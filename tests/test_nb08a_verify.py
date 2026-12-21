"""Synthetic fixtures only: no source items, IDs, or choices from NB08."""
from copy import deepcopy
from fractions import Fraction

import pytest

from tools.nb08a_verify import _parse_unit, _significant, verify_candidate


def fixture():
    def q(value, unit):
        return {"value": value, "unit": unit}

    def step(id_, label, expr, unit):
        return {"id": id_, "label": label, "expr": expr, "unit": unit}

    total = ["add", "r1", "r2"]
    right_route = ["div", "supply", total]
    witness = {
        "kind": "calculation", "answer_index": 0, "reference_value": "1.5", "reference_unit": "A",
        "choices": ["１５００ [ｍＡ]", "4.50 A", "2.25 A", "3 A", "−1.5 A"],
        "quantities": {"r1": q("20", "Ω"), "r2": q("40", "Ω"),
                       "supply": q("90", "V"), "two": q("2", "1")},
        "routes": {"beginner": [step("series", "合成抵抗", total, "Ω"),
                                step("current", "電流", ["div", "supply", "series"], "A")],
                   "exam": [step("quick", "直列をまとめて代入", right_route, "A")]},
        "options": [
            {"index": 0, "misconception": None, "expr": None, "reason": "回路全体の抵抗を反映している", "correction": None},
            {"index": 1, "misconception": "skip_r2", "expr": ["div", "supply", "r1"], "reason": "二つ目の抵抗を見落としている", "correction": "直列の両抵抗を加える"},
            {"index": 2, "misconception": "skip_r1", "expr": ["div", "supply", "r2"], "reason": "一つ目を式から外している", "correction": "全抵抗を分母に残す"},
            {"index": 3, "misconception": "double_current", "expr": ["mul", "two", right_route], "reason": "枝ごとに流れる値を二度数えている", "correction": "直列の電流は共通とみなす"},
            {"index": 4, "misconception": "wrong_polarity", "expr": ["neg", right_route], "reason": "指定の基準方向を逆に取っている", "correction": "電圧極性から電流の正方向を決める"},
        ],
        "prose": {"why_this_rule": "経路が一本道なので、流れる電流は抵抗を通過するたびに分かれない。",
                  "unit_and_sign_pitfalls": ["電圧はボルト、抵抗はオームで扱う。"],
                  "first_look": "分流ではない点を見て、抵抗の和で割る。",
                  "verification": "求めた電流を合成抵抗に掛けると電源電圧に戻る。",
                  "related_formulas": ["直列合成抵抗は各抵抗の和である。"]},
    }
    c = {"claims": {"beginner": [{"id": "series", **q("60", "Ω")}, {"id": "current", **q("3/2", "A")}],
                    "exam": [{"id": "quick", **q("1.50", "A")}]},
         "distractors": [{"index": i, "misconception": o["misconception"], **q(n, "A")}
                          for i, (o, n) in enumerate(zip(witness["options"], ["1.5", "4.5", "2.25", "3.0", "-1.5"]))]}
    return c, witness


def assert_hold(c, w, code):
    assert verify_candidate(c, w) == {"status": "HOLD", "ok": False, "errors": [code], "normalized": None}


def test_exact_parse_from_frozen_display_and_arithmetic_no_input_mutation():
    c, w = fixture()
    snapshots = deepcopy((c, w))
    outcome = verify_candidate(c, w)
    assert outcome["ok"] and outcome["status"] == "PASSED"
    out = outcome["normalized"]
    assert out["source_answer_choice"] == w["choices"][0]
    assert len(out["tab_b_exam"]["choice_explanations"]) == 5
    assert all(opt["is_correct"] == (i == 0) for i, opt in enumerate(out["tab_b_exam"]["choice_explanations"]))
    assert "(90 V) ÷ (60 Ω) = 1.5 A" in out["tab_a_beginner"]["steps"][-1]
    assert out["tab_b_exam"]["choice_explanations"][1]["reason"].endswith("4.5 A")
    assert (c, w) == snapshots


def test_missing_witness_holds_and_model_cannot_pass_with_self_review():
    c, w = fixture()
    assert_hold(c, None, "NO_INDEPENDENT_WITNESS")
    assert_hold({"quality_checks": {"self_verified": True}}, w, "CLAIM_SCHEMA")
    w["kind"] = "knowledge"
    assert_hold(c, w, "UNSUPPORTED_WITNESS_KIND")


@pytest.mark.parametrize(("field", "bad", "code"), [
    ("value", "12", "STEP_VALUE"), ("value", "1.5j", "STEP_NUMBER"),
    ("value", "1e999", "STEP_NUMBER"), ("unit", "mA", "STEP_UNIT"),
    ("id", "another", "STEP_ID"),
])
def test_matching_frozen_answer_does_not_hide_bad_intermediate(field, bad, code):
    c, w = fixture()
    c["claims"]["beginner"][0][field] = bad
    assert_hold(c, w, code)


def test_dimension_is_not_just_unit_label_and_zero_is_rejected():
    c, w = fixture()
    w["routes"]["exam"][0]["expr"] = ["add", "supply", "r2"]
    assert_hold(c, w, "UNIT_DIMENSION")
    w["quantities"]["zero"] = {"value": "0", "unit": "Ω"}
    w["routes"]["exam"][0]["expr"] = ["div", "supply", "zero"]
    assert_hold(c, w, "ZERO_DIVISION")


def test_expression_does_not_execute_or_accept_unbound_inputs():
    c, w = fixture()
    w["routes"]["exam"][0]["expr"] = ["__import__", "os"]
    assert_hold(c, w, "EXPR_SYNTAX")
    w["routes"]["exam"][0]["expr"] = "frozen_answer"
    assert_hold(c, w, "UNBOUND_OPERAND")


def test_distractor_is_bound_to_error_calculation_and_display():
    c, w = fixture()
    c["distractors"][1]["misconception"] = "skip_r1"
    assert_hold(c, w, "DISTRACTOR_RULE")
    c, w = fixture()
    w["options"][1]["expr"] = w["options"][2]["expr"]
    assert_hold(c, w, "DISTRACTOR_REPRODUCTION")
    c, w = fixture()
    w["choices"][1] = "4500 mA"
    assert verify_candidate(c, w)["ok"]
    w["choices"][1] = "1500 mA"
    assert_hold(c, w, "CHOICES_NOT_UNIQUE")


def test_witness_unchanged_option_index_and_required_unit():
    c, w = fixture()
    c["distractors"][1], c["distractors"][2] = c["distractors"][2], c["distractors"][1]
    assert_hold(c, w, "DISTRACTOR_INDEX")
    c, w = fixture()
    w["choices"][1] = "4.50"
    assert_hold(c, w, "CHOICE_UNIT_UNGROUNDED")
    w["choice_common_unit"] = "A"
    assert verify_candidate(c, w)["ok"]


def test_copy_detection_resists_aliases_commutation_and_punctuation():
    c, w = fixture()
    w["routes"]["exam"] = deepcopy(w["routes"]["beginner"])
    c["claims"]["exam"] = deepcopy(c["claims"]["beginner"])
    w["routes"]["exam"][0].update(id="renamed", label="別表現", expr=["add", "r2", "r1"])
    w["routes"]["exam"][1].update(id="finish", label="着眼点", expr=["div", "supply", "renamed"])
    c["claims"]["exam"][0]["id"] = "renamed"
    c["claims"]["exam"][1]["id"] = "finish"
    assert_hold(c, w, "TAB_SEMANTIC_COPY")
    c, w = fixture()
    w["prose"]["first_look"] = "　経路が一本道なので 流れる電流は抵抗を通過するたびに分かれない！！"
    assert_hold(c, w, "TAB_INTRO_COPY")


def test_disconnected_padding_does_not_count_as_a_new_step():
    c, w = fixture()
    w["routes"]["beginner"][1]["expr"] = w["routes"]["exam"][0]["expr"]
    assert_hold(c, w, "UNUSED_ROUTE_STEP")


def test_optional_model_prose_has_no_unchecked_approval():
    c, w = fixture()
    exact = verify_candidate(c, w)["normalized"]
    c["draft"] = deepcopy(exact)
    assert verify_candidate(c, w)["normalized"] == exact
    c["draft"]["tab_a_beginner"]["steps"][-1] = "表示だけ異なる未検算の式"
    assert_hold(c, w, "UNBOUND_DRAFT_TEXT")
    c, w = fixture()
    c["draft"] = deepcopy(exact)
    c["draft"]["tab_b_exam"]["choice_explanations"][1]["reason"] = exact["tab_b_exam"]["choice_explanations"][2]["reason"]
    assert_hold(c, w, "UNBOUND_DRAFT_TEXT")
    c, w = fixture()
    c["editorial"] = {"why_this_rule": "数式を含まない提案であっても公開可否は別審査"}
    assert_hold(c, w, "EDITORIAL_REVIEW_REQUIRED")


@pytest.mark.parametrize(("value", "expected"), [
    ("7.056", "7.06"), ("1.505", "1.50"), ("1.515", "1.52"),
    ("-1.505", "-1.50"), ("999.9", "1000"), ("0.0009999", ".001"),
    ("7/3", "2.33"), ("0", "0"),
])
def test_exact_significant_projection(value, expected):
    assert _significant(Fraction(value)) == Fraction(expected)


def test_rounding_requires_explicit_pin_and_does_not_relax_step_check():
    c, w = fixture()
    w["reference_value"] = "1.505"
    w["quantities"]["supply"]["value"] = "90.3"
    w["choices"] = ["1.50 A", "4.52 A", "2.26 A", "3.01 A", "-1.50 A"]
    c["claims"]["beginner"][-1]["value"] = "1.505"
    c["claims"]["exam"][0]["value"] = "1.505"
    for d, n in zip(c["distractors"], ["1.505", "4.515", "2.2575", "3.01", "-1.505"]):
        d["value"] = n
    assert_hold(c, w, "FROZEN_KEY_VALUE")
    w["choice_projection"] = "engineering_3sig"
    assert verify_candidate(c, w)["ok"]
    c["claims"]["exam"][0]["value"] = "1.50"
    assert_hold(c, w, "STEP_VALUE")


@pytest.mark.parametrize(("s", "factor", "canonical"), [
    ("kWh", Fraction(3600000), "J"), ("mV", Fraction(1, 1000), "V"),
    ("cm³", Fraction(1, 10**6), "m^3"), ("µA", Fraction(1, 10**6), "A"),
    ("%", Fraction(1, 100), "1"), ("m/s²", Fraction(1), "m/s^2"),
    ("MJ/kg", Fraction(10**6), "J/kg"), ("m³/s", Fraction(1), "m^3/s"),
])
def test_supported_si_projection(s, factor, canonical):
    assert _parse_unit(s) == (factor, _parse_unit(canonical)[1])


def test_dimensionless_missing_display_unit_preserved_in_legacy_output():
    c, w = fixture()
    w["reference_unit"] = ""
    w["choices"] = ["1.500", "4.500", "2.250", "3", "-1.5"]
    w["quantities"]["supply"]["unit"] = "Ω"
    for step in w["routes"]["beginner"][1:] + w["routes"]["exam"]:
        step["unit"] = "1"
    for step in c["claims"]["beginner"][1:] + c["claims"]["exam"] + c["distractors"]:
        step["unit"] = "1"
    outcome = verify_candidate(c, w)
    assert outcome["ok"]
    assert outcome["normalized"]["reported_unit"] is None


def test_neutral_operation_does_not_disguise_a_copied_route():
    c, w = fixture()
    w["quantities"]["one"] = {"value": "1", "unit": "1"}
    w["routes"]["exam"] = deepcopy(w["routes"]["beginner"])
    c["claims"]["exam"] = deepcopy(c["claims"]["beginner"])
    w["routes"]["exam"][1]["expr"] = ["mul", ["div", "supply", "series"], "one"]
    assert_hold(c, w, "TAB_SEMANTIC_COPY")
