"""Misconception-driven distractor generators for numeric families in joint_next3_v1.

Strictly avoids mechanical multiplier padding; every distractor originates from
an explicit electrical engineering misconception or intermediate-formula error.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from random import Random
from typing import Any, Sequence

import sympy as s

from .core import CandidateRejection, labels_with_margin


@dataclass(frozen=True)
class MisconceptionCandidate:
    code: str
    value: s.Expr
    rationale: str


def _rat(v: Any) -> s.Rational:
    return s.Rational(str(v))


def _dedup_pool(
    exact: s.Expr,
    raw: Sequence[MisconceptionCandidate],
    *,
    min_rel_diff: float = 0.03,
    min_abs_diff: float = 0.0,
) -> list[MisconceptionCandidate]:
    exact_f = float(exact.evalf(40))
    out: list[MisconceptionCandidate] = []
    seen: list[float] = []
    for cand in raw:
        try:
            vf = float(cand.value.evalf(40))
        except Exception:
            continue
        if not isfinite(vf) or vf <= 0 or vf >= 1e9:
            continue
        if abs(vf - exact_f) < max(min_abs_diff, min_rel_diff * max(abs(vf), abs(exact_f))):
            continue
        if any(abs(vf - sv) < max(min_abs_diff * 0.5, 0.02 * max(abs(vf), abs(sv))) for sv in seen):
            continue
        seen.append(vf)
        out.append(cand)
    return out


def generate_dc_thevenin_distractors(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    """Generate genuine circuit-analysis misconceptions for TH_DC_THV_MAXP_A."""
    e1 = _rat(data["E1"])
    e2 = _rat(data["E2"])
    r1 = _rat(data["R1"])
    r2 = _rat(data["R2"])
    r3 = _rat(data["R3"])

    g_all = s.Rational(1, 1) / r1 + s.Rational(1, 1) / r2 + s.Rational(1, 1) / r3
    r_th = s.Rational(1, 1) / g_all
    v_th = (e1 / r1 + e2 / r2) / g_all

    g_12 = s.Rational(1, 1) / r1 + s.Rational(1, 1) / r2
    r_12 = s.Rational(1, 1) / g_12
    v_12 = (e1 / r1 + e2 / r2) / g_12

    v_flip = (e1 / r1 - e2 / r2) / g_all
    v_avg = (e1 + e2) / 2
    v_abs_avg = (abs(e1) + abs(e2)) / 2

    raw = [
        MisconceptionCandidate(
            "M_DC_FORGET_FACTOR4",
            (v_th**2) / r_th,
            "最大電力整合時の係数1/4を忘れ、開放電圧V_thの全額がR_Lに加わるものとして V_th²/R_th を計算した誤り。",
        ),
        MisconceptionCandidate(
            "M_DC_FACTOR2_TOTAL_POWER",
            (v_th**2) / (2 * r_th),
            "等価電源が供給する全電力 V_th²/(2R_th)（内部抵抗と負荷の合計消費電力）をR_L単独の消費電力と取り違えた誤り。",
        ),
        MisconceptionCandidate(
            "M_DC_OMIT_R3_IN_RTH",
            (v_th**2) / (4 * r_12),
            "等価内部抵抗R_thの算出時に並列固定抵抗R₃を含め忘れ、R₁∥R₂のみをR_thとした誤り。",
        ),
        MisconceptionCandidate(
            "M_DC_OMIT_R3_BOTH",
            (v_12**2) / (4 * r_12),
            "並列固定抵抗R₃の存在をV_th・R_thの両方で無視し、2電源とR₁・R₂のみで最大電力を求めた誤り。",
        ),
        MisconceptionCandidate(
            "M_DC_WRONG_E2_POLARITY",
            (v_flip**2) / (4 * r_th),
            "図中の電源E₂の極性（＋/−の向き）を逆向きに読み違えて開放電圧を算出した誤り。",
        ),
        MisconceptionCandidate(
            "M_DC_NO_R3_IN_VTH_ONLY",
            (v_12**2) / (4 * r_th),
            "R_thにはR₃を含めたが、開放電圧V_thの算出時にR₃による分圧（コンダクタンス1/R₃）を落とした誤り。",
        ),
        MisconceptionCandidate(
            "M_DC_RL_EQUALS_R3",
            (v_th * r3 / (r_th + r3)) ** 2 / r3,
            "最大電力条件をR_L＝R_thではなくR_L＝R₃と誤認してR_L消費電力を算出した誤り。",
        ),
        MisconceptionCandidate(
            "M_DC_SIMPLE_AVG_VTH",
            (v_avg**2) / (4 * r_th),
            "コンダクタンス重み付けを行わず、単純平均 (E₁+E₂)/2 を開放電圧V_thとした誤り。",
        ),
        MisconceptionCandidate(
            "M_DC_ABS_AVG_VTH",
            (v_abs_avg**2) / (4 * r_th),
            "極性と抵抗比を無視して (|E₁|+|E₂|)/2 を開放電圧V_thとした誤り。",
        ),
    ]
    return _dedup_pool(exact[0], raw, min_rel_diff=0.05)


def generate_fac_demand_distractors(
    part_idx: int,
    data: dict[str, Any],
    exact: tuple[s.Expr, ...],
) -> list[MisconceptionCandidate]:
    """Generate genuine facility-management misconceptions for LW_FAC_DEMAND_TRF_B."""
    sn = _rat(data["Sn_kVA"])
    pf = _rat(data["pf"])
    pi_kw = _rat(data["Pi_kW"])
    pc_kw = _rat(data["Pc_full_kW"])
    blocks = [(_rat(b[0]), _rat(b[1]), _rat(b[2])) for b in data["blocks"]]

    e_out = sum(p * (t1 - t0) for t0, t1, p in blocks)
    p_avg = e_out / 24
    p_max = max(p for _, _, p in blocks)
    p_min = min(p for _, _, p in blocks)

    if part_idx == 0:
        # Part (a): Daily load factor LF [%]
        lf_exact = exact[0]
        p_rms = s.sqrt(sum((p**2) * (t1 - t0) for t0, t1, p in blocks) / 24)
        distinct_p = sorted({p for _, _, p in blocks})
        unweighted_blocks_mean = sum(p for _, _, p in blocks) / len(blocks)
        distinct_levels_mean = sum(distinct_p) / len(distinct_p)
        h_min = sum((t1 - t0) for t0, t1, p in blocks if p == p_min)
        e_no_min = e_out - p_min * h_min

        raw = [
            MisconceptionCandidate(
                "M_LF_DENOM_SN",
                (p_avg / sn) * 100,
                "日負荷率の分母を最大有効電力P_maxではなく変圧器定格容量S_n [kVA]とした誤り。",
            ),
            MisconceptionCandidate(
                "M_LF_MUL_PF",
                lf_exact * pf,
                "有効電力比に不要な力率cosθを掛けてしまった誤り。",
            ),
            MisconceptionCandidate(
                "M_LF_DIV_PF",
                lf_exact / pf,
                "最大電力または平均電力の片方だけを力率cosθで割ってしまった誤り。",
            ),
            MisconceptionCandidate(
                "M_LF_RMS_OVER_MAX",
                (p_rms / p_max) * 100,
                "1日の平均電力ではなく二乗平均平方根（実効値相当）を最大電力で割った誤り。",
            ),
            MisconceptionCandidate(
                "M_LF_MIDPOINT_MIN_MAX",
                ((p_max + p_min) / (2 * p_max)) * 100,
                "各時間帯の継続時間を無視し、最大電力と最小電力の単純平均を平均電力とした誤り。",
            ),
            MisconceptionCandidate(
                "M_LF_UNWEIGHTED_BLOCKS",
                (unweighted_blocks_mean / p_max) * 100,
                "時間帯幅の違いを無視し、各区間の電力を等重み平均した誤り。",
            ),
            MisconceptionCandidate(
                "M_LF_DISTINCT_LEVELS",
                (distinct_levels_mean / p_max) * 100,
                "出現した電力水準の単純平均を平均電力と誤認した誤り。",
            ),
            MisconceptionCandidate(
                "M_LF_OMIT_MIN_BLOCK",
                (e_no_min / (24 * p_max)) * 100,
                "最小負荷時間帯（夜間軽負荷）の電力量を合算し忘れた誤り。",
            ),
        ]
        # Keep all LF distractors physically plausible in (10%, 98%)
        filtered = [c for c in raw if 10.0 < float(c.value.evalf(20)) < 98.0]
        return _dedup_pool(lf_exact, filtered, min_rel_diff=0.04, min_abs_diff=2.0)

    # Part (b): 24-hour total transformer loss W_loss [kWh]
    e_iron = 24 * pi_kw
    e_cu = sum(pc_kw * ((p / (pf * sn)) ** 2) * (t1 - t0) for t0, t1, p in blocks)
    e_cu_no_pf = sum(pc_kw * ((p / sn) ** 2) * (t1 - t0) for t0, t1, p in blocks)
    e_cu_linear = sum(pc_kw * (p / (pf * sn)) * (t1 - t0) for t0, t1, p in blocks)
    e_cu_avg_const = 24 * pc_kw * ((p_avg / (pf * sn)) ** 2)
    e_cu_mul_pf = sum(pc_kw * ((p * pf / sn) ** 2) * (t1 - t0) for t0, t1, p in blocks)

    raw_b = [
        MisconceptionCandidate(
            "M_FAC_FORGET_PF_IN_COPPER",
            e_iron + e_cu_no_pf,
            "銅損の負荷率比で力率cosθによる除算を忘れ、(P/S_n)²を用いた誤り。",
        ),
        MisconceptionCandidate(
            "M_FAC_LINEAR_COPPER",
            e_iron + e_cu_linear,
            "銅損が負荷比の2乗に比例することを忘れ、1乗比例として算出した誤り。",
        ),
        MisconceptionCandidate(
            "M_FAC_CONST_COPPER",
            24 * (pi_kw + pc_kw),
            "銅損も鉄損と同様に24時間つねに全負荷相当で発生するものとして算出した誤り。",
        ),
        MisconceptionCandidate(
            "M_FAC_OMIT_IRON",
            e_cu,
            "24時間発生する鉄損電力量（24P_i）の加算を忘れ、銅損電力量のみを答えた誤り。",
        ),
        MisconceptionCandidate(
            "M_FAC_USE_AVG_LOAD_SQUARED",
            e_iron + e_cu_avg_const,
            "(a)で求めた1日平均電力が24時間一定に流れたものとして銅損を計算した誤り（2乗平均と平均の2乗の混同）。",
        ),
        MisconceptionCandidate(
            "M_FAC_MUL_PF_INSTEAD_DIV",
            e_iron + e_cu_mul_pf,
            "皮相電力換算で力率cosθを割るべきところを掛けてしまった誤り。",
        ),
        MisconceptionCandidate(
            "M_FAC_FORGET_24H_IRON",
            pi_kw + e_cu,
            "鉄損P_i [kW]に24時間を掛け忘れ、1時間分だけを加算した誤り。",
        ),
    ]
    return _dedup_pool(exact[1], raw_b, min_rel_diff=0.05, min_abs_diff=3.0)


def select_four_distractors(
    pool: Sequence[MisconceptionCandidate],
    exact: s.Expr,
    rng: Random,
    *,
    digits: int | None = None,
    min_rel_margin: float = 0.04,
    min_abs_margin: float = 0.0,
    max_attempts: int = 40,
) -> tuple[list[MisconceptionCandidate], list[str]]:
    """Deterministically select 4 distinct, well-separated misconceptions."""
    if len(pool) < 4:
        raise CandidateRejection("INSUFFICIENT_MISCONCEPTION_POOL", f"only {len(pool)} candidates")
    pool_list = list(pool)
    last_err: Exception | None = None
    for _ in range(max_attempts):
        chosen = rng.sample(pool_list, 4)
        try:
            presented = labels_with_margin(
                exact,
                [c.value for c in chosen],
                digits=digits,
                min_rel_margin=min_rel_margin,
                min_abs_margin=min_abs_margin,
            )
            return chosen, presented
        except CandidateRejection as exc:
            last_err = exc
            continue
    raise CandidateRejection("DISTRACTOR_SELECTION_EXHAUSTED", f"pool={len(pool_list)}, last={last_err}")
