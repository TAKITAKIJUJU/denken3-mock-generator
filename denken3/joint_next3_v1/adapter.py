"""Minimal-diff adapter connecting joint_next3_v1 alongside existing joint9_v2 without modifying joint9_v2.

Usage in Codex / main repository:
    from joint_next3_v1.adapter import generate_unified_candidate, UNIFIED_PUBLIC_CONTRACT_KEYS
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .families import NEXT3_FAMILY_IDS, candidate as next3_candidate

UNIFIED_PUBLIC_CONTRACT_KEYS: tuple[str, ...] = ("stem", "figure", "parts")


@dataclass(frozen=True)
class UnifiedCandidateEnvelope:
    source_package: str
    family_id: str
    version: str
    view: dict[str, Any]
    answers: list[int]
    private_record: dict[str, Any]


def generate_unified_candidate(
    family_id: str,
    seed: int,
    *,
    use_law_revised: bool = True,
    reference_date: str = "2026-04-01",
    evidence_verified: bool = False,
) -> UnifiedCandidateEnvelope:
    """Dispatch to joint_next3_v1 for the 3 pilot families, or existing joint9_v2 for legacy 9 families.

    Never mutates or overwrites joint9_v2 modules or law HOLD gates.
    """
    if family_id in NEXT3_FAMILY_IDS:
        res = next3_candidate(family_id, seed)
        return UnifiedCandidateEnvelope(
            source_package="joint_next3_v1",
            family_id=family_id,
            version=res.private_record["version"],
            view=res.view,
            answers=res.answers,
            private_record=res.private_record,
        )

    # Read-only delegation to existing joint9_v2 when installed on sys.path
    from denken3 import joint9_v2  # type: ignore[import-not-found]

    if use_law_revised and family_id in joint9_v2.LAW_FAMILY_IDS:
        res = joint9_v2.candidate_law_revised(
            family_id,
            seed,
            reference_date=reference_date,
            evidence_verified=evidence_verified,
        )
        return UnifiedCandidateEnvelope(
            source_package="joint9_v2.law_revised",
            family_id=family_id,
            version=res.private_record["version"],
            view=res.view,
            answers=res.answers,
            private_record=res.private_record,
        )

    res = joint9_v2.candidate(
        family_id,
        seed,
        reference_date=reference_date,
        evidence_verified=evidence_verified,
    )
    return UnifiedCandidateEnvelope(
        source_package="joint9_v2",
        family_id=family_id,
        version=res.private_record["version"],
        view=res.view,
        answers=res.answers,
        private_record=res.private_record,
    )


def verify_view_contract(view: dict[str, Any]) -> None:
    """Verify strict public projection contract shared with joint9_v2."""
    if tuple(sorted(view.keys())) != tuple(sorted(UNIFIED_PUBLIC_CONTRACT_KEYS)):
        raise ValueError(f"view keys mismatch: {sorted(view.keys())}")
    if not isinstance(view["stem"], str) or not view["stem"].strip():
        raise ValueError("view.stem must be a non-empty string")
    if view["figure"] is not None and not isinstance(view["figure"], str):
        raise ValueError("view.figure must be SVG string or None")
    parts = view["parts"]
    if not isinstance(parts, list) or not parts:
        raise ValueError("view.parts must be a non-empty list")
    for idx, part in enumerate(parts, start=1):
        if part.get("number") != idx:
            raise ValueError(f"part number mismatch at index {idx}")
        if not isinstance(part.get("prompt"), str) or not part["prompt"].strip():
            raise ValueError(f"empty prompt at part {idx}")
        choices = part.get("choices")
        if not isinstance(choices, list) or len(choices) != 5:
            raise ValueError(f"part {idx} must have exactly 5 choices")
