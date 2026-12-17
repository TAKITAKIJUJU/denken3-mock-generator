import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from denken3.engine_foundation.rules import DecisionTable, evaluate_decision_table as evaluate


def condition(field, op, value):
    return dict(field=field, op=op, value=value)


def rule(id, decision, *conditions):
    return dict(id=id, decision=decision, source_ref="Synthetic test evidence only", conditions=list(conditions))


def table(*rules):
    return DecisionTable.model_validate(dict(schema_version="denken3-decision-table/1", subject="power", rules=list(rules)))


@pytest.mark.parametrize(("op", "accepted"), [
    ("gt", {3}), ("gte", {2, 3}), ("lt", {1}), ("lte", {1, 2}),
    ("eq", {2}), ("ne", {1, 3}),
])
def test_boundary_inclusive_exclusive(op, accepted):
    t = table(rule("limit", "candidate", condition("x", op, 2)))
    assert {n for n in [1, 2, 3] if evaluate(t, {"x": n}).decision == "candidate"} == accepted


@pytest.mark.parametrize("evidence", [None, True, "2", float("nan"), float("inf"), [], {}])
def test_missing_or_wrong_type_does_not_make_ne_true(evidence):
    t = table(rule("limit", "candidate", condition("x", "ne", 2)))
    facts = {} if evidence is None else {"x": evidence}
    assert evaluate(t, facts).reason == "missing_or_invalid_evidence"


def test_numeric_equals_uses_numeric_semantics_without_admitting_bool():
    t = table(rule("threshold", "candidate", condition("x", "eq", 1)))
    assert evaluate(t, {"x": 1.0}).decision == "candidate"
    assert evaluate(t, {"x": True}).decision == "hold"


def test_hold_and_missing_hold_evidence_precede_candidate_regardless_of_order():
    candidate = rule("valid", "candidate", condition("topic", "eq", "x"))
    guard = rule("quality", "hold", condition("score", "gte", 85))
    for t in [table(candidate, guard), table(guard, candidate)]:
        assert evaluate(t, {"topic": "x", "score": 84.999}).decision == "candidate"
        assert evaluate(t, {"topic": "x", "score": 85}).reason == "explicit_hold"
        assert evaluate(t, {"topic": "x"}).reason == "missing_or_invalid_evidence"


def test_other_topic_with_missing_values_is_not_relevant():
    t = table(rule("unrelated", "hold", condition("missing_field", "eq", False), condition("topic", "eq", "y")),
              rule("valid", "candidate", condition("topic", "eq", "x")))
    assert evaluate(t, {"topic": "x"}).rule_ids == ("valid",)
    assert evaluate(t, {"topic": "z"}).reason == "no_candidate"


def test_overlapping_matches_are_held_rather_than_selecting_first():
    a = rule("a", "candidate", condition("t", "gte", 1), condition("t", "lte", 2))
    b = rule("b", "candidate", condition("t", "gte", 2), condition("t", "lte", 3))
    result = evaluate(table(b, a), {"t": 2})
    assert result.decision == "hold"
    assert result.reason == "ambiguous_candidate"
    assert result.rule_ids == ("a", "b")


@pytest.mark.parametrize("conditions", [
    [condition("x", "gt", 2), condition("x", "lte", 2)],
    [condition("x", "gte", 2), condition("x", "lte", 2), condition("x", "ne", 2)],
    [condition("x", "eq", 2), condition("x", "eq", 10)],
    [condition("x", "ne", True), condition("x", "ne", False)],
    [condition("x", "eq", True), condition("x", "gte", 2)],
])
def test_contradictory_or_incompatible_conditions_rejected(conditions):
    with pytest.raises(ValidationError):
        table(rule("conflict", "candidate", *conditions))


def test_mutation_of_validated_table_does_not_bypass_evaluation():
    t = table(rule("valid", "candidate", condition("x", "gte", 1)))
    t.rules[0].conditions[0].op = "unexpected"
    with pytest.raises(ValidationError):
        evaluate(t, {"x": 1})


def test_checked_in_schema_matches_validation_model():
    path = Path(__file__).parents[1] / "schemas/decision-table.v1.json"
    assert json.loads(path.read_text()) == DecisionTable.model_json_schema()
