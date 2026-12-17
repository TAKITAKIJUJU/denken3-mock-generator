"""Private, evidence-gated knowledge question candidates, never approvals.

Authoring data supplies prose and alternatives; an independently managed evidence
manifest binds the exact question, the decision table, the source version and the
one correct choice. This is a receipt verifier, not an automated legal solver.
Neither external URLs nor decision-table data are evaluated as code.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import Field, StringConstraints, field_validator, model_validator
from rapidfuzz import fuzz

from . import rules as _rules
from .rules import DataModel, DecisionTable, ID, Scalar

MAX_KNOWLEDGE_BYTES = 256 * 1024
MAX_CORPUS_ENTRIES = 20_000
MAX_CORPUS_CHARS = 6_000_000
MAX_SOURCE_BYTES = 32 * 1024 * 1024
SIMILARITY_HOLD = 85.0
QuestionLine = Annotated[str, StringConstraints(min_length=1, max_length=600)]
SourceRef = Annotated[str, StringConstraints(min_length=10, max_length=600)]
IsoDate = Annotated[str, StringConstraints(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$"),
                    Field(json_schema_extra={"format": "date"})]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
Subject = Literal["power", "law"]
_RESERVED = frozenset({"rapidfuzz_max_score", "unique_choice_count", "law_as_of"})
_LAW_HOSTS = frozenset({"laws.e-gov.go.jp", "www.meti.go.jp", "meti.go.jp",
                       "www.shiken.or.jp", "shiken.or.jp"})


def _date(value: str) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("expected YYYY-MM-DD date")
    return date.fromisoformat(value)


def _plain(value: str) -> str:
    if not value.strip() or any(unicodedata.category(c)[0] == "C" for c in value):
        raise ValueError("empty or control characters in plain text")
    return value.strip()


def _normal(value: str) -> str:
    # Ignore punctuation/spacing for duplicate detection, but retain arithmetic
    # signs and other symbols that can change the technical meaning.
    return "".join(c for c in unicodedata.normalize("NFKC", value).casefold().replace("−", "-")
                   if not c.isspace() and (unicodedata.category(c)[0] not in {"P", "C"}
                                           or c in "-.%,/"))


def _https_source(value: str) -> str | None:
    u = urlsplit(value)
    # Port, embedded credentials and fragment are intentionally not accepted.
    if (u.scheme != "https" or not u.hostname or u.netloc != u.hostname or
            not u.path or u.path == "/" or u.fragment
            or not re.fullmatch(r"[a-z0-9.-]+", u.hostname)
            or ".." in u.hostname or u.hostname.startswith(".") or u.hostname.endswith(".")):
        return None
    return u.hostname


class SourcePin(DataModel):
    source_ref: SourceRef
    locator: QuestionLine
    document_sha256: Digest
    as_of: IsoDate
    valid_from: IsoDate
    valid_until: IsoDate | None = None  # exclusive

    @field_validator("source_ref", "locator")
    @classmethod
    def plain(cls, v: str) -> str:
        return _plain(v)

    @model_validator(mode="after")
    def validate_source(self):
        if (not re.fullmatch(r"urn:denken3:proof:[a-z0-9_-]{1,100}", self.source_ref)
                and (any(c.isspace() for c in self.source_ref) or not _https_source(self.source_ref))):
            raise ValueError("expected document HTTPS source or local proof URN")
        if self.document_sha256 == "0" * 64:
            raise ValueError("placeholder document pin")
        start, anchor = _date(self.valid_from), _date(self.as_of)
        until = _date(self.valid_until) if self.valid_until is not None else None
        if not (start <= anchor and (until is None or anchor < until)):
            raise ValueError("source basis date outside validity range")
        return self


class Option(DataModel):
    id: ID
    text: QuestionLine
    trap_id: ID | None = None
    reason: QuestionLine | None = None

    @field_validator("text", "reason")
    @classmethod
    def plain(cls, v: str | None) -> str | None:
        return None if v is None else _plain(v)

    @model_validator(mode="after")
    def paired_trap(self):
        if (self.trap_id is None) != (self.reason is None):
            raise ValueError("trap_id and reason must be supplied together")
        return self


class KnowledgeRule(DataModel):
    id: ID
    title: QuestionLine
    stem: QuestionLine
    category: ID
    source: SourcePin
    options: Annotated[list[Option], Field(min_length=5, max_length=5)]

    @field_validator("title", "stem")
    @classmethod
    def plain(cls, v: str) -> str:
        v = _plain(v)
        if not _normal(v):
            raise ValueError("nonsemantic title or stem")
        return v

    @model_validator(mode="after")
    def unique_options(self):
        labels = {_normal(o.text) for o in self.options}
        traps = [o.trap_id for o in self.options if o.trap_id is not None]
        if len({o.id for o in self.options}) != 5 or len(labels) != 5 or "" in labels:
            raise ValueError("five unique options required")
        if len(traps) != 4 or len(set(traps)) != 4:
            raise ValueError("four distinct and reasoned misconceptions required")
        return self


class KnowledgePack(DataModel):
    schema_version: Literal["denken3-knowledge-rules/2"]
    subject: Subject
    rules: Annotated[list[KnowledgeRule], Field(min_length=1, max_length=100)]

    @model_validator(mode="after")
    def unique_scope(self):
        ids = {r.id for r in self.rules}
        stems = {_normal(r.stem) for r in self.rules}
        if len(ids) != len(self.rules) or len(stems) != len(self.rules):
            raise ValueError("duplicate rule id or normalized stem")
        if self.subject == "law":
            for rule in self.rules:
                host = _https_source(rule.source.source_ref)
                if (host not in _LAW_HOSTS
                        and not (host and re.fullmatch(r"www\.safety-[a-z]+\.meti\.go\.jp", host))):
                    raise ValueError("law rule requires an official source domain")
        return self


class Evidence(DataModel):
    """Caller must obtain this receipt separately from the untrusted pack."""
    rule_id: ID
    rule_sha256: Digest
    gate_sha256: Digest
    source: SourcePin
    correct_option_id: ID
    rejected_option_ids: Annotated[list[ID], Field(min_length=4, max_length=4,
                                                  json_schema_extra={"uniqueItems": True})]
    rationale: QuestionLine
    facts: Annotated[dict[ID, Scalar], Field(max_length=48)]

    @field_validator("rationale")
    @classmethod
    def plain(cls, v: str) -> str:
        return _plain(v)

    @model_validator(mode="after")
    def evidence_does_not_override_probes(self):
        if len(set(self.rejected_option_ids)) != 4 or self.correct_option_id in self.rejected_option_ids:
            raise ValueError("receipt must reject four distinct non-answer choices")
        if _RESERVED & self.facts.keys():
            raise ValueError("receipt cannot provide generator-computed probe values")
        return self


def _sha(model: DataModel) -> str:
    canonical = json.dumps(model.model_dump(mode="json"), ensure_ascii=False,
                           sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def rule_digest(rule: KnowledgeRule) -> str:
    return _sha(rule)


def decision_digest(table: DecisionTable) -> str:
    return _sha(table)


def _load_bounded(path: Path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_KNOWLEDGE_BYTES + 1)
    if len(raw) > MAX_KNOWLEDGE_BYTES:
        raise ValueError("knowledge pack too large")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_rules._unique_keys,
                         parse_constant=_rules._nonfinite)
    except (UnicodeDecodeError, RecursionError) as exc:
        raise ValueError("invalid knowledge pack encoding or nesting") from exc
    return doc


def load_knowledge_pack(path: Path) -> KnowledgePack:
    """Read a bounded candidate file. No source fetch or capability escalation."""
    return KnowledgePack.model_validate(_load_bounded(path))


def load_knowledge_evidence(path: Path) -> Evidence:
    """Use only with a receipt supplied via an independent trusted path."""
    return Evidence.model_validate(_load_bounded(path))


@dataclass(frozen=True)
class ReviewOption:
    id: str
    text: str
    trap_id: str | None
    reason: str | None


@dataclass(frozen=True)
class CandidateResult:
    status: Literal["candidate", "hold"]
    reason: str
    score: float | None = None
    gate_rule_ids: tuple[str, ...] = ()
    stem: str | None = None
    options: tuple[ReviewOption, ...] = ()
    correct_option_id: str | None = None
    rationale: str | None = None
    source_ref: str | None = None
    source_locator: str | None = None
    as_of: str | None = None


def generate_knowledge_candidate(
    pack: KnowledgePack,
    rule_id: str,
    evidence: Evidence | None,
    table: DecisionTable,
    corpus: tuple[str, ...],
    *,
    as_of: str,
    source_bytes: bytes | None = None,
    seed: int = 0,
) -> CandidateResult:
    """Return private review material only after all independent guards pass.

    `corpus` is the caller-selected, private comparison set. Passing a lexical
    comparison does not demonstrate originality, factual accuracy or completeness
    of that corpus. The answer and traps are not a student-facing projection.
    """
    if type(seed) is not int or not 0 <= seed < 2**64:
        return CandidateResult("hold", "invalid_seed")
    try:
        _date(as_of)
    except (ValueError, TypeError):
        return CandidateResult("hold", "invalid_as_of")
    if evidence is None:
        return CandidateResult("hold", "missing_review_evidence")
    # DataModel instances contain mutable lists/dicts. Re-validate snapshots so a
    # post-load edit cannot bypass input contracts, even when a matching pin is
    # supplied to the caller. Do not attempt to repair malformed evidence.
    try:
        pack = KnowledgePack.model_validate(pack.model_dump())
        evidence = Evidence.model_validate(evidence.model_dump())
        table = DecisionTable.model_validate(table.model_dump())
    except ValueError:
        return CandidateResult("hold", "invalid_input")
    rule = next((item for item in pack.rules if item.id == rule_id), None)
    if not rule or evidence.rule_id != rule_id or pack.subject != table.subject:
        return CandidateResult("hold", "scope_mismatch")
    if (rule.source != evidence.source or rule_digest(rule) != evidence.rule_sha256
            or decision_digest(table) != evidence.gate_sha256):
        return CandidateResult("hold", "review_pin_mismatch")
    if rule.source.as_of != as_of:
        return CandidateResult("hold", "basis_date_mismatch")
    if type(source_bytes) is not bytes or not 1 <= len(source_bytes) <= MAX_SOURCE_BYTES:
        return CandidateResult("hold", "missing_or_invalid_source_snapshot")
    if hashlib.sha256(source_bytes).hexdigest() != rule.source.document_sha256:
        return CandidateResult("hold", "source_bytes_mismatch")
    (target,) = [choice for choice in rule.options if choice.trap_id is None]
    if (target.id != evidence.correct_option_id or set(evidence.rejected_option_ids)
            != {o.id for o in rule.options if o.trap_id is not None}):
        return CandidateResult("hold", "answer_receipt_conflict")
    if type(corpus) is not tuple or not 1 <= len(corpus) <= MAX_CORPUS_ENTRIES:
        return CandidateResult("hold", "missing_or_invalid_corpus")
    if any(type(v) is not str or not 1 <= len(v) <= 3000 for v in corpus):
        return CandidateResult("hold", "missing_or_invalid_corpus")
    if sum(map(len, corpus)) > MAX_CORPUS_CHARS:
        return CandidateResult("hold", "missing_or_invalid_corpus")
    comparison = tuple(_normal(v) for v in corpus)
    if any(not v for v in comparison):
        return CandidateResult("hold", "missing_or_invalid_corpus")
    scores = (fuzz.ratio(_normal(rule.stem), v) for v in comparison)
    score = max(scores)
    if score >= SIMILARITY_HOLD:
        return CandidateResult("hold", "similarity_guard", score)
    # Constrain output language and prohibit caller overrides for these probes.
    facts = dict(evidence.facts, rapidfuzz_max_score=score, unique_choice_count=5)
    if pack.subject == "law":
        facts["law_as_of"] = as_of
    gate = _rules.evaluate_decision_table(table, facts)
    if gate.decision != "candidate":
        return CandidateResult("hold", f"gate_{gate.reason}", score, gate.rule_ids)
    options = sorted(rule.options, key=lambda o: hashlib.sha256(
        f"{seed}:{evidence.rule_sha256}:{o.id}".encode("ascii")).digest())
    return CandidateResult(
        "candidate", "review_candidate_only", score, gate.rule_ids, rule.stem,
        tuple(ReviewOption(o.id, o.text, o.trap_id, o.reason) for o in options),
        target.id, evidence.rationale, rule.source.source_ref, rule.source.locator, as_of,
    )
