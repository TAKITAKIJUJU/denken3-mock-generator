"""Full synthetic Law profiles: replay, sealed projection and negative cases."""
from collections import Counter
from dataclasses import replace
from itertools import groupby

import pytest

from denken3.models import digest
from denken3.phase3_law import Hold
from denken3.phase3b_law import RECORDED, check_frame, law_html, law_packs, score, stage
from denken3.phase3b_law_search import propose


@pytest.fixture(scope="module")
def packs():
    return law_packs(0)


def _keys(obj):
    if isinstance(obj, dict):
        yield from obj
        for value in obj.values():
            yield from _keys(value)
    if isinstance(obj, list):
        for value in obj:
            yield from _keys(value)


@pytest.mark.parametrize("mode", ("C", "D"))
def test_isolation_and_shape(mode, packs):
    blind, expert = packs
    assert blind["synthetic"] is expert["synthetic"] is True
    assert expert["approvals"] == 0 and expert["status"] == "HOLD"
    assert not ({"proof", "answer", "rationale", "explanation", "expected", "model_id",
                 "source", "inputs", "review", "correct"} & set(_keys(blind)))
    rendered = law_html(blind, mode)
    assert rendered.count("<section") == 13 and rendered.count("data-law-part") == 16
    assert rendered.count("<svg") == 1 and "65分" in rendered and "架空" in rendered
    assert not any(v in rendered for v in ("<script", "data-answer", "data-correct", "<input"))
    report = expert["papers"][mode]
    assert report["score_path"] == dict(marks=100, mandatory=16, optional=0, independent_credit=True)
    assert report["status"] == "HOLD" and report["difficulty"]["calibrated"] is False
    assert [q["points"] for q in blind["papers"][mode]] == [[6]]*10 + [[6,7], [6,7], [7,7]]
    assert Counter(it["topic"] for it in report["items"]) == dict(statutes=5,standards=5,facility=1,b=2)
    assert [r["link"] for r in report["reviews"][10:]] == ["linked","independent","linked"]
    assert [r["legal_scope"] for r in report["reviews"][10:]] == ["none","none","fictional-b-only"]
    for question, review in zip(blind["papers"][mode], report["reviews"], strict=True):
        assert question["hash"] == review["receipt"] == digest(review["inputs"])
        assert (review["source"] is None) == (mode == "D")


@pytest.mark.parametrize("mode", ("C", "D"))
def test_answer_warnings_recomputed_from_actual_order(mode, packs):
    report = packs[1]["papers"][mode]
    frame = stage(mode)
    pos = [next(i for i,c in enumerate(p.choices) if c.id == p.answer) for b in frame for p in b.item.parts]
    assert len(pos) == 16
    flags = set()
    if max(Counter(pos).values()) >= 7:
        flags.add("W_ANSWER_POSITION_CONCENTRATION")
    if max(sum(1 for _ in grp) for _, grp in groupby(pos)) >= 3:
        flags.add("W_ANSWER_POSITION_RUN")
    assert flags == set(report["warnings"])


def test_linked_and_independent_parts_both_score_separately():
    blocks = stage("D")
    selections = {(b.number,p.id): p.answer for b in blocks for p in b.item.parts}
    assert score("D", blocks, selections) == 100
    for block in blocks[10:]:
        a, b = block.item.parts
        selections[block.number, a.id] = next(c.id for c in a.choices if c.id != a.answer)
    assert score("D", blocks, selections) == 81
    with pytest.raises(Hold, match="scoring key"):
        score("D", blocks, {(14,"a"): "none"})


def test_reject_reference_and_malformed_order():
    f = stage("C")
    with pytest.raises(Hold, match="invalid reference"):
        check_frame("C", f, reference=RECORDED.model_copy(update={"minutes": 90}))
    with pytest.raises(Hold, match="reordered"):
        check_frame("C", f[:-1])
    with pytest.raises(Hold, match="reordered"):
        check_frame("C", f[:10] + (f[11], f[10], f[12]))
    with pytest.raises(Hold, match="duplicate"):
        check_frame("C", f[:11] + (replace(f[10], number=12), f[12]))
    with pytest.raises(Hold, match="slot"):
        check_frame("C", f[:10] + (replace(f[11], number=11), replace(f[10], number=12), f[12]))


@pytest.mark.parametrize("mode", ("C", "D"))
def test_lineage_and_replay_cannot_migrate(mode):
    f = stage(mode)
    with pytest.raises(Hold):
        check_frame(mode, (replace(f[0], source_hash="4"*64), *f[1:]))
    with pytest.raises(Hold):
        check_frame(mode, f, 1)
    with pytest.raises(Hold):
        check_frame(mode, (*f[:11], replace(f[11], svg=f[11].svg.replace("試験Ⅰ","試験Ⅲ")), f[12]))
    with pytest.raises(Hold):
        check_frame(mode, (*f[:12], replace(f[-1], legal_scope="none")))
    f[12].item.parts[0].points = 6
    with pytest.raises(ValueError):
        check_frame(mode, f)


def test_seed_proposals_are_bounded_distinct_and_fully_replayable(packs):
    for bad in ({"start":False}, {"mode":"A"}, {"start":-1}, {"start":2**31-1,"limit":2},
                {"limit":17}, {"limit":0}):
        with pytest.raises(ValueError):
            propose(**bad)
    exhausted = propose(mode="D", limit=1)
    assert exhausted["status"] == "budget-exhausted" and exhausted["proposed_seed"] is None
    found = propose(mode="D", limit=2)
    assert found["approvals"] == 0 and found["release"] == "HOLD"
    assert found["proposed_seed"] == 1 and found["status"] == "needs-fresh-review"
    assert found["attempts"][:1] == exhausted["attempts"]
    original = found["attempts"][0]["papers"]["D"]
    assert original["review_sha256"] == digest(packs[1]["papers"]["D"])
    new = found["attempts"][-1]["papers"]["D"]
    assert new["review_sha256"] == digest(check_frame("D", stage("D",1), 1))
    assert new["warnings"] == [] and original["warnings"]
