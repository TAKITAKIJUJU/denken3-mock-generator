"""Independent synthetic fixtures only; no learner or source text or private keys."""
import pytest
import sympy as s
from denken3.engine_foundation import power_transmission_drill as d

def fixture():
    return {k:{"split":[f"{k} given:"]+[f" input{i}:" for i in range(1,n)]+["; end"],
            "labels":[f"relation {i}" for i in range(5)] if k not in d.QUANTITY else []} for k,n in d.ARITY.items()}

def stem(g,k,vs):
    seq=g[k]["split"]
    return "".join(a+str(b) for a,b in zip(seq,vs))+seq[-1]

@pytest.mark.parametrize("kind,inputs,expected",[
    (d.WAVE,[100,100],2),(d.WAVE,[300,100],0),(d.WAVE,[100,300],1),
    (d.ANGLE,[30,10,20,60],1),(d.ANGLE,[30,10,20,90],4),
    (d.ANGLE,[30,20,10,60],2),(d.ANGLE,[30,10,20,40],0),(d.ANGLE,[30,10,20,95],3)])
def test_independent_operating_cases(kind,inputs,expected):
    desc=fixture();view=d.Visible(desc)
    q=stem(desc,kind,inputs)
    choices=[dict(id=f"c{i}",text=x) for i,x in enumerate(desc[kind]["labels"])]
    assert view.choose(None,dict(stem=q,choices=list(reversed(choices))))==f"c{expected}"
    bad=[dict(c) for c in choices];bad[1]["text"]=bad[0]["text"]
    with pytest.raises(ValueError):view.choose(None,dict(stem=q,choices=bad))
    with pytest.raises(ValueError):view.parse(q+" !")

@pytest.mark.parametrize("kind,v,x",[
    (d.HEAT,["24","17","5","0.12"],s.sqrt(300000)),
    (d.CHARGE,["50","44","12","0.013"],s.Rational(3432,5)*s.pi/s.sqrt(3)/1000),
    (d.SWING,["4","12","9"],s.Rational(12,5))])
def test_independent_real_quantity(kind,v,x):
    desc=fixture();view=d.Visible(desc)
    k,vs,_=view.parse(stem(desc,kind,v))
    assert s.simplify(d.physical(k,vs)-x)==0

@pytest.mark.parametrize("kind,vs",[(d.HEAT,[7,5,12,1]),(d.ANGLE,[66,1,1,99]),(d.SWING,[1,0,7]),(d.CHARGE,[60,5,-2,1]),(d.WAVE,[1,"1e2"])])
def test_invalid_operating_conditions(kind,vs):
    desc=fixture()
    with pytest.raises(ValueError):d.Visible(desc).parse(stem(desc,kind,vs))

def test_unpinned_grammar_rejected():
    with pytest.raises(ValueError):d.Visible.checked(b"{}")

def test_comparators_must_exist_and_be_complete():
    with pytest.raises(ValueError,match="route"):d._occupied({})
    with pytest.raises(ValueError,match="incomplete"):
        d._occupied({k:[{"kind":"one"}] for k in ("first_original","second_original","existing_drills")})

def test_pictures_are_required_only_where_expected():
    with pytest.raises(ValueError):d.figure(d.HEAT,[],[], "<svg/>")
    with pytest.raises(ValueError):d.figure(d.WAVE,[],[], "<svg/>")
