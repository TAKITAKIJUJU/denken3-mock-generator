"""Shared core contracts, hashing, choice validation, and projection helpers for joint_next12_v1."""

from __future__ import annotations

import hashlib
import json
import math
import random
from dataclasses import dataclass
from copy import deepcopy
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

VERSION_NEXT12 = "joint-next12-v1"
VERSION_PILOT_R2 = "joint-next3-v1-r2"
VERSION_PILOT_FROZEN = "joint-next3-v1"

FROZEN_PILOT_THEORY_ID = "TH_DC_THV_MAXP_A"
FROZEN_PILOT_THEORY_HASH = "f625d3ab31019d84de956fd5e02c3cee0580d6ecf4ce677f51221c77646a199f"

LEGACY_VERSIONS = frozenset({
    "joint9-v1",
    "joint9-v2",
    "joint9-v2-law-r1",
    "joint-next3-v1",
})

REJECTED_OLD_PILOT_HASHES = frozenset({
    "98652e6ce7c734b08cb81754d53e366f7df1c421475dbd97306596ef70c9a3b5",  # old PW_NUC_LWR_CLOZE_A
    "4380f5eeb34200c6315524905f80f66c954165e300ee541d8f2dd2ed00546c8b",  # old LW_FAC_DEMAND_TRF_B
})

LAW_REFERENCE_DATE_CANDIDATE = "2026-04-01"
LAW_POLICY_NOTE = (
    "令和8年度第三種電気主任技術者試験に係る問題作成方針の原則基準日候補（2026-04-01）に基づく暫定整理。"
    "公式問題作成方針PDF原本全文・基準日時点の法令本文ハッシュ突合・専門家確認が完了するまでHOLDを維持する。"
)

SENSITIVE_PRIVATE_KEYS = frozenset({
    "answer",
    "answers",
    "correct_index",
    "correct_indices",
    "solution",
    "explanation",
    "beginner_explanation",
    "distractor_reasons",
    "independent_check",
    "private_meta",
    "propositions_ledger",
    "internal_audit_notes",
})

EXAMINEE_STRIP_KEYS = SENSITIVE_PRIVATE_KEYS | frozenset({
    "family_id",
    "version",
    "seed",
    "audit_input_hash",
    "inputs",
    "choice_order",
    "law_metadata",
    "law_status",
    "law_dependency",
    "structural_variant",
})


class GenerationRejected(ValueError):
    """Raised when a candidate item violates physical, rounding, spacing, or quality contracts."""


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest_next12_v1(
    *,
    version: str,
    family_id: str,
    seed: int,
    inputs: Dict[str, Any],
    prompt: str,
    figure: Optional[str],
    choice_order: Any,
) -> str:
    """7-dimension canonical SHA-256 audit hash binding all immutable item surfaces."""
    payload = {
        "version": version,
        "family_id": family_id,
        "seed": int(seed),
        "inputs": inputs,
        "prompt": prompt,
        "figure": figure or "",
        "choice_order": choice_order,
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def validate_audit_hash(
    item: Dict[str, Any],
    expected_hash: str,
    *,
    allow_frozen_pilot_theory: bool = False,
) -> Tuple[bool, str]:
    """Validate 7-dimension audit hash and explicitly reject legacy versions or superseded pilot hashes."""
    version = item.get("version")
    family_id = item.get("family_id")
    if expected_hash in REJECTED_OLD_PILOT_HASHES:
        return False, "rejected_old_pilot_hash"
    if version in LEGACY_VERSIONS:
        if (
            allow_frozen_pilot_theory
            and family_id == FROZEN_PILOT_THEORY_ID
            and expected_hash == FROZEN_PILOT_THEORY_HASH
            and item.get("audit_input_hash") == FROZEN_PILOT_THEORY_HASH
        ):
            return True, "frozen_pilot_theory_ok"
        return False, f"rejected_legacy_version:{version}"
    recomputed = digest_next12_v1(
        version=str(version),
        family_id=str(family_id),
        seed=int(item["seed"]),
        inputs=item["inputs"],
        prompt=item["prompt"],
        figure=item.get("figure_svg") or "",
        choice_order=item["choice_order"],
    )
    if recomputed != expected_hash or item.get("audit_input_hash") != expected_hash:
        return False, "hash_mismatch"
    return True, "ok"


def round_sig(value: float, sig: int) -> float:
    if value == 0.0:
        return 0.0
    mag = math.floor(math.log10(abs(value)))
    return round(value, sig - 1 - mag)


def format_num_label(value: float, unit: str, decimals: int, *, prefix: str = "") -> str:
    if decimals == 0:
        num_s = f"{round(value):d}"
    else:
        num_s = f"{value:.{decimals}f}"
    return f"{prefix}{num_s} {unit}".strip()


def parse_num_from_label(label: str) -> float:
    cleaned = label.replace("±", "").strip().split()[0]
    return float(cleaned)


def labels_with_margin(
    *,
    exact_value: float,
    distractors: Sequence[Tuple[str, float, str]],
    unit: str,
    decimals: int,
    rng: random.Random,
    min_rel_gap: float = 0.04,
    min_abs_gap: float = 0.0,
    prefix: str = "",
    allow_negative: bool = False,
) -> Dict[str, Any]:
    """Build 5 unique numeric choices from misconception-based distractors with rounding-robust uniqueness.

    `distractors` is a sequence of `(misconception_id, numeric_value, reason)` tuples.
    Only misconception-derived candidates are used (never arbitrary multiplier padding).
    """
    if not math.isfinite(exact_value) or (not allow_negative and exact_value <= 0):
        raise GenerationRejected(f"Non-physical exact value: {exact_value}")

    correct_label = format_num_label(exact_value, unit, decimals, prefix=prefix)
    correct_disp = parse_num_from_label(correct_label)

    selected: List[Tuple[str, float, str, str]] = []
    used_labels = {correct_label}
    used_vals = [correct_disp]

    for mid, raw_val, reason in distractors:
        if not math.isfinite(raw_val) or (not allow_negative and raw_val <= 0):
            continue
        lbl = format_num_label(raw_val, unit, decimals, prefix=prefix)
        if lbl in used_labels:
            continue
        disp = parse_num_from_label(lbl)
        # Ensure minimum pairwise separation against correct and already chosen distractors
        too_close = False
        for prev in used_vals:
            abs_gap = abs(disp - prev)
            rel_gap = abs_gap / max(abs(disp), abs(prev), 1e-12)
            if abs_gap < min_abs_gap or rel_gap < min_rel_gap:
                too_close = True
                break
        if too_close:
            continue
        selected.append((mid, disp, lbl, reason))
        used_labels.add(lbl)
        used_vals.append(disp)
        if len(selected) == 4:
            break

    if len(selected) < 4:
        raise GenerationRejected(
            f"Insufficient distinct misconception distractors ({len(selected)}/4)"
        )

    # Rounding robustness check: exact, sig3, sig4, and rounded display must all map uniquely to correct_disp
    test_probes = {
        "exact": exact_value,
        "sig3": round_sig(exact_value, 3),
        "sig4": round_sig(exact_value, 4),
    }
    all_disp = [correct_disp] + [s[1] for s in selected]
    for probe_name, probe_val in test_probes.items():
        dists = sorted((abs(v - probe_val), i) for i, v in enumerate(all_disp))
        if dists[0][1] != 0:
            raise GenerationRejected(f"Rounding probe {probe_name} mapped to distractor")
        if dists[1][0] <= dists[0][0] * 1.5 + 1e-12:
            raise GenerationRejected(f"Rounding tie risk on probe {probe_name}")

    entries = [
        {
            "id": "CORRECT",
            "label": correct_label,
            "value": correct_disp,
            "is_correct": True,
            "reason": "正答",
        }
    ]
    for mid, disp, lbl, reason in selected:
        entries.append(
            {
                "id": mid,
                "label": lbl,
                "value": disp,
                "is_correct": False,
                "reason": reason,
            }
        )

    rng.shuffle(entries)
    correct_index = next(i + 1 for i, e in enumerate(entries) if e["is_correct"])
    choices = [e["label"] for e in entries]
    choice_order = [e["id"] for e in entries]
    distractor_reasons = {
        str(i + 1): e["reason"] for i, e in enumerate(entries) if not e["is_correct"]
    }

    # Compute min pairwise relative gap
    sorted_vals = sorted(all_disp)
    min_pair_rel = min(
        abs(sorted_vals[i + 1] - sorted_vals[i]) / max(abs(sorted_vals[i + 1]), abs(sorted_vals[i]), 1e-12)
        for i in range(len(sorted_vals) - 1)
    )
    return {
        "choices": choices,
        "correct_index": correct_index,
        "choice_order": choice_order,
        "distractor_reasons": distractor_reasons,
        "min_pairwise_rel_gap_pct": round(min_pair_rel * 100.0, 2),
    }


def check_cloze_matrix(
    rows: Sequence[Tuple[str, ...]],
    correct_idx_0based: int,
    *,
    min_close_distractors: int = 2,
    max_two_knowledge_unique: int = 2,
    forbid_majority_leak: bool = True,
) -> Dict[str, Any]:
    """Audit a 5-row cloze or T/F combination table for partial-knowledge resistance and majority leak."""
    if len(rows) != 5 or len(set(rows)) != 5:
        raise GenerationRejected("Combination table must have 5 distinct rows")
    ncols = len(rows[0])
    correct = rows[correct_idx_0based]

    # Count matching columns for each distractor
    match_counts = [
        sum(1 for c in range(ncols) if r[c] == correct[c])
        for i, r in enumerate(rows)
        if i != correct_idx_0based
    ]
    close_count = sum(1 for m in match_counts if m == ncols - 1)
    if close_count < min_close_distractors:
        raise GenerationRejected(
            f"Close distractors ({ncols-1}/{ncols} match) = {close_count} < {min_close_distractors}"
        )

    # Single-knowledge uniqueness
    one_unique = 0
    for c in range(ncols):
        matching = [i for i, r in enumerate(rows) if r[c] == correct[c]]
        if matching == [correct_idx_0based]:
            one_unique += 1
    if one_unique > 0:
        raise GenerationRejected(f"Single-knowledge unique leak: {one_unique} columns")

    # Pair-knowledge uniqueness (for 4-column tables)
    two_unique = 0
    pair_total = 0
    if ncols >= 3:
        for c1 in range(ncols):
            for c2 in range(c1 + 1, ncols):
                pair_total += 1
                matching = [
                    i for i, r in enumerate(rows)
                    if r[c1] == correct[c1] and r[c2] == correct[c2]
                ]
                if matching == [correct_idx_0based]:
                    two_unique += 1
        if ncols >= 4 and two_unique > max_two_knowledge_unique:
            raise GenerationRejected(
                f"2-knowledge uniqueness too high: {two_unique}/{pair_total} > {max_two_knowledge_unique}"
            )

    # Column majority vote check
    majority_row: List[Optional[str]] = []
    for c in range(ncols):
        freq: Dict[str, int] = {}
        for r in rows:
            freq[r[c]] = freq.get(r[c], 0) + 1
        max_f = max(freq.values())
        top = [k for k, v in freq.items() if v == max_f]
        majority_row.append(top[0] if len(top) == 1 else None)

    majority_matches_correct = tuple(majority_row) == tuple(correct)
    if forbid_majority_leak and majority_matches_correct:
        raise GenerationRejected("Column majority vote leaks the exact correct answer")

    return {
        "ncols": ncols,
        "close_distractor_count": close_count,
        "one_knowledge_unique": one_unique,
        "two_knowledge_unique": two_unique,
        "pair_total": pair_total,
        "majority_matches_correct": majority_matches_correct,
        "distractor_match_counts": sorted(match_counts, reverse=True),
    }


def check_statement_lengths(choices: Sequence[str], max_ratio: float = 1.45) -> float:
    lengths = [len(c.strip()) for c in choices]
    if not lengths or min(lengths) == 0:
        raise GenerationRejected("Empty choice statement")
    ratio = max(lengths) / min(lengths)
    if ratio > max_ratio:
        raise GenerationRejected(f"Statement length ratio {ratio:.2f} exceeds {max_ratio:.2f}")
    return round(ratio, 3)


def make_law_hold_meta(
    *,
    law_names: Sequence[str],
    articles: Sequence[str],
    sources_checked: Sequence[str],
    unverified_items: Sequence[str],
    hold_reason: str,
) -> Dict[str, Any]:
    return {
        "law_dependency": "STATUTORY",
        "law_status": "HOLD",
        "candidate_reference_date": LAW_REFERENCE_DATE_CANDIDATE,
        "law_names": list(law_names),
        "articles": list(articles),
        "sources_checked": list(sources_checked),
        "unverified_items": list(unverified_items),
        "hold_reason": hold_reason,
        "auto_release_prohibited": True,
        "policy_note": LAW_POLICY_NOTE,
    }


def project_blind_audit(item: Dict[str, Any]) -> Dict[str, Any]:
    """Return blind-audit-safe representation: preserves audit hash/ID/seed, strips answers/solutions/ledger."""
    out: Dict[str, Any] = {}
    for k, v in item.items():
        if k in SENSITIVE_PRIVATE_KEYS:
            continue
        out[k] = v
    return out


def project_examinee(item: Dict[str, Any]) -> Dict[str, Any]:
    """Return examinee-safe representation: strips internal family_id, seed, audit hash, answers, and solutions."""
    fields = ("subject", "topic", "format", "subquestion_count", "prompt", "figure_svg",
              "choices_table", "choices", "parts")
    return {key: deepcopy(item[key]) for key in fields if key in item}
