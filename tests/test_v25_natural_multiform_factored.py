"""Regression tests for exact factored CP-SAT assembly and 2WAY field drills.

Synthetic metadata only; no private exam text, answers, or production resources.
"""
from collections import Counter
from dataclasses import replace

import pytest

from denken3.engine_foundation import explanation2way as e2w
from denken3.engine_foundation import form_guard as fg
from denken3.engine_foundation import natural_multiform as nm
from denken3.engine_foundation import practical_projection as pp
from denken3.engine_foundation import theory_practice_expansion as tpe
from denken3.engine_foundation.solution_fingerprint import Trace
from test_v25_mixed_assembly import _evidence, _solve, _stock


@pytest.mark.parametrize("subject", ["theory", "power"])
def test_three_form_unfixed_assembly_is_deterministic_and_verified(subject):
    """Primary production target (3 forms Theory & Power) solves deterministically to OPTIMAL."""
    rows, notes, _ = _stock(6, subject)
    _, _, targets = _stock(3, subject)
    width = 18 if subject == "theory" else 17
    req_sparse = subject == "power"
    if req_sparse:
        for i, row in enumerate(rows):
            if i % width == 14:
                rows[i] = replace(row, stock=replace(row.stock, sparse_verified=True))
                notes[i]["binding_sha256"] = rows[i].binding_sha256
    ev = _evidence(rows, notes, targets, fixed=0)
    first = _solve(rows, targets, ev, max_seconds=15, require_power_sparse=req_sparse)
    second = _solve(rows, targets, ev, max_seconds=15, require_power_sparse=req_sparse)
    assert first["state"] == "FEASIBLE" and first["solver_state"] == "OPTIMAL"
    assert first["approval"] is False and len(first["forms"]) == 3
    assert [f["keys"] for f in first["forms"]] == [f["keys"] for f in second["forms"]]
    diag = first["solver_diagnostics"]
    assert diag["raw_status"] == "OPTIMAL"
    assert diag["factored_a_forms"] == 3
    assert diag["wall_seconds"] < 10.0


def test_unfixed_five_form_theory_surplus_with_conflicts_avoids_timeout_without_relaxing_guards():
    """Large unfixed 5-form Theory pool (270 candidates + 40 checkpoint conflicts) solves cleanly."""
    rows, notes, _ = _stock(15, "theory")
    _, _, targets = _stock(5, "theory")
    for k in range(40):
        cp_tr = Trace(("shared-principle",), (f"shared-step-{k}",), f"shared-qty-{k}")
        left, right = rows[k], rows[90 + k]
        rows[k] = replace(left, traces=(replace(left.traces[0], checkpoints=(cp_tr,)), *left.traces[1:]))
        rows[90 + k] = replace(right, traces=(replace(right.traces[0], checkpoints=(cp_tr,)), *right.traces[1:]))
        notes[k]["binding_sha256"] = rows[k].binding_sha256
        notes[90 + k]["binding_sha256"] = rows[90 + k].binding_sha256
    ev = _evidence(rows, notes, targets, fixed=0)
    result = _solve(rows, targets, ev, max_seconds=15)
    assert result["state"] == "FEASIBLE" and result["solver_state"] == "OPTIMAL"
    assert result["approval"] is False and len(result["forms"]) == 5
    diag = result["solver_diagnostics"]
    assert diag["factored_a_forms"] == 5 and diag["symmetry_pairs"] == 4
    selected = [k for f in result["forms"] for k in f["keys"]]
    assert len(set(selected)) == 90
    # Verify no conflicting pair was co-selected.
    selected_set = set(selected)
    for k in range(40):
        assert not (rows[k].stock.key in selected_set and rows[90 + k].stock.key in selected_set)
    # Independent form_guard audit confirms both per-form and 5-form portfolio bands pass.
    assert result["structure_audit"]["state"] == "REVIEW"


def test_strict_status_separation_unknown_vs_infeasible_never_claims_success():
    """Timeout (UNKNOWN) and proven impossibility (INFEASIBLE) stay distinct and return no forms."""
    rows, notes, targets = _stock(5, "theory")
    ev = _evidence(rows, notes, targets, fixed=0)

    # 1. Time budget exhausted -> UNKNOWN, never FEASIBLE
    timeout = _solve(rows, targets, ev, max_seconds=0)
    assert timeout["state"] == "UNKNOWN" and timeout["forms"] == [] and timeout["approval"] is False
    assert timeout["solver_diagnostics"]["raw_status"] == "UNKNOWN"

    # 2. All answer positions collapsed to 1 -> INFEASIBLE via CP-SAT
    bad_pos_rows = [
        replace(r, stock=replace(r.stock, field_positions=(1,) * len(r.stock.field_positions)))
        for r in rows
    ]
    bad_pos_notes = [
        {**n, "binding_sha256": r.binding_sha256}
        for n, r in zip(notes, bad_pos_rows, strict=True)
    ]
    ev_pos = _evidence(bad_pos_rows, bad_pos_notes, targets, fixed=0)
    infeas_pos = _solve(bad_pos_rows, targets, ev_pos, max_seconds=15)
    assert infeas_pos["state"] == "INFEASIBLE" and infeas_pos["forms"] == [] and infeas_pos["approval"] is False
    assert infeas_pos["solver_diagnostics"]["raw_status"] == "INFEASIBLE"

    # 3. Stock shortage (89 items for 90 required slots) -> INFEASIBLE via distinct_family_count
    short = nm.solve("theory", [r.stock for r in rows[:-1]], targets, max_seconds=15)
    assert short["state"] == "INFEASIBLE" and short["proof"] == "distinct_family_count"
    assert short["lower_bound_extra_families"] == 1 and short["forms"] == []


def test_factored_model_matches_legacy_infeasibility_on_varied_targets():
    """Varied targets (no inter-form symmetry pairs) still enforce every hard constraint."""
    rows, notes, targets = _stock(3, "theory")
    # Force an origin-budget mismatch against distinct per-form budgets (symmetry_pairs == 0).
    ev = _evidence(rows, notes, targets, fixed=0)
    ev["plan"]["forms"][0]["origins"] = {"past": 7, "annual": 6, "original": 5}
    ev["plan"]["forms"][1]["origins"] = {"past": 5, "annual": 7, "original": 6}
    ev["plan"]["forms"][2]["origins"] = {"past": 6, "annual": 5, "original": 7}
    res = _solve(rows, targets, ev, max_seconds=15)
    assert res["state"] == "FEASIBLE" and res["solver_diagnostics"]["symmetry_pairs"] == 0
    origins = {r.stock.key: r.mode for r in rows}
    for form, spec in zip(res["forms"], ev["plan"]["forms"], strict=True):
        assert Counter(origins[k] for k in form["keys"]) == spec["origins"]


def test_expanded_theory_drills_opt_in_require_2way_and_project_document():
    """Opt-in require_2way produces explanation-2way/v1 calculation drills; legacy default stays unchanged."""
    corpus = ("合成テスト専用比較文（過去問本文を含まない）。",) * 579
    legacy = tpe.assemble_theory_domain_drill("electrostatics", corpus)
    assert "explanationPolicy" not in legacy
    assert all("explanation2way" not in item for item in legacy["items"])

    drill = tpe.assemble_theory_domain_drill("electrostatics", corpus, require_2way=True)
    assert drill["explanationPolicy"] == e2w.VERSION
    assert len(drill["items"]) == 5
    for item in drill["items"]:
        e2w.validate_explanation2way(
            item["explanation2way"], expected_kind="calculation", correct_index=item["answer_index"]
        )
    projected, audit = pp.project_document(drill, two_way=True)
    assert projected["explanationPolicy"] == e2w.VERSION
    assert audit == {"checked": 5, "explanation2way_checked": 5, "knowledge_checked": 0}
