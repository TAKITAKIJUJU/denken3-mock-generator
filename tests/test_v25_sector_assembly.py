"""Synthetic structural regressions. No private corpora or candidate answers."""
from collections import Counter
from copy import deepcopy

import pytest

from denken3.engine_foundation.sector_assembly import FRAME, _choose, assemble, prepare


def dummy(subject):
    a,b,_,domains=FRAME[subject]
    out=[]; field=0
    words=["alpha","bravo","charlie","delta","echo","foxtrot","golf","hotel","india","juliet",
           "kilo","lima","mike","november","oscar","papa","quebec","romeo","sierra","tango"]
    for i in range(len(a)+len(b)):
        a_slot=i<len(a)
        d=domains[i%len(domains)] if subject=="power" or a_slot else "facility_management"
        n=1 if a_slot else 2; parts=[]
        for _ in range(n):
            parts.append({"id":str(field),"case_fingerprint":f"f{field}","answer_index":field%5,
                          "stem":words[field],"past_score":0})
            field+=1
        out.append({"id":f"m{i}","section":"A" if a_slot else "B","kind":f"type{i}",
                    "source_type":"knowledge" if a_slot and i<4 else "calculation","domain":d,"parts":parts})
    if subject=="power":
        # Structural test marker only. The numerical source test exercises LU.
        out[-1]["parts"][0]["verification"]={"pandapower_NR_SuperLU":{
            "sparse_lu_solves":1,"newton_iterations":1,"final_jacobian_residual_check":True}}
    return out


@pytest.mark.parametrize(("subject","points","duration"),[
    ("law", [6]*10+[6,7,6,7,7,7],65),("power",[5]*20,90)])
def test_official_weights_and_strict_learner_key_balance(subject,points,duration):
    d=assemble((dummy(subject),[],[]),subject,"original");g=d["items"]
    assert d["duration_minutes"]==duration and d["max_points"]==100
    assert [p["points"] for row in g for p in row["parts"]]==points
    assert all(r["family"]==r["kind"] for r in g)
    hist=d["evidence"]["position_counts"].values()
    assert max(hist)-min(hist)<=1
    assert d["evidence"]["distinct_families"]==len(g)
    assert all(n==r["number"] for n,r in enumerate(g,1))


@pytest.mark.parametrize("issue",["missing_major","unbalanced_keys","no_knowledge","no_flow_evidence","same_kind","lexical_conflict","missing_domain"])
def test_no_quota_or_balance_relaxation(issue):
    g=dummy("power"); conflict=[]
    if issue=="missing_major":g.pop()
    elif issue=="unbalanced_keys":
        for r in g:
            for p in r["parts"]:p["answer_index"]=0
    elif issue=="no_flow_evidence": del g[-1]["parts"][0]["verification"]
    elif issue=="same_kind": g[0]["kind"]=g[1]["kind"]
    elif issue=="no_knowledge":
        for r in g:r["source_type"]="calculation"
    elif issue=="missing_domain":
        for r in g:r["domain"]="distribution"
    else:conflict=[(0,1)]
    with pytest.raises(ValueError,match="HOLD"): _choose(g,conflict,"power","original")


def test_drill_does_not_borrow_from_another_domain_or_count_duplicated_templates():
    base=dummy("power")[:5]
    for g in base:g["domain"]="distribution"
    d=assemble((base,[],[]),"power","practice","distribution")
    assert d["max_points"]==25 and set(d["evidence"]["position_counts"].values())=={1}
    for mark in ("domain","kind"):
        alt=deepcopy(base);alt[0][mark]="hydro" if mark=="domain" else alt[1]["kind"]
        with pytest.raises(ValueError,match="HOLD"):_choose(alt,[],"power","practice","distribution")


def test_wrong_corpus_stops_before_selection():
    with pytest.raises(ValueError,match="wrong corpus count"):prepare([],("small",),"law",None)


def fake_eligible():
    from denken3.engine_foundation.sector_assembly import STAGES
    return {"section":"A","source_type":"knowledge","kind":"synthetic","id":"m","domain":"statutes",
            "parts":[{"id":"s","case_fingerprint":"fg","stem":"教材とは無関係の検査用文字列。",
                      "answer_id":"A","target":"t","steps":["検査用"],"status":"candidate","gates_passed":True,
                      "choices":[{"id":i,"text":s} for i,s in zip("ABCDE",["新月","木立","桜色","鳥居","長靴"])],
                      "distractor_reasons":{i:i for i in "BCDE"},"gates":dict.fromkeys(STAGES,"synthetic")}]}


def test_visible_blind_mismatch_or_missing_gates_never_eligible():
    row=fake_eligible(); corpus=("本番原典ではないテスト用プレースホルダー",)*310
    def blind(_type, data):
        assert set(data)=={"stem","choices"} and all(set(x)=={"id","text"} for x in data["choices"])
        return "A"
    assert len(prepare([row],corpus,"law",blind)[0])==1
    bad=deepcopy(row); del bad["parts"][0]["gates"]["independent"]
    assert prepare([bad],corpus,"law",blind)[2]
    assert prepare([row],corpus,"law",lambda *_:"D")[2]
    assert prepare([row],(row["parts"][0]["stem"],)*310,"law",blind)[2]


def test_drill_rejects_exact_id_case_and_numeric_neutral_match():
    from denken3.engine_foundation.sector_assembly import _distinct_drill_pool
    q=lambda value,fp,id:{"parts":[{"stem":value,"case_fingerprint":fp,"id":id}]}
    ex={"items":[q("EXAMPLE 42", "same-physics","keep-id")]}
    pool=([q("new wording","same-physics","a"),q("ＥＸＡＭＰＬＥ　４２","other-fingerprint","b"),
           q("EXAMPLE 43","new-case","c"),q("NOT IN THE EXAM","other","keep-id"),
           q("CHECK VOLTMETER RESISTANCE","kept1","d"),q("CHOOSE THE FLUX IN THE COIL","kept2","e")],
           [(0,1),(1,2),(2,3),(4,5)],[])
    left,pairs,skips=_distinct_drill_pool(pool,ex)
    assert len(left)==2 and pairs==[(0,1)] and skips==[]
    assert [g['parts'][0]['case_fingerprint'] for g in left]==["kept1","kept2"]
