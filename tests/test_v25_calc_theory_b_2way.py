"""2WAY Theory stages against exact independent oracles on synthetic inputs only."""
from itertools import product

import pytest
import sympy as sp
from hypothesis import given, settings, strategies as st

from denken3.engine_foundation import full_families as families
from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.practical_working import T
from denken3.engine_foundation.twoway_calculation import Lesson
from denken3.engine_foundation.twoway_theory_b import KINDS, plan


def project(kind, raw, expected):
    recipe, quantity, scale = plan(kind, list(map(T, raw)), Lesson)
    label = families.SPEC[kind][1]
    result = recipe.finish(quantity, scale, expected, label)
    return result, quantity.value*scale


@pytest.mark.parametrize('kind,edge', tuple(product(sorted(KINDS), (0, -1))))
def test_projection_matches_independent_exact_model_and_two_tabs(kind, edge):
    raw = [axis[edge] for axis in families.SPEC[kind][2]]
    independent, _ = families._reference(kind, raw)
    result, canonical = project(kind, raw, independent)
    assert sp.simplify(canonical-independent) == 0
    assert validate_explanation2way(result, expected_kind='calculation') is result
    assert len(result['detailed']['steps']) >= 2
    assert result['fast']['steps'][-1].startswith('選ぶ値は ')


def test_units_at_visible_intermediate_values():
    # A centimetre and a millinewton per metre give a 0.02 coefficient.
    result, _ = project('parallel_wires_current', [8, 20], 40*sp.sqrt(5))
    rows = [row['math'] for row in result['detailed']['steps']]
    assert 'I² = 20 × 8 ÷ 0.02' in rows[-2]
    assert 'mN/m' in result['fast']['shortcut']
    assert 'Fsi' in rows[1] and rows[-1].endswith(' A')
    # For capacitor charging the raw kΩ and μF are kept, so no fake division
    # by the rendered 0.632 approximation occurs in the detailed solution.
    result, _ = project('rc_transient_v', [12, 2, 3], 12*(1-sp.exp(-1)))
    rows = [row['math'] for row in result['detailed']['steps']]
    assert '2 × 3 = 6.00 ms' in rows[0]
    assert rows[1].startswith('n = 6 ÷ τ = ')
    assert rows[-1].startswith('VC = 12 × F ≈ ')


@pytest.mark.parametrize('kind,raw', [
    ('match_power', (18, 0)),
    ('millman_node_voltage', (18, 0, 6, 8, 12)),
    ('bridge_input_res', (6, 9, '2.5', 10)),
    ('rc_transient_v', (12, 0, 2)),
    ('plate_cap_voltage_pull', (60, 2, 2, 2)),
    ('parallel_wires_current', (0, 10)),
    ('mutual_inductance_emf', (4, 16, 110, 6, 4)),
    ('mutual_inductance_emf', (4, 16, 80, 6, 0)),
    ('thevenin_load_current', (18, 4, 0, 10, 8)),
])
def test_invalid_physical_conditions_hold(kind, raw):
    with pytest.raises(ValueError, match='^HOLD:2WAY_PARAMETERS$'):
        plan(kind, list(map(T, raw)), Lesson)


def test_wrong_exact_answer_does_not_change_worked_arithmetic():
    with pytest.raises(ValueError, match='^HOLD:2WAY_NUMERIC_BRIDGE$'):
        project('thevenin_load_current', [18, 6, 12, 2, 8], 100)


@given(st.integers(1, 19), st.integers(1, 19), st.integers(1, 8), st.integers(1, 40))
@settings(max_examples=18, deadline=None)
def test_balanced_bridge_center_resistor_never_changes_two_branch_result(r1, r2, ratio, rg):
    # Driven by a 1 V test signal: total current equals the sum of the
    # reciprocal branch resistances when middle points are at equal voltage.
    expected = 1/(1/sp.Integer(r1+r2) + 1/sp.Integer((r1+r2)*ratio))
    lesson, value = project('bridge_input_res', [r1, r2, ratio, rg], expected)
    assert value == expected
    assert 'R1 × R4' in lesson['detailed']['steps'][0]['math']
    assert plan('bridge_input_res', list(map(T, [r1, r2, ratio, rg+1])), Lesson)[1].value == value


@given(st.integers(1, 10), st.integers(1, 12), st.integers(1, 18))
@settings(max_examples=18, deadline=None)
def test_local_units_and_physical_reference_agree_for_magnetic_force(r,f,scale):
    mu0 = sp.Rational(4, 10_000_000)*sp.pi
    # Use physical SI quantities and independently reconstruct the force
    # from the returned current; scaling distance only affects I as sqrt(r).
    _, current, _ = plan('parallel_wires_current', list(map(T, [r, f])), Lesson)
    _, stretched, _ = plan('parallel_wires_current', list(map(T, [r*scale, f])), Lesson)
    assert sp.simplify(mu0*current.value**2/(2*sp.pi*sp.Rational(r,100)) - sp.Rational(f,1000)) == 0
    assert sp.simplify(stretched.value/current.value - sp.sqrt(scale)) == 0
