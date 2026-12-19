"""Synthetic exercise of the two routes, in display units and independent SI."""
import pytest
import sympy as s
from hypothesis import given, settings, strategies as st

from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.power_blueprints import F
from denken3.engine_foundation.power_calc import _author
from denken3.engine_foundation.power_calc_blind import _balance
from denken3.engine_foundation.practical_working import T
from denken3.engine_foundation.twoway_calculation import Lesson
from denken3.engine_foundation.twoway_power_b import KINDS, plan


def _lesson(kind, slot, raw):
    return plan(kind, slot, list(map(T, raw)), Lesson)


CASES = tuple(
    pytest.param(k, slot, raw, id=f'{k}-sample{j + 1}-part{slot + 1}')
    for k in sorted(KINDS)
    for j, raw in enumerate(F[k].samples)
    for slot in range(len(F[k].prompts))
)


@pytest.mark.parametrize('kind,slot,raw', CASES)
def test_verified_samples_two_way_match_pint_si_and_blind(kind, slot, raw):
    author, _ = _author(kind, raw)
    blind = _balance(kind, slot, tuple(map(s.Rational, raw)))
    l, r, scale = _lesson(kind, slot, raw)
    target = F[kind].prompts[slot][0]
    assert s.simplify(author[slot] - blind) == 0
    assert s.simplify(r.value*scale - blind) == 0
    payload = l.finish(r, scale, blind, target)
    assert validate_explanation2way(payload, expected_kind='calculation') is payload
    assert len(payload['detailed']['steps']) >= 2
    assert payload['fast']['steps'][0] not in {row['text'] for row in payload['detailed']['steps']}
    with pytest.raises(ValueError, match='HOLD:2WAY_NUMERIC_BRIDGE'):
        l.finish(r, scale, blind + 1, target)


@pytest.mark.parametrize('power', ['24.9', '24.9999'])
def test_feeder_uses_one_high_voltage_root_and_unrounded_voltage_in_losses(power):
    v, r, p = s.Integer(10), s.Integer(1), s.Rational(power)
    _, va, sv = _lesson('feeder_pair', 0, (v, r, p))
    _, los, sl = _lesson('feeder_pair', 1, (v, r, p))
    assert (sv, sl) == (1000, 10**6)
    assert va.value > v/2
    assert v - va.value < v/2
    # Independent sending/receiving power balance, not the tutorial I²R route.
    assert s.simplify(los.value - p*(v/va.value-1)) == 0
    # Unrounded current must be used even when the displayed Vr is very near 5 kV.
    assert s.simplify(los.value*sl - _balance('feeder_pair', 1, (v, r, p))) == 0
    assert 0 < los.value < p


@settings(max_examples=15, deadline=None)
@given(v=st.integers(1, 110), base=st.integers(8, 170), tf=st.integers(4, 85),
       line=st.integers(2, 15), xt=st.integers(2, 15), factor=st.integers(2, 4))
def test_short_circuit_rebasing_does_not_change_physical_current(v, base, tf, line, xt, factor):
    # Keep transformer fixed, express the same line reactance on a different
    # system base. The actual fault current must not change.
    _, left, scale = _lesson('short_circuit_mva', 0, (base, v, tf, xt, line))
    _, right, scale2 = _lesson('short_circuit_mva', 0, (base*factor, v, tf, xt, line*factor))
    # Independent per-unit route (tutorial detailed steps use actual ohms).
    reactance = factor*(s.Rational(xt*base, tf)+line)/100
    expected = base*factor/(s.sqrt(3)*v*reactance) * 1000
    assert s.simplify(left.value*scale - expected) == 0
    assert s.simplify(right.value*scale2 - expected) == 0


def test_max_efficiency_at_rated_boundary_and_voltage_drop_near_unity():
    for kind, raw in [('sub_eff_max', (400, 20, 20, '0.93')),
                      ('line_drop_pf', (1, 8, 100, 11, '0.9999'))]:
        l, out, scale = _lesson(kind, 0, raw)
        blind = _balance(kind, 0, tuple(map(s.Rational, raw)))
        assert s.simplify(out.value*scale - blind) == 0
        validate_explanation2way(l.finish(out,scale,blind,F[kind].prompts[0][0]))
    assert _lesson('sub_eff_max', 0, (400, 20, 20, '0.93'))[0].rows[0]['math'].endswith(' = 1.00')


def test_neutral_current_direction_and_zero_limit():
    assert _lesson('dist_bal', 0, (17, 41))[1].value == 24
    assert _lesson('dist_bal', 0, (41, 17))[1].value == 24
    # A physical zero is fine for the display method, even though upstream
    # bank admission requires nonzero current for this template.
    assert _lesson('dist_bal', 0, (17, 17))[1].value == 0
    assert _lesson('dist_current', 0, (100, 1, 400))[1].value == 250/s.sqrt(3)


@pytest.mark.parametrize('kind,slot,raw', [
    ('dist_bal',True,(15,20)), ('dist_current',0,(120,'1.1',400)),
    ('feeder_pair',0,(10,1,25)), ('feeder_pair',1,(10,1,26)),
    ('dist_current',0,(120,0,400)), ('sub_eff_max',0,(300,12,8,'0.7')),
    ('line_drop_pf',0,(2,4,22,10,1)), ('short_circuit_mva',0,(100,10,0,3,5)),
])
def test_out_of_frame_route_is_fail_closed(kind, slot, raw):
    with pytest.raises(ValueError,match='HOLD:2WAY_POWER_CONDITIONS'):
        _lesson(kind, slot, raw)
