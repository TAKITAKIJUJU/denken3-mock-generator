from copy import deepcopy
from fractions import Fraction
from xml.etree import ElementTree as ET

import pytest

from denken3.engine_foundation.bank_engineering import parse_choice
from denken3.engine_foundation.theory_mixed_elective import (
    FAMILY, _ASK_B, _MODEL, make_candidate, solve_visible,
)

# Synthetic unit-test corpus; sealed official data is checked separately.
CORPUS = ("合成対照 圧力計と気体の状態変化",) * 579


@pytest.fixture(scope="module", params=(0, 3))
def candidate(request):
    return make_candidate(request.param, CORPUS)


def test_isolated_genuine_paired_question(candidate):
    x = candidate
    assert x["scope"] == "isolated_candidate"
    assert x["family"] == FAMILY and x["points"] == [5, 5]
    assert ET.fromstring(x["svg"]).tag.endswith("}svg")
    assert solve_visible(x["common"], x["a"], x["b"]) == x["answer_ids"]
    assert all(parse_choice(c["text"],"iz") > 0 for c in x["a"]["choices"])
    assert len({c["text"] for c in x["b"]["choices"]}) == 5
    assert len(x["explanation"][0]) >= 2 and len(x["explanation"][1]) >= 2


def test_public_load_change_switches_answer_not_initial_current(candidate):
    x = candidate
    def prediction(load):
        a_id, b_id = solve_visible(x["common"],x["a"],dict(x["b"],stem=_ASK_B.format(load)))
        return a_id, x["b"]["choices"][int(b_id)-1]["text"]
    a1, regulated = prediction("1 mA")
    # Derive the safe overload in the test as 110% of the initial current.
    from denken3.engine_foundation.bank_engineering import format_given
    value = parse_choice(x["a"]["choices"][int(a1)-1]["text"],"iz") + Fraction(2,1000)
    a2, off = prediction(format_given(str(11*value/10),"A"))
    cap = x["a"]["choices"][int(a1)-1]["text"]
    assert "下限以上" in prediction(cap)[1]
    assert "下限を下回る" in prediction(format_given(str(value-Fraction(1,1000)),"A"))[1]
    assert a1 == a2
    assert "保たれ" in regulated and "下回り" in off


def test_boundary_invalid_and_unseen_conditions_fail_closed(candidate):
    x = candidate
    from denken3.engine_foundation.bank_engineering import format_given
    cap = parse_choice(x["a"]["choices"][int(x["answer_ids"][0])-1]["text"],"iz")
    value = format_given(str(cap+Fraction(2,1000)),"A")
    for load in (value,"0 A","2 A","5 V"):
        with pytest.raises(ValueError):
            solve_visible(x["common"],x["a"],dict(x["b"],stem=_ASK_B.format(load)))
    with pytest.raises(ValueError):
        solve_visible(x["common"].removesuffix(_MODEL), x["a"], x["b"])
    with pytest.raises(ValueError):
        solve_visible(x["common"], x["a"], dict(x["b"],key="1"))


def test_duplicate_answer_or_unknown_assertion_rejected(candidate):
    x = candidate
    for key in ("a", "b"):
        damaged = deepcopy(x)
        damaged[key]["choices"][0]["text"] = damaged[key]["choices"][1]["text"]
        with pytest.raises(ValueError):
            solve_visible(damaged["common"], damaged["a"], damaged["b"])


def test_numbers_alone_do_not_make_new_families_and_real_overlap_is_rejected(candidate):
    x = candidate
    with pytest.raises(ValueError, match="official occurrence"):
        make_candidate(0, (x["b"]["stem"],) + CORPUS[:-1])
    with pytest.raises(ValueError, match="corpus"):
        make_candidate(0, ())


def test_workload_annotation_cannot_be_borrowed_by_same_model_wrong_measurement():
    from denken3.engine_foundation.workload_calibration import _code
    def classify(first,second):
        return _code({"section":"B","kind":FAMILY,"parts":[
            {"kind":FAMILY,"target":first},{"kind":FAMILY,"target":second}]})
    assert classify("additional_load_limit","regulation_after_load") == "C3/K2"
    for wrong in ("iz","is","vout"):
        with pytest.raises(ValueError,match="HOLD"):
            classify(wrong,"regulation_after_load")


def test_replay_rejects_absent_or_unpinned_official_evidence(tmp_path):
    from tools.v25_theory_mixed_review import replay
    fake = tmp_path / "not-original.jsonl"
    fake.write_text('{"id":"synthetic","stem":"synthetic"}',encoding="utf-8")
    with pytest.raises(ValueError,match="digest"):
        replay(fake,fake,fake,fake,fake)
