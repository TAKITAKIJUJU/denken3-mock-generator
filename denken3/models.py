"""Phase 0 data contracts and canonical revision hashes."""

from hashlib import sha256
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ID = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9-]{0,63}$")]
Text = Annotated[str, StringConstraints(min_length=1, max_length=5000)]
Number = Annotated[str, StringConstraints(pattern=r"^-?(0|[1-9][0-9]{0,7})(\.[0-9]{1,8})?$")]
Positive = Annotated[int, Field(gt=0, le=100)]
Subject = Literal["theory", "power", "machines", "law"]
Unit = Literal["uC", "A", "mA", "mJ", "W", "mW", "ohm", "Hz", "V", "uJ", "ms", "mm", "N", "turn"]
State = Literal["draft", "local_verified", "audit_pending", "approved", "rejected", "stale", "hold"]


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Component(Model):
    id: ID
    kind: Literal["source", "resistor", "inductor", "capacitor"]
    plus: ID
    minus: ID
    # Source RMS voltage, resistance in ohms, inductance in henries.
    value: Number


class Position(Model):
    x: Annotated[int, Field(ge=-12, le=12)]
    y: Annotated[int, Field(ge=-12, le=12)]


class Route(Model):
    bends: list[Position] = Field(default_factory=list, max_length=4)
    symbol_segment: Annotated[int, Field(ge=0, le=4)] = 0


class Circuit(Model):
    ground: ID  # Zero-potential reference for MNA.
    frequency_hz: Number
    source_phase_deg: Literal[0] = 0
    voltage_basis: Literal["rms", "dc"]
    components: list[Component] = Field(min_length=2, max_length=8)
    layout: dict[ID, Position]
    label_locations: dict[ID, Literal["top", "bottom", "left", "right"]]
    routes: dict[ID, Route] = Field(default_factory=dict)
    ground_symbol: ID | None = None

    @model_validator(mode="after")
    def topology(self):
        nodes = {node for e in self.components for node in (e.plus, e.minus)}
        ids = {e.id for e in self.components}
        if set(self.layout) != nodes or self.ground not in nodes:
            raise ValueError("node/layout mismatch")
        if len(ids) != len(self.components) or set(self.label_locations) != ids:
            raise ValueError("component IDs and label locations must match")
        if set(self.routes) - ids or (self.ground_symbol is not None and self.ground_symbol not in nodes):
            raise ValueError("invalid route or displayed ground reference")
        if len({(p.x, p.y) for p in self.layout.values()}) != len(nodes):
            raise ValueError("coincident nodes")
        pairs = {frozenset((e.plus, e.minus)) for e in self.components}
        if len(pairs) != len(ids) or any(len(pair) != 2 for pair in pairs):
            raise ValueError("diagram requires distinct endpoints and edges")
        if sum(e.kind == "source" for e in self.components) != 1:
            raise ValueError("exactly one source required")
        return self


class Choice(Model):
    id: ID
    text: Text | None = None
    value: Number | None = None
    unit: Unit | None = None
    model_id: ID | None = None
    rationale: Text
    math_latex: Text | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def check_format(self):
        self.choice_format()
        return self

    def choice_format(self):
        if (self.text is not None and self.text.strip() and self.value is None
                and self.unit is None and self.model_id is None):
            return "text"
        if self.text is None and self.value is not None and self.unit is not None:
            return "numeric"
        raise ValueError("choice requires either text or value and unit")


class Part(Model):
    id: ID
    prompt: Text
    choices: list[Choice] = Field(min_length=5, max_length=5)
    answer: ID
    points: Positive
    explanation: list[Text] = Field(min_length=1, max_length=12)
    expected: Number | None = None
    unit: Unit | None = None
    measurement: ID | None = None
    metric: Literal["current", "power"] | None = None
    places: Annotated[int, Field(ge=0, le=6)] = 1
    mode: Literal["exact", "nearest"] = "exact"
    interval: list[Number] | None = Field(default=None, min_length=2, max_length=2)
    margin: Number = "0"
    min_abs_gap: Number = "0"
    min_rel_gap: Number = "0"
    depends_on: ID | None = None
    significant: Annotated[int, Field(ge=2, le=4)] | None = Field(default=None, exclude_if=lambda v: v is None)
    choice_columns: list[Text] | None = Field(default=None, min_length=2, max_length=4,
                                             exclude_if=lambda v: v is None)

    @model_validator(mode="after")
    def choices_have_stable_ids(self):
        ids = {choice.id for choice in self.choices}
        if len(self.choices) != 5 or len(ids) != 5 or self.answer not in ids:
            raise ValueError("expected five unique choices and a valid answer")
        if self.choice_columns and any(
                c.text is None or len(c.text.split("｜")) != len(self.choice_columns) or
                not all(cell.strip() for cell in c.text.split("｜")) for c in self.choices):
            raise ValueError("combination option columns disagree")
        return self


class Item(Model):
    id: ID
    revision: Positive = 1
    schema_version: Literal[1] = 1
    subject: Subject = "theory"
    kind: Literal["numeric", "knowledge", "law"]
    section: Literal["A", "B"]
    topic: ID
    family: ID
    objective: Text
    stem: Text
    source_refs: list[Text] = Field(default_factory=list)
    law_refs: list[ID] = Field(default_factory=list)
    circuit: Circuit | None = None
    recipe: ID | None = None
    recipe_version: str | None = None
    seed: int | None = None
    parameters: dict[str, Number] = Field(default_factory=dict)
    parts: list[Part] = Field(min_length=1, max_length=2)

    @model_validator(mode="after")
    def section_matches_parts(self):
        if (len(self.parts) != (1 if self.section == "A" else 2)
                or len({p.id for p in self.parts}) != len(self.parts)):
            raise ValueError("invalid number of parts for section")
        previous = set()
        for part in self.parts:
            if part.depends_on is not None and part.depends_on not in previous:
                raise ValueError("dependency must be an earlier part")
            previous.add(part.id)
        return self


class FixedRules(Model):
    id: ID
    title: Text
    mandatory: list[ID]
    select_one: list[ID] = Field(min_length=2)
    total_points: Positive


def canonical(value):
    """UTF-8, sorted object keys, fixed separators, no floating-point NaN/Infinity."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False).encode("utf-8")


def digest(value):
    return sha256(canonical(value)).hexdigest()


def hashes(item, svg, rules):
    record = item.model_dump(mode="json", exclude={"revision", "parts", "circuit"})
    if item.recipe_version == "theory-1" and item.revision >= 2:
        record["revision"] = item.revision
    core = [
        part.model_dump(mode="json", exclude={"explanation"}) for part in item.parts
    ]
    for part in core:
        for choice in part["choices"]:
            choice.pop("rationale")
    topology = item.circuit.model_dump(exclude={"layout", "label_locations", "routes", "ground_symbol"}) if item.circuit else None
    return {
        "problem_core": digest([record, core, topology]),
        "figure": digest([item.circuit.model_dump() if item.circuit else None, svg]),
        "explanation": digest([[p.explanation, [c.rationale for c in p.choices]] for p in item.parts]),
        "scoring_rule": digest([rules, [[p.id, p.answer, p.points] for p in item.parts]]),
    }


class Verification(Model):
    checker: ID
    version: str
    inputs: dict[str, str]
    status: Literal["not_run", "not_applicable", "fail", "hold", "pass"]
    evidence: Text

    def is_current(self, current, version):
        return self.version == version and all(current.get(key) == value for key, value in self.inputs.items())


def duplicate_signature(item):
    """Use rendered content and exact topology, independent of seed and display order."""
    from .choices import choice_label

    topology = item.circuit.model_dump(exclude={"layout", "label_locations", "routes", "ground_symbol"}) if item.circuit else None
    parts = [[part.prompt.split(), part.metric, part.measurement,
              sorted(" ".join(choice_label(choice, part.places, numeric=item.kind == "numeric", significant=part.significant).split())
                     for choice in part.choices)] for part in item.parts]
    return digest([item.stem.split(), parts, topology])
