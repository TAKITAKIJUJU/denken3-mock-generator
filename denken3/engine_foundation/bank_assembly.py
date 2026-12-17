"""Assemble two isolated practice sets from gate-passed theory candidates.

This consumes the in-memory output of the quality gates, not raw, self-approved
external input. It does not read a catalog, mark approvals or register sets.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from dataclasses import dataclass


DOMAINS = ("electronics", "ac")
SET_SIZE = 5


@dataclass(frozen=True)
class _Item:
    id: str
    domain: str
    kind: str
    target: str
    answer_index: int
    case_fingerprint: str
    series_fingerprint: str | None


def _text(value):
    return isinstance(value, str) and value != "" and value.strip() == value


def _groups(rows, key):
    result = defaultdict(list)
    for i, row in enumerate(rows):
        result[key(row)].append(i)
    return result


def _unavailable(reason, evidence):
    return {"status": "UNAVAILABLE", "reason": reason, "sets": {}, "evidence": evidence}


def assemble(items):
    """Pick exactly five per domain or return no sets at all.

    Each ID, case fingerprint and (domain, kind, target) skill may occur at most
    once across a pair. An optional upstream series fingerprint also excludes
    alternate numeric versions or other known equivalents. Each set covers at
    least three kinds and targets, with at most two per kind/answer position.
    IDs are sorted before solving; the bounded single-worker CP-SAT search has
    a fixed seed and deterministic-time budget. No relaxation on a shortage.
    """
    from ortools.sat.python import cp_model

    rows = []
    excluded = Counter()
    seen = set()
    for raw in items:
        if not isinstance(raw, Mapping):
            return _unavailable("INVALID_INPUT_ROW", {})
        item_id = raw.get("id")
        if not _text(item_id):
            return _unavailable("INVALID_ID", {})
        if item_id in seen:
            return _unavailable("DUPLICATE_ID", {"id": item_id})
        seen.add(item_id)
        status = raw.get("status")
        if not (status == "PASS" or (status == "candidate" and raw.get("gates_passed") is True)):
            excluded[str(status)] += 1
            continue
        fields = ("domain", "kind", "target", "case_fingerprint")
        pos = raw.get("answer_index")
        series = raw.get("series_fingerprint")
        if (not all(_text(raw.get(k)) for k in fields)
                or raw["domain"] not in DOMAINS or type(pos) is not int
                or not 0 <= pos < 5 or (series is not None and not _text(series))):
            return _unavailable("INVALID_PASS_ROW", {"id": item_id})
        rows.append(_Item(item_id, raw["domain"], raw["kind"], raw["target"], pos,
                          raw["case_fingerprint"], series))
    rows.sort(key=lambda r: r.id)
    by_domain = _groups(rows, lambda r: r.domain)
    evidence = {
        "eligible": {d: len(by_domain[d]) for d in DOMAINS},
        "excluded": dict(sorted(excluded.items())),
        "set_size": SET_SIZE,
        "min_kinds": 3, "min_targets": 3,
        "max_per_kind": 2, "max_per_answer_index": 2,
    }
    if any(len(by_domain[d]) < SET_SIZE for d in DOMAINS):
        return _unavailable("INSUFFICIENT_ELIGIBLE_POOL", evidence)

    model = cp_model.CpModel()
    choose = [model.new_bool_var(f"item_{i}") for i in range(len(rows))]
    for key in (lambda r: r.case_fingerprint, lambda r: (r.domain, r.kind, r.target),
                lambda r: r.series_fingerprint):
        for value, group in _groups(rows, key).items():
            if value is not None and len(group) > 1:
                model.add_at_most_one(choose[i] for i in group)

    coverage = []
    for domain in DOMAINS:
        pool = by_domain[domain]
        model.add(sum(choose[i] for i in pool) == SET_SIZE)
        for field, minimum, maximum in (("kind", 3, 2), ("target", 3, None),
                                       ("answer_index", 3, 2)):
            groups = defaultdict(list)
            for i in pool:
                groups[getattr(rows[i], field)].append(choose[i])
            represented = []
            for group in groups.values():
                if maximum:
                    model.add(sum(group) <= maximum)
                present = model.new_bool_var("represented")
                model.add_max_equality(present, group)
                represented.append(present)
            model.add(sum(represented) >= minimum)
            coverage.extend(represented)
    # Primary preference: wider combined measured coverage (a tie is permitted).
    # Secondary preference: stable input-ID ranking, never numerical merit.
    max_rank = len(DOMAINS) * SET_SIZE * len(rows)
    model.maximize((max_rank + 1) * sum(coverage)
                   - sum((i + 1) * b for i, b in enumerate(choose)))
    solver = cp_model.CpSolver()
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    solver.parameters.max_deterministic_time = 5.0
    status = solver.solve(model)
    evidence["solver_status"] = solver.status_name(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        reason = "INFEASIBLE_BALANCE" if status == cp_model.INFEASIBLE else "NO_VERIFIED_ASSIGNMENT"
        return _unavailable(reason, evidence)

    selected = [r for r, v in zip(rows, choose) if solver.value(v)]
    sizes = {}
    groups = {}
    for domain in DOMAINS:
        chosen = [r for r in selected if r.domain == domain]
        kinds = Counter(r.kind for r in chosen)
        targets = Counter(r.target for r in chosen)
        positions = Counter(r.answer_index for r in chosen)
        if (len(chosen) != SET_SIZE or len(kinds) < 3 or len(targets) < 3
                or max(kinds.values()) > 2 or max(positions.values()) > 2):
            return _unavailable("INVALID_SOLVER_ASSIGNMENT", evidence)
        sizes[domain] = {"kinds": dict(sorted(kinds.items())),
                         "targets": dict(sorted(targets.items())),
                         "answer_positions_1based": {str(p + 1): n for p, n in sorted(positions.items())}}
        groups[domain] = [r.id for r in chosen]
    identities = [[r.id for r in selected], [r.case_fingerprint for r in selected],
                  [(r.domain, r.kind, r.target) for r in selected],
                  [r.series_fingerprint for r in selected if r.series_fingerprint is not None]]
    if any(len(values) != len(set(values)) for values in identities):
        return _unavailable("INVALID_SOLVER_ASSIGNMENT", evidence)
    evidence["selected"] = sizes
    return {"status": "PASS", "sets": groups, "reason": None, "evidence": evidence}
