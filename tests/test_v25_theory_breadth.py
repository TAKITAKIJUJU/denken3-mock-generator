"""Numerical ID collision cannot bypass cross-mode and qualitative blind gates."""
from copy import deepcopy

import pytest

from denken3.engine_foundation.theory_breadth import _install, shared_guard
from denken3.engine_foundation.theory_judgment import DOMAINS, load_wording, make_part, solve_visible
from denken3.engine_foundation.workload_calibration import _code


def fake_wording():
    """Synthetic tokens only, deliberately not private learner prose."""
    from itertools import permutations

    fake={}
    for family in DOMAINS:
        rows=[]
        for i,flow in enumerate(permutations(("flat","rising","falling"))):
            if family=="shield_cavity":
                local={"grounded":i%2==0}
                tokens=["zero_ground","zero_floating","no_local","bond_only","surface_charge"]
            elif family=="coil_open_induction":
                local={"flow":list(flow)}
                z=flow.index("flat")
                tokens=[{"zero":z,"reverse":True,"current":False},
                        {"zero":z,"reverse":False,"current":False},
                        {"zero":z,"reverse":True,"current":True},
                        {"zero":(z+1)%3,"reverse":True,"current":False},"all_zero"]
            else:
                local={"a_lower":i%2==0}
                tokens=["ab_open","ba_open","ab_equal","open_ab","all_equal"]
            rows.append({"conditions":local,"stem":f"Synthetic judgment test {family} {i}",
                         "working":["Synthetic acknowledgment"],"options":[
                {"text":f"Synthetic location {family} alternative {j}","meaning":p,"rejection":"Synthetic rationale"}
                for j,p in enumerate(tokens)]})
        fake[family]=rows
    return fake


@pytest.fixture
def words():
    return fake_wording()


def projection(p):
    return {k:p[k] for k in ("stem","choices")}


@pytest.mark.parametrize("kind",tuple(DOMAINS))
def test_qualitative_variants_and_arbitrary_position_are_visible_only(kind,words):
    for v in range(6):
        for index in range(5):
            p=make_part(kind,v,index,wording=words)
            assert len(p["distractor_reasons"])==4
            assert solve_visible(projection(p),wording=words)==p["answer_id"]
            flipped={**projection(p),"choices":p["choices"][index+1:]+p["choices"][:index+1]}
            assert solve_visible(flipped,wording=words)==p["answer_id"]
            new_g={"kind":kind,"section":"A","domain":p["domain"],"parts":[p]}
            assert _code(new_g)=="K2"


@pytest.mark.parametrize("kind",tuple(DOMAINS))
def test_corrupt_givens_and_malformed_choices_fail_closed(kind,words):
    row=projection(make_part(kind,1,2,wording=words))
    bad=deepcopy(row);bad["answer_id"]="ignored-oracle"
    with pytest.raises(ValueError,match="blind input"):solve_visible(bad,wording=words)
    bad=deepcopy(row);bad["choices"][1]["text"]=bad["choices"][0]["text"]
    with pytest.raises(ValueError,match="duplicate"):solve_visible(bad,wording=words)
    bad=deepcopy(row);bad["choices"][1]["text"]="unknown displayed option"
    with pytest.raises(ValueError,match="unique"):solve_visible(bad,wording=words)
    bad=deepcopy(row);bad["stem"]=bad["stem"]+" changed"
    with pytest.raises(ValueError,match="physical conditions"):solve_visible(bad,wording=words)


@pytest.mark.parametrize("kind",("shield_cavity","voltmeter_loading_judgment"))
def test_blind_condition_change_is_not_an_internal_oracle(kind,words):
    first=projection(make_part(kind,0,0,wording=words))
    second={**first,"stem":words[kind][1]["stem"]}
    assert second["stem"]!=first["stem"]
    assert solve_visible(second,wording=words)!=solve_visible(first,wording=words)


def test_open_coil_two_flat_segments_holds(words):
    row=projection(make_part("coil_open_induction",0,2,wording=words))
    words["coil_open_induction"][0]["conditions"]["flow"]=["flat","flat","falling"]
    with pytest.raises(ValueError,match="physical conditions"):solve_visible(row,wording=words)


def test_correct_proposition_absent_never_falls_back_to_stored_position(words):
    p=make_part("voltmeter_loading_judgment",0,0,wording=words)
    words["voltmeter_loading_judgment"][0]["options"][0]["meaning"]="open_ba"
    with pytest.raises(ValueError,match="unique"):solve_visible(projection(p),wording=words)


def test_private_wording_pin_is_required(tmp_path,monkeypatch):
    monkeypatch.delenv("V25_THEORY_JUDGMENT_PACK",raising=False)
    with pytest.raises(ValueError,match="provide the owner-only"):load_wording()
    local=tmp_path/"wrong.json";local.write_text("{}")
    with pytest.raises(ValueError,match="digest mismatch"):load_wording(local)


@pytest.mark.parametrize("overlap",("id","fingerprint","stem"))
def test_cross_mode_repeat_is_refused_despite_other_changed_identities(overlap):
    a={"id":"first","case_fingerprint":"fp1","stem":"合成独立照合。磁束の変化率が1のときの閉回路の向きと電流を確かめる。"}
    b={"id":"second","case_fingerprint":"fp2","stem":"真空に置いたコンデンサの等価容量と境界電位の比較。"}
    assert shared_guard([a],[b])["status"]=="PASS"
    if overlap=="id": b["id"]=a["id"]
    elif overlap=="fingerprint": b["case_fingerprint"]=a["case_fingerprint"]
    else: b["stem"]=a["stem"].replace("1","789.25")
    result=shared_guard([a],[b])
    assert result["status"]=="HOLD" and sum(result["identity_overlap"].values())==1


def test_nonexact_near_clone_is_refused():
    a={"id":"a","case_fingerprint":"a","stem":"真空に設置された平行平板コンデンサに直流電圧を印加した場合に誘導される電荷の大きさを求めよ"}
    b={"id":"b","case_fingerprint":"b","stem":"真空に設置された平行平板コンデンサに直流電圧を印加した場合に誘導される電荷の大きさを答えよ"}
    r=shared_guard([a],[b]);assert r["status"]=="HOLD" and not any(r["identity_overlap"].values())


def test_only_same_domain_a_and_same_answer_position_can_be_installed(words):
    p=make_part("shield_cavity",1,2,wording=words)
    g={"section":"A","kind":"old","domain":"electrostatics","parts":[p],"number":1}
    old={"items":[g]}; frozen=deepcopy(old)
    assert _install(old,{"old":p})["items"][0]["kind"]==p["kind"]
    assert old==frozen
    with pytest.raises(ValueError,match="changed"):_install(old,{"old":{**p,"answer_index":3}})
    with pytest.raises(ValueError,match="unmatched"):_install(old,{"missing":p})
    with pytest.raises(ValueError,match="changed"):_install({"items":[{**g,"section":"B"}]},{"old":p})
