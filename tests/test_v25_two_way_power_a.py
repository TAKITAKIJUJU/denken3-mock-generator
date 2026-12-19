"""Offline synthetic checks of two routes in the current Power A frames."""

from copy import deepcopy
import random

from hypothesis import given, settings, strategies as st
import pytest
import sympy as sp

from denken3.engine_foundation import power_calc as power
from denken3.engine_foundation.bank_engineering import format_choice
from denken3.engine_foundation.explanation2way import validate_explanation2way
from denken3.engine_foundation.theory_bank import _format_learner_five
from denken3.engine_foundation.twoway_calculation import Lesson, project_calculation_2way
from denken3.engine_foundation.twoway_power_a import KINDS, plan

CASES = [(k, raw) for k in sorted(KINDS) for raw in power.F[k].samples]


@pytest.mark.parametrize("k,raw", CASES)
def test_exact_worked_result_matches_independently_solved_visible_givens(k, raw):
    f = power.F[k]
    t, question, _ = f.prompts[0]
    view = {"stem": f.given.format(*raw)+question, "choices": []}
    model, part, target, p = power._parse(view)
    assert (k, 0, t) == (model, part, target)
    visible = power._balance(model, part, p)
    authored = power._author(k, raw)[0][0]
    lesson, result, scale = plan(k, 0, raw, Lesson)
    assert sp.simplify(result.value*scale-visible)==0
    assert sp.simplify(visible-authored)==0
    rendered = lesson.finish(result, scale, visible, t)
    assert validate_explanation2way(rendered,expected_kind="calculation") is rendered
    assert rendered["fast"]["steps"][-1]=="選ぶ値は "+format_choice(visible,t)+"。"
    assert all(scale!=1000 or "000000" not in x["math"] for x in rendered["detailed"]["steps"])


def card_for(k):
    f = power.F[k]
    target, question, _ = f.prompts[0]
    raw = f.samples[0]
    answers, canonical = power._author(k, raw)
    ans = answers[0]
    choices, index, _, _ = _format_learner_five(ans, power._mutations(k,0,ans,canonical),random.Random(994),target)
    stem = f.given.format(*raw)+question
    return {
        "id": "synthetic",
        "kind": "pw_"+k,
        "target": target,
        "unit_target": target,
        "params": {str(i):str(x) for i,x in enumerate(raw)},
        "stem": stem,
        "choices": choices,
        "answer_index": index,
        "answer_id": choices[index]["id"],
        "exact_answer": str(ans),
        "status": "candidate",
        "gates_passed": True,
        # The trusted lesson must not read or repeat this text.
        "steps": ["NOTICE_DO_NOT_COPY_LEGACY_STEP"],
    }


@pytest.mark.parametrize("k", sorted(KINDS))
def test_projection_only_adds_2way_and_keeps_the_independent_printed_choice(k):
    p = card_for(k)
    orig = deepcopy(p)
    view = {key:deepcopy(p[key]) for key in ("stem","choices")}
    assert power.solve_blind(view)==p["answer_id"]
    projected = project_calculation_2way(p)
    assert p==orig
    lesson = projected.pop("explanation2way")
    assert projected==p
    assert "NOTICE_DO_NOT_COPY_LEGACY_STEP" not in repr(lesson)
    assert validate_explanation2way(lesson,expected_kind="calculation") is lesson


@pytest.mark.parametrize("k,raw,part",[
    ("cycle",(100,30),0),
    ("cycle",(35,100),0),
    ("cycle",(0,30),0),
    ("sub_parallel",(4,0,500),0),
    ("dist_demand",(250,150,"0.99"),0),
    ("dist_demand",(250,150,2),0),  # aggregate cannot be smaller than a member
    ("qbank",(400,100,"0.25"),0),   # no positive compensation required
    ("qbank",(400,90,"0.25"),0),    # would require additional lagging power
    ("relay_ratio",(4,0,1200),0),
    ("relay_ratio",(4,100,1200),1), # not a B subquestion
])
def test_unphysical_or_unsupported_frame_holds(k,raw,part):
    with pytest.raises(ValueError,match="HOLD:2WAY_(PARAMETERS|FAMILY)"):
        plan(k,part,raw,Lesson)


@settings(max_examples=20, deadline=None)
@given(a=st.integers(1,99),b=st.integers(1,99))
def test_energy_balance_with_fractional_percent_even_at_endpoints(a,b):
    p = (sp.Integer(a),sp.Integer(b))
    lesson, final, scale = plan("cycle",0,p,Lesson)
    answer = power._balance("cycle",0,p)
    assert final.value*scale==answer
    assert 0<final.value<1
    validate_explanation2way(lesson.finish(final,scale,answer,"pf"),expected_kind="calculation")


@settings(max_examples=20, deadline=None)
@given(r1=st.integers(1,12),r2=st.integers(1,12),total=st.integers(1,999))
def test_parallel_route_splits_current_and_keeps_the_voltage_drop_equal(r1,r2,total):
    p = tuple(map(sp.Integer,(r1,r2,total)))
    lesson, result, scale = plan("sub_parallel",0,p,Lesson)
    assert 0<result.value<total
    assert result.value*r1==(total-result.value)*r2
    exact = power._balance("sub_parallel",0,p)
    assert result.value*scale==exact
    validate_explanation2way(lesson.finish(result,scale,exact,"i_rms_a"),expected_kind="calculation")
