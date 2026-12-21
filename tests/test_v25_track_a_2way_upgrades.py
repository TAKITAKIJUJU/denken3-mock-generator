"""Synthetic regression checks for audited Track A 2WAY wording upgrades."""
import random

import pytest
import sympy as sp

from denken3.engine_foundation import (
    bank_ac,
    bank_electronics as el,
    full_families as fam,
    power_calc as pw,
    theory_annual,
    theory_annual_blind,
)
from denken3.engine_foundation.bank_engineering import format_choice
from denken3.engine_foundation.bank_learner import render_learner
from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.practical_projection import project_calculation_2way


def _evidence(part, expected, target):
    ix = 2
    key = format_choice(expected, target)
    scale = abs(expected) if expected else sp.Integer(1)
    labels = [format_choice(expected + scale * q, target) if q else key for q in (1, 2, 0, 3, 4)]
    return dict(
        part,
        status="candidate",
        gates_passed=True,
        answer_index=ix,
        answer_id=str(ix),
        exact_answer=str(expected),
        choices=[{"id": str(i), "text": v} for i, v in enumerate(labels)],
        steps=["fixture"],
    )


def _theory_part(kind, raw):
    expected = fam._author(kind, raw)[0]
    target = fam.SPEC[kind][1]
    return _evidence(
        dict(
            kind=kind,
            target=target,
            params={f"x{i}": str(n) for i, n in enumerate(raw)},
            stem=fam._stem(kind, raw),
        ),
        expected,
        target,
    )


def _power_part(kind, raw, idx=0):
    f = pw.F[kind]
    target = f.prompts[idx][0]
    expected = pw._author(kind, raw)[0][idx]
    semantic = {
        "turbine_pair": ("generator_terminal_p", "net_export_p"),
        "heat_pair": ("steam_shaft_p", "generator_terminal_p"),
    }.get(kind, [q[0] for q in f.prompts])[idx]
    return _evidence(
        dict(
            kind="pw_" + kind,
            target=semantic,
            unit_target=target,
            params={str(i): str(n) for i, n in enumerate(raw)},
            stem=f.given.format(*raw) + ("\n" if len(f.prompts) > 1 else "") + f.prompts[idx][1],
        ),
        expected,
        target,
    )


@pytest.mark.parametrize(
    "kind",
    [
        "cap_charge_current_ramp",
        "star_line_current",
        "cap_series_parallel_v",
        "solenoid_inductance",
        "match_power",
        "bridge_input_res",
        "rc_transient_v",
        "mutual_inductance_emf",
        "delta_rl_line_current",
    ],
)
@pytest.mark.parametrize("edge", [0, -1])
def test_upgraded_theory_extension_routes_pass_2way_gate_with_structured_pitfalls(kind, edge):
    raw = [axis[edge] for axis in fam.SPEC[kind][2]]
    part = _theory_part(kind, raw)
    projected = project_calculation_2way(part)
    ex = validate_explanation2way(projected["explanation2way"], expected_kind="calculation", correct_index=part["answer_index"])
    assert "①" in ex["fast"]["pitfalls"] and "②" in ex["fast"]["pitfalls"]
    assert len(ex["detailed"]["steps"]) >= 2


@pytest.mark.parametrize("kind", ["dist_dc", "sub_ct"])
def test_upgraded_power_routes_pass_2way_gate_across_all_samples(kind):
    for raw in pw.F[kind].samples:
        part = _power_part(kind, raw, 0)
        projected = project_calculation_2way(part)
        ex = validate_explanation2way(projected["explanation2way"], expected_kind="calculation", correct_index=part["answer_index"])
        assert "①" in ex["fast"]["pitfalls"] and "②" in ex["fast"]["pitfalls"]


def test_hold_power_sub_tap_baseline_preserved():
    part = _power_part("sub_tap", pw.F["sub_tap"].samples[0], 0)
    projected = project_calculation_2way(part)
    ex = validate_explanation2way(projected["explanation2way"], expected_kind="calculation", correct_index=part["answer_index"])
    assert ex["fast"]["conditions"] == "無負荷の理想変圧器で巻数比を使う。"


@pytest.mark.parametrize("target", ["z_ohm", "p_w", "pf", "i_rms_a"])
def test_upgraded_parallel_rlc_targets_have_three_point_pitfalls(target):
    rng = random.Random(20261221)
    case = bank_ac.make_case("parallel_rlc", rng, 0)
    case["target"] = target
    ans = bank_ac.author(case)[0]
    assert sp.simplify(ans - bank_ac.verify(case)) == 0
    part = _evidence(dict(case, stem=render_learner(case)), ans, target)
    projected = project_calculation_2way(part)
    ex = validate_explanation2way(projected["explanation2way"], expected_kind="calculation", correct_index=part["answer_index"])
    assert all(marker in ex["fast"]["pitfalls"] for marker in ("①", "②", "③"))


def test_upgraded_theory_annual_cell_route_passes_2way_gate():
    part = theory_annual.make_part("cell", tuple(map(sp.Rational, ("4", "2.4", "12", "1.2"))), 80202518, "theory_annual:cell", (), [])
    exact, idx = theory_annual_blind.solve(part["stem"], [c["text"] for c in part["choices"]])
    assert idx == part["answer_index"] and format_choice(exact, part["target"]) == part["choices"][idx]["text"]
    projected = project_calculation_2way({**part, "status": "candidate", "gates_passed": True})
    ex = validate_explanation2way(projected["explanation2way"], expected_kind="calculation", correct_index=part["answer_index"])
    assert "①" in ex["fast"]["pitfalls"] and "②" in ex["fast"]["pitfalls"]


def test_opamp_noninv_iin_intentional_hold_preserved():
    case = el.make_case("opamp_noninv", random.Random(7), 0)
    case["target"] = "iin"
    ans = el.author(case)[0]
    part = _evidence(dict(case, stem=render_learner(case)), ans, "iin")
    with pytest.raises(ValueError, match=r"^HOLD:2WAY_ZERO_INPUT_ROUTE$"):
        project_calculation_2way(part)
