import pytest
import sympy as s
from balanced import compensation, efficiency_peak, line_ratio, load


def test_line_and_phase():
    for a in ("D", "Y"):
        for b in ("D", "Y"):
            k = line_ratio(primary=a, secondary=b, n1=7, n2=2)
            assert k*line_ratio(primary=b, secondary=a, n1=2, n2=7) == 1
            if a == b:
                assert k == s.Rational(7, 2)
    assert line_ratio(primary="Y", secondary="D", n1=1, n2=1) == s.sqrt(3)
    with pytest.raises(ValueError):
        line_ratio(primary="Z", secondary="D", n1=1, n2=1)


def test_phasors_and_limits():
    a, b = (load(line_v=200, watts=8000, pf_percent=80, direction=d) for d in ("lag","lead"))
    assert a.vars == -b.vars > 0
    assert a.watts**2+a.vars**2 == a.va**2 == 3*200**2*a.line_a**2
    assert compensation(load=a, rating_va=8000) == a.vars
    assert compensation(load=a, rating_va=10000) == 0
    q = compensation(load=a, rating_va=9200)
    assert s.simplify(a.watts**2+(a.vars-q)**2) == 9200**2
    for item, limit in [(a, 7999), (b, 8000)]:
        with pytest.raises(ValueError):
            compensation(load=item, rating_va=limit)
    assert efficiency_peak(iron_w=5, full_copper_w=20) == s.S.Half
    assert efficiency_peak(iron_w=21, full_copper_w=20) == 1


@pytest.mark.parametrize("bad", [False, 0, -1, 101, 0.8, "80"])
def test_bad_pf(bad):
    with pytest.raises(ValueError):
        load(line_v=200, watts=10, pf_percent=bad, direction="lag")
