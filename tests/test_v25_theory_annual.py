"""Only invented values and synthetic packets; real source/model data stay off Git."""
import json
from itertools import combinations
import random
import pytest
import sympy as s

from denken3.engine_foundation import theory_annual as a
from denken3.engine_foundation.bank_engineering import too_close, format_choice
from denken3.engine_foundation.theory_annual_blind import solve

def case(k):
    # All values constructed independently of any past examination.
    x={"coil":("75","0.36","0.00072"),"cell":("4","2.4","12","1.2"),
       "load":("40","4","6","3")}
    return tuple(map(s.Rational,x[k]))


@pytest.mark.parametrize("kind",sorted(a.KINDS))
@pytest.mark.parametrize("seed",[33,99])
def test_source_target_forward_and_display_cross_check(kind,seed):
    p=case(kind)
    bank=("回路と無関係な独自のダミー文。",)
    made=a.make_part(kind,p,seed,"fixture",bank,[])
    choices=[c["text"] for c in made["choices"]]
    exact,idx=solve(made["stem"],choices)
    assert exact!=a._solve(kind,p) and idx==made["answer_index"]
    assert format_choice(exact,made["target"])==choices[idx]
    assert all(not too_close(x,y,made["target"]) for x,y in combinations(choices,2))
    assert len(made["distractor_reasons"])==4 and made["evidence"]["changed_parameters"]>=2
    assert not made["svg"] if kind=="coil" else made["svg"].startswith("<svg")
    assert a.make_part(kind,p,seed,"fixture",bank,[])==made


@pytest.mark.parametrize("kind",sorted(a.KINDS))
def test_visible_choice_and_hidden_condition_defects_rejected(kind):
    p=case(kind)
    item=a.make_part(kind,p,2,"test",("受験用合成比較資料。",),[])
    labels=[c["text"] for c in item["choices"]]
    idx=item["answer_index"]
    labels[idx]=labels[(idx+1)%5]
    with pytest.raises(ValueError): solve(item["stem"],labels)
    with pytest.raises(ValueError): solve(item["stem"]+"与件に変更あり", [c["text"] for c in item["choices"]])


@pytest.mark.parametrize("f,p",[
    ("coil",(s.Rational("1.5"),1,1)),("cell",(1,1,2,1)),
    ("cell",(1,3,2,1)),("load",(12,1,100,1)),("load",(10,3,100,2))])
def test_nonphysical_or_ambiguous_rejected(f,p):
    with pytest.raises(ValueError): a._solve(f,tuple(map(s.Rational,p)))


def binary(path, data):
    path.write_bytes(data)
    return a._hash(data)


def fixture(tmp):
    paper=tmp/"paper";key=tmp/"key";frame=tmp/"frame";corpus=tmp/"corpus";mapping=tmp/"binding"
    doc={k:binary(p,k.encode()) for k,p in [("paper",paper),("key",key)]}
    questions=[dict(number=n,pages=[n+2],parts=[dict(number="",points=5,correct=3)]) for n in range(1,19)]
    pin=binary(frame,a._pack(dict(**doc,subject="theory",day="demo",questions=questions)))
    rows=[dict(id=f"theory:2000:annual:{n}",stem=f"数値参照用の合成模擬入力その{n}。") for n in range(1,580)]
    bankpin=binary(corpus,b"".join(a._pack(r)+b"\n" for r in rows))
    slots=[dict(number=i,projection_sha256=a._hash(a._pack(row)),kind="figure-locked",pages=[i+2]) for i,row in enumerate(rows[:18],1)]
    # 75 turns / 0.36 A / 0.72 mWb (the invented source key is 0.15 H).
    slots[1].update(kind="coil",source_choices_si=["0.03","0.04","0.15","0.24","0.6"],
                    params=dict(turns="75",current_a="0.36",flux_wb="0.00072"))
    cfg=dict(**doc,schema="v25-owner-annual-binding/1",year=2000,term="annual",date="demo",
             frame_sha256=pin,corpus_sha256=bankpin,slots=slots)
    args=dict(mapping=mapping,corpus=corpus,frame=frame,question_pdf=paper,key_pdf=key,
              mapping_sha=binary(mapping,a._pack(cfg)),seed=7)
    return args,cfg


def test_partial_is_not_a_mock_and_pin_is_detached(tmp_path):
    args,cfg=fixture(tmp_path)
    result=a.build(**args)
    assert result["whole_exam_available"] is False and result["formal_registrations"]==0
    assert len(result["holds"])==17 and result["total_points"]==5 and result["items"][0]["number"]==2
    assert result["source_slots"]==18 and result["mode"]=="annual_partial"
    cfg["slots"][1]["params"]["turns"]="80"; args["mapping"].write_bytes(a._pack(cfg))
    with pytest.raises(ValueError,match="pin"): a.build(**args)


@pytest.mark.parametrize("where",["paper","key","frame","corpus","page","position","source-option"])
def test_source_chain_fails_closed(tmp_path,where):
    args,cfg=fixture(tmp_path)
    if where in {"paper","key","frame","corpus"}:
        args[{"paper":"question_pdf","key":"key_pdf"}.get(where,where)].write_bytes(b"wrong")
    else:
        if where=="page": cfg["slots"][1]["pages"]=[99]
        if where=="position": cfg["slots"][1]["number"]=18
        if where=="source-option": cfg["slots"][1]["source_choices_si"][2]="0.9"
        args["mapping_sha"]=binary(args["mapping"],a._pack(cfg))
    with pytest.raises(ValueError): a.build(**args)
