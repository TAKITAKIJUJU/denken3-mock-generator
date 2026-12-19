from fractions import Fraction as F
import pytest
from denken3.engine_foundation.theory_trace_checks import (
    ac_coupling_gain_squared as gain,axis_intercepts as intercepts,
    harmonic_rms_ledger as ledger,load_intersection as load,
)


def test_curve_intercepts_at_vertices_and_between_samples():
    assert intercepts([(-3,-1),(-2,0),(0,3),(2,5)]) == (3,-2)
    assert intercepts([(-3,-1),(1,3)]) == (2,-2)


@pytest.mark.parametrize("pts", [[(1,2),(2,3)],[(0,2),(0,4)],[(-1,2),(1,2)]])
def test_reject_ambiguous_unshown_or_vertical(pts):
    with pytest.raises(ValueError, match="HOLD"):
        intercepts(pts)


def test_piecewise_kvl_intersection_and_boundaries():
    curve = [(0,0),(1,1),(2,4)]
    for e in (F(0),F(3),F(7),F(10)):
        v,i = load(curve,2,e)
        assert v+2*i == e
    v1,i1 = load(curve,2,3)
    v2,i2 = load(curve,2,7)
    assert v2 > v1 and i2 > i1
    for bad in [(-1,3),(2,20)]:
        with pytest.raises(ValueError, match="HOLD"):
            load(curve,*bad)


def test_spectral_witness_against_sample_average():
    import math
    v,i,h = 3,7,2
    points = [2*math.pi*t/128 for t in range(128)]
    vs = [math.sqrt(2)*v*math.sin(x) for x in points]
    for n in (2,3,5):
        amps = [math.sqrt(2)*(i*math.sin(x)+h*math.sin(n*x+0.4)) for x in points]
        watts,s2=ledger(v,i,{n:h})
        assert sum(a*b for a,b in zip(vs,amps))/128 == pytest.approx(float(watts))
        assert sum(a*a for a in amps)/128*v*v == pytest.approx(float(s2))
    assert ledger(v,i,{}) == (21,441)
    for invalid in [{0:2},{1:2},{2:-1}]:
        with pytest.raises(ValueError,match="HOLD"): ledger(v,i,invalid)


def test_filter_limits_and_cutoff():
    assert gain(0,2)==0 and gain(2,2)==F(1,2)
    assert F(99,100)<gain(80,2)<1
    for bad in [(1,0),(-1,1),(0.1,1)]:
        with pytest.raises(ValueError,match="HOLD"):gain(*bad)
