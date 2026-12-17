"""Synthetic public fixtures only; no privately restored learner material."""
import copy
import hashlib
import itertools

import pytest
import sympy as sp
from hypothesis import given, strategies as st
from denken3.engine_foundation import law_facility as bank
from denken3.engine_foundation.bank_engineering import format_choice,too_close
from denken3.engine_foundation.theory_full_exam import _project_choices

CORPUS=("特定の受験回に属さない合成入力による局所的な試験",)*310
@pytest.fixture(scope="module")
def packed():
    return bank.candidates(90402,CORPUS,meti_pdf="/nonexistent/synthetic-fixture.pdf")

def test_physics_groups_not_blocked_by_unavailable_legal_source(packed):
    groups,hold=packed
    assert {h["kind"] for h in hold}=={"facility_b_ground","facility_dielectric"}
    assert sum(g["section"]=="A" for g in groups)==9
    assert sum(g["section"]=="B" for g in groups)==4
    for g in groups:
        for p in g["parts"]:
            assert p["gates"]["peer_similarity"]=="below_threshold"
            assert p["gates"]["blind"]=="exactly_one_displayed_choice"
            assert len(p["steps"])==3 and len(p["distractor_reasons"])==4

@pytest.mark.parametrize("seed",[5,18])
def test_views_and_replays(seed):
    for k in ("distribution","coincidence","compensation","transformer"):
        g=bank._one(k,bank.SCENES[k],seed,CORPUS)
        assert g["dependency"]==dict(verified=True,basis="exact_unrounded",**{"from":"a","to":"b"})
        assert g["parts"][0]["params"]==g["parts"][1]["params"]
        for p in g["parts"]:
            assert bank.solve_blind(dict(stem=p["stem"],choices=list(reversed(p["choices"]))))==p["answer_id"]

def test_rejects_missing_given_tamper_and_hidden_fields(packed):
    g=next(g for g in packed[0] if g["kind"]=="facility_sag")
    p=g["parts"][0]
    view=dict(stem=p["stem"],choices=p["choices"])
    for bad in ({**view,"answer_id":p["answer_id"]}, {**view,"stem":p["stem"].replace("kN","N")},
                {**view,"stem":p["stem"].replace("風荷重を無視","風荷重も考慮")}):
        with pytest.raises(ValueError):bank.solve_blind(bad)
    duplicate=copy.deepcopy(view)
    duplicate["choices"][0]["text"]=duplicate["choices"][1]["text"]
    with pytest.raises(ValueError):bank.solve_blind(duplicate)

def test_preserves_blind_key_after_shell_projection(packed):
    gs=copy.deepcopy(packed[0])
    assert not _project_choices(gs)
    for g in gs:
        for p in g["parts"]:
            assert bank.solve_blind(dict(stem=p["stem"],choices=p["choices"]))==p["answer_id"]
            assert not any(too_close(a["text"],b["text"],p["quantity"])
                           for a,b in itertools.combinations(p["choices"],2))

@pytest.mark.parametrize("sec,coefficient",[("0.99",600),("1",600),("1.01",300),("2",300),("2.01",150)])
def test_legal_time_boundaries(sec,coefficient):
    k="b_ground";scene=bank.SCENES[k];raw={"t":sec,"i":"20"}
    rk,j,t,x=bank._read(scene.display.format(**raw)+"\n"+scene.questions[0][0])
    assert bank._author(k,j,scene,raw,t)==bank._alternative(rk,j,x)[0]==sp.Rational(coefficient,20)
    assert bank.statutory_row(scene.display.format(**raw)+"\n"+scene.questions[0][0])=={600:"fast",300:"intermediate",150:"base"}[coefficient]

@pytest.mark.parametrize("voltage",[600,7001])
def test_ac_test_voltage_outside_scoped_row(voltage):
    with pytest.raises(ValueError,match="out of verified"):
        bank._relations("dielectric",0,(sp.Integer(voltage),))
    sc=bank.SCENES["dielectric"]
    with pytest.raises(ValueError):bank.statutory_row(sc.display.format(u=voltage)+"\n"+sc.questions[0][0])

def test_specific_statutory_evidence_not_inferred_from_correct_answers(monkeypatch,tmp_path):
    proof=tmp_path/"fake-synthetic.bin";proof.write_bytes(b"synthetic bytes for gate tests only")
    with pytest.raises(ValueError,match="unverified"):bank.scope_gate("dielectric",proof,bank.METI_DATE)
    monkeypatch.setattr(bank,"METI_SHA",hashlib.sha256(proof.read_bytes()).hexdigest())
    with pytest.raises(ValueError,match="unverified"):bank.scope_gate("dielectric",proof,"2026-04-02")
    assert bank.scope_gate("dielectric",proof,bank.METI_DATE)["pdf_page"]==25
    assert bank.scope_gate("b_ground",proof,bank.METI_DATE)["table"]=="17-1"

def test_missing_corpus_rejected():
    with pytest.raises(ValueError,match="310"):bank.candidates(5,("fixture",))

def test_prior_near_copy_holds_only_matching_subject():
    scene=bank.SCENES["sag"];stem=scene.display.format(span=100,t=8,w=8)+"\n"+scene.questions[0][0]
    gs,hs=bank.candidates(3,(stem,)*310,meti_pdf="/nonexistent/not.pdf")
    assert any(h["kind"]=="facility_sag" and "similarity" in h["reason"] for h in hs)
    assert any(g["kind"]=="facility_distribution" for g in gs)

@given(st.integers(1,40),st.integers(1,90),st.integers(600,700))
def test_displayed_dc_power_balance(r_milliohm,i,v):
    r=sp.Rational(r_milliohm,1000);x=tuple(map(sp.Rational,(r,v,i)))
    drop=bank._alternative("distribution",0,x)[0]
    recv=bank._alternative("distribution",1,x)[0]
    assert recv==bank._dep("distribution",x,drop)
    assert sp.Integer(v)*i-recv==2*r*i**2
