"""Private P3B review reconciliation. Only counts leave this module.

An image review is an observation supplied by a reviewer, not something a
position join or a hash can prove. Replay against a fresh phase3_source
projection, externally retained LOCAL hash pins and a separate solver.
No call grants catalogue eligibility, expert approval, rights or release.
"""

from collections import Counter
from copy import deepcopy
from math import isclose, isfinite

from .models import digest
from .phase3_source import DIGEST, SITTINGS


def _require(condition):
    if not condition:
        raise ValueError("inconsistent private comparison or candidate evidence")


def _hash(value):
    return isinstance(value, str) and DIGEST.fullmatch(value) is not None


def _positions(values, count):
    _require(isinstance(values, list) and len(values) == count)
    _require(all(type(i) is int and 1 <= i <= 5 for i in values))


def _state(row, slot, indexed):
    """Order records map each paper position to its catalogue position."""
    number = int(slot["number"])
    count = len(slot["points"])
    _require(type(row["number"]) is int and row["number"] == indexed["number"] == number)
    _require(row["group"] == slot["group"] and digest(row["points"]) == digest(slot["points"]))
    _require(row["position"] == indexed["status"] and row["catalog"] == indexed["catalog_refs"])
    _require(row["independent_approval"] is False and row["rights"] is False and row["delivery"] == "HOLD")
    _require(isinstance(row["reason"], str) and row["reason"].strip())
    pages = row["pages"]
    _require(pages and all(type(p) is int and p > 0 for p in pages) and pages == sorted(set(pages)))
    _require(len(row["rendered"]) == len(pages) and all(map(_hash, row["rendered"])))
    _require(_hash(row["payload"]))
    stem, diagram = row["stem"], row["diagram"]
    official, printed, order = row["paper_key"], row["catalog_key"], row["order"]
    _positions(official, count)
    if row["position"] == "missing":
        _require(stem == diagram == "missing" and printed == order == row["catalog"] == [])
        return "missing"
    # Ambiguous joins, unresolved parts and unsupported key shapes stop this protocol.
    _require(row["position"] == "associated" and len(row["catalog"]) == 1)
    ref = row["catalog"][0]
    _require(not ref.get("part") and _hash(ref["hash"]) and _hash(ref["item"]))
    _require(type(ref["revision"]) is int and ref["revision"] > 0)
    _positions(printed, count)
    _require(stem in ("same", "changed", "review") and diagram in ("same", "NA", "changed", "review"))
    _require(len(order) == count)
    for mapping in order:
        if mapping is not None:
            _positions(mapping, 5)
            _require(len(set(mapping)) == 5)
    if "changed" in (stem, diagram) or None in order:
        return "changed"
    if "review" in (stem, diagram):
        return "review"
    if any(m[x-1] != y for m, x, y in zip(order, official, printed, strict=True)):
        return "key_review"
    if any(m != [1, 2, 3, 4, 5] for m in order):
        return "permuted"
    # A disagreement between printed and explanation keys in the DB is also a hold.
    if indexed["key_comparisons"] != ["key_position_matches"] * count:
        return "key_review"
    return "equivalent"


def _verify_candidate(candidate, row, pins, solve):
    """Only a freshly replayed, uniquely nearest numeric answer counts here."""
    _require(candidate["source"] == pins["review"] and candidate["source_slot"] == digest(row))
    _require(candidate["group"] == row["group"] and candidate["release"] == "HOLD")
    _require(type(candidate["approval"]) is int and candidate["approval"] == 0)
    _require(type(candidate["rights"]) is int and candidate["rights"] == 0)
    _require(candidate["recipe"] and candidate["teaching"] and candidate["skills"])
    blind = candidate["blind"]
    _require(candidate["seal"] == digest(blind))
    _require(blind["common"] and blind["data"])
    report = candidate["verification"]
    for name in ("generator", "verifier"):
        _require(_hash(pins[name]) and report[name] == pins[name])
    # Only the frozen displayed givens go to the separate equation path.
    replay = solve(deepcopy(blind))
    for p, points, ans, traps, saved, result in zip(
        blind["subquestions"], row["points"], candidate["solution"], candidate["traps"],
        report["methods"], replay, strict=True
    ):
        unit, value, method = result
        _require(unit == p["unit"] == saved["unit"] and method and method == saved["way"])
        _require(p["points"] == points and p["prompt"])
        choices = p["options"]
        _require(len(choices) == len(set(choices)) == len(traps) == 5 and all(traps))
        _require(all(type(v) in (int, float) and isfinite(v) for v in choices))
        _require(isfinite(value) and isclose(value, ans["unrounded"], rel_tol=1e-12))
        _require(float(value) == saved["value"])
        distances = [abs(v-float(value)) for v in choices]
        _require(distances == saved["distance_by_position"] and all(map(isfinite, distances)))
        first, second = sorted(distances)[:2]
        guard = abs(value)*1e-12
        _require(saved["guard"] == guard and second-first > 2*guard)
        _require(isclose(ans["margin"], second-first, rel_tol=1e-10))
        _require(type(ans["position"]) is int and ans["position"] == distances.index(first)+1)
        _require(traps.count("正") == 1 and traps[ans["position"]-1] == "正")


def reconcile(sitting, *, association, review, pins, candidates=(), solve=None):
    """Return aggregate counts only; unexpected evidence fails closed.

    association: inspect_sitting(..., official_key=...)[1] against the pinned DB.
    pins: independently kept hashes of sources, review, per-slot payloads,
    and (if provided) frozen candidates, generator and independent solver.
    Not a signature. Compare actual input bytes to pins before calling.
    """
    _require(sitting in SITTINGS and sitting.matches_profile())
    rules = sitting.rules()
    _require(association["rules"] == rules and review["rule"] == digest(rules))
    _require(review["sitting"] == rules["sitting"] and review["timing"] == sitting.profile.minutes)
    _require(review["review_by"] and review["version"] and review["rule_pages"])
    for key in ("db", "archive", "paper", "key", "policy"):
        _require(_hash(pins[key]) and review[key] == pins[key])
    _require(association["official_file_sha256"] == {key: pins[key] for key in ("paper", "key")})
    _require(pins["review"] == digest(review))
    states = Counter()
    allowed = {}
    seen = set()
    for slot, indexed, row, stamp in zip(
        rules["slots"], association["slots"], review["rows"], pins["payloads"], strict=True
    ):
        _require(row["payload"] == stamp)
        state = _state(row, slot, indexed)
        _require(state == row["state"])
        states[state] += 1
        if state == "equivalent":
            item = row["catalog"][0]["item"]
            _require(item not in seen)
            seen.add(item)
            allowed[row["number"]] = row
    checked = set()
    for candidate in candidates:
        n = candidate["slot"]
        _require(type(n) is int and n in allowed and n not in checked and callable(solve))
        _require(pins["candidates"].get(str(n)) == digest(candidate))
        _verify_candidate(candidate, allowed[n], pins, solve)
        checked.add(n)
    _require(set(pins["candidates"]) == {str(n) for n in checked})
    return dict(sitting=rules["sitting"], slots=len(rules["slots"]), states=dict(states),
                numeric_candidates=len(checked), checked_units=sum(len(allowed[n]["points"]) for n in checked),
                candidate_coverage_complete=len(checked) == len(rules["slots"]),
                expert_approvals=0, rights=0, delivery="HOLD")
