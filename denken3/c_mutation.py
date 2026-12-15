"""Offline C mutation candidates. The output is never a professional receipt or admission."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import stat
import time
from time import perf_counter
from unicodedata import normalize

from . import c_mutation_engine as engine, c_source, c_workflow, c_producer, display_choices
from .catalog.adapt import AUTHORING_FIELDS
from . import c_mutation_common, c_mutation_families
from .c_mutation_families import family
from .c_producer import (_json, _raw, _save, _tie_source, canonical, digest,
                         projection)

_HINT_TOKENS = {
    "flow": ("流量", "使用水量", "流入量"),
    "head": ("落差", "水頭"),
    "efficiency": ("効率",),
    "output": ("出力",),
    "density": ("密度",),
    "gravity": ("重力加速度",),
}
_CHECK_TYPES = {"required_thought_process", "validity_conditions_and_constraints",
                "physical_constraints_on_modification", "topology_change_precautions"}
_MAX_RUNS = 512
_FILES = {"plan.json", "candidate.private.json", "blind.json",
          "machine-check.json", "opened.json"}
_REASONS = {"dependent-or-optional-B", "knowledge-or-law-not-supported",
            "display-check-failed", "opened-key-or-unit-mismatch",
            "human-editorial-review-and-rights-required", "unsupported-or-invalid-plan",
            "source-missing-or-inconsistent", "unsupported-family-or-topic", "deadline", "search-exhausted",
            "physical-exhausted", "unsupported", "invalid-input", "opened-explanation-mismatch"}
_METRICS = {"attempts", "physical", "rendered", "verified", "preflight"}


def _private_dir(path):
    m = path.lstat().st_mode
    _require(stat.S_ISDIR(m) and not m & 0o077)


def _cache(dest, identity, version, attempts):
    _private_dir(dest)
    path = dest / "result.json"
    _require(not path.is_symlink() and path.is_file() and path.stat().st_size <= 16384)
    result = _json(path.read_bytes())
    _require(set(result) in ({"job", "version", "files", "status", "reason", "metrics"},
                            {"job", "version", "files", "status", "reason", "metrics", "editorial_flags"})
             and result["job"] == identity and result["version"] == version
             and result["status"] in {"candidate", "HOLD"} and result["reason"] in _REASONS
             and isinstance(result["files"], dict) and result["files"].keys() <= _FILES
             and isinstance(result["metrics"], dict) and result["metrics"].keys() <= _METRICS
             and all(type(v) is int and 0 <= v <= attempts for v in result["metrics"].values())
             and isinstance(result.get("editorial_flags", []), list)
             and all(isinstance(x, str) and re.fullmatch(r"[EW]_[A-Z0-9_]{1,70}|draft-or-source-incomplete", x)
                     for x in result.get("editorial_flags", [])))
    if result["status"] == "candidate":
        _require(result["reason"] == "human-editorial-review-and-rights-required"
                 and bool(result["metrics"].get("verified"))
                 and set(result["files"]) == (_FILES if _review_ready(result.get("editorial_flags", []))
                                               else _FILES - {"opened.json"}))
    else:
        _require("opened.json" not in result["files"] and not result["metrics"].get("verified"))
    for name, pin in result["files"].items():
        _pin(dest / name, pin)
    return result


def _pin(path, sha, maximum=16 * 1024**2):
    if (not re.fullmatch(r"[0-9a-f]{64}", sha) or path.is_symlink()
            or not path.is_file() or path.stat().st_size > maximum):
        raise ValueError("input-pin")
    data = path.read_bytes()
    if len(data) > maximum or _raw(data) != sha:
        raise ValueError("input-pin")
    return data


def _require(ok):
    if not ok:
        raise ValueError("unsupported-or-invalid-source-contract")


def _values(value, depth=0):
    """Lead extraction only: never return raw data, clauses or executable expressions."""
    if depth > 3:
        return
    if isinstance(value, str):
        yield normalize("NFKC", value[:8000])
    elif isinstance(value, list):
        for item in value[:40]:
            yield from _values(item, depth + 1)
    elif isinstance(value, dict):
        for key, item in list(value.items())[:40]:
            yield from _values(key, depth + 1)
            yield from _values(item, depth + 1)


def hints(db, item, revision, content):
    row = db.execute("""
        SELECT content_hash, json_extract(body,'$.ai_analysis.original_question_generation')
          FROM current_items WHERE id=? AND revision=?""", (item, revision)).fetchone()
    _require(row and row[0] == content)
    obj = json.loads(row[1] or "{}")
    _require(isinstance(obj, dict))
    result = {}
    for field in AUTHORING_FIELDS:
        if field not in obj:
            continue
        value = obj[field]
        strings = list(_values(value))
        tokens = sorted(k for k, aliases in _HINT_TOKENS.items()
                        if any(a in s for a in aliases for s in strings))
        # Each mention is only a lead, including negative statements. No constraints
        # or alternate targets are inferred from mention/non-mention.
        result[field] = {"shape": type(value).__name__, "mentions": tokens,
                         "review": "required" if field in _CHECK_TYPES else "unverified"}
    return result


def planning_leads(lead):
    def mentions(key):
        return lead.get(key, {}).get("mentions", [])
    return {
        "reviewQuantityCandidates": mentions("modifiable_parameters"),
        "reviewPrerequisites": sorted(set(mentions("validity_conditions_and_constraints"))
                                      | set(mentions("physical_constraints_on_modification"))),
        "reviewReasoning": mentions("required_thought_process"),
        "reviewDistractors": mentions("typical_error_causes"),
        "reviewAlternativeTargets": mentions("reverse_problem_conversion"),
        "reviewConditionChanges": mentions("non_numerical_transformations"),
        "reviewStructureChanges": mentions("topology_change_precautions"),
    }


def _review_ready(flags):
    # A paired numeric choice needs editorial review; preserve the warning and
    # still supply an opened payload. Never change the workflow's acceptance gate.
    return set(flags) <= {"W_NONSINGLE_REVIEW"}


def _source(job, db):
    opened = _json(_pin(Path(job["source"]), job["source_sha256"]))
    ledger = _json(_pin(Path(job["ledger"]), job["ledger_sha256"]))
    packet = _json(_pin(Path(job["packet"]), job["packet_sha256"]))
    # Pin reference structure, not old authored content. The selected slot's
    # original (not newly generated) comparison is separately witnessed.
    number = job["number"]
    _require(type(number) is int and 1 <= number <= len(ledger["slots"])
             and packet["sitting"] == ledger["sitting"] == job["sitting"]
             and digest(packet) == ledger["packet_hash"]
             and digest(packet["rules"]) == packet["rules_hash"] == ledger["rules_hash"]
             and packet["catalog"] == ledger["db_sha256"] == c_source.DATABASE
             and packet["corrections"] == "none-found-in-listing"
             and all(packet[k] == ledger[k] for k in ("paper_sha256", "answer_sha256")))
    if isinstance(opened, list):
        selected = [q for q in opened if q["row"]["number"] == number]
        _require(len(selected) == 1)
        opened = selected[0]
    header = {k: opened[k] for k in ("subject", "sitting", "day", "occurrence",
                                    "topic", "skill", "source_paper", "source")}
    source_fields = {"rule", "answers", "catalog", "pages", "day", "paperRender", "comparison",
                     "keyRender", "answerPage", "official", "ref", "printed", "permutation",
                     "lawStatus", "topicReason", "paperOnly", "originalLaw", "targetLaw", "exceptions"}
    _require(header["source"].keys() <= source_fields)
    if header["source"]["ref"] is not None:
        _require(set(header["source"]["ref"]) == {"item", "revision", "ordinal", "hash"})
    stub = {**header, "row": {"number": number}, "change": "numeric"}
    slot = _tie_source(stub, ledger)
    _require(header["source"]["answerPage"] in packet["key_pages"]
             and header["source"]["official"] == packet["rows"][number-1]["positions"]
             and header["topic"] in job["topics"])
    route = family(job["family"])
    if (slot["section"] != (route.section if route else "A") or
            len(slot["points"]) != (route.parts if route else 1)):
        return "dependent-or-optional-B", header, slot, {}, ledger, packet
    if header["subject"] == "law":
        return "knowledge-or-law-not-supported", header, slot, {}, ledger, packet
    if route is None or header["topic"] not in route.topics:
        return "unsupported-family-or-topic", header, slot, {}, ledger, packet
    _require(digest(opened["parameterSpec"]) == digest(job["spec"]))
    ref = header["source"]["ref"]
    if ref is None and "paperOnly" in header["source"] and len(slot["candidates"]) == 1:
        # An ambiguous DB index can suggest editing leads, not identity or an
        # original answer. The official-only source keeps its editorial pin.
        ref = slot["candidates"][0]
    lead = hints(db, ref["item"], ref["revision"], ref["hash"]) if ref else {}
    return None, header, slot, lead, ledger, packet


def _build(job, mutation, seed, max_attempts, deadline, engine_pin, src, clocks):
    hold, header, slot, lead, ledger, packet = src
    # The only data crossing the engine boundary are explicit typed parameters.
    # The curated mapping retains origin but a mention tagged here is not a rule.
    metrics = {"attempts": 0, "physical": 0, "rendered": 0, "verified": 0, "preflight": 0}
    result = {"status": "HOLD", "reason": hold, "metrics": metrics}
    if hold:
        return result, {}
    route = family(job["family"])
    if mutation not in route.modes:
        result["reason"] = "unsupported"
        return result, {}
    start = perf_counter()
    generated = route.module.generate(job["family"], mutation, job["spec"], seed,
                                      max_attempts, deadline)
    clocks["generation"] += perf_counter() - start
    metrics.update(attempts=generated["attempts"], physical=generated["physical"])
    if "hold" in generated:
        result["reason"] = generated["hold"] if generated["hold"] in _REASONS else "search-exhausted"
        return result, {}
    metrics["rendered"] = 1
    row = generated["row"]
    row["number"] = slot["number"]
    (part,) = row["parts"]
    (part["points"],) = slot["points"]
    ident = digest([header["occurrence"], job["family"], mutation, generated["params"],
                    generated["target"]])
    draft = {**header, "row": row, "id": "c-mut-" + ident, "revision": 1,
             "author": "c-mutation-generator (machine draft)", "change": mutation,
             "plan": dict(reason={"numeric": "原典と同じ計算対象の数値改変。",
                                  "condition": ("運転方向ごとに異なる損失条件を扱う条件改変。"
                                                if job["family"] == "hydro" else "原典に対応する条件改変。"),
                                  "inverse": "既知量と求める量を入れ替える逆問題。"}[mutation]
                                 + "原典との難易度・技能同等性は未校正。",
                          conditions="表示条件と制約の対応範囲内。",
                          method="定義された量の関係と単位換算。",
                          difficulty="uncalibrated", secondary=[], units=[generated["unit"]],
                          rounding=[generated["rounding"]], dependencies=[[]],
                          diagram="machine-pending" if row["figure"] else "none")}
    blind = projection([draft])
    (visible,) = _json(blind)
    plan = {"version": engine_pin, "seed": seed, "family": job["family"], "mutation": mutation,
            "familyContract": route.protocol,
            "officialSource": {"paper": header["source_paper"], "occurrence": header["occurrence"],
                               "sitting": header["sitting"], "number": slot["number"],
                               "section": slot["section"], "points": slot["points"],
                               "skill": header["skill"], "topic": header["topic"],
                               "ruleHash": header["source"]["rule"]},
            "analysisLeads": lead, "editorReviewQueue": planning_leads(lead),
            "reviewedInput": job["spec"], "adopted": generated["params"],
            "delivery": "HOLD"}
    files = {"plan.json": canonical(plan), "candidate.private.json": canonical([draft]),
             "blind.json": blind}
    start = perf_counter()
    try:
        check = route.module.verify_visible(visible)
    except (ValueError, ArithmeticError):
        result["reason"] = "display-check-failed"
        return result, files
    finally:
        clocks["blindCheck"] += perf_counter() - start
    # Opening step: the checker was called with display data only.
    if (type(check["choice"]) is not int or not 1 <= check["choice"] <= 5
            or check.get("unique") is not True
            or not isinstance(check.get("option_verdicts"), list)
            or not all(type(v) is bool for v in check["option_verdicts"])
            or check["option_verdicts"] != [j == check["choice"] for j in range(1, 6)]
            or type(part["correct"]) is not int
            or check["choice"] != part["correct"] or check["unit"] != generated["unit"]):
        result["reason"] = "opened-key-or-unit-mismatch"
        return result, files
    verify_opened = getattr(route.module, "verify_opened", None)
    if verify_opened:
        try:
            verify_opened(visible, check, part)
        except (ValueError, KeyError, IndexError, ArithmeticError):
            result["reason"] = "opened-explanation-mismatch"
            return result, files
    metrics["verified"] = 1
    if row["figure"]:
        # Reviewed by the display parser for its bounded table/SVG grammar only.
        # A professional receipt is still required; see machine-check.json.
        draft["plan"]["diagram"] = "reviewed"
        files["candidate.private.json"] = canonical([draft])
    files["machine-check.json"] = canonical({"schema": "c-display-check-v1", "delivery": "HOLD",
                                             "opened_sha256": _raw(files["candidate.private.json"]),
                                             "blind_sha256": _raw(blind),
                                             "openedMatch": True, "check": check})
    flags = c_workflow._preflight(draft, ledger, packet)
    if not flags:
        metrics["preflight"] = 1
    if _review_ready(flags):
        files["opened.json"] = files["candidate.private.json"]
    result.update(status="candidate", reason="human-editorial-review-and-rights-required",
                  editorial_flags=flags)
    return result, files


def display_identity(blind, occurrence):
    """Conservative display equality only. Ignore run IDs and option order.
    This does not prove equality of rearranged prose/diagrams or conceptual novelty.
    """
    (entry,) = _json(blind)
    row = entry["row"]
    parts = []
    for p in row["parts"]:
        labels = sorted(digest([c["text"], c["math"], c["cells"]]) for c in p["choices"])
        parts.append([p["prompt"], p["formula"], p["columns"], labels])
    return digest([occurrence, row["stem"], row["figure"], parts])


def run(manifest, db_path, destination, *, seconds=30, max_attempts=64):
    _require(type(seconds) is int and 1 <= seconds <= 120
             and type(max_attempts) is int and 1 <= max_attempts <= 500)
    _private_dir(destination)
    _require(not destination.resolve().is_relative_to(db_path.resolve()))
    jobs = _json(manifest)
    _require(isinstance(jobs, list) and 0 < len(jobs) <= 64)
    count = 0
    for j in jobs:
        _require(isinstance(j, dict) and isinstance(j["modes"], list)
                 and 0 < len(j["modes"]) <= 3 and isinstance(j["seeds"], list)
                 and 0 < len(j["seeds"]) <= 64
                 and all(type(s) is int and 0 <= s <= 2**63-1 for s in j["seeds"])
                 and all(m in ("numeric", "condition", "inverse") for m in j["modes"])
                 and len(set(j["modes"])) == len(j["modes"])
                 and len(set(j["seeds"])) == len(j["seeds"])
                 and isinstance(j.get("family"), str) and len(j["family"]) <= 40)
        count += len(j["seeds"]) * len(j["modes"])
    _require(count <= _MAX_RUNS)
    modules = [engine, c_source, c_workflow, c_producer, display_choices,
               c_mutation_common, c_mutation_families]
    routes = {k: family(k) for k in sorted({j["family"] for j in jobs})}
    common_pins = [_raw(Path(module.__file__).read_bytes()) for module in modules]
    route_pins = {r.module.__name__: digest([_raw(Path(x.__file__).read_bytes())
                                           for x in (r.module, *getattr(r.module, "VERSION_DEPS", ()))])
                  for r in routes.values() if r is not None}
    index = _raw(Path(__file__).read_bytes())
    version = digest([common_pins, route_pins, index])
    results, stats, times, counts, seen = [], Counter(), Counter(), Counter(), {}
    begin = time.monotonic()
    deadline = begin + seconds
    with c_source.readonly(db_path) as db:
        for j in jobs:
            start = perf_counter()
            source_error = False
            try:
                src = _source(j, db)
            except (ValueError, OSError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
                source_error = True
            times["source"] += perf_counter() - start
            route = routes[j["family"]]
            item_version = digest([common_pins, route_pins.get(route.module.__name__) if route else None, index])
            per_job = {k: v for k, v in j.items()
                       if k not in ("modes", "seeds", "source", "packet", "ledger")}
            for mutation in j["modes"]:
                for seed in j["seeds"]:
                    identity = digest([item_version, per_job, mutation, seed, max_attempts])
                    dest = destination / identity
                    report = dest / "result.json"
                    cached = False
                    if source_error:
                        result = {"status": "HOLD", "reason": "source-missing-or-inconsistent", "metrics": {}}
                    elif os.path.lexists(report):
                        start = perf_counter()
                        result = _cache(dest, identity, item_version, max_attempts)
                        times["cache"] += perf_counter() - start
                        cached = True
                    elif time.monotonic() >= deadline:
                        result = {"status": "HOLD", "reason": "deadline", "metrics": {}}
                    else:
                        if os.path.lexists(dest):
                            _private_dir(dest)
                        try:
                            result, files = _build(j, mutation, seed, max_attempts, deadline, item_version, src, times)
                        except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, ArithmeticError):
                            result, files = ({"status": "HOLD", "reason": "unsupported-or-invalid-plan",
                                              "metrics": {}}, {})
                        # Timeouts are resumable, not immutable negative results.
                        if time.monotonic() >= deadline:
                            result = {"status": "HOLD", "reason": "deadline",
                                      "metrics": result["metrics"]}
                        elif result["reason"] != "deadline":
                            for name, data in files.items():
                                _save(dest / name, data)
                            result.update(job=identity, version=item_version,
                                          files={name: _raw(data) for name, data in files.items()})
                            _save(report, canonical(result))
                    report_row = dict(result, job=identity, cached=cached, mutation=mutation,
                                      family=j["family"] if route else "unsupported")
                    if result["status"] == "candidate" and "blind.json" in result.get("files", {}):
                        signature = display_identity(_pin(dest / "blind.json", result["files"]["blind.json"]),
                                                     src[1]["occurrence"])
                        seen.setdefault(signature, []).append(report_row)
                    counts[report_row["family"], result["status"], result["reason"]] += 1
                    results.append(report_row)
                    if not cached:
                        stats.update(result["metrics"])
    for entries in seen.values():
        keeper = min(e["job"] for e in entries)
        for e in entries:
            if e["job"] != keeper:
                e["duplicateOf"] = keeper
    return {"runs": results, "mechanical": dict(stats), "version": version,
            "duplicateDisplays": sum(len({x["job"] for x in es})-1 for es in seen.values()),
            "phaseMs": {key: round(v*1000, 2) for key, v in times.items()},
            "counts": [{"family": k[0], "status": k[1], "reason": k[2], "count": v}
                       for k, v in sorted(counts.items())],
            "elapsedMs": round((time.monotonic()-begin)*1000, 2), "admissions": 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("pin")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--attempts", type=int, default=64)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        args.destination.mkdir(mode=0o700, exist_ok=True)
        _require(not args.destination.is_symlink() and not args.destination.stat().st_mode & 0o077)
        result = run(_pin(args.manifest, args.pin), args.database, args.destination,
                     seconds=args.seconds, max_attempts=args.attempts)
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError, ArithmeticError):
        parser.exit(1, "HOLD: private inputs, cache or budget failed validation\n")
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
