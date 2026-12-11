"""Validate complete independent explanation audits without changing approvals."""

from typing import Annotated, Literal
from pydantic import Field, TypeAdapter

from ..models import Model
from .explanation_review import review_questions

SHA = Annotated[str, Field(pattern="^[0-9a-f]{64}$")]


class Finding(Model):
    question: str
    audit_input_hash: SHA
    explanation_hash: SHA
    part_number: Literal["", "(a)", "(b)"]
    verdict: Literal["pass", "revise", "hold"]
    findings: list[str]
    evidence_gaps: list[str]


def intake(raw, questions):
    rows = TypeAdapter(list[Finding]).validate_json(raw)
    expected = [(q["number"], p["number"], q["hash"], p["review_hash"])
                for q in questions for p in q["parts"]]
    actual = [(r.question, r.part_number, r.audit_input_hash, r.explanation_hash) for r in rows]
    if actual != expected:
        raise ValueError("incomplete, reordered or mismatched explanation audit")
    return rows
