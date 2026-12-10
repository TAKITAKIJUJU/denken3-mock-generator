"""Versioned editorial contract. Imported assertions never confer approval."""

from datetime import date
from typing import Annotated, Literal

from pydantic import Field, JsonValue, StringConstraints, model_validator

from ..models import Model

Nonempty = Annotated[str, StringConstraints(min_length=1, max_length=1024, strip_whitespace=True)]
Sha = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Page = Annotated[int, Field(gt=0)]
Number = Annotated[int, Field(ge=1, le=5)]
Subject = Literal["theory", "power", "law"]


class Source(Model):
    filename: Nonempty
    pdf_sha256: Sha | None = None
    reported_pages: Page
    input_version: Literal["2", "3", "catalog-1"]
    # This is a declaration from extraction unless an actual PDF was hashed locally.
    pdf_hash_verified: bool = False


class Occurrence(Model):
    year: Annotated[int, Field(ge=1900, le=2200)] | None = None
    session: Literal["annual", "first", "second", "unknown"] = "unknown"
    original_number: Page | None = None
    category: Literal["A", "B"] | None = None
    part: Nonempty | None = None
    code: Nonempty
    reported: dict[str, JsonValue] = Field(default_factory=dict)


class ChoiceKnowledgeEvidence(Model):
    key_principle_or_error: str | None = None
    conditions: JsonValue = None
    exceptions: JsonValue = None
    correction_candidate: JsonValue = None
    references: JsonValue = None
    reported_statement_truth: bool | None = Field(
        default=None, exclude_if=lambda value: value is None,
        description="Unverified truth claim recorded in the source extraction",
    )


class KnowledgeQuestion(Model):
    format: Literal["statement_selection", "fill_blank", "combination", "diagram_selection", "undetermined"]
    statement_polarity: Literal["true", "false"] | None = None
    wording_source: Literal["prompt", "stem"] | None = None

    @model_validator(mode="after")
    def statement_contract(self):
        if self.statement_polarity is not None and self.format != "statement_selection":
            raise ValueError("statement polarity applies to simple statement selection")
        return self


class Choice(Model):
    number: Number
    text: Nonempty
    quantity: str | None = None
    unit: str | None = None
    rationale: str | None = None
    truth: bool | None = Field(default=None, description="Technical truth of the statement itself")
    answer_match: bool | None = Field(
        default=None, exclude_if=lambda value: value is None,
        description="Claim of whether this option answers the question as asked",
    )
    knowledge_evidence: ChoiceKnowledgeEvidence | None = Field(default=None, exclude_if=lambda value: value is None)
    reported_numeric_value: JsonValue = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def quantity_contract(self):
        if (self.quantity is None) != (self.unit is None):
            raise ValueError("quantity and unit must be supplied together")
        return self


class Target(Model):
    id: Nonempty
    prompt: Annotated[str, StringConstraints(min_length=1, max_length=10000, strip_whitespace=True)]
    kind: Literal["numeric", "knowledge", "mixed", "unknown"] = "unknown"
    choices: Annotated[list[Choice], Field(min_length=1, max_length=5)]
    printed_answer: list[Number] = Field(default_factory=list)
    explanation_answer: list[Number] = Field(default_factory=list)
    suggested_answer: list[Number] = Field(default_factory=list)
    formulas: list[str] = Field(default_factory=list)
    solution: JsonValue = None
    pages: list[Page] = Field(default_factory=list)
    knowledge: KnowledgeQuestion | None = Field(default=None, exclude_if=lambda value: value is None)
    numeric_format: Literal["scalar", "multiple_values", "combination", "expression", "unresolved"] | None = Field(
        default=None, exclude_if=lambda value: value is None,
    )

    @model_validator(mode="after")
    def unique_choices(self):
        numbers = {c.number for c in self.choices}
        if len(numbers) != len(self.choices):
            raise ValueError("duplicate choice numbers")
        for answers in (self.printed_answer, self.explanation_answer, self.suggested_answer):
            if not set(answers) <= numbers or len(set(answers)) != len(answers):
                raise ValueError("answer references must be unique existing choice numbers")
        return self


class Condition(Model):
    symbol: Nonempty
    meaning: str | None = None
    value: JsonValue = None
    exact_expression: str | None = None
    unit: str | None = None


class NodeReference(Model):
    path: Nonempty
    reported_node: Nonempty


class Circuit(Model):
    role: Literal["original", "equivalent", "additional"]
    name: Nonempty
    nodes: list[Nonempty]
    references: list[NodeReference]
    evidence: dict[str, JsonValue]

    @model_validator(mode="after")
    def unique_nodes(self):
        if len(set(self.nodes)) != len(self.nodes):
            raise ValueError("duplicate circuit node IDs")
        return self


class LawBasis(Model):
    temporal_role: Literal["as_examined", "current"]
    title: Nonempty
    article: Nonempty
    effective_on: date | None = None
    applicable_on: date | None = None
    source_url: str | None = None
    requirements: list[str] = Field(default_factory=list)
    exceptions: list[str] = Field(default_factory=list)
    amendment_ref: str | None = None


class TheoryFields(Model):
    kind: Literal["theory"] = "theory"


class PowerFields(Model):
    kind: Literal["power"] = "power"
    equipment: list[str] = Field(default_factory=list)
    operating_conditions: list[str] = Field(default_factory=list)


class ReportedLawVersion(Model):
    citations: list[Nonempty]
    reference_date_text: str | None
    verification_status: Nonempty
    standards: JsonValue = None
    answer_and_basis: JsonValue = None
    official_sources: list[JsonValue] = Field(default_factory=list)
    exam_year: JsonValue = None


class ReportedLawVersions(Model):
    as_examined: ReportedLawVersion
    current: ReportedLawVersion
    amendment_history: dict[str, JsonValue]


class LawFields(Model):
    kind: Literal["law"] = "law"
    bases: list[LawBasis] = Field(default_factory=list)
    # Dates in external reports stay in the report until tied to the official exam rules.
    official_exam_cutoff: date | None = Field(default=None, exclude_if=lambda value: value is None)
    reported_versions: ReportedLawVersions | None = Field(default=None, exclude_if=lambda value: value is None)
    non_applicability_reason: Nonempty | None = Field(default=None, exclude_if=lambda value: value is None)
    domain_metadata: dict[str, JsonValue] = Field(default_factory=dict, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def applicability_contract(self):
        if self.non_applicability_reason and self.bases:
            raise ValueError("law basis and non-applicability are mutually exclusive")
        return self


SubjectFields = Annotated[TheoryFields | PowerFields | LawFields, Field(discriminator="kind")]


class Relationship(Model):
    other_item: Nonempty
    proposed_kind: Literal["identical", "numeric_variant", "partial_revision", "similar", "unknown"]
    rationale: Nonempty


class AuthoringAnalysis(Model):
    core_knowledge_tested: JsonValue = None
    required_thought_process: JsonValue = None
    validity_conditions_and_constraints: JsonValue = None
    modifiable_parameters: JsonValue = None
    physical_constraints_on_modification: JsonValue = None
    typical_error_causes: JsonValue = None
    non_numerical_transformations: JsonValue = None
    reverse_problem_conversion: JsonValue = None
    topology_change_precautions: JsonValue = None
    structural_similarity_to_other_problems: JsonValue = None


class Analysis(Model):
    themes: list[str] = Field(default_factory=list)
    prerequisite_knowledge: list[str] = Field(default_factory=list)
    structural_features: list[str] = Field(default_factory=list)
    original_question_generation: AuthoringAnalysis | None = None
    extensions: dict[str, JsonValue] = Field(default_factory=dict)


class Finding(Model):
    code: Nonempty
    path: Nonempty
    detail: str = ""
    blocking: bool = True


class Problem(Model):
    local_id: Nonempty
    category: Literal["A", "B"]
    problem_pages: list[Page] = Field(min_length=1)
    answer_pages: list[Page] = Field(default_factory=list)
    source_verbatim: dict[str, JsonValue]
    stem: str
    occurrences: list[Occurrence]
    targets: list[Target] = Field(min_length=1)
    conditions: list[Condition] = Field(default_factory=list)
    circuits: list[Circuit] = Field(default_factory=list)
    independent_calculation: list[dict[str, JsonValue]] = Field(default_factory=list)
    ai_analysis: Analysis = Field(default_factory=Analysis)
    unconfirmed_items: list[JsonValue] = Field(default_factory=list)
    proposed_relationships: list[Relationship] = Field(default_factory=list)
    subject_fields: SubjectFields
    findings: list[Finding] = Field(default_factory=list)
    input_trace: dict[str, JsonValue] = Field(default_factory=dict)

    @model_validator(mode="after")
    def unique_targets(self):
        if len({t.id for t in self.targets}) != len(self.targets):
            raise ValueError("duplicate answer target IDs")
        if self.category == "A" and len(self.targets) != 1:
            raise ValueError("A requires one answer target")
        return self


class CatalogDocument(Model):
    schema_version: Literal["catalog-1"]
    subject: Subject
    topic: Nonempty
    source: Source
    problems: list[Problem] = Field(min_length=1)

    @model_validator(mode="after")
    def check_document(self):
        ids = {p.local_id for p in self.problems}
        if len(self.problems) != len(ids):
            raise ValueError("duplicate local problem IDs")
        for problem in self.problems:
            if problem.subject_fields.kind != self.subject:
                raise ValueError("subject extension differs from document subject")
            pages = problem.problem_pages + problem.answer_pages
            pages += [page for target in problem.targets for page in target.pages]
            if max(pages) > self.source.reported_pages:
                raise ValueError(f"{problem.local_id}: page outside declared PDF")
        return self
