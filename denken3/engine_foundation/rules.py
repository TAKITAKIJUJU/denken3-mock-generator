"""Bounded, data-only intake for a future Power/Law decision table."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import json
from math import isfinite
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StrictBool, StrictInt, StrictStr, StringConstraints, model_validator

MAX_RULE_BYTES = 256 * 1024
ID = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Scalar = Annotated[StrictStr, StringConstraints(max_length=160)] | StrictBool | StrictInt | FiniteFloat


class DataModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


def _kind(value):
    if type(value) is bool:
        return bool
    if type(value) is int or (type(value) is float and isfinite(value)):
        return "number"
    if type(value) is str and len(value) <= 160:
        return str
    return None


def _compare(actual, op, expected):
    """Return None for missing/wrong-kind evidence, never count bool as int."""
    if _kind(actual) != _kind(expected) or _kind(actual) is None:
        return None
    if op == "eq":
        return actual == expected
    if op == "ne":
        return actual != expected
    if op == "lt":
        return actual < expected
    if op == "lte":
        return actual <= expected
    if op == "gt":
        return actual > expected
    if op == "gte":
        return actual >= expected
    return None


class Condition(DataModel):
    model_config = ConfigDict(json_schema_extra={"allOf": [{
        "if": {"properties": {"op": {"enum": ["lt", "lte", "gt", "gte"]}}},
        "then": {"properties": {"value": {"type": "number"}}},
    }]})

    field: ID
    op: Literal["eq", "ne", "lt", "lte", "gt", "gte"]
    value: Scalar

    @model_validator(mode="after")
    def ordered_value_is_numeric(self):
        if self.op not in ("eq", "ne") and type(self.value) not in (int, float):
            raise ValueError("ordered comparison requires a numeric literal")
        return self


class Rule(DataModel):
    id: ID
    conditions: Annotated[list[Condition], Field(min_length=1, max_length=20)]
    decision: Literal["candidate", "hold"]
    source_ref: Note

    @model_validator(mode="after")
    def satisfiable_conditions(self):
        groups: dict[str, list[Condition]] = {}
        for condition in self.conditions:
            groups.setdefault(condition.field, []).append(condition)
        for conditions in groups.values():
            kinds = {_kind(c.value) for c in conditions}
            if len(kinds) != 1:
                raise ValueError("mixed literal kinds for a decision field")
            equals = [c.value for c in conditions if c.op == "eq"]
            if equals and not all(_compare(equals[0], c.op, c.value) is True for c in conditions):
                raise ValueError("contradictory decision conditions")
            if kinds == {bool} and not any(all(_compare(v, c.op, c.value) for c in conditions) for v in (False, True)):
                raise ValueError("contradictory decision conditions")
            lower = max(((c.value, c.op == "gt") for c in conditions if c.op in ("gt", "gte")), default=None)
            upper = min(((c.value, c.op == "lte") for c in conditions if c.op in ("lt", "lte")), default=None)
            if lower and upper:
                singleton = lower[0] == upper[0]
                if lower[0] > upper[0] or (singleton and (
                    lower[1] or not upper[1] or not all(_compare(lower[0], c.op, c.value) for c in conditions)
                )):
                    raise ValueError("empty numeric decision interval")
        return self


class DecisionTable(DataModel):
    schema_version: Literal["denken3-decision-table/1"]
    subject: Literal["power", "law"]
    rules: Annotated[list[Rule], Field(min_length=1, max_length=500)]

    @model_validator(mode="after")
    def unique_rule_ids(self):
        if len({rule.id for rule in self.rules}) != len(self.rules):
            raise ValueError("duplicate rule id")
        return self


def _unique_keys(pairs):
    result = {}
    for k, v in pairs:
        if k in result:
            raise ValueError("duplicate JSON key")
        result[k] = v
    return result


def _nonfinite(_value):
    raise ValueError("non-finite JSON number")


def load_decision_table(path: Path) -> DecisionTable:
    """Validate a local file. Never execute expressions, fetch refs or approve content."""
    with path.open("rb") as stream:
        raw = stream.read(MAX_RULE_BYTES + 1)
    if len(raw) > MAX_RULE_BYTES:
        raise ValueError("decision table too large")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_nonfinite)
    except (UnicodeDecodeError, RecursionError) as exc:
        raise ValueError("invalid decision table encoding or nesting") from exc
    return DecisionTable.model_validate(data)


@dataclass(frozen=True)
class DecisionResult:
    """A gate outcome only; a candidate is not an approval."""
    decision: Literal["candidate", "hold"]
    reason: Literal["matched_candidate", "explicit_hold", "missing_or_invalid_evidence", "ambiguous_candidate", "no_candidate"]
    rule_ids: tuple[str, ...] = ()


def evaluate_decision_table(table: DecisionTable, facts: Mapping[str, Scalar]) -> DecisionResult:
    """Fail closed. Authoritative facts are supplied separately by a trusted caller.

    False conditions make the whole conjunction false despite unrelated missing
    fields. Otherwise missing or wrong-kind facts remain unknown, not false (in
    particular, a missing field does not satisfy `ne`). Order never grants a pass.
    """
    # Pydantic instances contain mutable containers; validate a detached snapshot.
    table = DecisionTable.model_validate(table.model_dump(warnings=False))
    matched_hold: list[str] = []
    matched_candidate: list[str] = []
    unknown: list[str] = []
    for rule in table.rules:
        results = [_compare(facts.get(c.field), c.op, c.value) for c in rule.conditions]
        if False in results:
            continue
        if None in results:
            unknown.append(rule.id)
        elif rule.decision == "hold":
            matched_hold.append(rule.id)
        else:
            matched_candidate.append(rule.id)
    if matched_hold:
        return DecisionResult("hold", "explicit_hold", tuple(sorted(matched_hold)))
    if len(matched_candidate) > 1:
        return DecisionResult("hold", "ambiguous_candidate", tuple(sorted(matched_candidate)))
    if unknown:
        return DecisionResult("hold", "missing_or_invalid_evidence", tuple(sorted(unknown)))
    if matched_candidate:
        return DecisionResult("candidate", "matched_candidate", tuple(matched_candidate))
    return DecisionResult("hold", "no_candidate")
