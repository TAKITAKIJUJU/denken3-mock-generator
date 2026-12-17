"""Bounded, data-only intake for a future Power/Law decision table."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, FiniteFloat, StrictBool, StrictInt, StrictStr, StringConstraints, model_validator

MAX_RULE_BYTES = 256 * 1024
ID = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,63}$")]
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Scalar = Annotated[StrictStr, StringConstraints(max_length=160)] | StrictBool | StrictInt | FiniteFloat


class DataModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Condition(DataModel):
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
