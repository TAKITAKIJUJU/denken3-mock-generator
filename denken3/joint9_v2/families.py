"""All 9 joint9-v2 family definitions, SymPy+float dual solvers, and bounded candidate generator.

Drop-in compatible with commit 2728e9a (`04_現行実装インターフェース.txt`):
- Exact family IDs, figure names, input keys, finite value pools, and units
- Explicit target count verification (no silent zip truncation!)
- Replaces mechanical FACTORS multipliers with genuine misconception formulas
- 64-draw bounded search with typed `CandidateRejection` diagnostics
- Strict separation of public `view` (zero answer/provenance leak) vs `private_record`
- Separate `HOLD` / `AUDIT_ONLY` accounting for law families (never `APPROVED`)
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from math import pi, sqrt
from random import Random
from typing import Any

import sympy as s

from .cloze import cloze as generate_cloze
from .compat import (
    CandidateRejection,
    Family,
    digest_v2,
    settle_law,
    stable_second,
)
from .distractors import generate_misconception_pool, select_four_distractors
from .topology import render_figure_with_graph


# ---------------------------------------------------------------------------
# SymPy exact + independent float solvers for all 8 numeric families
# ---------------------------------------------------------------------------

def _solve_mag(N: s.Rational, l_Fe: s.Rational, l_g_mm: s.Rational, S_cm2: s.Rational, mu_r: s.Rational, B: s.Rational) -> tuple[s.Expr, ...]:
    # Note: commit 2728e9a mag solver returns (I,) as the rendered target (1 target, unit "A").
    # Inductance L = N^2 / R_m is also computed separately when needed via `mag_inductance_exact`,
    # preventing silent zip truncation between solver output length and units length.
    mu0 = 4 * s.pi * s.Rational(1, 10**7)
    l_g = l_g_mm * s.Rational(1, 1000)
    I_exact = B * (l_Fe / mu_r + l_g) / (mu0 * N)
    return (I_exact,)


def _indep_mag(N: float, l_Fe: float, l_g_mm: float, S_cm2: float, mu_r: float, B: float) -> tuple[float, ...]:
    mu0 = 4.0 * pi * 1e-7
    l_g = l_g_mm * 1e-3
    return (B * (l_Fe / mu_r + l_g) / (mu0 * N),)


def mag_inductance_exact(N: float, l_Fe: float, l_g_mm: float, S_cm2: float, mu_r: float) -> s.Expr:
    """Optional auxiliary inductance L [H] for diagnostic/extension use without violating 1-target contract."""
    mu0 = 4 * s.pi * s.Rational(1, 10**7)
    n_r = s.Rational(str(N))
    l_fe_r = s.Rational(str(l_Fe))
    l_g_r = s.Rational(str(l_g_mm)) * s.Rational(1, 1000)
    s_r = s.Rational(str(S_cm2)) * s.Rational(1, 10**4)
    mu_r_r = s.Rational(str(mu_r))
    rm = (l_fe_r / mu_r_r + l_g_r) / (mu0 * s_r)
    return (n_r**2) / rm


def _solve_rlc(V: s.Rational, f: s.Rational, R: s.Rational, XL: s.Rational) -> tuple[s.Expr, ...]:
    w = 2 * s.pi * f
    Z2 = R**2 + XL**2
    C_uF = (XL / (w * Z2)) * s.Integer(10**6)
    I_rms = V * R / Z2
    return (C_uF, I_rms)


def _indep_rlc(V: float, f: float, R: float, XL: float) -> tuple[float, ...]:
    w = 2.0 * pi * f
    z2 = R * R + XL * XL
    return ((XL / (w * z2)) * 1e6, V * R / z2)


def _solve_bjt(
    Vcc: s.Rational,
    R1_k: s.Rational,
    R2_k: s.Rational,
    Rc_k: s.Rational,
    Re_k: s.Rational,
    RL_k: s.Rational,
    hfe: s.Rational,
    k_hie: s.Rational,
    Vbe: s.Rational,
) -> tuple[s.Expr, ...]:
    Vb = Vcc * R2_k / (R1_k + R2_k)
    Ve = Vb - Vbe
    Ic = Ve / Re_k
    Vce = Vcc - Ic * (Rc_k + Re_k)
    if Ic <= 0 or Vce <= s.Rational(1, 2) or Vcc - Ic * Rc_k <= Vb:
        raise CandidateRejection("BJT_OUT_OF_ACTIVE_REGION")
    Rac = (Rc_k * RL_k) / (Rc_k + RL_k)
    hie = k_hie / Ic
    Av = hfe * Rac / hie
    return (Vce, Av)


def _indep_bjt(
    Vcc: float,
    R1_k: float,
    R2_k: float,
    Rc_k: float,
    Re_k: float,
    RL_k: float,
    hfe: float,
    k_hie: float,
    Vbe: float,
) -> tuple[float, ...]:
    # Independent route: divider-node KCL, emitter potential, collector-node KVL, load conductance.
    vb = (Vcc / R1_k) / (1 / R1_k + 1 / R2_k)
    ve = vb - Vbe
    ie = ve / Re_k
    vc = Vcc - ie * Rc_k
    if ie <= 0 or vc - ve <= 0.5 or vc <= vb:
        raise CandidateRejection("BJT_OUT_OF_ACTIVE_REGION")
    return (vc - ve, (hfe * ie / k_hie) / (1 / Rc_k + 1 / RL_k))


def _solve_drop(
    Vr_kV: s.Rational,
    P_kW: s.Rational,
    pf1: s.Rational,
    pf2: s.Rational,
    r: s.Rational,
    x: s.Rational,
    L: s.Rational,
) -> tuple[s.Expr, ...]:
    if not (0 < pf1 < pf2 <= 1):
        raise CandidateRejection("INVALID_LAGGING_COMPENSATION")
    R = r * L
    X = x * L
    sin1 = s.sqrt(1 - pf1**2)
    sin2 = s.sqrt(1 - pf2**2)
    tan1 = sin1 / pf1
    tan2 = sin2 / pf2
    dV = (P_kW / Vr_kV) * (R + X * tan1)
    Qc = P_kW * (tan1 - tan2)
    return (dV, Qc)


def _indep_drop(
    Vr_kV: float,
    P_kW: float,
    pf1: float,
    pf2: float,
    r: float,
    x: float,
    L: float,
) -> tuple[float, ...]:
    # Independent route: line current and apparent-power triangles (lagging/non-overcompensated).
    if not (0 < pf1 < pf2 <= 1):
        raise CandidateRejection("INVALID_LAGGING_COMPENSATION")
    i_line = P_kW / (sqrt(3) * Vr_kV * pf1)
    dv = sqrt(3) * i_line * L * (r * pf1 + x * sqrt(1 - pf1**2))
    q_before = sqrt((P_kW / pf1)**2 - P_kW**2)
    q_after = sqrt(max(0.0, (P_kW / pf2)**2 - P_kW**2))
    return (dv, q_before - q_after)


def _solve_sharing(Sa: s.Rational, pZa: s.Rational, Sb: s.Rational, pZb: s.Rational, pf: s.Rational) -> tuple[s.Expr, ...]:
    s_a_lim = Sa + Sb * (pZa / pZb)
    s_b_lim = Sb + Sa * (pZb / pZa)
    s_max = s_a_lim if s_a_lim <= s_b_lim else s_b_lim
    p_max = s_max * pf
    return (s_max, p_max)


def _indep_sharing(Sa: float, pZa: float, Sb: float, pZb: float, pf: float) -> tuple[float, ...]:
    s_max = min(Sa + Sb * (pZa / pZb), Sb + Sa * (pZb / pZa))
    return (s_max, s_max * pf)


def _solve_fuel(
    Pg_MW: s.Rational,
    aux_pct: s.Rational,
    eta_B: s.Rational,
    eta_T: s.Rational,
    eta_G: s.Rational,
    H: s.Rational,
    h: s.Rational,
) -> tuple[s.Expr, ...]:
    # Pg_MW is generator-end output (発電端出力); aux_pct is an intentional exam distractor condition.
    # 1 MWh = 3600 MJ; H [MJ/kg] = 1000*H [MJ/t]
    fuel_t = (Pg_MW * h * 3600) / (eta_B * eta_T * eta_G * H * 1000)
    return (fuel_t,)


def _indep_fuel(
    Pg_MW: float,
    aux_pct: float,
    eta_B: float,
    eta_T: float,
    eta_G: float,
    H: float,
    h: float,
) -> tuple[float, ...]:
    return ((Pg_MW * h * 3600.0) / (eta_B * eta_T * eta_G * H * 1000.0),)


def _solve_ground(Vn_kV: s.Rational, f: s.Rational, C_uF: s.Rational, trip_s: s.Rational) -> tuple[s.Expr, ...]:
    # Theoretical capacitance model (explicitly HOLD; NOT Interpretation Art. 17 Table 17-2)
    w = 2 * s.pi * f
    Ig = s.sqrt(3) * w * (C_uF * s.Rational(1, 10**6)) * (Vn_kV * 1000)
    v_lim = s.Integer(600 if trip_s <= 1 else (300 if trip_s <= 2 else 150))
    Rb = v_lim / Ig
    return (Ig, Rb)


def _indep_ground(Vn_kV: float, f: float, C_uF: float, trip_s: float) -> tuple[float, ...]:
    ig = sqrt(3.0) * 2.0 * pi * f * (C_uF * 1e-6) * (Vn_kV * 1000.0)
    v_lim = 600.0 if trip_s <= 1.0 else (300.0 if trip_s <= 2.0 else 150.0)
    return (ig, v_lim / ig)


def _solve_withstand(Vn_kV: s.Rational, f: s.Rational, C_total_uF: s.Rational, Q_comp_kvar: s.Rational) -> tuple[s.Expr, ...]:
    # Interpretation Art. 1 Table 1-1 (1.15/1.1) & Art. 15 Table 15-1 (1.5x); HOLD pending independent audit
    Vt = (Vn_kV * 1000) * s.Rational(115, 110) * s.Rational(3, 2)
    w = 2 * s.pi * f
    Ic = w * (C_total_uF * s.Rational(1, 10**6)) * Vt
    S_src = abs(Vt * Ic / 1000 - Q_comp_kvar)
    return (Ic, S_src)


def _indep_withstand(Vn_kV: float, f: float, C_total_uF: float, Q_comp_kvar: float) -> tuple[float, ...]:
    vt = (Vn_kV * 1000.0) * (1.15 / 1.1) * 1.5
    ic = 2.0 * pi * f * (C_total_uF * 1e-6) * vt
    return (ic, abs(vt * ic / 1000.0 - Q_comp_kvar))


# ---------------------------------------------------------------------------
# Commit 2728e9a compatible SPECS registry (8 numeric families)
# ---------------------------------------------------------------------------

SPECS: dict[str, Family] = {
    "TH_MAG_GAP_IND_A": Family(
        family_id="TH_MAG_GAP_IND_A",
        solver=_solve_mag,
        independent=_indep_mag,
        units=("A",),
        keys=("N", "l_Fe", "l_g_mm", "S_cm2", "mu_r", "B"),
        values=((400, 500, 250), (0.5, 0.4, 0.6), (2, 1, 3), (10, 12, 8), (1000, 800, 1200), (0.8, 0.6, 0.5)),
        stem=(
            "巻数 {N} 回、鉄心の磁路長 {l_Fe} m、断面積 {S_cm2} cm²、比透磁率 {mu_r}、空隙長 {l_g_mm} mm。"
            "空隙の磁束密度を {B} T とする。漏れ・端効果は無視し、μ₀＝4π×10⁻⁷ H/m とする。"
        ),
        prompts=("必要な直流電流の最近値を選べ。",),
        figure="mag",
        law_status="NONE",
    ),
    "TH_AC_RLC_RES_B": Family(
        family_id="TH_AC_RLC_RES_B",
        solver=_solve_rlc,
        independent=_indep_rlc,
        units=("μF", "A"),
        keys=("V", "f", "R", "XL"),
        values=((100, 200), (50, 60), (6, 9, 12), (8, 12, 16)),
        stem=(
            "実効電圧 {V} V、周波数 {f} Hz の交流電源に、抵抗 {R} Ω と誘導リアクタンス {XL} Ω の直列枝を接続し、"
            "これに並列に理想コンデンサ C を接続する。"
        ),
        prompts=(
            "(a) 入力力率が1となる容量の最近値を選べ。",
            "(b) 同じ状態で電源から流れる実効電流の最近値を選べ。",
        ),
        figure="rlc",
        law_status="NONE",
    ),
    "TH_BJT_BIAS_AMP_B": Family(
        family_id="TH_BJT_BIAS_AMP_B",
        solver=_solve_bjt,
        independent=_indep_bjt,
        units=("V", ""),
        keys=("Vcc", "R1_k", "R2_k", "Rc_k", "Re_k", "RL_k", "hfe", "k_hie", "Vbe"),
        values=((12, 15), (30, 40), (10, 12), (2, 2.4), (1, 1.2), (2.8, 4), (80, 100), (2, 2.5), (0.7,)),
        stem=(
            "電流帰還バイアスの共通エミッタ回路。電源 {Vcc} V、分圧抵抗は上側 {R1_k} kΩ・下側 {R2_k} kΩ、"
            "コレクタ抵抗 {Rc_k} kΩ、エミッタ抵抗 {Re_k} kΩ、交流負荷 {RL_k} kΩ。V_BE＝{Vbe} V。"
            "直流でベース電流を無視し、交流で電源を接地、結合・バイパス容量を短絡、出力抵抗を無限大とする。"
            "入力はベース端子の交流電圧。トランジスタは能動領域で動作し、小信号電流増幅率は {hfe} とする。バイアス抵抗を含まないトランジスタ単体のベース・エミッタ間小信号抵抗 rπ は {k_hie}/I_C kΩ（I_C は mA）。"
        ),
        prompts=(
            "(a) 無信号時のコレクタ・エミッタ間電圧の最近値を選べ。",
            "(b) 出力電圧と入力電圧の振幅比の最近値を選べ。",
        ),
        figure="bjt",
        law_status="NONE",
    ),
    "PW_DIST_VDROP_PF_B": Family(
        family_id="PW_DIST_VDROP_PF_B",
        solver=_solve_drop,
        independent=_indep_drop,
        units=("V", "kvar"),
        keys=("Vr_kV", "P_kW", "pf1", "pf2", "r", "x", "L"),
        values=((6.6,), (528, 660, 990), (0.75, 0.8), (0.95, 0.96, 1), (0.3, 0.4), (0.35, 0.4), (3, 4, 5)),
        stem=(
            "平衡三相3線式、受電端線間電圧 {Vr_kV} kV、有効電力（三相合計）{P_kW} kW、遅れ力率 {pf1}。"
            "線路長 {L} km、1線1 km当たり R＝{r} Ω、X＝{x} Ω。並列進相設備で受電端総合力率を {pf2} とする。ただし過補償は行わず、補償後も遅れ力率又は力率1とする。図は単線結線図である。"
            "受電端電圧と負荷有効電力は一定とし、電圧降下は受電端電圧と同相の成分で近似する。"
        ),
        prompts=(
            "(a) 補償前の線間電圧降下の最近値を選べ。",
            "(b) 必要な三相合計進相容量の最近値を選べ。",
        ),
        figure="drop",
        law_status="NONE",
    ),
    "PW_SUB_TRF_PAR_B": Family(
        family_id="PW_SUB_TRF_PAR_B",
        solver=_solve_sharing,
        independent=_indep_sharing,
        units=("kVA", "kW"),
        keys=("Sa", "pZa", "Sb", "pZb", "pf"),
        values=((500, 600, 1000), (4, 4.5, 5), (300, 400, 500), (4, 6), (0.8, 0.85, 0.9)),
        stem=(
            "同じ二次母線に二台の三相変圧器を並列接続。容量は A＝{Sa} kVA・B＝{Sb} kVA。"
            "各自容量ベースの短絡インピーダンスは A＝{pZa} %・B＝{pZb} %。"
            "電圧比、極性、位相差、X/R は同じ。負荷力率は {pf}。"
        ),
        prompts=(
            "(a) いずれも定格を超えない最大の合計皮相電力の最近値を選べ。",
            "(b) 同じ負荷状態の有効電力の最近値を選べ。",
        ),
        figure="sharing",
        law_status="NONE",
    ),
    "PW_THERM_EFF_FUEL_A": Family(
        family_id="PW_THERM_EFF_FUEL_A",
        solver=_solve_fuel,
        independent=_indep_fuel,
        units=("t",),
        keys=("Pg_MW", "aux_pct", "eta_B", "eta_T", "eta_G", "H", "h"),
        values=((500, 600, 700), (3.5, 4, 5), (0.88, 0.9, 0.91), (0.45, 0.46, 0.47), (0.98, 0.99), (26, 42, 54), (1, 24)),
        stem=(
            "発電端出力 {Pg_MW} MW、所内率 {aux_pct} %。ボイラからタービン、発電機までの効率は順に "
            "{eta_B}、{eta_T}、{eta_G}。発熱量 {H} MJ/kg の燃料を用い、{h} 時間運転する。"
            "効率は各段の入口に対する出口の比とする。"
        ),
        prompts=("燃料消費質量の最近値を選べ。",),
        figure="fuel",
        law_status="NONE",
    ),
    "LW_TECH_BGROUND_B": Family(
        family_id="LW_TECH_BGROUND_B",
        solver=_solve_ground,
        independent=_indep_ground,
        units=("A", "Ω"),
        keys=("Vn_kV", "f", "C_uF", "trip_s"),
        values=((6.6,), (50, 60), (1.39, 1.7, 2.22), (0.5, 1.5, 3)),
        stem=(
            "HOLD・理論対地容量モデル（電気設備技術基準の解釈第17条17-2表のこう長算定式とは別枠）。"
            "非接地三相3線、公称線間電圧 {Vn_kV} kV、{f} Hz、1線あたり対地容量 {C_uF} μF。"
            "完全1線地絡とする。後段の仮定では遮断 {trip_s} 秒、限度電位を1秒以下600 V、"
            "1秒超2秒以下300 V、その他150 Vとし、電流の切上げを行わない。"
        ),
        prompts=(
            "(a) 容量性の地絡電流の最近値を選べ。",
            "(b) この仮定で電位限度を守る抵抗上限の最近値を選べ。",
        ),
        figure="ground",
        law_status="HOLD",
    ),
    "LW_TECH_WITHSTAND_B": Family(
        family_id="LW_TECH_WITHSTAND_B",
        solver=_solve_withstand,
        independent=_indep_withstand,
        units=("A", "kVA"),
        keys=("Vn_kV", "f", "C_total_uF", "Q_comp_kvar"),
        values=((6.6,), (50, 60), (0.45, 0.6, 0.8), (0, 5, 10)),
        stem=(
            "HOLD・条項適用独立監査待ち。公称電圧 {Vn_kV} kV、最大使用電圧を公称値の1.15/1.1倍、"
            "試験電圧をその1.5倍とする（解釈第1条1-1表・第15条15-1表参照）。{f} Hz、"
            "三線一括対地容量 {C_total_uF} μF。補償リアクトルの容量は試験電圧で {Q_comp_kvar} kvar。損失は無視する。"
        ),
        prompts=(
            "(a) ケーブル側充電電流の最近値を選べ。",
            "(b) 補償を差し引いた試験電源容量の最近値を選べ。",
        ),
        figure="withstand",
        law_status="HOLD",
    ),
}

ALL_FAMILY_IDS: tuple[str, ...] = tuple(SPECS.keys()) + ("LW_BIZ_FACILITY_CLOZE_A",)


@dataclass(frozen=True)
class CandidateResult:
    """Result bundle separating public blind `view` from `private_record`."""

    view: dict[str, Any]
    answers: list[int]
    private_record: dict[str, Any]
    attempts: int
    rejection_counts: dict[str, int]


def _check_domain_invariants(family: Family, data: dict[str, Any], exact: tuple[s.Expr, ...]) -> None:
    """Enforce physical and exam-validity domain invariants before distractor selection."""
    if len(exact) != len(family.units) or len(exact) != len(family.prompts):
        raise CandidateRejection(
            "TARGET_COUNT_MISMATCH",
            f"exact={len(exact)}, units={len(family.units)}, prompts={len(family.prompts)}",
        )

    if family.figure == "bjt":
        vce_f = float(exact[0].evalf(40))
        vcc_f = float(data["Vcc"])
        if not (0.5 < vce_f < vcc_f - 0.5):
            raise CandidateRejection("BJT_OUT_OF_ACTIVE_REGION", f"Vce={vce_f:.3f} V")

    if family.figure == "withstand":
        vn = float(data["Vn_kV"]) * 1000.0
        vt = vn * (1.15 / 1.1) * 1.5
        ic = float(exact[0].evalf(40))
        s_cable = vt * ic / 1000.0
        q_comp = float(data["Q_comp_kvar"])
        # Reject over-compensation (Q_comp >= S_cable) or near-cancellation (< 2 kVA)
        if q_comp >= s_cable or (s_cable - q_comp) < 2.0:
            raise CandidateRejection(
                "WITHSTAND_OVER_OR_NEAR_COMPENSATION",
                f"S_cable={s_cable:.3f} kVA, Q_comp={q_comp:.3f} kvar",
            )


def _format_choice_text(num_str: str, unit: str) -> str:
    return f"{num_str} {unit}".strip() if unit else num_str


def candidate(
    name: str,
    seed: int,
    *,
    max_draws: int = 64,
    reference_date: str = "2026-04-01",
    evidence_verified: bool = False,
) -> CandidateResult:
    """Commit 2728e9a compatible bounded candidate generator for all 9 families."""
    if name == "LW_BIZ_FACILITY_CLOZE_A":
        view, answers, priv = generate_cloze(
            seed, reference_date=reference_date, evidence_verified=evidence_verified
        )
        return CandidateResult(
            view=view,
            answers=answers,
            private_record=priv,
            attempts=1,
            rejection_counts={},
        )

    if name not in SPECS:
        raise KeyError(f"unknown family: {name}")

    family = SPECS[name]
    rng = Random(f"{name}:{seed}")
    rejections: Counter[str] = Counter()

    for attempt in range(1, max_draws + 1):
        data = {k: rng.choice(vals) for k, vals in zip(family.keys, family.values, strict=True)}
        try:
            exact = family.solve(**data)
            _check_domain_invariants(family, data, exact)

            rows: list[list[str]] = []
            part_rationales: list[list[dict[str, Any]]] = []
            for p_idx, ex_val in enumerate(exact):
                pool = generate_misconception_pool(family.figure, p_idx, data, exact)
                chosen_4, presented = select_four_distractors(pool, ex_val, rng)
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

            # Enforce B-problem intermediate rounding interval propagation
            stable_second(family.figure, data, exact, rows)

            # Build and validate declarative circuit/system topology graph + SVG
            _, svg = render_figure_with_graph(family.figure, data)

            # Shuffle choice positions using the same rng; compute sorted-rank & display-position metrics
            parts_view: list[dict[str, Any]] = []
            answers: list[int] = []
            diagnostics: list[dict[str, Any]] = []

            for p_idx, (prompt, unit, row, rats) in enumerate(
                zip(family.prompts, family.units, rows, part_rationales, strict=True), start=1
            ):
                # Compute numerical sorted rank of correct answer (0=smallest .. 4=largest)
                num_vals = [float(x) for x in row]
                correct_val = num_vals[0]
                sorted_rank = sorted(num_vals).index(correct_val)

                order = [0, 1, 2, 3, 4]
                rng.shuffle(order)
                correct_pos_1based = order.index(0) + 1
                answers.append(correct_pos_1based)

                shuffled_choices = [
                    {"text": _format_choice_text(row[idx], unit), "math": None}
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

            # Public view MUST NEVER include answer-bearing fields, rationales, or diagnostics
            view: dict[str, Any] = {
                "stem": family.stem.format(**data),
                "figure": svg,
                "parts": parts_view,
            }

            if family.law_status == "HOLD":
                citation = (
                    "電気設備技術基準の解釈第17条（理論対地容量モデル・HOLD）"
                    if family.figure == "ground"
                    else "電気設備技術基準の解釈第1条1-1表・第15条15-1表（HOLD）"
                )
                status = settle_law(reference_date, citation, evidence_verified=evidence_verified)
            else:
                status = "CANDIDATE_READY"

            private_record: dict[str, Any] = {
                "family": name,
                "version": "joint9-v2",
                "seed": seed,
                "hash": digest_v2(name, seed, view),
                "inputs": data,
                "answer": answers,
                "status": status,
                "attempts": attempt,
                "rejections": dict(rejections),
                "diagnostics": diagnostics,
            }
            return CandidateResult(
                view=view,
                answers=answers,
                private_record=private_record,
                attempts=attempt,
                rejection_counts=dict(rejections),
            )
        except CandidateRejection as exc:
            rejections[exc.reason] += 1
            continue
        except ValueError as exc:
            rejections[f"VALUE_ERROR:{type(exc).__name__}"] += 1
            continue

    raise CandidateRejection(
        "MAX_DRAWS_EXCEEDED",
        f"family={name}, seed={seed}, draws={max_draws}, rejections={dict(rejections)}",
    )
