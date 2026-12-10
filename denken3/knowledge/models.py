"""Contracts for evidence, legal coverage, knowledge and registered recipes."""

from datetime import date
from hashlib import sha256
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, StringConstraints, model_validator

from ..audit import BlindResponse
from ..catalog.schema import Sha
from ..models import ID, Model, Text
from ..recipes import CATALOG
from .logic import Expression, Signature, validate_expressions

Revision = Annotated[int, Field(strict=True, ge=1, le=2_147_483_647)]
Nonblank = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000)]


class Contract(Model):
    model_config = {"frozen": True, "revalidate_instances": "always"}


class Ref(Contract):
    id: ID
    revision: Revision

    def key(self):
        return self.id, self.revision


class Period(Contract):
    start: date
    end: date | None = None

    @model_validator(mode="after")
    def ordered(self):
        if self.end is not None and self.start >= self.end:
            raise ValueError("empty or reversed effective period")
        return self

    def includes(self, day):
        return self.start <= day and (self.end is None or day < self.end)


class CatalogRef(Contract):
    document: Sha
    revision: Revision
    input_sha256: Sha
    item: Sha | None = None
    item_revision: Revision | None = None
    item_content_sha256: Sha | None = None

    @model_validator(mode="after")
    def complete(self):
        present = tuple(value is not None for value in
                        (self.item, self.item_revision, self.item_content_sha256))
        if any(present) and not all(present):
            raise ValueError("incomplete catalog item reference")
        return self


class Evidence(Contract):
    kind: Literal["evidence"] = "evidence"
    origin: Literal["synthetic", "catalog", "egov-v2", "ministry-pdf", "ministry-html"]
    title: Text
    sha256: Sha
    catalog: CatalogRef | None = None
    url: Text | None = None
    retrieved_on: date | None = None

    @model_validator(mode="after")
    def source(self):
        if (self.origin == "catalog") != (self.catalog is not None):
            raise ValueError("catalog evidence requires a catalog reference")
        if self.origin == "catalog" and self.sha256 != self.catalog.input_sha256:
            raise ValueError("catalog evidence hash must be the document input hash")
        if self.origin in {"synthetic", "catalog"}:
            if self.url is not None or self.retrieved_on is not None:
                raise ValueError("local evidence must use local provenance")
            return self
        if self.url is None or self.retrieved_on is None:
            raise ValueError("official evidence requires a URL and retrieval date")
        url = urlsplit(self.url)
        host = url.hostname or ""
        if (url.scheme != "https" or url.username or url.password or url.fragment
                or url.port not in (None, 443) or not host.endswith(".go.jp")):
            raise ValueError("official evidence requires a government HTTPS URL")
        if self.origin == "egov-v2" and (host != "laws.e-gov.go.jp"
                                        or not url.path.startswith("/api/2/law_data/")):
            raise ValueError("expected the e-Gov v2 law data endpoint")
        return self

    def check_bytes(self, content):
        if not content or len(content) > 10_000_000:
            raise ValueError("source size out of range")
        if sha256(content).hexdigest() != self.sha256:
            raise ValueError("evidence digest mismatch")
        if self.origin == "ministry-pdf" and not content.startswith(b"%PDF-"):
            raise ValueError("expected PDF bytes")
        if self.origin == "ministry-html" and not content.lstrip().lower().startswith((b"<!doctype html", b"<html")):
            raise ValueError("expected HTML bytes")


class Citation(Contract):
    evidence: Ref
    locator: Text


class Transition(Contract):
    period: Period
    condition: Expression
    description: Text
    citation: Citation


class LegalVersion(Contract):
    kind: Literal["legal"] = "legal"
    authority: Literal["egov-v2", "ministry-pdf", "ministry-html"]
    instrument_id: Text
    official_revision_id: Text
    article: Text
    paragraph: Text | None = None
    item_label: Text | None = None
    promulgated_on: date
    instrument_promulgated_on: date | None = None
    enforced_on: date | None = None
    effective: Period | None = None
    issued_on: date | None = None
    citation: Citation
    signature: Signature = Field(default_factory=Signature)
    applicability: Expression
    exceptions: list[Expression] = Field(default_factory=list, max_length=16)
    exception_status: Literal["unverified", "verified_none", "verified_with_exceptions"] = "unverified"
    transitions: list[Transition] = Field(default_factory=list, max_length=16)

    @model_validator(mode="after")
    def dates_and_scope(self):
        if self.instrument_promulgated_on is not None and self.instrument_promulgated_on > self.promulgated_on:
            raise ValueError("revision promulgation precedes the original instrument")
        if self.enforced_on is not None and self.enforced_on < self.promulgated_on:
            raise ValueError("enforcement precedes promulgation")
        if self.effective is not None and (self.enforced_on is None or self.effective.start < self.enforced_on):
            raise ValueError("effective period precedes known enforcement")
        check_exceptions(self.exception_status, self.exceptions)
        validate_expressions(self.signature, [self.applicability, *self.exceptions,
                                               *(entry.condition for entry in self.transitions)])
        return self


class LegalContext(Contract):
    exam_date: date
    legal_basis_date: date


def check_exceptions(status, exceptions):
    if (status == "verified_none" and exceptions) or (status == "verified_with_exceptions" and not exceptions):
        raise ValueError("exception status does not match the exception list")


class NumericRule(Contract):
    type: Literal["numeric_rule"]
    description: Text
    proposition: Expression


class ComparisonRule(Contract):
    type: Literal["attribute_comparison"]
    left_attribute: ID
    right_attribute: ID
    description: Text
    proposition: Expression


class CausalRule(Contract):
    type: Literal["causal"]
    cause: Expression
    description: Text
    proposition: Expression


class NormRule(Contract):
    type: Literal["conditional_norm"]
    modality: Literal["obligation", "prohibition", "permission"]
    legal: Ref
    description: Text
    proposition: Expression


Rule = Annotated[NumericRule | ComparisonRule | CausalRule | NormRule, Field(discriminator="type")]


class Atom(Contract):
    kind: Literal["atom"] = "atom"
    origin: Literal["synthetic", "ai_analysis", "authored"]
    author: Nonblank
    effective: Period
    citations: list[Citation] = Field(min_length=1, max_length=16)
    prerequisites: list[Ref] = Field(default_factory=list, max_length=16)
    signature: Signature
    conditions: list[Expression] = Field(default_factory=list, max_length=16)
    exceptions: list[Expression] = Field(default_factory=list, max_length=16)
    exception_status: Literal["unverified", "verified_none", "verified_with_exceptions"] = "unverified"
    rule: Rule

    @model_validator(mode="after")
    def scoped(self):
        check_exceptions(self.exception_status, self.exceptions)
        expressions = [*self.conditions, *self.exceptions, self.rule.proposition]
        if isinstance(self.rule, CausalRule):
            expressions.append(self.rule.cause)
        validate_expressions(self.signature, expressions)
        return self


class Artifact(Contract):
    kind: Literal["template", "verifier"]
    implementation: Literal["exam-html", "quality-gates", "logic-verifier"]
    sha256: Sha


class Recipe(Contract):
    kind: Literal["recipe"] = "recipe"
    implementation: ID
    implementation_sha256: Sha
    author: Nonblank
    scope: Text
    signature: Signature
    input_constraints: list[Expression] = Field(min_length=1, max_length=16)
    forbidden: list[Expression] = Field(default_factory=list, max_length=16)
    knowledge: list[Ref] = Field(min_length=1, max_length=16)
    template: Ref
    verifiers: list[Ref] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def scoped(self):
        from ..theory.generate import IMPLEMENTATIONS

        if self.implementation not in CATALOG and self.implementation not in IMPLEMENTATIONS:
            raise ValueError("unregistered recipe implementation")
        validate_expressions(self.signature, [*self.input_constraints, *self.forbidden])
        return self


class Certification(Contract):
    tier: Literal[0, 1, 2]
    auditor: Nonblank
    evidence: Nonblank
    effective: Period


class Review(Contract):
    reviewer: Nonblank
    evidence: Nonblank
    subject_sha256: Sha
    decision: Literal["pass", "reject"]


class ProblemReview(Review):
    independent_answer: BlindResponse
    method: Literal["human_specialist", "external_ai_with_specialist_review"]
    explanation_evidence: Nonblank
    scoring_evidence: Nonblank


class Candidate(Contract):
    kind: Literal["problem"] = "problem"
    recipe: Ref
    seed: Annotated[int, Field(ge=0, le=2**32 - 1)]
    author: Nonblank
    presentation_revision: Revision | None = Field(default=None, exclude_if=lambda value: value is None)
    knowledge_date: date
    legal_context: LegalContext | None = None
    input_sha256: Sha
    rules_sha256: Sha
    local_hashes: dict[Literal["problem_core", "figure", "explanation", "scoring_rule"], Sha]
    audit_input_sha256: Sha
    verdict: Literal["audit_pending", "hold", "rejected"]
