"""Private, offline C planning. Prepare only changed slots for blind review; never authorize."""
import argparse
from collections import Counter
from pathlib import Path
import json
import re
import time

from .catalog.adapt import AUTHORING_FIELDS
from .c_producer import (CHANGES, _frame, _json, _raw, _require, _save, _screen,
                         _sha, _take, _text, _tie_source, canonical, digest,
                         compare_transcript, projection, read_witness)

_ERRORS = (ValueError, TypeError, KeyError, AttributeError, IndexError, OverflowError)
_CONFLICTS = {"ambiguous-period-or-section", "competing", "structure-review"}


def _template(ledger, slot, day):
    """No solution, AI prose or claimed comparisons. The author supplies missing facts."""
    rules = ledger["rules"]
    subject, name = rules["profile"]["subject"], rules["sitting"]
    refs, n = slot["candidates"], slot["number"]
    selected = len(refs) == 1 and slot["status"] in {"position-only", "key-order-review"}
    ref = refs[0] if selected else None
    source = dict(rule=ledger["rules_hash"], answers=ledger["answer_sha256"],
                  catalog=ledger["db_sha256"], pages=slot["paper_pages"],
                  day=rules["profile"]["legal_reference_day"], paperRender=None,
                  comparison=None, keyRender=None, answerPage=None, official=[],
                  ref=_take(ref, ("item", "revision", "ordinal", "hash")) if selected else None,
                  printed=[], permutation=[], lawStatus=None if subject == "law" else "n/a")
    if not selected:
        source["topicReason"] = ""
    row = dict(number=n, stem="", figure="", solution_figure="", parts=[])
    for i, pts in enumerate(slot["points"]):
        part = dict(number="" if slot["section"] == "A" else ("(a)", "(b)")[i],
                    points=pts, columns=[], prompt="", formula="", lines=[], rationales=[""] * 5,
                    choices=[dict(id=f"c{k}", text="", math="", cells=[]) for k in range(1, 6)])
        if subject == "law":
            part["teaching"] = dict(basis="", referenceDay=day, afterIdea=False, mathml=[])
        row["parts"].append(part)
    size = len(row["parts"])
    return dict(id="", revision=1, author="", subject=subject, sitting=name, day=day, row=row,
                occurrence=ref["occurrence_hash"] if selected else slot["editorial_pin"],
                topic=subject + ":" + ref["topic"] if selected else "", skill="", change=None,
                source_paper=ledger["paper_sha256"], source=source,
                plan=dict(reason="", conditions="", method="", difficulty="uncalibrated",
                          secondary=[], units=[""] * size, rounding=[""] * size,
                          dependencies=[None] * size, diagram=None))


def _preflight(q, ledger, packet):
    """Fail early on predictable intake errors. No evaluator, solver or review receipt."""
    try:
        slot = _tie_source(q, ledger)
        _require(q["source"]["answerPage"] in packet["key_pages"] and
                 digest(q["source"]["official"]) == digest(packet["rows"][slot["number"]-1]["positions"]))
        projection([q])
        plan, row = q["plan"], q["row"]
        _require(_text(q["author"]) and _text(q["skill"]) and q["change"] in CHANGES
                 and type(q["revision"]) is int and q["revision"] > 0
                 and all(_text(plan[k]) for k in ("reason", "method", "conditions"))
                 and plan["diagram"] == ("reviewed" if row["figure"] or row["solution_figure"] else "none"))
        codes = []
        for i, (p, pts, unit, rnd, deps) in enumerate(zip(
                row["parts"], slot["points"], plan["units"], plan["rounding"],
                plan["dependencies"], strict=True)):
            _require(p["points"] == pts and type(p["correct"]) is int and 1 <= p["correct"] <= 5
                     and _text(unit) and _text(rnd) and _text(p["prompt"])
                     and isinstance(deps, list) and all(type(j) is int and 1 <= j <= i for j in deps)
                     and p["lines"] and all(map(_text, p["lines"]))
                     and len(p["rationales"]) == 5 and all(map(_text, p["rationales"])))
            report = _screen(p, row["figure"])
            codes.extend(report["errors"] + report["warnings"])
        return sorted(set(codes))
    except _ERRORS:
        return ["draft-or-source-incomplete"]


def prepare(root, request):
    """Input is an independently held request. One sitting/set, one selected proof per slot."""
    r = _json(request)
    name, day = r["sitting"], r["targetDay"]
    _require(re.fullmatch(r"(theory|power|law):[0-9]{4}:(annual|first|second)", name)
             and re.fullmatch("[a-z0-9][a-z0-9-]{0,47}", r["set_id"])
             and r["kind"] in {"real", "synthetic"}
             and type(r["revision"]) is int and 0 < r["revision"] < 2**53
             and isinstance(r["proofs"], list))
    def pinned(path, key):
        _require(not path.is_symlink() and _sha(r[key]))
        data = path.read_bytes()
        _require(_raw(data) == r[key])
        return data
    sources = {k: pinned(root / f"{name.replace(':','-')}.{k}.json", k)
               for k in ("ledger", "packet")}
    ledger, packet = map(_json, sources.values())
    rules = _frame(ledger)
    _require(name == rules["sitting"] == packet["sitting"] and digest(packet) == ledger["packet_hash"]
             and digest(packet["rules"]) == packet["rules_hash"] == ledger["rules_hash"]
             and packet["catalog"] == ledger["db_sha256"] and packet["corrections"] == "none-found-in-listing"
             and all(packet[k] == ledger[k] for k in ("paper_sha256", "answer_sha256"))
             and (bool(day) if name.startswith("law:") else day is None))
    transcript = pinned(root / (name.replace(":", "-") + ".transcript.json"), "transcript")
    compare_transcript(packet, transcript, r["transcript"])
    # Optional editorial routing only. A non-single scalar/vector choice is not
    # machine-cleared or made eligible for proof reuse/admission by this flag.
    review_paired = r.get("reviewPairedNumeric", False)
    _require(type(review_paired) is bool)
    old, cache = {}, {}
    for proof in r["proofs"]:
        rec, _ = read_witness(root, proof, cache)
        q = rec["draft"]
        n = q["row"]["number"]
        _require(q["sitting"] == name and n not in old and rec["pins"][name] == r["ledger"]
                 and rec["pins"][name + ".packet"] == r["packet"])
        old[n] = (proof, q, rec["flags"])
    drafts = {}
    if "opened" in r:
        seen = set()
        for q in _json(pinned(root / "opened.json", "opened")):
            n = q["row"]["number"]
            _require(type(n) is int and 1 <= n <= len(ledger["slots"]) and n not in drafts
                     and q["sitting"] == name and q["day"] == day and _text(q["id"]) and q["id"] not in seen)
            drafts[n] = q
            seen.add(q["id"])

    records, templates, retained, changed = [], [], [], []
    for slot in ledger["slots"]:
        n = slot["number"]
        _require(slot["editorial_pin"] == digest([ledger["packet_hash"], n, slot["candidates"]]))
        refs = []
        for ref in slot["candidates"]:
            refs.append(dict(_take(ref, ("item", "revision", "ordinal", "hash", "occurrence_hash")),
                             analysisFields=[k for k in AUTHORING_FIELDS if k in ref.get("analysis_fields", [])]))
        q = drafts.get(n)
        issues = []
        if n in old:
            proof, previous, flags = old[n]
            if q is None or digest(q) == digest(previous):
                if previous["day"] != day:
                    issues.append("target-day-changed")
                issues.extend(flags)
                state = "revise" if issues else "reuse"
                if not issues:
                    retained.append(proof)
            elif q["id"] == previous["id"] and (type(q["revision"]) is not int or
                                                   q["revision"] <= previous["revision"]):
                state, issues = "revise", ["revision-conflict"]
            else:
                state = "inspect"
        else:
            state = "inspect"
        if state == "inspect" and q is None:
            if slot["status"] in _CONFLICTS | {"missing"}:
                issues.append("needs-official-resolution")
            state = "source-hold" if issues else "edit"
            templates.append(_template(ledger, slot, day))
        elif state == "inspect":
            issues = _preflight(q, ledger, packet)
            paired_review = (review_paired and issues == ["W_NONSINGLE_REVIEW"]
                             and all(p["columns"] for p in q["row"]["parts"]))
            state = "revise" if issues and not paired_review else "blind"
            if state == "blind":
                changed.append(q)
        records.append(dict(number=n, units=len(slot["points"]), state=state, issues=issues,
                            source=slot["status"], pages=slot["paper_pages"], refs=refs,
                            editorialPin=slot["editorial_pin"], openedHash=digest(q) if q else None,
                            previousProof=old[n][0] if n in old else None))
    dest = root / "work" / _raw(request)
    # One immutable, independently reviewable batch per changed major (including all dependent parts).
    for q in changed:
        batch = dest / "review" / digest(q)
        for k, data in sources.items():
            _save(batch / f"{name.replace(':','-')}.{k}.json", data)
        _save(batch / "opened.json", canonical([q]))
        _save(batch / "blind.json", projection([q]))
        _save(batch / "blind-request.json", canonical({"opened": digest([q])}))
    summary = {field: dict(Counter(x[field] for x in records)) for field in ("state", "source")}
    summary.update(units=sum(x["units"] for x in records), slots=len(records),
                   gaps=len(records)-len(retained), approvalsIssued=0, delivery="HOLD")
    report = dict(schema="c-editorial-plan-v1", request=_raw(request), sitting=name,
                  set_id=r["set_id"], revision=r["revision"], kind=r["kind"],
                  targetDay=day, summary=summary, slots=records, reusable=retained)
    _save(dest / "edit.json", canonical(templates))
    if not summary["gaps"]:
        _save(dest / "package-request.json", canonical(dict(set_id=r["set_id"], revision=r["revision"],
                                                            proofs=retained, transcript=r["transcript"])))
    _save(dest / "plan.json", canonical(report))
    return report


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("private", type=Path)
    cli.add_argument("request", type=Path)
    cli.add_argument("pin")
    args = cli.parse_args()
    start = time.monotonic()
    try:
        request = args.request.read_bytes()
        _require(_raw(request) == args.pin)
        report = prepare(args.private, request)
    except (OSError, *_ERRORS):
        cli.exit(1, "HOLD: private request, frame or evidence mismatch\n")
    print(json.dumps(dict(report["summary"], request=report["request"],
                          elapsedMs=round(1000*(time.monotonic()-start), 1)), sort_keys=True))


if __name__ == "__main__":
    main()
