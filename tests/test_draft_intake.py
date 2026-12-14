import hashlib
import json

import pytest

from denken3.draft_intake import _rules, prepare


def _inputs(tmp_path, subject="theory", change=None):
    shape = _rules(subject)
    paper = dict(id="synthetic-fixed-review", version=1, subject=subject, mode="D",
                 minutes=shape["profile"]["minutes"], points=100, questions=[])
    review = {}
    for slot in shape["slots"]:
        n = int(slot["number"])
        parts = []
        for lane, points in enumerate(slot["points"]):
            suffix = "" if len(slot["points"]) == 1 else "ab"[lane]
            parts.append(dict(id=suffix or "main", points=points, prompt="合成", options=["1","2","3","4","5"]))
            review[str(n)+suffix]=dict(choice=1,rationale=["合成"]*5)
        paper["questions"].append(dict(number=n, section=slot["section"], group=slot["group"],
                                       stem="合成テスト", figure=None, parts=parts))
    if change:
        change(paper,review)
    a=tmp_path/"blind.json"
    b=tmp_path/"review.json"
    a.write_text(json.dumps(paper))
    b.write_text(json.dumps(dict(units=review,paper_sha256=hashlib.sha256(a.read_bytes()).hexdigest())))
    return a,b


@pytest.mark.parametrize(("subject","majors","units"),[("theory",18,22),("power",17,20),("law",13,16)])
def test_prepared_structure_is_not_approval(tmp_path,subject,majors,units):
    result=prepare(*_inputs(tmp_path,subject))
    assert (result["majors"],result["units"],result["release"])==(majors,units,"HOLD")
    assert result["formal_specialist"]==result["formal_rights"]=="not_granted"


def test_changed_problem_cannot_reuse_previous_opened_review(tmp_path):
    a,b=_inputs(tmp_path)
    a.write_bytes(a.read_bytes()+b" ")
    with pytest.raises(ValueError,match="review_binds_exact_paper"):
        prepare(a,b)


def test_embedded_key_rejected_before_release(tmp_path):
    def change(p,r): p["questions"][2]["parts"][0]["correct_choice"]=1
    with pytest.raises(ValueError,match="blind_key_field"):
        prepare(*_inputs(tmp_path,change=change))


def test_non_reconciled_blind_choice_rejected(tmp_path):
    def change(p,r): del r["17b"]
    with pytest.raises(ValueError,match="review_shape"):
        prepare(*_inputs(tmp_path,change=change))


def test_blind_numeric_disorder_blocks_intake_without_repair(tmp_path):
    def change(p,r): p["questions"][0]["parts"][0]["options"]=["1","2","4","5","3"]
    with pytest.raises(ValueError,match="display_quality_gate"):
        prepare(*_inputs(tmp_path,change=change))


def test_teaching_only_on_request_and_ordered_math(tmp_path):
    def change(p,r):
        p["as_of"]="2026-04-01"
        for proof in r.values():
            proof.update(idea="考え方",steps="操作",basis="前提",math=[r"\frac12",r"\dot m"])
    pair=_inputs(tmp_path,"law",change)
    assert "teaching" not in prepare(*pair)
    report=prepare(*pair,teaching=True)
    assert report["release"]=="HOLD"
    assert len(report["teaching"]) == 16
    lesson=report["teaching"]["11b"]
    assert lesson["basis"]=="前提" and lesson["referenceDay"]=="2026-04-01"
    assert lesson["afterIdea"] and len(lesson["mathml"])==2
    assert "<mfrac>" in lesson["mathml"][0] and "<mover>" in lesson["mathml"][1]


@pytest.mark.parametrize("bad",[{"math":"no array"}, {"math":[""]}, {"steps":[]}, {"basis":" "}, {"math":[r"\UnknownCommand"]}])
def test_reject_incomplete_teaching_without_faking_approval(tmp_path,bad):
    def change(p,r):
        p["as_of"]="2026-04-01"
        for proof in r.values():
            proof.update(idea="着眼",steps="途中",basis="基準",math=[])
        r["11a"].update(bad)
    with pytest.raises(ValueError):
        prepare(*_inputs(tmp_path,"law",change),teaching=True)
