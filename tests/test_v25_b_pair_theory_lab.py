"""Synthetic controls only, not bank content or a learner key."""
from fractions import Fraction as F
import pytest
import sympy as s
from hypothesis import given, strategies as st
from denken3.engine_foundation.theory_b_pair_lab import checked_model, pick_visible
from denken3.engine_foundation.bank_engineering import format_choice
P="bipolar_waveform_thermal_design"
D="integrating_converter_return"
H="regenerative_threshold_trace"

@given(st.integers(1,40),st.integers(1,20),st.integers(1,10),st.integers(1,10))
def test_waveform_integral_energy_balance(on,rest,hi,lo):
    rms,r=checked_model(P,(on,on+rest,hi,-lo,19))
    assert s.simplify(rms**2 - s.Rational(on*hi**2+rest*lo**2,on+rest))==0
    assert s.simplify(r*rms**2-19)==0

@given(st.integers(1,50),st.integers(1,20),st.integers(1,5))
def test_reverse_charge_equals_input(ms,f,k):
    v,n=checked_model(D,(ms,2*k,5,11,2,f))
    assert n==ms*f*k and s.simplify(v*55-ms*2000*k)==0

@pytest.mark.parametrize("trace,expected",[((5,0),(-1,-1)),((5,-5),(-1,1)),((-5,0),(1,1)),((0,5),(1,-1))])
def test_hysteresis_memory(trace,expected):
    span,seq=checked_model(H,(9,2,1,*trace))
    assert span==6 and seq==expected

@pytest.mark.parametrize("kind,vals",[(P,(2,1,4,-1,4)),(P,(1,3,4,1,4)),(D,(3,1,3,2,4,1)),(H,(9,2,1,3,0)),(H,(5,0,10,1,2))])
def test_hold_edges(kind,vals):
    with pytest.raises(ValueError):checked_model(kind,vals)

def test_unique_and_crowding():
    rows=[{"id":str(i+1),"text":format_choice(k,"p_w")} for i,k in enumerate((1,2,3,4,5))]
    assert pick_visible(rows,4,"p_w")=="4"
    rows[4]["text"]=format_choice(F(201,50),"p_w")
    with pytest.raises(ValueError): pick_visible(rows,4,"p_w")

def test_new_family_remains_unknown_to_default_admission_workload():
    from denken3.engine_foundation.workload_calibration import _code
    from denken3.engine_foundation.theory_b_pair_lab import MODELS,rehearsal_compare,rehearsal_code
    domain,_,targets,bands=MODELS[D]
    g=dict(section="B",kind=D,domain=domain,parts=[
        dict(kind=D,domain=domain,points=5,target=t) for t in targets])
    with pytest.raises(ValueError): _code(g)
    assert rehearsal_code(g)==bands
    g["parts"][0]["target"]="bad"
    with pytest.raises(ValueError): rehearsal_code(g)
    with pytest.raises(ValueError): rehearsal_compare({})
