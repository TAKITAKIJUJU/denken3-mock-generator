"""Private blind-study receipts. No authoring import, approval, bank or network.

Use freeze() *before* opening the expert half. The secret response bytes stay
outside Git; pin only their SHA-256 in the private run log. compare() accepts
the original bytes and both exact review artifacts. Local hashes fix versions;
they neither certify the operator's identity nor prove an actual blind order.
"""
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import Field, model_validator

from .models import ID, Model, Text, canonical

Position = Annotated[int, Field(ge=1, le=5)]
Fingerprint = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
SKILLS = Literal["rule", "balance", "conversion", "phasor", "readout",
                 "topology", "boundary", "equipment", "field", "transient"]
INTEGER = Annotated[int, Field(ge=0, le=64)]


def nearest(values: list[Fraction], lo: Fraction, hi: Fraction) -> int:
    """Independent exact check using *displayed* values in one common unit.

    A unique nearest neighbour over a closed interval must win against every
    alternative at both endpoints: the difference of the two squared distances
    is affine. Do not resolve ties with a preferred ID or generator index.
    """
    if (len(values) != 5 or not all(type(x) is Fraction for x in [*values, lo, hi])
            or len(set(values)) != 5 or lo > hi):
        raise ValueError("invalid_display_domain")
    hits = [
        i for i, point in enumerate(values, 1)
        if all((edge - point)**2 < (edge - other)**2
               for edge in (lo, hi) for other in values if other != point)
    ]
    if len(hits) != 1:
        raise ValueError("ambiguous_display_interval")
    return hits[0]


class Observation(Model):
    """One sampled answer unit. Demand is a reviewer judgement, not text length."""
    unit: ID
    pick: Position | None
    work: Text
    skills: list[SKILLS] = Field(min_length=1, max_length=10)
    transformations: INTEGER
    branches: INTEGER
    arithmetic: INTEGER
    diagram: Literal["needed", "illustrative", "absent", "unclear"]
    distractors: Literal["plausible", "weak", "ambiguous", "unassessed"]
    cue: Literal["none-seen", "extraneous", "uncertain"]
    estimate_seconds: int = Field(ge=1, le=5400)
    concern: Text | None = None

    @model_validator(mode="after")
    def complete(self):
        if not self.work.strip() or len(self.skills) != len(set(self.skills)):
            raise ValueError("invalid_blind_evidence")
        if self.concern is not None and not self.concern.strip():
            raise ValueError("blank_concern")
        if (self.pick is None or self.diagram == "unclear" or self.cue != "none-seen"
                or self.distractors != "plausible") and not self.concern:
            raise ValueError("review_caveat_required")
        return self


class Trial(Model):
    format: Literal["phase3b-internal-blind-v1"]
    scope: Literal["power-c", "power-d", "law-c", "law-d", "theory-d"]
    author: ID
    reviewer: ID
    blind: Fingerprint
    expert: Fingerprint
    sample: list[Observation] = Field(min_length=1, max_length=22)

    @model_validator(mode="after")
    def check(self):
        if self.author == self.reviewer:
            raise ValueError("separate_roles_required")
        if len({s.unit for s in self.sample}) != len(self.sample):
            raise ValueError("duplicate_response_unit")
        if self.blind == self.expert:
            raise ValueError("not_a_split_packet")
        return self


class Assessment(Model):
    """After unsealing the expert artifact. No implicit 'good' default.

    The reviewer must recover the key in display order, not from a sorted
    choice list or the parent field of a B pair.
    """
    unit: ID
    expected: Position
    rationale: Literal["consistent", "incomplete", "conflict", "unassessed"]
    option_reasons: int = Field(ge=0, le=5)
    conditions: Literal["stated", "implicit", "incorrect", "unassessed"]
    units: Literal["consistent", "conflict", "not-applicable", "unassessed"]
    note: Text


def _sha(raw):
    if not isinstance(raw, bytes) or not 0 < len(raw) <= 8_000_000:
        raise ValueError("invalid_packet_bytes")
    return sha256(raw).hexdigest()


def freeze(scope, blind, expert_sha, *, author, reviewer, sample):
    """Return secret response bytes and a separately retained commitment."""
    trial = Trial(format="phase3b-internal-blind-v1", scope=scope, author=author,
                  reviewer=reviewer, blind=_sha(blind), expert=expert_sha, sample=sample)
    raw = canonical(trial.model_dump(mode="json"))
    return raw, _sha(raw)


def compare(raw, commitment, *, blind, expert, readings):
    """Verify the frozen sample and aggregate only. Not a signed audit.

    Expert readings are explicit reviewer transcriptions of the keyed artifact.
    The caller checks unit allocation and rationale against that artifact.
    """
    if _sha(raw) != commitment:
        raise ValueError("blind_response_changed")
    trial = Trial.model_validate_json(raw)
    if canonical(trial.model_dump(mode="json")) != raw:
        raise ValueError("noncanonical_blind_response")
    if (_sha(blind), _sha(expert)) != (trial.blind, trial.expert):
        raise ValueError("packet_version_changed")
    if not isinstance(readings, list) or len(readings) != len(trial.sample):
        raise ValueError("sample_size_changed")
    after = [Assessment.model_validate(x) for x in readings]
    if [a.unit for a in after] != [s.unit for s in trial.sample]:
        raise ValueError("sample_order_changed")
    if any(not a.note.strip() for a in after):
        raise ValueError("expert_reading_requires_evidence")
    counts = Counter()
    for s, a in zip(trial.sample, after, strict=True):
        if s.pick is None:
            counts["unresolved"] += 1
        elif s.pick == a.expected:
            counts["agreed"] += 1
        else:
            counts["disagreed"] += 1
        counts["requires_attention"] += int(bool(
            s.concern or s.pick != a.expected or a.rationale != "consistent"
            or a.option_reasons != 5 or a.conditions != "stated"
            or a.units not in ("consistent", "not-applicable")))
    return {
        "scope": trial.scope, "units_sampled": len(trial.sample),
        **{k: counts[k] for k in ("agreed", "disagreed", "unresolved", "requires_attention")},
        "difficulty_proxy": {
            "skill_mentions": dict(Counter(k for r in trial.sample for k in r.skills)),
            "histograms": {k: dict(Counter(getattr(r, k) for r in trial.sample))
                           for k in ("arithmetic", "branches", "transformations", "diagram",
                                     "distractors", "cue")},
            "sample_estimated_seconds": sum(r.estimate_seconds for r in trial.sample),
            "measured": False, "calibrated": False,
        },
        "rationale_checks": dict(Counter(a.rationale for a in after)),
        "all_five_reasons": sum(a.option_reasons == 5 for a in after),
        "approval": "pending", "eligibility": "HOLD",
        "external_approval": False, "review": "internal-sample-only",
    }
