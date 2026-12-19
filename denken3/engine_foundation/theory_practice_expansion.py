"""Assemble 5-question Theory New C (practice) drill sets for the 5 expanded domains.

Covers electrostatics, magnetism, dc, three_phase, and measurement (5 distinct
independently verified families per domain = 25 practice items total), with
fail-closed cross-mode non-overlap checking, Worker display projection, visible-only
blind verification, and balanced answer-position selection.
"""
from __future__ import annotations

from collections import Counter
from copy import deepcopy

from .bank_corpus import max_similarity
from .full_families import SPEC, make_extension
from .full_family_blind import solve_visible
from .theory_bank import PEER_THRESHOLD
from .theory_breadth import shared_guard
from .theory_full_exam import _project_choices

EXPANDED_DOMAINS = ("electrostatics", "magnetism", "dc", "three_phase", "measurement")
SET_SIZE = 5
DOMAIN_LABELS = {
    "electrostatics": "静電気",
    "magnetism": "電磁気",
    "dc": "直流回路・過渡現象",
    "three_phase": "三相交流",
    "measurement": "電気計測",
}


def domain_families(domain: str) -> tuple[str, ...]:
    if domain not in EXPANDED_DOMAINS:
        raise ValueError(f"HOLD: unsupported expanded theory practice domain: {domain}")
    return tuple(k for k, (d, _, _) in SPEC.items() if d == domain)


def _select_five(domain: str, candidates: list[dict]) -> list[dict]:
    from ortools.sat.python import cp_model as cp

    kinds = domain_families(domain)
    if len(kinds) < SET_SIZE:
        raise ValueError(f"HOLD: insufficient families for {domain}")
    m = cp.CpModel()
    z = [m.new_bool_var(f"sel_{i}") for i in range(len(candidates))]
    m.add(sum(z) == SET_SIZE)
    for k in kinds:
        cols = [v for v, c in zip(z, candidates) if c["kind"] == k]
        m.add(sum(cols) <= 1)
    # Require 5 distinct families and balanced answer positions (max 2 per pos, >=3 distinct pos).
    present = []
    for pos in range(5):
        cnt = sum(v for v, c in zip(z, candidates) if c["answer_index"] == pos)
        m.add(cnt <= 2)
        p = m.new_bool_var(f"pos_{pos}")
        m.add(cnt > 0).only_enforce_if(p)
        m.add(cnt == 0).only_enforce_if(p.Not())
        present.append(p)
    m.add(sum(present) >= 3)
    m.maximize(10_000 * sum(present) - sum((i + 1) * v for i, v in enumerate(z)))
    solver = cp.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_deterministic_time = 5
    status = solver.solve(m)
    if status not in (cp.OPTIMAL, cp.FEASIBLE):
        raise ValueError(f"HOLD: infeasible balanced 5-question practice set for {domain}")
    return [c for v, c in zip(z, candidates) if solver.value(v)]


def assemble_theory_domain_drill(
    domain: str,
    corpus: tuple[str, ...],
    *,
    seeds: tuple[int, ...] = (20261231, 20261232, 20261233, 20261234, 20261235),
    exclude_parts: tuple[dict, ...] = (),
    peer_parts: tuple[dict, ...] = (),
    require_2way: bool = False,
) -> dict:
    """Build one fail-closed 5-question New C practice set for a Theory domain."""
    kinds = domain_families(domain)
    pool: list[dict] = []
    seen_fp: set[str] = set()
    guard_parts = tuple(exclude_parts) + tuple(peer_parts)
    for seed in seeds:
        for k in kinds:
            row = make_extension(k, seed, corpus, require_2way=True) if require_2way else make_extension(k, seed, corpus)
            if row.get("status") != "candidate" or row.get("gates_passed") is not True:
                continue
            if row["case_fingerprint"] in seen_fp:
                continue
            if guard_parts and shared_guard([row], guard_parts)["status"] != "PASS":
                continue
            seen_fp.add(row["case_fingerprint"])
            pool.append(row)

    # Project choices through the exact Worker CBT contract before selecting positions.
    groups = [{"parts": [deepcopy(p)]} for p in pool]
    invalid = _project_choices(groups)
    eligible = [g["parts"][0] for g in groups if g["parts"][0]["id"] not in invalid]
    available = {p["kind"] for p in eligible}
    if len(available) < SET_SIZE:
        missing = ",".join(sorted(set(kinds) - available))
        raise ValueError(f"HOLD: {domain}: {len(available)}/{SET_SIZE} eligible families; unavailable={missing}")
    chosen = _select_five(domain, eligible)

    # Post-selection peer similarity & visible-only blind verification.
    if require_2way:
        from .explanation2way import VERSION as TWOWAY_VERSION, validate_explanation2way
    for idx, item in enumerate(chosen, 1):
        others = tuple(q["stem"] for q in chosen if q is not item)
        peer = max_similarity(item["stem"], others)
        if peer >= PEER_THRESHOLD:
            raise ValueError(f"HOLD: intra-drill peer collision in {domain}")
        if solve_visible({"stem": item["stem"], "choices": item["choices"]}) != item["answer_id"]:
            raise ValueError(f"HOLD: post-projection blind disagreement in {domain}")
        if require_2way:
            validate_explanation2way(
                item.get("explanation2way"), expected_kind="calculation", correct_index=item["answer_index"]
            )
        item["number"] = idx
        item["points"] = 5
        item["peer_score"] = peer

    pos_counts = dict(sorted(Counter(p["answer_index"] for p in chosen).items()))
    out = {
        "schema": "v25-theory-practice-expansion/1",
        "subject": "theory",
        "mode": "practice",
        "domain": domain,
        "domain_label": DOMAIN_LABELS[domain],
        "max_points": 25,
        "items": chosen,
        "evidence": {
            "set_size": len(chosen),
            "distinct_families": len({p["kind"] for p in chosen}),
            "position_counts": pos_counts,
            "cross_mode_guard": shared_guard(chosen, exclude_parts) if exclude_parts else {"status": "NOT_CHECKED", "pairs": 0},
        },
    }
    if require_2way:
        out["explanationPolicy"] = TWOWAY_VERSION
    return out


def assemble_all_expanded_theory_drills(
    corpus: tuple[str, ...],
    *,
    exclude_parts: tuple[dict, ...] = (),
    require_2way: bool = False,
) -> dict:
    """Assemble all 5 expanded Theory New C drill sets (25 items total)."""
    sets = {}
    all_items = []
    for i, domain in enumerate(EXPANDED_DOMAINS):
        base = 20261240 + i * 10
        seeds = tuple(base + j for j in range(5))
        drill = assemble_theory_domain_drill(
            domain,
            corpus,
            seeds=seeds,
            exclude_parts=exclude_parts,
            peer_parts=tuple(all_items),
            require_2way=require_2way,
        )
        sets[domain] = drill
        all_items.extend(drill["items"])
    bundle = {
        "schema": "v25-theory-practice-expansion-bundle/1",
        "subject": "theory",
        "mode": "practice",
        "domains": list(EXPANDED_DOMAINS),
        "total_items": len(all_items),
        "sets": sets,
    }
    if require_2way:
        from .explanation2way import VERSION as TWOWAY_VERSION
        bundle["explanationPolicy"] = TWOWAY_VERSION
    return bundle


def _active_inventories(exam, practice):
    """Check the complete owner-only comparator frames, not a caller-selected subset."""
    from .theory_full_exam import CORPUS_DIGEST
    def valid_part(p):
        return isinstance(p, dict) and all(isinstance(p.get(k), str) and p[k].strip()
                                           for k in ("id", "case_fingerprint", "stem"))
    if not isinstance(exam, dict) or not isinstance(practice, dict):
        raise ValueError("HOLD: missing theory comparator documents")
    if (exam.get("schema") != "v25-theory-elective-exam/1" or exam.get("mode") != "original"
            or exam.get("presentation") != "learner"
            or (exam.get("evidence") or {}).get("corpus_sha256") != CORPUS_DIGEST):
        raise ValueError("HOLD: unrecognized theory mock comparator")
    majors = exam.get("items")
    if not isinstance(majors, list) or len(majors) != 18:
        raise ValueError("HOLD: need all 18 offered mock majors, including both B alternatives")
    groups = []
    for n, g in enumerate(majors, 1):
        if (not isinstance(g, dict) or g.get("number") != n or g.get("section") != ("A" if n <= 14 else "B")
                or not isinstance(g.get("parts"), list) or len(g["parts"]) != (1 if n <= 14 else 2)):
            raise ValueError("HOLD: incomplete theory mock frame")
        groups.extend(g["parts"])
    drills = practice.get("items")
    if (practice.get("schema_version") != "denken3-theory-bank-review/1" or practice.get("subject") != "theory"
            or practice.get("mode") != "practice" or practice.get("presentation") != "learner"
            or practice.get("corpus_sha256") != CORPUS_DIGEST or not isinstance(drills, list) or len(drills) != 10
            or not all(valid_part(p) for p in groups + drills)
            or Counter(p.get("domain") for p in drills) != {"electronics": 5, "ac": 5}
            or len({p["id"] for p in groups + drills}) != 32):
        raise ValueError("HOLD: incomplete or duplicate mock/practice inventory")
    return tuple(groups), tuple(drills)


def audit_against_active(corpus, exam, practice):
    """Try each complete set separately; partial supply and absent comparators are never PASS."""
    mock, drills = _active_inventories(exam, practice)
    results = {}
    accepted = []
    for i, domain in enumerate(EXPANDED_DOMAINS):
        base = 20261240 + 10 * i
        try:
            out = assemble_theory_domain_drill(domain, corpus, seeds=tuple(range(base, base + 5)),
                                              exclude_parts=mock, peer_parts=drills + tuple(accepted))
        except ValueError as e:
            if not str(e).startswith("HOLD:"):
                raise
            results[domain] = {"status": "HOLD", "reason": str(e)}
            continue
        accepted.extend(out["items"])
        results[domain] = {"status": "PASS", "count": len(out["items"]),
                           "against_mock": out["evidence"]["cross_mode_guard"],
                           "against_existing_practice": shared_guard(out["items"], drills)}
    return {"scope": "local_only_no_registration", "eligible": len(accepted),
            "status": "PASS" if len(accepted) == len(EXPANDED_DOMAINS)*SET_SIZE else "HOLD",
            "domains": results}


def main():
    """Read only digest-pinned local snapshots; stdout contains aggregates, never private stems."""
    import argparse
    import json
    from pathlib import Path
    from hashlib import sha256
    from .bank_corpus import load_corpus
    from .theory_full_exam import CORPUS_DIGEST

    parser = argparse.ArgumentParser(description=main.__doc__)
    for key in ("corpus", "mock", "practice"):
        parser.add_argument("--"+key, type=Path, required=True)
    for key in ("mock", "practice"):
        parser.add_argument("--"+key+"-sha256", required=True)
    args = parser.parse_args()
    def pinned(path, digest):
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != digest:
            raise ValueError("HOLD: private comparator digest mismatch")
        return json.loads(raw)
    report = audit_against_active(load_corpus(args.corpus, expected_sha256=CORPUS_DIGEST),
                                  pinned(args.mock, args.mock_sha256),
                                  pinned(args.practice, args.practice_sha256))
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] == "PASS" else 2


if __name__ == "__main__":
    raise SystemExit(main())
