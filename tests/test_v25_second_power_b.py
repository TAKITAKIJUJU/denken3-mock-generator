"""Synthetic/visibility-level adversarial tests; private artifacts not required."""
from copy import deepcopy
import random
import pytest
import sympy as sp
from denken3.engine_foundation import power_second_b as b2
from denken3.engine_foundation.theory_bank import _format_learner_five
from tools.v25_theory_cbt_svg import project

# All regression inputs below are independent synthetic controls, never the private author snapshot.
CONTROL={
    "pw_b2_two_load_radial": ((11,2,3,26,41),(8,3,2,34,21),(7,2,3,17,29)),
    "pw_b2_daily_reservoir": ((9,4,7,44000,61,78),(7,8,9,67000,66,86),(11,6,5,76000,73,91)),
    "pw_b2_extraction_balance": ((23,3300,2650,2120,370,11,93),(19,3270,2580,1990,340,13,92),(30,3440,2690,2150,390,17,97)),
}
CASES=[(k,row) for k,rows in CONTROL.items() for row in rows]

@pytest.mark.parametrize("k,raw",CASES)
def test_unrounded_visible_and_physical(k,raw):
    spec=b2.SPECS[k];p=tuple(sp.Rational(str(v)) for v in raw)
    svg=project(b2.figure(spec.headings,raw));vals,wrong,_=b2._author(k,p)
    assert b2._independent(k,b2._read_table(svg,spec.headings))==vals
    for i,ans in enumerate(vals):
        opts,ix,*_=_format_learner_five(ans,wrong[i],random.Random(3),spec.targets[i])
        stem=spec.common+'\n'+spec.asks[i]
        assert b2.solve_visible(stem,svg,list(reversed(opts)))==opts[ix]["id"]
        for invalid in (svg.replace("運転条件","資料",1),svg.replace('x="287"','x="387"',1)):
            with pytest.raises(ValueError):b2.solve_visible(stem,invalid,opts)
        with pytest.raises(ValueError):b2.solve_visible(stem.replace(spec.common,""),svg,opts)
        near=deepcopy(opts);near[1]["text"]=near[0]["text"]
        with pytest.raises(ValueError):b2.solve_visible(stem,svg,near)

@pytest.mark.parametrize("raw",CONTROL["pw_b2_two_load_radial"])
def test_independent_sparse(raw):
    vals,ev=b2.grid_certificate(raw)
    p=tuple(sp.Rational(str(v)) for v in raw)
    assert vals==pytest.approx(tuple(map(float,b2._independent("pw_b2_two_load_radial",p))),rel=2e-9)
    assert ev["jacobian_shape"]==[4,4] and ev["final_jacobian_residual_check"] and ev["newton_iterations"]>0

@pytest.mark.parametrize("k,p",[
    ("pw_b2_daily_reservoir",[24,3,4,10000,40,85]),
    ("pw_b2_extraction_balance",[1,3000,2000,1500,300,20,95]),
    ("pw_b2_two_load_radial",[6,1,0,12,15])])
def test_unsupported_boundary_held(k,p):
    with pytest.raises(ValueError):b2._guard(k,p)

@pytest.mark.parametrize("k",b2.SPECS)
def test_real_dependency_affects_b(k):
    spec=b2.SPECS[k];p=list(map(lambda x:sp.Rational(str(x)),CONTROL[k][0]))
    before=b2._independent(k,p)
    # Independently perturb the upstream branch, night inflow, or heat off-take.
    j={"pw_b2_two_load_radial":1,"pw_b2_daily_reservoir":1,"pw_b2_extraction_balance":5}[k]
    p[j]*=sp.Rational(11,10); b2._guard(k,p);after=b2._independent(k,p)
    assert all(x!=y for x,y in zip(before,after))


@pytest.mark.parametrize("k,bands",[
    ("pw_b2_two_load_radial","C3/C2"),("pw_b2_daily_reservoir","C2/C3"),("pw_b2_extraction_balance","C2/C3")])
def test_workload_requires_reviewed_targets(k,bands):
    from denken3.engine_foundation.workload_calibration import _code as formal
    from denken3.engine_foundation.power_second_b import isolated_work_code as _code
    parts=[dict(kind=k,target=t) for t in b2.SPECS[k].skills]
    assert _code(dict(section="B",kind=k,parts=parts))==bands
    with pytest.raises(ValueError):_code(dict(section="B",kind=k,parts=parts[::-1]))
    with pytest.raises(ValueError):formal(dict(section="B",kind=k,parts=parts))
