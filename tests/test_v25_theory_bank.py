from fractions import Fraction
from random import Random
import importlib.util
import os

from hypothesis import given, settings, strategies as st
import pytest
import sympy as sp
from denken3.engine_foundation.bank_display import choice_text, render_stem
from denken3.engine_foundation.theory_bank import _format_five, blind_projection


def test_symmetric_half_even_and_complex_zeros():
    assert choice_text(sp.Rational("1.234565"))=="1.23456"
    assert choice_text(sp.Rational("1.234575"))=="1.23458"
    assert choice_text(sp.Rational("-1.234575"))=="-1.23458"
    assert choice_text(2-3*sp.I)=="2-3j"
    assert choice_text(-2+3*sp.I)=="-2+3j"
    assert choice_text(sp.Rational("999999.5"))=="1000000"


@settings(max_examples=35,derandomize=True,deadline=None,database=None)
@given(st.integers(100_000,899_000),st.booleans(),st.booleans())
def test_rounded_collision_is_removed_for_real_electronics_and_complex_ac(n,neg,complex_part):
    a = sp.Rational((-1 if neg else 1)*n,100_000)
    direction = -1 if neg else 1
    offset = sp.Rational(direction,1_000_000)
    answer = a + (4*sp.I if complex_part else 0)
    wrong=[("close-to-answer",answer+offset),("first",answer+direction),("close-to-wrong",answer+direction+offset),
           ("second",answer+2*direction),("third",answer+3*direction),("fourth",answer+4*direction)]
    rows,index,reasons,removed=_format_five(answer,wrong,Random(9))
    assert len({x["text"] for x in rows}) == 5
    assert {r["reason"] for r in removed} == {"close-to-answer","close-to-wrong"}
    assert rows[index]["text"]==choice_text(answer)
    assert len(reasons)==4


def test_six_digits_do_not_misclassify_near_zero_or_across_decade():
    assert choice_text(0) != choice_text(sp.Rational(1,10**6))
    assert choice_text(-1) != choice_text(sp.Rational(-999999,10**6))


def test_output_fails_if_not_enough_distinct_display_choices():
    with pytest.raises(ValueError,match="fewer"):
        _format_five(1,[("wrong",1+Fraction(1,10**9))]*10,Random(0))


def test_blind_view_omits_answer_steps_and_topology_aliases():
    case={"kind":"opamp_inv","params":{"vin":"1/5","rin":2000,"rf":10000,"rail":12},"target":"gain"}
    assert "条件: rail=12 [V]" in render_stem(case)
    record=case|dict(stem=render_stem(case),choices=[],answer_id="secret",steps=["secret"])
    actual=blind_projection(record)
    assert set(actual)=={"kind","params","target","stem","choices"}
    assert "secret" not in str(actual)


def test_requires_579_instead_of_silent_similarity_skip():
    if any(importlib.util.find_spec(d) is None for d in ("lcapy","schemdraw","pint","rapidfuzz","ortools")):
        if os.getenv("V25_REQUIRE_ALL")=="1":
            pytest.fail("missing locked bank dependency")
        pytest.skip("optional theory dependencies missing")
    from denken3.engine_foundation.theory_bank import generate_bank
    with pytest.raises(ValueError,match="579"):
        generate_bank(1,("not an actual corpus",))


def test_seeded_pipeline_holds_bad_external_verifier_and_compiles_no_partial_set(monkeypatch):
    if any(importlib.util.find_spec(d) is None for d in ("lcapy","schemdraw","pint","rapidfuzz","ortools")):
        if os.getenv("V25_REQUIRE_ALL")=="1":
            pytest.fail("missing locked bank dependency")
        pytest.skip("optional theory dependencies missing")
    from denken3.engine_foundation import bank_electronics
    from denken3.engine_foundation.theory_bank import generate_bank
    verify=bank_electronics.verify
    monkeypatch.setattr(bank_electronics,"verify",lambda case: verify(case)+1)
    dummy=tuple(f"合成索引テスト専用 {i}" for i in range(579))
    result=generate_bank(20261218,dummy,20)
    targets=[q for q in result["items"] if q["domain"]=="electronics"]
    assert targets and all(q["status"]=="HOLD" and q["hold"]["stage"]=="independent" for q in targets)
    assert all("answer_id" not in q for q in targets)
    assert result["compilation"]["status"]=="UNAVAILABLE"
    assert not any(result["compilation"]["sets"].values())
