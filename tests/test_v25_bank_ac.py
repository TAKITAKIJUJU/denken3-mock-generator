"""Cold numerical oracles for the new RC||L branch and the resonance limit."""
from random import Random
import importlib.util
import os

import pytest
import sympy as sp

from denken3.engine_foundation import bank_ac as ac


@pytest.fixture(scope="module", autouse=True)
def bank_deps():
    missing = [name for name in ("lcapy", "pint") if importlib.util.find_spec(name) is None]
    if missing:
        if os.getenv("V25_REQUIRE_ALL") == "1":
            pytest.fail("required locked dependency missing: " + ", ".join(missing))
        pytest.skip("optional locked theory-bank dependencies missing")


@pytest.mark.parametrize(("target", "answer"), [
    ("z_ohm", sp.Rational(20,3)-sp.I*sp.Rational(10,3)),
    ("i_rms_a", 3*sp.sqrt(5)), ("p_w", 300), ("q_var", -150), ("pf", 2/sp.sqrt(5)),
])
def test_rc_series_shunted_by_l_has_capacitive_port(target, answer):
    # Series branch current 6+j8 A; shunt inductor current −j5 A.
    p = dict(r_ohm=3, l_h="1/100", c_f="1/4000", v_rms=50, omega_rad_s=1000)
    case = dict(kind="series_rc_parallel_l", params=p, target=target)
    actual, alternatives, _ = ac.author(case)
    assert sp.simplify(answer-actual) == sp.simplify(answer-ac.verify(case)) == 0
    assert len({sp.simplify(value) for _,value in alternatives}) >= 4
    assert all(sp.simplify(value-actual) != 0 for _,value in alternatives)


@pytest.mark.parametrize(("target", "answer"), [
    ("f0_hz", 500/sp.pi), ("z_ohm", 50), ("i_rms_a", 2),
])
def test_parallel_resonance_has_finite_port_and_independent_positive_frequency(target, answer):
    p = dict(r_ohm=50, l_h="1/100", c_f="1/10000", v_rms=100)
    case = dict(kind="parallel_resonance", params=p, target=target)
    actual, _, _ = ac.author(case)
    assert sp.simplify(actual-answer) == sp.simplify(ac.verify(case)-answer) == 0


def test_resonance_rejects_given_drive_frequency_and_nonpositive_or_untrusted_input():
    case = ac.make_case("parallel_resonance", Random(23), 0)
    for update in ({"omega_rad_s":1}, {"l_h":"1/0"}, {"c_f":"sin(1)"}, {"r_ohm":0}):
        bad = {**case, "params":{**case["params"], **update}}
        for solve in (ac.author, ac.verify):
            with pytest.raises(ValueError, match="HOLD"):
                solve(bad)
