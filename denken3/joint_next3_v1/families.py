"""Family solvers, finite parameter pools, bounded candidate generator, and leak guards for joint_next3_v1.

Implements ONLY the 3 pilot_selected families:
1. TH_DC_THV_MAXP_A    (Theory / DC Circuit / A-problem with SVG diagram)
2. PW_NUC_LWR_CLOZE_A  (Power / Nuclear LWR / A-problem 4-slot 5-choice cloze table)
3. LW_FAC_DEMAND_TRF_B (Law / Facility Management / B-problem 2-part coupled calc with SVG load curve)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import isfinite
from random import Random
from typing import Any, Sequence

import sympy as s

from .cloze_lwr import generate_pw_nuc_lwr_cloze
from .core import (
    CandidateRejection,
    FamilySpec,
    PACKAGE_VERSION,
    digest_next3_v1,
    display_digits,
)
from .distractors import (
    generate_dc_thevenin_distractors,
    generate_fac_demand_distractors,
    select_four_distractors,
)
from .topology import (
    render_daily_load_curve_svg,
    render_dc_thevenin_svg,
    validate_load_blocks,
)

NEXT3_FAMILY_IDS: tuple[str, ...] = (
    "TH_DC_THV_MAXP_A",
    "PW_NUC_LWR_CLOZE_A",
    "LW_FAC_DEMAND_TRF_B",
)


def _rat(v: Any) -> s.Rational:
    return s.Rational(str(v))


# ---------------------------------------------------------------------------
# 1. TH_DC_THV_MAXP_A: Dual solvers (Millman exact vs Superposition float)
# ---------------------------------------------------------------------------

def solve_dc_thevenin(E1: float, E2: float, R1: float, R2: float, R3: float) -> tuple[s.Expr, ...]:
    """Exact SymPy Rational solver via Millman's theorem and Thevenin max power transfer."""
    for name, val in (("E1", E1), ("E2", E2), ("R1", R1), ("R2", R2), ("R3", R3)):
        if type(val) not in (int, float) or not isfinite(val):
            raise ValueError(f"non-numeric or non-finite {name}")
    if E1 <= 0 or E2 == 0 or R1 <= 0 or R2 <= 0 or R3 <= 0:
        raise ValueError("nonphysical DC circuit input")

    e1, e2, r1, r2, r3 = _rat(E1), _rat(E2), _rat(R1), _rat(R2), _rat(R3)
    g = s.Rational(1, 1) / r1 + s.Rational(1, 1) / r2 + s.Rational(1, 1) / r3
    r_th = s.Rational(1, 1) / g
    v_th = (e1 / r1 + e2 / r2) / g
    if abs(float(v_th.evalf(30))) < 3.0 - 1e-12:
        raise CandidateRejection("DEGENERATE_LOW_VTH", f"|V_th|={abs(float(v_th.evalf(10))):.4f} V < 3.0 V")
    p_max = (v_th**2) / (4 * r_th)
    if float(p_max.evalf(30)) < 1.0:
        raise CandidateRejection("PMAX_TOO_SMALL", f"P_max={float(p_max.evalf(10)):.4f} W < 1.0 W")
    return (p_max,)


def indep_dc_thevenin(E1: float, E2: float, R1: float, R2: float, R3: float) -> tuple[float, ...]:
    """Independent float verification via Superposition theorem + R_L = R_th load current."""
    r23 = (R2 * R3) / (R2 + R3)
    v_th_1 = E1 * (r23 / (R1 + r23))
    r13 = (R1 * R3) / (R1 + R3)
    v_th_2 = E2 * (r13 / (R2 + r13))
    v_th = v_th_1 + v_th_2
    r_th = (R1 * R2 * R3) / (R1 * R2 + R2 * R3 + R3 * R1)
    i_load = v_th / (2.0 * r_th)
    p_max = (i_load**2) * r_th
    return (p_max,)


# ---------------------------------------------------------------------------
# 2. LW_FAC_DEMAND_TRF_B: Dual solvers (energy-sum vs per-block alpha^2)
# ---------------------------------------------------------------------------

def solve_fac_demand_trf(
    Sn_kVA: float,
    pf: float,
    Pi_kW: float,
    Pc_full_kW: float,
    blocks: Sequence[Sequence[int]],
) -> tuple[s.Expr, ...]:
    """Exact SymPy Rational solver for daily load factor [%] and 24h transformer loss [kWh]."""
    for name, val in (("Sn_kVA", Sn_kVA), ("pf", pf), ("Pi_kW", Pi_kW), ("Pc_full_kW", Pc_full_kW)):
        if type(val) not in (int, float) or not isfinite(val) or val <= 0:
            raise ValueError(f"nonphysical facility input {name}={val!r}")
    if not (0.5 <= pf <= 1.0):
        raise ValueError(f"out-of-range power factor pf={pf}")

    norm_blocks = [tuple(int(x) for x in b) for b in blocks]
    validate_load_blocks(norm_blocks)

    p_max_int = max(b[2] for b in norm_blocks)
    if p_max_int < 200:
        raise CandidateRejection("UNREALISTIC_LOW_HV_DEMAND", f"P_max={p_max_int} kW < 200 kW")
    if p_max_int / pf > Sn_kVA + 1e-9:
        raise CandidateRejection(
            "TRANSFORMER_OVERLOAD",
            f"S_max={p_max_int / pf:.2f} kVA > Sn={Sn_kVA} kVA",
        )

    sn = _rat(Sn_kVA)
    pf_r = _rat(pf)
    pi_r = _rat(Pi_kW)
    pc_r = _rat(Pc_full_kW)
    r_blocks = [(_rat(b[0]), _rat(b[1]), _rat(b[2])) for b in norm_blocks]

    e_out = sum(p * (t1 - t0) for t0, t1, p in r_blocks)
    p_avg = e_out / 24
    p_max = max(p for _, _, p in r_blocks)
    lf_pct = (p_avg / p_max) * 100

    e_iron = 24 * pi_r
    e_cu = sum(pc_r * ((p / (pf_r * sn)) ** 2) * (t1 - t0) for t0, t1, p in r_blocks)
    w_loss = e_iron + e_cu

    if not (e_iron < w_loss < 24 * (pi_r + pc_r)):
        raise CandidateRejection("LOSS_OUT_OF_BOUNDS", f"W_loss={float(w_loss.evalf(10))}")
    return (lf_pct, w_loss)


def indep_fac_demand_trf(
    Sn_kVA: float,
    pf: float,
    Pi_kW: float,
    Pc_full_kW: float,
    blocks: Sequence[Sequence[int]],
) -> tuple[float, ...]:
    """Independent float verification via per-interval apparent load ratio alpha_i."""
    total_kwh = 0.0
    max_p = 0.0
    total_loss = 0.0
    for t0, t1, p_kw in blocks:
        dt = float(t1 - t0)
        total_kwh += p_kw * dt
        if p_kw > max_p:
            max_p = float(p_kw)
        alpha = (p_kw / pf) / Sn_kVA
        total_loss += (Pi_kW + (alpha**2) * Pc_full_kW) * dt
    lf_pct = ((total_kwh / 24.0) / max_p) * 100.0
    return (lf_pct, total_loss)


# ---------------------------------------------------------------------------
# Family registry & finite parameter samplers
# ---------------------------------------------------------------------------

SPECS: dict[str, FamilySpec] = {
    "TH_DC_THV_MAXP_A": FamilySpec(
        family_id="TH_DC_THV_MAXP_A",
        subject="理論",
        topic="直流回路",
        slot="A",
        solver=solve_dc_thevenin,
        independent=indep_dc_thevenin,
        units=("W",),
        part_digits=(1,),
        keys=("E1", "E2", "R1", "R2", "R3"),
        prompts=("R_L で消費される電力の最大値 [W] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。",),
        figure="dc_two_source_shunt_thevenin",
        law_dependency="NONE",
    ),
    "LW_FAC_DEMAND_TRF_B": FamilySpec(
        family_id="LW_FAC_DEMAND_TRF_B",
        subject="法規",
        topic="電気施設管理",
        slot="B",
        solver=solve_fac_demand_trf,
        independent=indep_fac_demand_trf,
        units=("%", "kWh"),
        part_digits=(1, 1),
        keys=("Sn_kVA", "pf", "Pi_kW", "Pc_full_kW", "blocks"),
        prompts=(
            "(a) この日負荷曲線から求められる日負荷率 [%] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。",
            "(b) この変圧器における 1 日（24 時間）の総損失電力量（鉄損電力量と銅損電力量の和）[kWh] として、最も近いものを次の(1)〜(5)のうちから一つ選べ。",
        ),
        figure="step_daily_load_curve",
        law_dependency="NONE",
    ),
}

_DC_POOL = {
    "E1": (12, 18, 24, 30, 36),
    "E2": (-18, -12, -6, 6, 12, 18, 24),
    "R1": (3, 4, 6, 8, 12),
    "R2": (2, 3, 4, 6, 12),
    "R3": (3, 4, 6, 8, 12),
}

# Realistic HV transformer ratings (Sn_kVA, Pi_kW_choices, Pc_full_kW_choices)
_TRF_RATINGS: tuple[tuple[int, tuple[float, ...], tuple[float, ...]], ...] = (
    (300, (1.0, 1.2, 1.5), (4.0, 4.8, 5.4)),
    (400, (1.2, 1.5, 1.8), (5.0, 6.0, 7.2)),
    (500, (1.5, 2.0, 2.5), (6.4, 8.0, 9.6)),
    (600, (1.8, 2.4, 3.0), (7.5, 9.0, 10.8)),
    (750, (2.0, 2.5, 3.0), (9.0, 10.5, 12.0)),
    (1000, (2.5, 3.0, 4.0), (10.0, 12.0)),
)

_TIME_PARTITIONS: tuple[tuple[tuple[int, int], ...], ...] = (
    ((0, 6), (6, 12), (12, 18), (18, 24)),
    ((0, 6), (6, 10), (10, 16), (16, 24)),
    ((0, 8), (8, 14), (14, 20), (20, 24)),
    ((0, 4), (4, 12), (12, 18), (18, 24)),
)

# Relative load profiles (morning-night, forenoon, peak, evening)
_LOAD_SHAPES: tuple[tuple[float, float, float, float], ...] = (
    (0.25, 0.50, 1.00, 0.50),
    (0.25, 0.75, 1.00, 0.50),
    (0.20, 0.60, 1.00, 0.40),
    (0.30, 0.60, 0.90, 0.45),
    (0.20, 0.50, 0.90, 0.60),
    (0.25, 0.50, 0.95, 0.40),
)


def _sample_inputs(family_id: str, rng: Random) -> dict[str, Any]:
    if family_id == "TH_DC_THV_MAXP_A":
        return {k: rng.choice(vals) for k, vals in _DC_POOL.items()}
    if family_id == "LW_FAC_DEMAND_TRF_B":
        sn, pi_pool, pc_pool = rng.choice(_TRF_RATINGS)
        pf = rng.choice((0.80, 0.85, 0.90))
        pi_kw = rng.choice(pi_pool)
        pc_kw = rng.choice(pc_pool)
        partition = rng.choice(_TIME_PARTITIONS)
        shape = rng.choice(_LOAD_SHAPES)
        p_cap = sn * pf
        blocks: list[list[int]] = []
        for (t0, t1), frac in zip(partition, shape, strict=True):
            # Round down to nearest 10 kW so P_max / pf <= Sn_kVA is strictly guaranteed
            p_kw = int((p_cap * frac) // 10) * 10
            p_kw = max(40, p_kw)
            blocks.append([t0, t1, p_kw])
        return {
            "Sn_kVA": sn,
            "pf": pf,
            "Pi_kW": pi_kw,
            "Pc_full_kW": pc_kw,
            "blocks": blocks,
        }
    raise KeyError(f"unknown family_id: {family_id}")


def _build_stem(family_id: str, data: dict[str, Any]) -> str:
    if family_id == "TH_DC_THV_MAXP_A":
        e1 = int(data["E1"]) if float(data["E1"]).is_integer() else data["E1"]
        e2_mag = abs(data["E2"])
        e2_disp = int(e2_mag) if float(e2_mag).is_integer() else e2_mag
        return (
            f"図の直流回路において、E₁ = {e1} V、E₂ = {e2_disp} V（極性は図示の向き）、"
            f"R₁ = {data['R1']} Ω、R₂ = {data['R2']} Ω、R₃ = {data['R3']} Ω とする。"
            "端子 a-b 間に接続した可変抵抗 R_L の値を変化させたとき、"
            "R_L で消費される電力の最大値を求めよ。"
        )
    if family_id == "LW_FAC_DEMAND_TRF_B":
        return (
            f"ある高圧需要家の受電用三相変圧器（定格容量 {data['Sn_kVA']} kVA、"
            f"鉄損 {data['Pi_kW']:.1f} kW、全負荷銅損 {data['Pc_full_kW']:.1f} kW）に供給される "
            "1 日（24 時間）の負荷電力の推移が図の日負荷曲線で示されている。"
            f"負荷の力率は終日 {data['pf']:.2f}（遅れ）で一定とする。"
        )
    raise KeyError(f"unknown family_id: {family_id}")


def _build_private_explanation(family_id: str, data: dict[str, Any], exact: tuple[s.Expr, ...]) -> str:
    if family_id == "TH_DC_THV_MAXP_A":
        e1, e2, r1, r2, r3 = data["E1"], data["E2"], data["R1"], data["R2"], data["R3"]
        g = 1.0 / r1 + 1.0 / r2 + 1.0 / r3
        r_th = 1.0 / g
        v_th = (e1 / r1 + e2 / r2) / g
        p_max = float(exact[0].evalf(12))
        pol_note = "上側正" if e2 > 0 else "下側正（E₁と逆極性）"
        return (
            f"R_Lを切り離した端子a-bから見たコンダクタンス和 G = 1/{r1} + 1/{r2} + 1/{r3} = {g:.6f} S より "
            f"R_th = {r_th:.4f} Ω。E₂は{pol_note}なので、ミルマンの定理より開放電圧 "
            f"V_th = ({e1}/{r1} + ({e2})/{r2}) / G = {v_th:.4f} V。"
            f"最大電力整合条件 R_L = R_th のとき P_max = V_th² / (4 R_th) = {p_max:.4f} W。"
        )
    if family_id == "LW_FAC_DEMAND_TRF_B":
        blocks = data["blocks"]
        e_out = sum(b[2] * (b[1] - b[0]) for b in blocks)
        p_avg = e_out / 24.0
        p_max = max(b[2] for b in blocks)
        e_iron = 24.0 * data["Pi_kW"]
        e_cu = float(exact[1].evalf(12)) - e_iron
        return (
            f"(a) 1日の総電力量 E = {e_out} kWh、平均電力 P_avg = {p_avg:.3f} kW、最大電力 P_max = {p_max} kW より "
            f"日負荷率 = {float(exact[0].evalf(10)):.3f}%。"
            f"(b) 鉄損電力量 = 24 × {data['Pi_kW']} = {e_iron:.2f} kWh、"
            f"各時間帯の皮相負荷比 α_i = P_i / ({data['pf']:.2f} × {data['Sn_kVA']}) を2乗して積分した銅損電力量 = {e_cu:.3f} kWh。"
            f"よって1日の総損失電力量 = {float(exact[1].evalf(10)):.3f} kWh。"
        )
    return ""


def _check_b_rounding_stability(
    family_id: str,
    exact: tuple[s.Expr, ...],
    rows: Sequence[Sequence[str]],
) -> None:
    """Verify part (b) exact value remains strictly nearest to displayed correct under +/- 0.5 ULP."""
    if family_id != "LW_FAC_DEMAND_TRF_B":
        return
    # Verify both parts against half-step rounding perturbation
    for p_idx in (0, 1):
        opts = [float(Fraction(x)) for x in rows[p_idx]]
        c0 = opts[0]
        ex_f = float(exact[p_idx].evalf(30))
        d = 1
        half_step = 0.5 * (10.0 ** (-d))
        for perturbed in (ex_f - half_step, ex_f, ex_f + half_step):
            e0 = abs(perturbed - c0)
            for other in opts[1:]:
                if e0 >= abs(perturbed - other):
                    raise CandidateRejection(
                        "ROUNDING_INSTABILITY",
                        f"part={p_idx + 1}, perturbed={perturbed:.4f}, c0={c0}, other={other}",
                    )


def assert_no_public_leak(view: dict[str, Any], private_record: dict[str, Any]) -> None:
    """Assert that public view contains no answer/rationale/hash/diagnostic fields or SVG answer leaks."""
    forbidden_keys = {"answer", "answers", "correct", "rationale", "rationales", "hash", "diagnostics", "explanation"}
    view_keys = set(view.keys())
    if view_keys & forbidden_keys:
        raise AssertionError(f"forbidden keys in public view: {view_keys & forbidden_keys}")

    serialized = str(view)
    if private_record["hash"] in serialized:
        raise AssertionError("audit hash leaked inside public view")
    for forbidden_token in ("M_DC_", "M_LF_", "M_FAC_", "正答", "誤答", "CANDIDATE_READY", "V_th =", "R_th =", "P_max =", "W_loss"):
        if forbidden_token in serialized:
            raise AssertionError(f"forbidden internal/answer token {forbidden_token!r} leaked in public view")


@dataclass(frozen=True)
class CandidateResult:
    view: dict[str, Any]
    answers: list[int]
    private_record: dict[str, Any]
    attempts: int
    rejection_counts: dict[str, int]


def candidate(
    family_id: str,
    seed: int,
    *,
    max_draws: int = 64,
    fixed_inputs: dict[str, Any] | None = None,
) -> CandidateResult:
    """Deterministic bounded candidate generator for the 3 pilot families in joint_next3_v1."""
    if family_id == "PW_NUC_LWR_CLOZE_A":
        tpl_idx = fixed_inputs.get("template_index") if fixed_inputs else None
        view, answers, priv = generate_pw_nuc_lwr_cloze(seed, template_index=tpl_idx)
        assert_no_public_leak(view, priv)
        return CandidateResult(view=view, answers=answers, private_record=priv, attempts=1, rejection_counts={})

    if family_id not in SPECS:
        raise KeyError(f"unknown joint_next3_v1 family: {family_id}")

    spec = SPECS[family_id]
    rng = Random(f"{family_id}:{PACKAGE_VERSION}:{seed}")
    rejections: Counter[str] = Counter()

    draws = 1 if fixed_inputs is not None else max_draws
    for attempt in range(1, draws + 1):
        data = dict(fixed_inputs) if fixed_inputs is not None else _sample_inputs(family_id, rng)
        try:
            exact = spec.solve(**data)

            rows: list[list[str]] = []
            part_rationales: list[list[dict[str, Any]]] = []
            for p_idx, ex_val in enumerate(exact):
                if family_id == "TH_DC_THV_MAXP_A":
                    pool = generate_dc_thevenin_distractors(data, exact)
                    min_rel, min_abs = 0.05, 0.5
                else:
                    pool = generate_fac_demand_distractors(p_idx, data, exact)
                    min_rel = 0.04 if p_idx == 0 else 0.05
                    min_abs = 2.0 if p_idx == 0 else 3.0

                chosen_4, presented = select_four_distractors(
                    pool,
                    ex_val,
                    rng,
                    digits=spec.part_digits[p_idx],
                    min_rel_margin=min_rel,
                    min_abs_margin=min_abs,
                )
                rows.append(presented)
                part_rationales.append(
                    [
                        {"code": "EXACT", "displayed": presented[0], "rationale": "正答"},
                        *[
                            {"code": c.code, "displayed": lbl, "rationale": c.rationale}
                            for c, lbl in zip(chosen_4, presented[1:], strict=True)
                        ],
                    ]
                )

            _check_b_rounding_stability(family_id, exact, rows)

            if family_id == "TH_DC_THV_MAXP_A":
                _, svg = render_dc_thevenin_svg(data)
            else:
                _, svg = render_daily_load_curve_svg(data)

            parts_view: list[dict[str, Any]] = []
            answers: list[int] = []
            diagnostics: list[dict[str, Any]] = []

            for p_idx, (prompt, unit, row, rats) in enumerate(
                zip(spec.prompts, spec.units, rows, part_rationales, strict=True), start=1
            ):
                num_vals = [float(Decimal(x)) for x in row]
                sorted_rank = sorted(num_vals).index(num_vals[0])

                order = [0, 1, 2, 3, 4]
                rng.shuffle(order)
                correct_pos_1based = order.index(0) + 1
                answers.append(correct_pos_1based)

                shuffled_choices = [
                    {"text": f"{row[idx]} {unit}".strip(), "math": None}
                    for idx in order
                ]
                parts_view.append(
                    {
                        "number": p_idx,
                        "prompt": prompt,
                        "columns": None,
                        "choices": shuffled_choices,
                    }
                )
                diagnostics.append(
                    {
                        "part": p_idx,
                        "exact_float": float(exact[p_idx - 1].evalf(20)),
                        "displayed_correct": row[0],
                        "sorted_rank_0based": sorted_rank,
                        "display_position_1based": correct_pos_1based,
                        "distractors": [rats[idx] for idx in order],
                    }
                )

            view: dict[str, Any] = {
                "stem": _build_stem(family_id, data),
                "figure": svg,
                "parts": parts_view,
            }
            audit_hash = digest_next3_v1(family_id, seed, data, view)
            private_record: dict[str, Any] = {
                "family": family_id,
                "subject": spec.subject,
                "topic": spec.topic,
                "version": PACKAGE_VERSION,
                "seed": seed,
                "hash": audit_hash,
                "inputs": data,
                "answer": answers,
                "status": "CANDIDATE_READY",
                "law_dependency": spec.law_dependency,
                "attempts": attempt,
                "rejections": dict(rejections),
                "explanation": _build_private_explanation(family_id, data, exact),
                "diagnostics": diagnostics,
            }
            assert_no_public_leak(view, private_record)
            return CandidateResult(
                view=view,
                answers=answers,
                private_record=private_record,
                attempts=attempt,
                rejection_counts=dict(rejections),
            )
        except CandidateRejection as exc:
            rejections[exc.reason] += 1
            if fixed_inputs is not None:
                raise
            continue
        except ValueError as exc:
            rejections[f"VALUE_ERROR:{type(exc).__name__}"] += 1
            if fixed_inputs is not None:
                raise
            continue

    raise CandidateRejection(
        "MAX_DRAWS_EXCEEDED",
        f"family={family_id}, seed={seed}, draws={max_draws}, rejections={dict(rejections)}",
    )
