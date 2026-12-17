"""Exact, synthetic circuit checks for the optional v2.5 theory profile."""
from fractions import Fraction
from importlib.util import find_spec
import os

from hypothesis import example, given, settings, strategies as st
import pytest
import sympy as sp
from pint import DimensionalityError, UnitRegistry


def theory():
    # The base profile need not install extras. In the locked v2.5 CI profile
    # fail on absence; do not turn a broken installed package into a skip.
    if find_spec("lcapy") is None:
        if os.environ.get("V25_REQUIRE_ALL") == "1":
            pytest.fail("required v2.5 theory dependency missing: lcapy")
        pytest.skip("optional v2.5 theory profile not installed")
    from denken3.engine_foundation import theory_smoke
    return theory_smoke


R = sp.Rational


def equal(a, b):
    assert sp.simplify(a-b) == 0, (a, b)


def list_unique_wrong(correct, values):
    vals = list(values)
    assert all(sp.simplify(v-correct) != 0 for v in vals)
    assert all(sp.simplify(v-w) != 0 for i, v in enumerate(vals) for w in vals[:i])


def ac(kind, c=Fraction(1, 400), **kw):
    p = dict(r_ohm=4, l_h=Fraction(1, 50), c_f=c, omega_rad_s=100, v_rms=8)
    return theory().ACCase(kind, **(p | kw))


@pytest.mark.parametrize("kind,z,current,watts,vars_,pf,phase", [
    ("parallel_rlc", 2+2*sp.I, 2-2*sp.I, 16, 16, sp.sqrt(2)/2, "lagging"),
    ("series_rl_parallel_c", R(16,5)-R(12,5)*sp.I, R(8,5)+R(6,5)*sp.I,
     R(64,5), -R(48,5), R(4,5), "leading"),
])
def test_ac_netlist_and_separate_reference_exact(kind, z, current, watts, vars_, pf, phase):
    """Same four components, genuinely different connections. Input V is RMS."""
    case = ac(kind)
    for result in (theory().solve_netlist(case), theory().solve_reference(case)):
        equal(result.z_ohm, z)
        equal(result.i_rms_a, current)
        equal(result.p_w, watts)
        equal(result.q_var, vars_)
        equal(result.pf, pf)
        assert result.phase == phase
        # Voltage reference is 0 degrees; passive sign convention, no factor 1/2.
        equal(8*sp.conjugate(result.i_rms_a), result.p_w+sp.I*result.q_var)
        equal(result.p_w**2+result.q_var**2, 64*sp.Abs(result.i_rms_a)**2)


def test_parallel_resonance_is_physical_but_sign_is_not_a_distractor():
    t = theory()
    case = ac("parallel_rlc", c=Fraction(1, 200))  # omega^2 LC = 1
    for res in (t.solve_netlist(case), t.solve_reference(case)):
        equal(res.z_ohm, 4)
        equal(res.i_rms_a, 2)
        equal(res.p_w, 16)
        equal(res.q_var, 0)
        equal(res.pf, 1)
        assert res.phase == "unity"
    wrong = t.ac_mutations(case)
    assert "j_sign" not in wrong and "reactance_swap" not in wrong
    list_unique_wrong(sp.Integer(4), wrong.values())


def test_nonresonant_mutation_changes_complex_impedance_not_real_power():
    t = theory()
    case = ac("parallel_rlc")
    wrong = t.ac_mutations(case, target="z_ohm")
    # The conjugate is truly different for the complex target, not for |Z|.
    equal(wrong["j_sign"], 2-2*sp.I)
    assert "parallel_sum_product" in wrong
    list_unique_wrong(2+2*sp.I, wrong.values())
    assert "j_sign" not in t.ac_mutations(case, target="p_w")


def test_reactance_swap_exercised_on_mixed_topology():
    # On simple parallel RLC the swapped-reactance error can collapse onto the
    # conjugate-sign error. Test it on a topology where it is actually distinct.
    t = theory()
    wrong = t.ac_mutations(ac("series_rl_parallel_c"), target="z_ohm")
    assert {"j_sign", "reactance_swap", "parallel_sum_product"} == set(wrong)
    list_unique_wrong(R(16,5)-R(12,5)*sp.I, wrong.values())


@settings(max_examples=32, derandomize=True, deadline=None, database=None)
@example(kind="parallel_rlc", r=4, a=5, b=5)
@example(kind="series_rl_parallel_c", r=1, a=1, b=2)
@given(kind=st.sampled_from(["parallel_rlc", "series_rl_parallel_c"]),
       r=st.integers(1, 12), a=st.integers(1, 9), b=st.integers(1, 9))
def test_generated_mutants_not_equal_to_answer_or_each_other(kind, r, a, b):
    """Exact, small rational family including explicit resonance, not all RLC."""
    t = theory()
    omega = 10
    case = t.ACCase(kind, r, Fraction(a, omega), Fraction(1, b*omega), omega, 6)
    # Distinct check independent of the function filtering the returned dict.
    ref = t.solve_reference(case)
    net = t.solve_netlist(case)
    for field in ("z_ohm", "i_rms_a", "p_w", "q_var", "pf"):
        equal(getattr(net, field), getattr(ref, field))
    assert net.phase == ref.phase
    for target in ("z_ohm", "p_w"):
        correct = getattr(ref, target)
        list_unique_wrong(correct, t.ac_mutations(case, target=target).values())


def test_display_collision_with_a_near_resonant_complex_impedance():
    # j-sign has different exact imaginary components, both read as zero at
    # the specified decimal-place precision. It must disappear, not be padded.
    t = theory()
    case = ac("parallel_rlc", c=Fraction(500001, 10**8))
    exact = t.ac_mutations(case, target="z_ohm")
    rounded = t.ac_mutations(case, target="z_ohm", decimals=2)
    assert "j_sign" in exact and "j_sign" not in rounded


@pytest.mark.parametrize("field,value", [
    ("r_ohm", 0), ("l_h", -1), ("c_f", 0), ("omega_rad_s", 0),
    ("v_rms", True), ("r_ohm", 1.1), ("omega_rad_s", float("inf")),
])
def test_invalid_ac_data_rejected_not_coerced(field, value):
    with pytest.raises(ValueError):
        theory().solve_reference(ac("parallel_rlc", **{field: value}))


def test_unknown_circuit_is_not_replaced_with_supported_topology():
    with pytest.raises(ValueError):
        theory().solve_netlist(ac("unsupported_ladder"))


def test_transient_zero_state_step_and_one_time_constant():
    x = theory().rc_step_smoke()
    equal(x["initial"], 0)
    equal(x["final"], 5)
    equal(x["tau_s"], 1)
    equal(x["lcapy"], x["reference"])
    symbols = x["lcapy"].free_symbols
    assert len(symbols) == 1
    # Evaluate away from the switching instant (unit-step convention there is
    # immaterial). Initial and final values alone cannot distinguish dynamics.
    t, = symbols
    equal(x["lcapy"].subs(t, 1), 5*(1-sp.exp(-1)))


def test_inverting_opamp_gain_direction_dimensions_and_current():
    t = theory()
    u = UnitRegistry()
    out = t.inverting_opamp(Fraction(1,2)*u.volt, 10*u.kiloohm, 40*u.kiloohm, 12*u.volt)
    equal(out.values["gain"], -4)
    equal(out.values["vout_v"], -2)
    equal(out.values["input_current_a"], R(1,20000))
    assert out.target == "gain"
    list_unique_wrong(-4, out.mutations.values())
    assert 4 in out.mutations.values() and 5 in out.mutations.values()
    # Negative control: numerical magnitude is plausible, but dimensions wrong.
    with pytest.raises((ValueError, DimensionalityError)):
        t.inverting_opamp(1*u.ampere, 10*u.kiloohm, 40*u.kiloohm, 12*u.volt)


@settings(max_examples=24, derandomize=True, deadline=None, database=None)
@example(r1=5, r2=5)
@given(r1=st.integers(1,20), r2=st.integers(1,20))
def test_opamp_mutants_vary_ratio_without_retaining_collisions(r1, r2):
    out = theory().inverting_opamp(Fraction(1,100), r1, r2, 12)
    gain = -R(r2,r1)
    equal(out.values["gain"], gain)
    list_unique_wrong(gain, out.mutations.values())
    if r1 == r2:
        assert "inverse_resistor_ratio" not in out.mutations


@pytest.mark.parametrize("vin", [-3, 3, 4])
def test_opamp_model_refuses_at_or_outside_rail(vin):
    with pytest.raises(ValueError):
        theory().inverting_opamp(vin, 1000, 4000, 12)


def test_bjt_active_region_and_original_mutations():
    t = theory()
    u = UnitRegistry()
    result = t.npn_bias(10*u.V, 700*u.mV, 930*u.kohm, 2*u.kohm, 100)
    v = result.values
    equal(v["ib_a"], R(1,100000))
    equal(v["ic_a"], R(1,1000))
    equal(v["ie_a"], R(101,100000))
    equal(v["vce_v"], 8)
    equal(v["vcb_v"], R(73,10))
    equal(v["ie_a"], v["ic_a"]+v["ib_a"])
    equal(v["vce_v"]+2000*v["ic_a"], 10)
    assert result.target == "vce_v" and len(result.mutations) >= 2
    list_unique_wrong(8, result.mutations.values())
    with pytest.raises((ValueError, DimensionalityError)):
        t.npn_bias(10*u.V, 700*u.mV, 930*u.kohm, 2*u.kohm, 100*u.V)


@pytest.mark.parametrize("vcc,vbe,rb,rc,beta", [
    (1,1,10,1,1),       # zero base drive (cutoff)
    (1,2,10,1,1),       # reverse base drive outside forward-active model
    (10,1,1000,10,100), # exactly Vcb=0; boundary is not forward-active
    (10,1,1000,11,100), # saturation
    (10,1,1000,10,False),
])
def test_bjt_refuses_unsupported_or_degenerate_bias(vcc, vbe, rb, rc, beta):
    with pytest.raises(ValueError):
        theory().npn_bias(vcc, vbe, rb, rc, beta)
