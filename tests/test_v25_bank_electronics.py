"""Synthetic DC circuits: separate closed-form and Lcapy netlist calibration."""
from copy import deepcopy
from random import Random

from hypothesis import given, settings, strategies as st
import pytest
import sympy as sp

from denken3.engine_foundation import bank_electronics as e


@pytest.mark.parametrize("kind,target", [
    (kind, target) for kind, (_, targets) in e.SCHEMA.items() for target in targets.split()
])
def test_each_target_has_verified_answer_and_distinct_misconceptions(kind,target):
    case=e.make_case(kind,Random(2026),0)
    case["target"]=target
    answer, modes, steps=e.author(case)
    assert e.verify(case)==answer
    assert len({value for _,value in modes} - {answer})>=4
    assert len(steps)>=3


@pytest.mark.parametrize("kind,changes", [
    ("opamp_inv", {"vin":"1","rf":"10000","rin":"1000","rail":"10"}),
    ("opamp_noninv", {"vin":"-1","rf":"9000","rin":"1000","rail":"10"}),
    ("npn_fixed", {"vcc":"7","vbe":"1","rb":"1000","rc":"10","beta":"100"}),
    ("npn_divider", {"r1":"10000","r2":"1000","vcc":"11","vbe":"1"}),
    ("zener", {"vs":"10","vz":"5","rs":"1000","rl":"1000"}),
    ("zener", {"vs":"10","vz":"5","rs":"100","rl":"1000","pmax":"9/40"}),
])
def test_physical_boundaries_fail_both_paths(kind,changes):
    c=e.make_case(kind,Random(123),0)
    c["params"].update(changes)
    for solver in (e.author,e.verify):
        with pytest.raises(ValueError):
            solver(c)


@settings(deadline=None, max_examples=30, derandomize=True)
@given(st.sampled_from(tuple(e.SCHEMA)),st.integers(0,10**6),st.integers(0,12))
def test_physical_bank_draws_agree_before_and_after_rounding(kind, seed, index):
    rng=Random(seed)
    c=e.make_case(kind,rng,index)
    answer, distractors,_=e.author(c)
    assert e.verify(c)==answer
    rendered=lambda n: format(float(n),".6g")
    assert len({rendered(v) for _,v in distractors}-{rendered(answer)})>=4


def test_loading_feedback_and_pin_current_are_not_idealized_away():
    c=e.make_case("npn_divider", Random(7),0)
    loaded=e.verify(c)   # IB changes under greater source resistance at constant Vth.
    weak=deepcopy(c)
    for r in ("r1","r2"):
        weak["params"][r]=str(sp.Rational(weak["params"][r])*2)
    assert 0<e.verify(weak)<loaded
    for k in ("opamp_inv","opamp_noninv"):
        case=e.make_case(k,Random(7),2)
        assert (e.verify(case)==0)==(k=="opamp_noninv")


@pytest.mark.parametrize("bad",["NaN","1e1000","1/0","1+1",0.25,True])
def test_exact_finite_component_contract(bad):
    c=e.make_case("opamp_inv",Random(5),0)
    c["params"]["rf"]=bad
    for solve in (e.author,e.verify):
        with pytest.raises(ValueError):
            solve(c)
