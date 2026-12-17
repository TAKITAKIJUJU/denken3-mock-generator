"""Synthetic known controls and tampered visible projections; no author imports."""
import pytest

from denken3.engine_foundation.bank_blind import solve_blind
from denken3.engine_foundation.bank_display import render_stem


def _public(kind, target, params, displayed):
    case = dict(kind=kind,target=target,params={k:str(v) for k,v in params.items()})
    return dict(**case,stem=render_stem(case),
                choices=[{"id": chr(97+i), "text": text} for i,text in enumerate(displayed)])


_INV = dict(vin="1/2",rin=10000,rf=20000,rail=15)
_PARA = dict(r_ohm=1,l_h=1,c_f=1,v_rms=1,omega_rad_s=1)
_FIX = dict(vcc=10,vbe="7/10",rb=100000,rc=1000,beta=50)
_DIV = dict(vcc=10,vbe="7/10",r1=1000,r2=1000,rc=100,re=100,beta=9)
_ZENER = dict(vs=10,vz=5,rs=100,rl=1000,pmax=1)


@pytest.mark.parametrize("kind,target,params,right",[
    ("opamp_inv","vout",_INV,"-1"),
    ("opamp_inv","iin",_INV,"0.00005"),
    ("opamp_noninv","vout",_INV,"1.5"),
    ("opamp_noninv","iin",_INV,"0"),
    ("npn_fixed","ib",_FIX,"0.000093"),
    ("npn_fixed","vce",_FIX,"5.35"),
    ("npn_divider","ic",_DIV,"0.0258"),
    ("zener","pz",_ZENER,"0.225"),
    ("parallel_rlc","pf",_PARA,"1"),
    ("series_rl_parallel_c","z_ohm",_PARA,"1-1j"),
    ("series_rc_parallel_l","z_ohm",_PARA,"1+1j"),
    ("series_rl_parallel_c","p_w",_PARA,"0.5"),
    ("series_rl_parallel_c","q_var",_PARA,"-0.5"),
    ("series_rc_parallel_l","q_var",_PARA,"0.5"),
    ("parallel_resonance","f0_hz",{k:v for k,v in _PARA.items() if k!="omega_rad_s"},"0.159155"),
])
def test_only_learner_data_selects_unique(kind,target,params,right):
    problem = _public(kind,target,params,["27",right,"-70","100.125","-2.5+4j"])
    assert solve_blind(problem) == "b"
    problem["choices"].reverse()
    assert solve_blind(problem) == "b"


@pytest.mark.parametrize("change",["given","unit","metadata","target","stem","answer","choice_extra",
                                   "duplicate","equivalent","no_answer","duplicate_id","missing","overprecision","infinite"])
def test_bad_or_leaky_public_projection_is_held(change):
    q = _public("opamp_inv","vout",_INV,["2","-1","1","0","3"])
    if change=="given":
        q["stem"] = q["stem"].replace("vin=1/2","vin=1/3")
    elif change=="unit":
        q["stem"] = q["stem"].replace("rin=10000 [Ω]","rin=10000 [V]")
    elif change=="metadata":
        q["params"]["vin"]="1/3"
    elif change=="target":
        q["target"]="gain"
    elif change=="stem":
        q["stem"]="別条件で動く。"+q["stem"]
    elif change=="answer":
        q["answer"]="b"
    elif change=="choice_extra":
        q["choices"][2]["correct"]=False
    elif change=="duplicate":
        q["choices"][4]["text"]="2"
    elif change=="equivalent":
        q["choices"][4]["text"]="-1.0000+0j"
    elif change=="no_answer":
        q["choices"][1]["text"]="200"
    elif change=="duplicate_id":
        q["choices"][-1]["id"]="a"
    elif change=="overprecision":
        q["choices"][4]["text"]="1.00000001"
    elif change=="missing":
        del q["params"]["rail"]
    else:
        q["choices"][1]["text"]="NaN"
    with pytest.raises(ValueError,match="BLIND_HOLD"):
        solve_blind(q)


@pytest.mark.parametrize("kind,target,params",[
    ("opamp_inv","vout",{**_INV,"rail":1}),
    ("npn_fixed","vce",{**_FIX,"rc":5000}),
    ("zener","pz",{**_ZENER,"pmax":"1/20"}),
    ("zener","iz",{**_ZENER,"vs":4}),
    ("zener","pz",{**_ZENER,"pmax":"9/40"}),
    ("parallel_rlc","pf",{**_PARA,"omega_rad_s":0}),
])
def test_physical_model_applicability_is_not_assumed(kind,target,params):
    with pytest.raises(ValueError,match="BLIND_HOLD"):
        solve_blind(_public(kind,target,params,["2","-1","1","0","3"]))
