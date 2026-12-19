"""Synthetic article-free checks of the additional theory 2WAY traces."""

import pytest
import sympy as s
from hypothesis import given, settings, strategies as st
from pint import UnitRegistry

from denken3.engine_foundation import full_families as fam
from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.practical_working import T
from denken3.engine_foundation.twoway_calculation import Lesson
from denken3.engine_foundation.twoway_theory_c import KINDS, plan


@pytest.mark.parametrize("edge", [0, -1])
@pytest.mark.parametrize("kind", sorted(KINDS))
def test_new_traces_match_rebuilt_independent_reference(kind, edge):
    _, unit, options = fam.SPEC[kind]
    values = [opts[edge] for opts in options]
    lesson, result, scale = plan(kind, list(map(T, values)), Lesson)
    expected, method = fam._reference(kind, values)
    assert method
    author, *_ = fam._author(kind, values)
    assert s.simplify(author - expected) == 0
    assert s.simplify(result.value * scale - expected) == 0
    view = lesson.finish(result, scale, expected, unit)
    assert validate_explanation2way(view, expected_kind="calculation") is view
    assert len(view["detailed"]["steps"]) >= 2


def test_displayed_traces_use_branch_quantities_in_distinct_topologies():
    values = list(map(T, [200, 6, 8]))
    y, yp, _ = plan("star_rl_active_power", values, Lesson)
    d, dp, _ = plan("delta_rl_active_power", values, Lesson)
    _, q, _ = plan("star_reactive_power", values, Lesson)
    _, apparent, _ = plan("star_apparent_power", values, Lesson)
    _, current, _ = plan("delta_rl_line_current", values, Lesson)
    assert yp.value == 2400 and dp.value == 7200
    assert q.value == 3200 and apparent.value == 4000
    assert current.value == 20 * s.sqrt(3)
    assert y.rows[1]["math"].startswith("Vp = 200 ÷ √(3)")
    assert d.rows[1]["math"].startswith("Ip = 200 ÷ Z")
    assert y.rows[-1]["math"].endswith(" W") and d.rows[-1]["math"].endswith(" W")


def test_trace_units_kept_in_ms_mh_and_var():
    ureg = UnitRegistry()
    assert (1 * ureg.millihenry / ureg.ohm).to("ms").magnitude == 1
    assert (1 * ureg.microfarad * ureg.ohm**2).to("mH").magnitude == pytest.approx(0.001)
    rl, _, _ = plan("rl_transient_current", list(map(T, [12, 4, 8])), Lesson)
    bridge, result, scale = plan("ac_bridge_inductance", list(map(T, [200, 150, 1])), Lesson)
    meter, factor, _ = plan("two_wattmeter_pf", list(map(T, [600, 200])), Lesson)
    assert rl.rows[0]["math"] == "τ = 8 ÷ 4 = 2.00 ms"
    assert rl.rows[3]["math"].startswith("ΔI = I∞ × e^(−n)")
    assert bridge.rows[-1]["math"] == "Lx = K × 1 ÷ 1000 = 30.0 mH"
    assert result.value * scale == s.Rational(3, 100)
    assert meter.rows[1]["math"].endswith(" var") and meter.rows[2]["math"].endswith(" VA")
    assert 0 < factor.value < 1


@given(st.integers(1, 9), st.integers(1, 9), st.integers(1, 9))
@settings(max_examples=12, deadline=None, database=None)
def test_bridge_ratios_reconstruct_equal_midpoint_potentials(r1, r2, r3):
    _, rx, _ = plan("bridge_balance_rx", list(map(T, [r1, r2, r3])), Lesson)
    assert rx.value > 0
    assert s.Rational(r3, r1 + r3) == rx.value / (s.Integer(r2) + rx.value)
