"""Core contracts, formatting, nearest-unique validation, and versioned audit hashing for joint_next3_v1."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import hashlib
import json
from math import isclose, isfinite
from typing import Any, Callable, Sequence

import sympy as s

PACKAGE_VERSION = "joint-next3-v1"


class CandidateRejection(ValueError):
    """Typed rejection raised during bounded candidate generation."""

    def __init__(self, reason: str, detail: str = "") -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}" if detail else reason)


def displayed(value_str: str, digits: int) -> str:
    """Format a high-precision numeric string to fixed decimal digits (HALF_UP)."""
    d = Decimal(value_str)
    if digits <= 0:
        return str(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    q = Decimal("1").scaleb(-digits)
    return str(d.quantize(q, rounding=ROUND_HALF_UP))


def display_digits(exact: s.Expr) -> int:
    """Default display decimal places: 3 for <10, 2 for 10..99.99, 1 for >=100."""
    val = abs(float(exact.evalf(40)))
    if val < 10.0:
        return 3
    if val < 100.0:
        return 2
    return 1


def labels_with_margin(
    exact: s.Expr,
    alternatives: Sequence[s.Expr],
    *,
    digits: int | None = None,
    min_rel_margin: float = 0.03,
    min_abs_margin: float = 0.0,
) -> list[str]:
    """Verify nearest-unique display labels and pairwise separation margin.

    Checks:
    1. Exactly 4 alternatives.
    2. Exact value and all alternatives are finite and strictly positive.
    3. All 5 displayed strings parse to 5 distinct Fractions (no display collision).
    4. Exact value is strictly closer to the 0th (correct) displayed Fraction than
       to any alternative displayed Fraction.
    5. All displayed choices are pairwise separated by at least
       max(min_abs_margin, min_rel_margin * max(|a|, |b|)).
    """
    if len(alternatives) != 4:
        raise CandidateRejection("INSUFFICIENT_DISTRACTORS", f"got {len(alternatives)}")
    exact_f = float(exact.evalf(40))
    if not isfinite(exact_f) or exact_f <= 0:
        raise CandidateRejection("NON_FINITE_OR_NONPOS_EXACT", str(exact))

    d = display_digits(exact) if digits is None else digits
    presented: list[str] = []
    for val in (exact, *alternatives):
        vf = float(val.evalf(40))
        if not isfinite(vf) or vf <= 0:
            raise CandidateRejection("NON_FINITE_OR_NONPOS_ALTERNATIVE", str(val))
        presented.append(displayed(str(val.evalf(40)), d))

    options = [Fraction(p) for p in presented]
    if len(set(options)) != 5:
        raise CandidateRejection("DISPLAY_COLLISION", str(presented))

    exact_rat = s.Rational(str(exact.evalf(40)))
    opt0_rat = s.Rational(options[0].numerator, options[0].denominator)
    err0 = abs(exact_rat - opt0_rat)

    for opt in options[1:]:
        opt_rat = s.Rational(opt.numerator, opt.denominator)
        err_other = abs(exact_rat - opt_rat)
        if err0 >= err_other:
            raise CandidateRejection(
                "NOT_UNIQUELY_NEAREST",
                f"exact={float(exact_rat):.6f}, opt0={options[0]}, other={opt}",
            )

    # Pairwise separation across all 5 displayed choices
    float_opts = [float(o) for o in options]
    for i in range(5):
        for j in range(i + 1, 5):
            gap = abs(float_opts[i] - float_opts[j])
            req = max(min_abs_margin, min_rel_margin * max(abs(float_opts[i]), abs(float_opts[j])))
            if gap < req:
                raise CandidateRejection(
                    "INSUFFICIENT_CHOICE_MARGIN",
                    f"opt[{i}]={presented[i]}, opt[{j}]={presented[j]}, gap={gap:.4f} < {req:.4f}",
                )

    return presented


def digest_next3_v1(
    family_id: str,
    seed: int,
    inputs: dict[str, Any],
    view: dict[str, Any],
    *,
    version: str = PACKAGE_VERSION,
) -> str:
    """Versioned SHA-256 audit hash bound to version, family_id, seed, inputs, stem, figure, and choice order."""
    if not version or version in ("joint9-v1", "joint9-v2", "joint9-v2-law-r1"):
        raise ValueError(f"legacy or invalid version forbidden: {version!r}")
    payload = json.dumps(
        [version, family_id, seed, inputs, view],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def verify_audit_hash(
    expected_hash: str,
    family_id: str,
    seed: int,
    inputs: dict[str, Any],
    view: dict[str, Any],
    *,
    legacy_hashes: set[str] | None = None,
) -> bool:
    """Verify hash matches current joint-next3-v1 payload and rejects any legacy hash reuse."""
    if legacy_hashes and expected_hash in legacy_hashes:
        return False
    actual = digest_next3_v1(family_id, seed, inputs, view)
    return actual == expected_hash


@dataclass(frozen=True)
class FamilySpec:
    """Specification for a numeric family in joint_next3_v1."""

    family_id: str
    subject: str
    topic: str
    slot: str
    solver: Callable[..., tuple[s.Expr, ...]]
    independent: Callable[..., tuple[float, ...]]
    units: tuple[str, ...]
    part_digits: tuple[int | None, ...]
    keys: tuple[str, ...]
    prompts: tuple[str, ...]
    figure: str
    law_dependency: str = "NONE"

    def solve(self, **data: Any) -> tuple[s.Expr, ...]:
        if set(data) != set(self.keys):
            raise ValueError(
                f"missing or unexpected inputs: got {sorted(data)}, expected {sorted(self.keys)}"
            )
        exact = self.solver(**data)
        check = self.independent(**data)
        if len(exact) != len(check) or len(exact) != len(self.units):
            raise ValueError("exact/independent/units target length mismatch")
        if not all(
            isclose(float(a.evalf(40)), float(b), rel_tol=1e-11, abs_tol=1e-11)
            for a, b in zip(exact, check, strict=True)
        ):
            raise ValueError("independent calculation differs from exact symbolic solver")
        return exact
