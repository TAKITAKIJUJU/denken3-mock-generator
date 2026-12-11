"""Compatibility layer matching commit 2728e9a contracts (04_現行実装インターフェース.txt).

Preserves:
- Family.solve() with SymPy Rational exact + independent float cross-check
- displayed() fixed-decimal formatting and Fraction-based nearest-unique labels()
- stable_second() interval propagation for B-problem intermediate rounding
- joint9-v2 digest (never reuses joint9-v1 hashes)
- settle_law() returning HOLD / AUDIT_ONLY (never APPROVED)
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from fractions import Fraction
import hashlib
import json
from math import isclose, isfinite
from typing import Any, Callable, Sequence

import sympy as s


class CandidateRejection(ValueError):
    """Typed rejection raised during bounded candidate generation."""

    def __init__(self, reason: str, detail: str = "") -> None:
        self.reason = reason
        self.detail = detail
        super().__init__(f"{reason}: {detail}" if detail else reason)


def validate_scope(phase: str, resistance_scope: str) -> None:
    if phase != "three_phase_3wire":
        raise ValueError(f"unsupported phase scope: {phase}")
    if resistance_scope != "per_conductor_per_km":
        raise ValueError(f"unsupported resistance scope: {resistance_scope}")


def displayed(value_str: str, digits: int) -> str:
    """Format a high-precision numeric string to fixed decimal digits (HALF_UP)."""
    d = Decimal(value_str)
    q = Decimal("1").scaleb(-digits)
    return str(d.quantize(q, rounding=ROUND_HALF_UP))


def display_digits(exact: s.Expr) -> int:
    return 3 if abs(float(exact.evalf(40))) < 10.0 else 2


def labels(exact: s.Expr, alternatives: Sequence[s.Expr]) -> list[str]:
    """Contract-compatible nearest-unique display label validator.

    Verifies:
    1. Exactly 4 alternatives.
    2. All 5 displayed strings parse to 5 distinct Fractions.
    3. Exact value is strictly closer to the 0th (correct) displayed Fraction
       than to any of the 4 alternative displayed Fractions.
    """
    if len(alternatives) != 4:
        raise CandidateRejection("INSUFFICIENT_DISTRACTORS", f"got {len(alternatives)}")
    exact_f = float(exact.evalf(40))
    if not isfinite(exact_f):
        raise CandidateRejection("NON_FINITE_EXACT", str(exact))
    digits = display_digits(exact)
    presented: list[str] = []
    for val in (exact, *alternatives):
        vf = float(val.evalf(40))
        if not isfinite(vf):
            raise CandidateRejection("NON_FINITE_ALTERNATIVE", str(val))
        presented.append(displayed(str(val.evalf(40)), digits))

    options = [Fraction(p) for p in presented]
    if len(set(options)) != 5:
        raise CandidateRejection("DISPLAY_COLLISION", str(presented))

    exact_rat = s.Rational(str(exact.evalf(40)))
    err0 = abs(exact_rat - s.Rational(options[0].numerator, options[0].denominator))
    for opt in options[1:]:
        err_other = abs(exact_rat - s.Rational(opt.numerator, opt.denominator))
        if err0 >= err_other:
            raise CandidateRejection(
                "NOT_UNIQUELY_NEAREST",
                f"exact={float(exact_rat):.6f}, opt0={options[0]}, other={opt}",
            )
    return presented


def stable_second(
    figure: str,
    data: dict[str, Any],
    exact: tuple[s.Expr, ...],
    rows: Sequence[Sequence[str]],
) -> None:
    """Verify that rounding the 1st target to its displayed half-step interval
    never causes the 2nd target to become closer to a wrong choice.

    Covers all 2-part B families: rlc, bjt, drop, sharing, ground, withstand.
    """
    if figure in ("mag", "fuel", "cloze") or len(exact) < 2 or len(rows) < 2:
        return

    first_exact = float(exact[0].evalf(40))
    d1 = display_digits(exact[0])
    first_disp = float(Decimal(rows[0][0]))
    half_step = 0.5 * (10.0 ** (-d1))
    lo1 = max(1e-12, first_disp - half_step)
    hi1 = first_disp + half_step

    second_opts = [float(Fraction(x)) for x in rows[1]]
    correct2 = second_opts[0]
    others2 = second_opts[1:]

    def check_val2(val2: float, tag: str) -> None:
        if not isfinite(val2):
            raise CandidateRejection("UNSTABLE_SECOND", f"{figure}:{tag} non-finite")
        e0 = abs(val2 - correct2)
        for o in others2:
            if e0 >= abs(val2 - o):
                raise CandidateRejection(
                    "UNSTABLE_SECOND",
                    f"{figure}:{tag} val2={val2:.6f} not uniquely nearest to {correct2} vs {o}",
                )

    endpoints = (lo1, first_disp, hi1)
    if figure == "sharing":
        # (b) P_max = S_max * pf
        pf = float(data["pf"])
        for s_val in endpoints:
            check_val2(s_val * pf, "sharing_pf")
    elif figure == "ground":
        # (b) R_B = V_lim / I_g (or V_lim / ceil(I_g) if statutory ceiling mode)
        trip_s = float(data["trip_s"])
        v_lim = 600.0 if trip_s <= 1.0 else (300.0 if trip_s <= 2.0 else 150.0)
        for ig_val in endpoints:
            check_val2(v_lim / ig_val, "ground_rb")
    elif figure == "withstand":
        # (b) S_src = |V_t * I_c / 1000 - Q_comp|
        vn = float(data["Vn_kV"]) * 1000.0
        vt = vn * (1.15 / 1.1) * 1.5
        q_comp = float(data["Q_comp_kvar"])
        for ic_val in endpoints:
            check_val2(abs(vt * ic_val / 1000.0 - q_comp), "withstand_s")
    elif figure == "bjt":
        # (a) is Vce; students also compute Ic = (Vcc - Vce) / (Rc + Re), then Av = hfe * (Rc||RL) / (k_hie / Ic)
        vcc = float(data["Vcc"])
        rc = float(data["Rc_k"])
        re = float(data["Re_k"])
        rl = float(data["RL_k"])
        hfe = float(data["hfe"])
        k_hie = float(data["k_hie"])
        r_ac = (rc * rl) / (rc + rl)
        for vce_val in endpoints:
            ic_from_vce = (vcc - vce_val) / (rc + re)
            if ic_from_vce <= 0:
                raise CandidateRejection("UNSTABLE_SECOND", "bjt non-positive Ic")
            av_val = hfe * r_ac / (k_hie / ic_from_vce)
            check_val2(av_val, "bjt_av")
    elif figure == "rlc":
        # (b) I = V * R / (R^2 + XL^2) is independent of C, but verify exact2 stability
        check_val2(float(exact[1].evalf(40)), "rlc_i")
    elif figure == "drop":
        # (b) Qc = P * (tan1 - tan2) is independent of dV, verify exact2 stability
        check_val2(float(exact[1].evalf(40)), "drop_qc")


@dataclass(frozen=True)
class Family:
    """Commit 2728e9a compatible Family contract."""

    family_id: str
    solver: Callable[..., tuple[s.Expr, ...]]
    independent: Callable[..., tuple[float, ...]]
    units: tuple[str, ...]
    keys: tuple[str, ...]
    values: tuple[tuple[Any, ...], ...]
    stem: str
    prompts: tuple[str, ...]
    figure: str
    law_status: str = "NONE"  # "NONE" or "HOLD"

    def solve(
        self,
        *,
        phase: str = "three_phase_3wire",
        resistance_scope: str = "per_conductor_per_km",
        **data: Any,
    ) -> tuple[s.Expr, ...]:
        if self.figure == "drop":
            validate_scope(phase, resistance_scope)
        if set(data) != set(self.keys):
            raise ValueError(f"missing or unexpected inputs: got {set(data)}, expected {set(self.keys)}")
        if any(
            v is not None
            and (type(v) not in (int, float) or v < 0 or (v == 0 and k != "Q_comp_kvar"))
            for k, v in data.items()
        ):
            raise ValueError("nonphysical input")
        exact = self.solver(
            **{k: s.Rational(str(v)) if v is not None else None for k, v in data.items()}
        )
        check = self.independent(**data)
        if len(exact) != len(check):
            raise ValueError("exact/independent target length mismatch")
        if not all(
            isclose(float(a.evalf(40)), float(b), rel_tol=1e-11, abs_tol=1e-11)
            for a, b in zip(exact, check, strict=True)
        ):
            raise ValueError("independent calculation differs")
        return exact


def digest_v2(name: str, seed: int, view: dict[str, Any]) -> str:
    """Versioned SHA-256 digest bound to joint9-v2 (never reuses joint9-v1)."""
    payload = json.dumps(["joint9-v2", name, seed, view], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def settle_law(
    reference_date: str,
    citation: str,
    *,
    evidence_verified: bool = False,
    expected_date: str = "2026-04-01",
) -> str:
    """Commit 2728e9a compatible law gate: returns HOLD or AUDIT_ONLY (never APPROVED)."""
    if reference_date != expected_date or not citation.strip() or not evidence_verified:
        return "HOLD"
    return "AUDIT_ONLY"
