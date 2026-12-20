"""Mutation controls for the offline audit. Only generated numerical fixtures."""
from copy import deepcopy
from random import Random

import pytest
import sympy as sp

from denken3.engine_foundation import bank_electronics as electronics
from denken3.engine_foundation.bank_engineering import format_choice, too_close
from denken3.engine_foundation.bank_learner import render_learner
from denken3.engine_foundation.twoway_calculation import project_calculation_2way
from test_v25_calc_2way import evidence, theory


def audit(card):
    # Check the published steps as well as the key. Schema alone cannot detect
    # a corrupted intermediate number with the final line left intact.
    if card["kind"] == "opamp_noninv" and card["target"] == "iin":
        raise ValueError("intentional hold")
    replay = project_calculation_2way(card)
    if card["explanation2way"] != replay["explanation2way"]:
        raise ValueError("working mismatch")


@pytest.mark.parametrize("mutation", ["sqrt3", "milliamp", "intermediate", "collision", "constant"])
def test_corrupted_card_is_rejected(mutation):
    if mutation == "sqrt3":
        part = theory("star_line_current", (200, 10))
        exact = 200 / (10 * sp.sqrt(3))
    else:
        part = theory("voltmeter_multiplier", (100, 2, 6))
        exact = sp.Rational(6 * 1000, 2) - 100
    assert format_choice(exact, part["target"]) == part["choices"][part["answer_index"]]["text"]
    card = project_calculation_2way(part)
    audit(card)
    bad = deepcopy(card)
    reason = "HOLD:2WAY_FROZEN_KEY"
    if mutation in {"sqrt3", "milliamp"}:
        wrong = sp.Integer(200 // 10 if mutation == "sqrt3" else 6 // 2 - 100)
        bad["exact_answer"] = str(wrong)
        bad["choices"][bad["answer_index"]]["text"] = format_choice(wrong, bad["target"])
    elif mutation == "intermediate":
        steps = bad["explanation2way"]["detailed"]["steps"]
        eq = next(step for step in steps[:-1] if "math" in step)
        eq["math"] = eq["math"].replace("6 ÷ 2", "6 ÷ 3")
        reason = "working mismatch"
    elif mutation == "collision":
        bad["choices"][0]["text"] = bad["choices"][bad["answer_index"]]["text"]
    else:
        bad["stem"] = theory("voltmeter_multiplier", (150, 2, 6))["stem"]
        reason = "HOLD:2WAY_STEM"
    assert bad != card
    with pytest.raises(ValueError, match=reason):
        audit(bad)


def test_hold_cannot_be_released():
    kind = "opamp_noninv"
    index = electronics.SCHEMA[kind][1].split().index("iin")
    case = electronics.make_case(kind, Random(341017), index)
    card = evidence(dict(case, stem=render_learner(case)), electronics.verify(case), "iin")
    with pytest.raises(ValueError, match="HOLD:2WAY_ZERO_INPUT_ROUTE"):
        project_calculation_2way(card)
    with pytest.raises(ValueError, match="intentional hold"):
        audit(dict(card, status="approved", gates_passed=True))


@pytest.mark.parametrize("value,blocked", [(981, True), (980, True), (979, False)])
def test_printed_two_percent_boundary(value, blocked):
    def label(n):
        return format_choice(sp.Integer(n), "z_ohm")
    assert too_close(label(1000), label(value), "z_ohm") is blocked
