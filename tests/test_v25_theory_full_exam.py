"""Fixed answer frame; model units are synthetic metadata, never past papers."""
from collections import Counter
from itertools import groupby
from copy import deepcopy

import pytest

from denken3.engine_foundation.theory_full_exam import DOMAINS,_group,_order,_project_choices,_select,_unrounded_dependency


def _g(i,domain,sec,positions):
    return {"id":f"g{i}", "domain":domain,"section":sec,"kind":f"k{i}",
            "parts":[{"id":f"p{i}-{j}","answer_index":p} for j,p in enumerate(positions)]}


def sample():
    # Exactly four of each final key; no signed / private input fixture.
    groups=[_g(i,DOMAINS[i%7],"A",[i%5]) for i in range(14)]
    for i in range(3):
        j=14+2*i;groups.append(_g(14+i,DOMAINS[i],"B",[j%5,(j+1)%5]))
    return groups


def test_full_cp_model_and_slot_order():
    g=sample();a,status=_select(g,[])
    assert status in {"OPTIMAL","FEASIBLE"}
    assert [i["section"] for i in a]==list("A"*14+"B"*3)
    assert len(set(i["kind"] for i in a))==17
    seq=[p["answer_index"] for i in a for p in i["parts"]]
    assert len(seq)*5==100 and set(Counter(seq).values())=={4}
    assert max(len(list(v)) for _,v in groupby(seq))<=2
    assert Counter(i["domain"] for i in a).keys()==set(DOMAINS)


@pytest.mark.parametrize("mutation",["absent_b","duplicate_kind","dominant_position","peer_conflict"])
def test_insufficient_or_duplicate_frame_fails_closed(mutation):
    gs=sample();conf=[]
    if mutation=="absent_b":gs.pop()
    if mutation=="duplicate_kind":gs[1]["kind"]=gs[0]["kind"]
    if mutation=="dominant_position":
        for g in gs:
            for p in g["parts"]:p["answer_index"]=0
    if mutation=="peer_conflict":conf=[(0,1)]
    with pytest.raises(ValueError,match="HOLD"):_select(gs,conf)


def test_reorder_scalar_stable_id_and_reason():
    r={"id":"p","choices":[{"id":str(i),"text":s} for i,s in enumerate(["4.00 mA","1.00 mA","3.00 mA","5.00 mA","2.00 mA"])],
       "answer_id":"0","answer_index":0,"distractor_reasons":{str(i):f"reason_{i}" for i in range(1,5)}}
    g=[{"parts":[r]}];assert _project_choices(g)=={}
    assert [x["id"] for x in r["choices"]]==["1","4","2","0","3"] and r["answer_index"]==3
    assert set(r["distractor_reasons"])=={"1","2","3","4"}


def test_B_reject_unrelated_or_duplicate_target():
    p={"id":"a","stem":"共通条件。\n第一の問い。","params":{"r":1},"target":"v","domain":"dc","kind":"series"}
    q={**deepcopy(p),"id":"b","target":"i","stem":"共通条件。\n第二の問い。"}
    assert _group("B",[p,q])["shared_stem"]=="共通条件。"
    for bad in (dict(q,target="v"),dict(q,params={"r":2}),dict(q,stem="別の条件。\n第二の問い。")):
        with pytest.raises(ValueError):_group("B",[p,bad])


def test_shared_dependency_uses_unrounded_not_picked_choice():
    from fractions import Fraction
    assert _unrounded_dependency("opamp_inv",{"vin":"3/2"},Fraction(-7,3))==Fraction(-7,2)
    assert _unrounded_dependency("npn_fixed",{"vcc":10,"beta":50,"rc":2400},Fraction(1,20000))==4
