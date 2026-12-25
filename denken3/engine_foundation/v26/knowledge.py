"""Closed-world intake. Only the owner-supplied reviewed registry defines facts."""
from datetime import date
from hashlib import sha256
import json
import unicodedata
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1200)]
Key = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{1,80}$")]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True, hide_input_in_errors=True)


def digest(obj):
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return sha256(raw.encode()).hexdigest()


def normalize(s):
    return "".join(unicodedata.normalize("NFKC", s).casefold().split()).rstrip("。.")


class Source(Strict):
    kind: Literal["statute", "interpretation", "principle"]
    publication: Text
    locator: Text
    version: Text
    as_of: Text
    excerpt: Text
    scope: Text
    reviewer: Text
    status: Literal["verified"]

    @model_validator(mode="after")
    def dated(self):
        if date.fromisoformat(self.as_of).isoformat() != self.as_of:
            raise ValueError("invalid applicability date")
        return self


class Fact(Strict):
    id: Key
    text: Text
    truth: bool
    support: Text  # exact span of the reviewed source
    reason: Text   # reviewed rationale under the given scope


class Card(Strict):
    id: Key
    subject: Literal["power", "law", "theory"]
    domain: Key
    topic: Key
    mode: Literal["correct", "incorrect", "fill"]
    stems: list[Text] = Field(min_length=1, max_length=12)
    source: Source
    facts: list[Fact] = Field(min_length=5, max_length=32)
    minutes: int = Field(ge=1, le=10)
    difficulty: Literal["basic", "standard", "stretch"]

    @model_validator(mode="after")
    def coherent(self):
        if self.subject == "law":
            required = {"statutes": "statute", "technical_standards": "interpretation"}
            if required.get(self.domain) != self.source.kind:
                raise ValueError("law source mismatch")
        elif self.subject == "theory":
            if self.source.kind != "principle" or self.domain not in {
                    "electrostatics", "magnetism", "dc", "ac", "three_phase", "electronics", "measurement"}:
                raise ValueError("theory principle required")
        elif (self.source.kind != "principle" or self.domain not in {
                "hydro", "thermal", "substation", "transmission", "distribution", "protection"}):
            raise ValueError("power principle required")
        if any(("（　）" in s) != (self.mode == "fill") for s in self.stems):
            raise ValueError("blank mismatch")
        seen = set()
        for f in self.facts:
            label = normalize(f.text)
            if not label or label in seen or f.support not in self.source.excerpt:
                raise ValueError("duplicate, contradictory or ungrounded statement")
            seen.add(label)
        matches = [f.truth == (self.mode != "incorrect") for f in self.facts]
        if (len({f.id for f in self.facts}) != len(self.facts)
                or len({normalize(f.reason) for f in self.facts}) != len(self.facts)
                or not any(matches) or matches.count(False) < 4):
            raise ValueError("inconsistent proposition bank")
        return self


class Option(Strict):
    fact: Key
    text: Text
    truth: bool
    reason: Text | None  # mandatory on all four distractors


class Draft(Strict):
    card: Key
    evidence: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
    stem: Text
    options: list[Option] = Field(min_length=5, max_length=5)
    answer_index: int = Field(ge=0, le=4)


def validate(draft, registry, *, as_of):
    """Rebind all claims and reasons, including after JSONL transport."""
    d = Draft.model_validate(draft)
    if d.card not in registry:
        raise ValueError("unknown evidence card")
    card = Card.model_validate(registry[d.card])
    if (card.id != d.card or digest(card.model_dump()) != d.evidence
            or card.source.as_of != as_of or d.stem not in card.stems):
        raise ValueError("unreviewed, stale or changed evidence")
    facts = {f.id: f for f in card.facts}
    if len({o.fact for o in d.options}) != 5:
        raise ValueError("repeated proposition")
    for i, option in enumerate(d.options):
        f = facts.get(option.fact)
        selected = i == d.answer_index
        if (not f or option.text != f.text or option.truth != f.truth
                or selected != (f.truth == (card.mode != "incorrect"))
                or option.reason != (None if selected else f.reason)):
            raise ValueError("incorrect truth, key, text or rationale")
    return dict(id=digest(d.model_dump()), family=card.id, topic=card.topic,
                subject=card.subject, section="A", source_type="knowledge",
                minutes=card.minutes, difficulty=card.difficulty, domain=card.domain,
                evidence=card.source.model_dump(), evidence_hash=d.evidence,
                parts=[dict(stem=d.stem, answer_index=d.answer_index,
                            choices=[o.model_dump() for o in d.options])])


class Selection(Strict):
    """The model composes five propositions from reviewed material only."""
    stem_index: int = Field(ge=0)
    ordered_ids: list[Key] = Field(min_length=5, max_length=5)
    answer_index: int = Field(ge=0, le=4)


def compose(card, selection):
    plan = Selection.model_validate(selection)
    facts = {f.id: f for f in card.facts}
    if plan.stem_index >= len(card.stems) or not set(plan.ordered_ids) <= facts.keys():
        raise ValueError("unknown statement or stem")
    options = []
    for i, key in enumerate(plan.ordered_ids):
        fact = facts[key]
        options.append(dict(fact=key, text=fact.text, truth=fact.truth,
                            reason=None if i == plan.answer_index else fact.reason))
    draft = dict(card=card.id, evidence=digest(card.model_dump()), stem=card.stems[plan.stem_index],
                 options=options, answer_index=plan.answer_index)
    validate(draft, {card.id: card}, as_of=card.source.as_of)
    return draft
