"""Independent synthetic checks of the ten new families. No private source text."""
import math
import re

import pytest
import sympy as sp

from denken3.engine_foundation import full_families as ff
from denken3.engine_foundation import full_family_blind as blind


# Inputs here come from the *visible* numbers, in their printed order and units.
# These are independent numerical simplifications, not the generator's solution.
NUMERICAL = {
    "coulomb_equilibrium_dist": lambda q1,q2,d: (d/100)*math.sqrt(q1)/(math.sqrt(q1)+math.sqrt(q2)),
    "plate_cap_voltage_pull": lambda d1,v,d2,er: v*(d2/d1)/er,
    "parallel_wires_current": lambda r,f: math.sqrt(f*r*50),
    "mutual_inductance_emf": lambda l1,l2,k,i,dt: (i/dt)*math.sqrt(l1*l2)*k/100,
    "thevenin_load_current": lambda e,r1,r2,r3,rl: e*r2/(r1*(r2+r3+rl)+r2*(r3+rl)),
    "rl_transient_current": lambda e,r,l: (e/r)*(-math.expm1(-1)),
    "delta_rl_active_power": lambda r,x,u: 3*u*u*(1/(r+1j*x)).real,
    "star_apparent_power": lambda r,x,u: u*u*abs(1/(r+1j*x)),
    "ammeter_true_res": lambda r,v,i: 1000*v/i-r,
    "ac_bridge_inductance": lambda r2,r3,c: r2*r3*c/1e6,
}
DISPLAY_NUM = re.compile(r"(?:＝| )([1-9][0-9]*) (?=µC|cm|mm|mN/m|mH|％|A|ms|Ω|V|mA|µF)")


@pytest.mark.parametrize("kind", NUMERICAL)
def test_new_c_exact_author_matches_independent_visible_physics(kind):
    grid = ff.SPEC[kind][2]
    for p in (tuple(v[0] for v in grid), tuple(v[-1] for v in grid)):
        stem = ff._stem(kind, p)
        # Dielectric constant at the end has no unit.
        vals = [int(x) for x in DISPLAY_NUM.findall(stem)]
        if kind == "plate_cap_voltage_pull":
            vals.append(int(re.search(r"εr＝([0-9]+)", stem)[1]))
        expected = NUMERICAL[kind](*vals)
        exact, _, _ = ff._author(kind, p)
        assert expected > 0
        assert float(exact) == pytest.approx(expected, rel=1e-12)


@pytest.mark.parametrize("new_gap", [1, 2])
def test_visible_widening_rejects_shrinkage_or_no_change(new_gap):
    stem = ff._stem("plate_cap_voltage_pull", (40, 2, new_gap, 3))
    with pytest.raises(ValueError, match="stated widening"):
        blind.solve_visible({"stem": stem, "choices": [{}]*5})


def test_parallel_wire_error_explanation_and_worked_bracketing():
    answer, errors, steps = ff._author("parallel_wires_current", (4,10))
    omitted = [v for why,v in errors if "2 を落とす" in why]
    assert omitted == [answer*sp.sqrt(2)]
    assert "÷ (2×10⁻⁷)" in steps[-1]
