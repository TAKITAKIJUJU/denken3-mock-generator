"""Genuine formula-based misconception distractor generators for all 8 numeric families.

Replaces the mechanical FACTORS multiplier path in commit 2728e9a (`denken3/joint9.py`)
while remaining 100% compatible with:
- `compat.labels(exact, alternatives)` (fixed-decimal nearest-unique check)
- `compat.stable_second(figure, data, exact, rows)` (B-problem interval propagation)
- bounded RNG selection (no fixed sorted rank forcing, no blanket 0.8/1.25 ban)
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from random import Random
from typing import Any, Callable, Sequence

import sympy as s


@dataclass(frozen=True)
class MisconceptionCandidate:
    """A single physically motivated wrong-calculation candidate."""

    code: str
    value: s.Expr
    rationale: str


def _rat(v: Any) -> s.Rational:
    return s.Rational(str(v))


def _pos_finite(expr: s.Expr, *, min_val: float = 1e-9, max_val: float = 1e12) -> bool:
    try:
        val = float(expr.evalf(40))
    except Exception:
        return False
    return isfinite(val) and min_val < val < max_val


def _dedup_and_filter(
    exact: s.Expr,
    raw: Sequence[MisconceptionCandidate],
    *,
    min_rel_diff: float = 1e-4,
    min_val: float = 1e-9,
    max_val: float = 1e12,
) -> list[MisconceptionCandidate]:
    exact_f = float(exact.evalf(40))
    out: list[MisconceptionCandidate] = []
    seen_vals: list[float] = []
    for c in raw:
        if not _pos_finite(c.value, min_val=min_val, max_val=max_val):
            continue
        vf = float(c.value.evalf(40))
        if abs(vf - exact_f) <= max(1e-9, min_rel_diff * abs(exact_f)):
            continue
        if any(abs(vf - sv) <= max(1e-9, 1e-4 * max(abs(vf), abs(sv))) for sv in seen_vals):
            continue
        seen_vals.append(vf)
        out.append(c)
    return out


# ---------------------------------------------------------------------------
# 1. TH_MAG_GAP_IND_A (mag) -> part 0: I [A]
# ---------------------------------------------------------------------------

def _mag_part0(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    N = _rat(data["N"])
    l_Fe = _rat(data["l_Fe"])
    l_g = _rat(data["l_g_mm"]) * s.Rational(1, 1000)
    mu_r = _rat(data["mu_r"])
    B = _rat(data["B"])
    mu0 = 4 * s.pi * s.Rational(1, 10**7)
    base = B / (mu0 * N)
    fe_eq = l_Fe / mu_r

    raw = [
        MisconceptionCandidate("omit_core_reluctance", base * l_g, "鉄心の磁気抵抗 l_Fe/μ_r を無視"),
        MisconceptionCandidate("omit_air_gap", base * fe_eq, "空隙の磁気抵抗 l_g を無視"),
        MisconceptionCandidate("mu_r_applied_to_gap", base * (l_Fe + l_g) / mu_r, "空隙長にも比透磁率 μ_r を適用"),
        MisconceptionCandidate("parallel_reluctance", base * (fe_eq * l_g) / (fe_eq + l_g), "鉄心と空隙の磁気抵抗を並列合成と誤認"),
        MisconceptionCandidate("subtract_core_from_gap", base * abs(l_g - fe_eq), "起磁力の和を差と誤算"),
        MisconceptionCandidate("double_gap_misread", base * (fe_eq + 2 * l_g), "空隙が2箇所あると誤認し 2*l_g を使用"),
        MisconceptionCandidate("half_gap_misread", base * (fe_eq + l_g / 2), "空隙長を半分と誤算"),
        MisconceptionCandidate("use_2pi_in_mu0", (B / (2 * s.pi * s.Rational(1, 10**7) * N)) * (fe_eq + l_g), "μ_0=2π×10⁻⁷ と係数を取り違え"),
        MisconceptionCandidate("half_mu_r_error", base * (l_Fe / (mu_r / 2) + l_g), "鉄心比透磁率の係数を 1/2 に誤算"),
        MisconceptionCandidate("one_and_half_gap", base * (fe_eq + s.Rational(3, 2) * l_g), "空隙のフリンジング補正を過大見積"),
    ]
    return _dedup_and_filter(exact[0], raw)


# ---------------------------------------------------------------------------
# 2. TH_AC_RLC_RES_B (rlc) -> part 0: C [μF], part 1: I [A]
# ---------------------------------------------------------------------------

def _rlc_part0(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    f = _rat(data["f"])
    R = _rat(data["R"])
    XL = _rat(data["XL"])
    w = 2 * s.pi * f
    Z2 = R**2 + XL**2
    Z = s.sqrt(Z2)
    scale = s.Integer(10**6)
    other_f = s.Rational(60) if f == 50 else s.Rational(50)

    raw = [
        MisconceptionCandidate("series_resonance_xl", scale / (w * XL), "直列共振式 X_C = X_L を誤用"),
        MisconceptionCandidate("swap_r_and_xl_num", scale * R / (w * Z2), "サセプタンス分子に X_L でなく R を使用"),
        MisconceptionCandidate("linear_sum_sq_denom", scale * XL / (w * (R + XL) ** 2), "分母を R²+X_L² でなく (R+X_L)² と誤算"),
        MisconceptionCandidate("impedance_mag_resonance", scale / (w * Z), "X_C = √(R²+X_L²) と誤認"),
        MisconceptionCandidate("omit_2_in_omega", scale * XL / (s.pi * f * Z2), "ω = πf と 2 を欠落"),
        MisconceptionCandidate("double_omega", scale * XL / (4 * s.pi * f * Z2), "ω = 4πf と係数を倍増"),
        MisconceptionCandidate("use_r_only_xc", scale / (w * R), "X_C = R と取り違え"),
        MisconceptionCandidate("use_sum_r_xl_xc", scale / (w * (R + XL)), "X_C = R + X_L と誤算"),
        MisconceptionCandidate("wrong_freq_50_60", scale * XL / (2 * s.pi * other_f * Z2), "電源周波数 50 Hz / 60 Hz を取り違え"),
        MisconceptionCandidate("double_xl2_denom", scale * XL / (w * (R**2 + 2 * XL**2)), "分母リアクタンス項を 2X_L² と誤算"),
    ]
    return _dedup_and_filter(exact[0], raw)


def _rlc_part1(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    V = _rat(data["V"])
    R = _rat(data["R"])
    XL = _rat(data["XL"])
    Z2 = R**2 + XL**2
    Z = s.sqrt(Z2)

    raw = [
        MisconceptionCandidate("v_over_r", V / R, "共振時インピーダンスを R 単独と誤認"),
        MisconceptionCandidate("rl_branch_current", V / Z, "RL枝電流 V/√(R²+X_L²) を電源電流と混同"),
        MisconceptionCandidate("v_over_xl", V / XL, "誘導枝リアクタンスのみで除算"),
        MisconceptionCandidate("v_over_r_plus_xl", V / (R + XL), "インピーダンスを R+X_L と代数加算"),
        MisconceptionCandidate("cap_branch_current", V * XL / Z2, "コンデンサ電流 I_C を電源電流と混同"),
        MisconceptionCandidate("linear_sum_sq_denom", V * R / (R + XL) ** 2, "分母を (R+X_L)² として計算"),
        MisconceptionCandidate("half_v_over_r", V / (2 * R), "並列等価抵抗を 2R と誤認"),
        MisconceptionCandidate("double_xl2_denom", V * R / (R**2 + 2 * XL**2), "分母を R²+2X_L² と誤算"),
        MisconceptionCandidate("v_over_sqrt2_z", V / (s.sqrt(2) * Z), "実効値換算 √2 を余計に除算"),
    ]
    return _dedup_and_filter(exact[1], raw)


# ---------------------------------------------------------------------------
# 3. TH_BJT_BIAS_AMP_B (bjt) -> part 0: Vce [V], part 1: Av [-]
# ---------------------------------------------------------------------------

def _bjt_part0(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    Vcc = _rat(data["Vcc"])
    R1 = _rat(data["R1_k"])
    R2 = _rat(data["R2_k"])
    Rc = _rat(data["Rc_k"])
    Re = _rat(data["Re_k"])
    RL = _rat(data["RL_k"])
    Vbe = _rat(data["Vbe"])

    Vb = Vcc * R2 / (R1 + R2)
    Ve = Vb - Vbe
    Ic = Ve / Re
    Rac = (Rc * RL) / (Rc + RL)

    Vb_no_add = Vcc * R2 / R1
    Ic_no_vbe = Vb / Re
    Ic_div_sum = Ve / (Rc + Re)
    Ic_double_vbe = (Vb - 2 * Vbe) / Re

    raw = [
        MisconceptionCandidate("vc_instead_of_vce", Vcc - Ic * Rc, "V_CE でなくコレクタ電位 V_C = V_CC - I_C R_c を算出"),
        MisconceptionCandidate("omit_vbe", Vcc - Ic_no_vbe * (Rc + Re), "V_BE = 0.7 V の降下を無視"),
        MisconceptionCandidate("include_rl_in_dc", Vcc - Ic * (Rac + Re), "交流負荷 R_L を直流コレクタ抵抗に並列合成"),
        MisconceptionCandidate("omit_rc_in_vce", Vcc - Ve, "R_c での電圧降下を欠落"),
        MisconceptionCandidate("drop_only_not_vce", Ic * (Rc + Re), "抵抗降下合計 I_C(R_c+R_e) を V_CE と取り違え"),
        MisconceptionCandidate("ic_div_rc_plus_re", Vcc - Ic_div_sum * (Rc + Re), "I_C を V_E/(R_c+R_e) と誤算"),
        MisconceptionCandidate("double_vbe_drop", Vcc - Ic_double_vbe * (Rc + Re), "V_BE を二重に減算"),
        MisconceptionCandidate("vb_ratio_omit_r2", Vcc - ((Vb_no_add - Vbe) / Re) * (Rc + Re), "分圧比を R2/R1 と誤算"),
        MisconceptionCandidate("subtract_vb_instead_ve", Vcc - Vb - Ic * Rc, "V_E の代わりに V_B を減算"),
    ]
    return _dedup_and_filter(exact[0], raw, min_val=0.1, max_val=float(Vcc) * 1.2)


def _bjt_part1(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    Vcc = _rat(data["Vcc"])
    R1 = _rat(data["R1_k"])
    R2 = _rat(data["R2_k"])
    Rc = _rat(data["Rc_k"])
    Re = _rat(data["Re_k"])
    RL = _rat(data["RL_k"])
    hfe = _rat(data["hfe"])
    k_hie = _rat(data["k_hie"])
    Vbe = _rat(data["Vbe"])

    Vb = Vcc * R2 / (R1 + R2)
    Ic = (Vb - Vbe) / Re
    hie = k_hie / Ic
    Rac = (Rc * RL) / (Rc + RL)
    Ic_no_vbe = Vb / Re
    hie_no_vbe = k_hie / Ic_no_vbe
    R_ac_r2 = 1 / (1 / Rc + 1 / RL + 1 / R2)

    raw = [
        MisconceptionCandidate("omit_rl_in_ac", hfe * Rc / hie, "交流負荷 R_L の並列接続を無視"),
        MisconceptionCandidate("use_rl_only", hfe * RL / hie, "R_c を無視し R_L 単独で利得計算"),
        MisconceptionCandidate("series_rc_rl", hfe * (Rc + RL) / hie, "R_c と R_L を直列合成と誤認"),
        MisconceptionCandidate("unbypassed_re", hfe * Rac / (hie + (hfe + 1) * Re), "バイパスコンデンサ C_e の短絡作用を無視"),
        MisconceptionCandidate("omit_vbe_in_ic", hfe * Rac / hie_no_vbe, "直流 I_C 算出時に V_BE を無視"),
        MisconceptionCandidate("use_k_hie_directly", hfe * Rac / k_hie, "h_ie = k_hie/I_C の I_C 除算を忘却"),
        MisconceptionCandidate("include_r2_in_ac_load", hfe * R_ac_r2 / hie, "出力側に分圧抵抗 R_2 を誤って並列合成"),
        MisconceptionCandidate("use_rc_over_re_approx", Rc / Re, "R_c/R_e 近似をバイパス有回路へ誤用"),
        MisconceptionCandidate("half_hfe_error", (hfe / 2) * Rac / hie, "小信号電流増幅率を半減誤読"),
    ]
    return _dedup_and_filter(exact[1], raw, min_val=0.5)


# ---------------------------------------------------------------------------
# 4. PW_DIST_VDROP_PF_B (drop) -> part 0: dV [V], part 1: Qc [kvar]
# ---------------------------------------------------------------------------

def _drop_part0(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    Vr = _rat(data["Vr_kV"])
    P = _rat(data["P_kW"])
    pf1 = _rat(data["pf1"])
    pf2 = _rat(data["pf2"])
    R = _rat(data["r"]) * _rat(data["L"])
    X = _rat(data["x"]) * _rat(data["L"])

    sin1 = s.sqrt(1 - pf1**2)
    sin2 = s.sqrt(1 - pf2**2)
    tan2 = sin2 / pf2
    I = P / (s.sqrt(3) * Vr * pf1)
    dv = exact[0]

    raw = [
        MisconceptionCandidate("omit_sqrt3", dv / s.sqrt(3), "線間電圧降下の √3 倍を欠落（相電圧降下を回答）"),
        MisconceptionCandidate("extra_sqrt3", dv * s.sqrt(3), "電流 I と電圧降下で √3 を二重乗算"),
        MisconceptionCandidate("single_phase_2wire", 2 * I * (R * pf1 + X * sin1), "単相2線式係数 2 を誤用"),
        MisconceptionCandidate("swap_cos_sin", s.sqrt(3) * I * (R * sin1 + X * pf1), "R・X に掛ける cosθ と sinθ を逆転"),
        MisconceptionCandidate("omit_x_term", s.sqrt(3) * I * R * pf1, "リアクタンス降下項 X sinθ を無視"),
        MisconceptionCandidate("omit_pf_in_current", dv * pf1, "電流算出時に力率 cosθ で割るのを忘却"),
        MisconceptionCandidate("use_z_magnitude", s.sqrt(3) * I * s.sqrt(R**2 + X**2), "√3 I Z で近似せず合成インピーダンスを使用"),
        MisconceptionCandidate("post_pf_vdrop", (P / Vr) * (R + X * tan2), "改善後力率 cosθ₂ での電圧降下を算出"),
        MisconceptionCandidate("omit_r_term", s.sqrt(3) * I * X * sin1, "抵抗降下項 R cosθ を無視"),
    ]
    return _dedup_and_filter(exact[0], raw)


def _drop_part1(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    P = _rat(data["P_kW"])
    pf1 = _rat(data["pf1"])
    pf2 = _rat(data["pf2"])
    sin1 = s.sqrt(1 - pf1**2)
    sin2 = s.sqrt(1 - pf2**2)
    tan1 = sin1 / pf1
    qc = exact[1]

    raw = [
        MisconceptionCandidate("use_sin_diff", P * (sin1 - sin2), "tanθ の代わりに sinθ の差を使用"),
        MisconceptionCandidate("use_cos_diff", P * (pf2 - pf1), "力率の差 (cosθ₂ - cosθ₁) をそのまま乗算"),
        MisconceptionCandidate("improve_to_unity", P * tan1, "改善後力率を 1.0 と誤認し P tanθ₁ を算出"),
        MisconceptionCandidate("use_s1_instead_p", qc / pf1, "有効電力 P でなく皮相電力 S₁ に (tanθ₁ - tanθ₂) を乗算"),
        MisconceptionCandidate("multiply_by_pf1", qc * pf1, "有効電力 P にさらに cosθ₁ を乗算"),
        MisconceptionCandidate("s1_sin_diff", (P / pf1) * (sin1 - sin2), "S₁(sinθ₁ - sinθ₂) で算出"),
        MisconceptionCandidate("extra_sqrt3_qc", qc * s.sqrt(3), "三相合計 P に対し √3 を余計に乗算"),
        MisconceptionCandidate("div_sqrt3_qc", qc / s.sqrt(3), "1相分換算と混同し √3 で除算"),
        MisconceptionCandidate("inv_pf_diff", P * (1 / pf1 - 1 / pf2), "皮相電力差 S₁ - S₂ を進相容量と混同"),
    ]
    return _dedup_and_filter(exact[1], raw)


# ---------------------------------------------------------------------------
# 5. PW_SUB_TRF_PAR_B (sharing) -> part 0: S_max [kVA], part 1: P_max [kW]
# ---------------------------------------------------------------------------

def _sharing_part0(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    Sa = _rat(data["Sa"])
    pZa = _rat(data["pZa"])
    Sb = _rat(data["Sb"])
    pZb = _rat(data["pZb"])
    pf = _rat(data["pf"])

    cand_a_limit = Sa + Sb * (pZa / pZb)
    cand_b_limit = Sb + Sa * (pZb / pZa)
    s_over = cand_a_limit if cand_a_limit > cand_b_limit else cand_b_limit
    z_min = pZa if pZa <= pZb else pZb
    z_max = pZb if pZa <= pZb else pZa
    s_max = exact[0]

    raw = [
        MisconceptionCandidate("simple_sum", Sa + Sb, "インピーダンス差を無視し定格容量を単純加算"),
        MisconceptionCandidate("overloaded_side", s_over, "過負荷になる側の限界式（大きい方）を採用"),
        MisconceptionCandidate("min_over_max_sum", (Sa + Sb) * (z_min / z_max), "合計容量に単純に %Z_min/%Z_max を乗算"),
        MisconceptionCandidate("avg_z_ratio", (Sa + Sb) * (2 * z_min / (pZa + pZb)), "平均インピーダンス比で算出"),
        MisconceptionCandidate("apply_pf_to_s", s_max * pf, "皮相電力に力率 cosφ を誤って乗算"),
        MisconceptionCandidate("div_pf_to_s", s_max / pf, "皮相電力を力率 cosφ で除算"),
        MisconceptionCandidate("direct_z_swap", Sa * (pZb / pZa) + Sb * (pZa / pZb), "各変圧器の分担比を逆に適用"),
        MisconceptionCandidate("twice_min_unit", 2 * (Sa if Sa <= Sb else Sb), "小容量機の2倍を上限と誤認"),
        MisconceptionCandidate("sa_plus_half_sb", Sa + Sb / 2, "B機を半負荷と概算"),
    ]
    return _dedup_and_filter(exact[0], raw)


def _sharing_part1(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    Sa = _rat(data["Sa"])
    pZa = _rat(data["pZa"])
    Sb = _rat(data["Sb"])
    pZb = _rat(data["pZb"])
    pf = _rat(data["pf"])

    cand_a_limit = Sa + Sb * (pZa / pZb)
    cand_b_limit = Sb + Sa * (pZb / pZa)
    s_over = cand_a_limit if cand_a_limit > cand_b_limit else cand_b_limit
    z_min = pZa if pZa <= pZb else pZb
    z_max = pZb if pZa <= pZb else pZa
    s_max = exact[0]
    sin_phi = s.sqrt(1 - pf**2)

    raw = [
        MisconceptionCandidate("simple_sum_pf", (Sa + Sb) * pf, "単純合計容量に力率を乗算"),
        MisconceptionCandidate("overloaded_pf", s_over * pf, "過負荷側の上限皮相電力に力率を乗算"),
        MisconceptionCandidate("div_by_pf", s_max / pf, "力率 cosφ を掛ける代わりに除算"),
        MisconceptionCandidate("reactive_power_q", s_max * sin_phi, "有効電力でなく無効電力 S_max sinφ を算出"),
        MisconceptionCandidate("omit_pf", s_max, "力率 cosφ の乗算を忘却"),
        MisconceptionCandidate("pf_squared", s_max * pf**2, "力率 cosφ を二重に乗算"),
        MisconceptionCandidate("min_max_z_pf", (Sa + Sb) * (z_min / z_max) * pf, "単純 %Z 比容量に力率を乗算"),
        MisconceptionCandidate("avg_z_pf", (Sa + Sb) * (2 * z_min / (pZa + pZb)) * pf, "平均 %Z 比容量に力率を乗算"),
        MisconceptionCandidate("direct_z_swap_pf", (Sa * (pZb / pZa) + Sb * (pZa / pZb)) * pf, "分担比逆転値に力率を乗算"),
    ]
    return _dedup_and_filter(exact[1], raw)


# ---------------------------------------------------------------------------
# 6. PW_THERM_EFF_FUEL_A (fuel) -> part 0: B [t]
# ---------------------------------------------------------------------------

def _fuel_part0(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    aux = _rat(data["aux_pct"]) / 100
    eta_B = _rat(data["eta_B"])
    eta_T = _rat(data["eta_T"])
    eta_G = _rat(data["eta_G"])
    B = exact[0]

    raw = [
        MisconceptionCandidate("div_by_1_minus_aux", B / (1 - aux), "発電端出力に対し所内率で二重補正（÷(1-L)）"),
        MisconceptionCandidate("mul_by_1_minus_aux", B * (1 - aux), "所内率分を減算した送電端ベースで燃料算出"),
        MisconceptionCandidate("omit_eta_g", B * eta_G, "発電機効率 η_G を除算し忘れ"),
        MisconceptionCandidate("omit_eta_b", B * eta_B, "ボイラ効率 η_B を除算し忘れ"),
        MisconceptionCandidate("omit_eta_t", B * eta_T, "タービン効率 η_T を除算し忘れ"),
        MisconceptionCandidate("avg_eta_error", B * (eta_B * eta_T * eta_G) / ((eta_B + eta_T + eta_G) / 3), "総合効率を積でなく算術平均で算出"),
        MisconceptionCandidate("add_aux_direct", B * (1 + aux), "所内率を (1+L) 倍として乗算"),
        MisconceptionCandidate("double_eta_g_div", B / eta_G, "発電機効率 η_G で二重除算"),
        MisconceptionCandidate("double_eta_b_div", B / eta_B, "ボイラ効率 η_B で二重除算"),
    ]
    return _dedup_and_filter(exact[0], raw)


# ---------------------------------------------------------------------------
# 7. LW_TECH_BGROUND_B (ground) -> part 0: I_g [A], part 1: R_B [Ω]
# ---------------------------------------------------------------------------

def _ground_part0(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    ig = exact[0]
    f = _rat(data["f"])
    other_f = s.Rational(60) if f == 50 else s.Rational(50)

    raw = [
        MisconceptionCandidate("use_3_instead_sqrt3", ig * s.sqrt(3), "線間電圧に対し √3 でなく 3 を乗算（3ωCV_n）"),
        MisconceptionCandidate("omit_sqrt3", ig / s.sqrt(3), "√3 係数を欠落（ωCV_n）"),
        MisconceptionCandidate("use_1_over_sqrt3_phase", ig / 3, "1相分充電電流 ωC(V_n/√3) を地絡電流と混同"),
        MisconceptionCandidate("omit_2_in_omega", ig / 2, "ω = πf と 2 を欠落"),
        MisconceptionCandidate("use_2_times", ig * 2, "係数を2倍誤算"),
        MisconceptionCandidate("wrong_freq_50_60", ig * (other_f / f), "周波数 50 Hz / 60 Hz を取り違え"),
        MisconceptionCandidate("apply_max_v_factor", ig * s.Rational(115, 110), "公称電圧に 1.15/1.1 を誤って乗算"),
        MisconceptionCandidate("use_3_over_2", ig * s.Rational(3, 2), "3/2 係数を誤用"),
        MisconceptionCandidate("use_2_over_sqrt3", ig * (2 / s.sqrt(3)), "係数 2 を √3 と混同"),
    ]
    return _dedup_and_filter(exact[0], raw)


def _ground_part1(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    ig = exact[0]
    rb = exact[1]
    trip_s = float(data["trip_s"])
    v_lim = s.Integer(600 if trip_s <= 1.0 else (300 if trip_s <= 2.0 else 150))
    alt_lims = [v for v in (s.Integer(600), s.Integer(300), s.Integer(150)) if v != v_lim]

    raw = [
        MisconceptionCandidate("wrong_vlim_tier_1", alt_lims[0] / ig, f"遮断時間区分を取り違え限度電圧 {alt_lims[0]} V を適用"),
        MisconceptionCandidate("wrong_vlim_tier_2", alt_lims[1] / ig, f"遮断時間区分を取り違え限度電圧 {alt_lims[1]} V を適用"),
        MisconceptionCandidate("from_3wcv_ig", v_lim / (ig * s.sqrt(3)), "3ωCV_n の地絡電流から R_B を算出"),
        MisconceptionCandidate("from_wcv_ig", v_lim / (ig / s.sqrt(3)), "ωCV_n の地絡電流から R_B を算出"),
        MisconceptionCandidate("from_phase_ic", v_lim / (ig / 3), "1相充電電流から R_B を算出"),
        MisconceptionCandidate("half_rb_factor", rb / 2, "安全率2を二重適用"),
        MisconceptionCandidate("ceil_ig_mismatch", v_lim / s.ceiling(ig), "切上げ条件でないのに I_g を切上げて算出"),
        MisconceptionCandidate("floor_ig_mismatch", v_lim / s.floor(ig), "I_g を切捨てて算出"),
        MisconceptionCandidate("use_100v_limit", s.Integer(100) / ig, "限度電圧を 100 V と誤認"),
    ]
    return _dedup_and_filter(exact[1], raw)


# ---------------------------------------------------------------------------
# 8. LW_TECH_WITHSTAND_B (withstand) -> part 0: I_c [A], part 1: S_src [kVA]
# ---------------------------------------------------------------------------

def _withstand_part0(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    ic = exact[0]
    f = _rat(data["f"])
    other_f = s.Rational(60) if f == 50 else s.Rational(50)

    raw = [
        MisconceptionCandidate("omit_115_110", ic / s.Rational(115, 110), "最大使用電圧換算 (1.15/1.1) を忘却"),
        MisconceptionCandidate("omit_1_5_factor", ic / s.Rational(3, 2), "試験電圧倍率 1.5 を忘却"),
        MisconceptionCandidate("use_1_25_factor", ic * s.Rational(125, 150), "特別高圧の 1.25 倍を誤用"),
        MisconceptionCandidate("extra_sqrt3_ic", ic * s.sqrt(3), "単相一括試験なのに √3 を誤って乗算"),
        MisconceptionCandidate("div_sqrt3_ic", ic / s.sqrt(3), "相電圧換算と混同し √3 で除算"),
        MisconceptionCandidate("wrong_freq_50_60", ic * (other_f / f), "電源周波数 50 Hz / 60 Hz を取り違え"),
        MisconceptionCandidate("triple_c0", ic * 3, "三線一括容量 C₀ をさらに 3 倍"),
        MisconceptionCandidate("third_c0", ic / 3, "三線一括容量 C₀ を 1/3 倍"),
        MisconceptionCandidate("half_omega", ic / 2, "ω = πf と 2 を欠落"),
    ]
    return _dedup_and_filter(exact[0], raw)


def _withstand_part1(data: dict[str, Any], exact: tuple[s.Expr, ...]) -> list[MisconceptionCandidate]:
    Vn = _rat(data["Vn_kV"]) * 1000
    Vt = Vn * s.Rational(115, 110) * s.Rational(3, 2)
    Q_comp = _rat(data["Q_comp_kvar"])
    ic = exact[0]
    s_cable = Vt * ic / 1000
    s_src = exact[1]

    raw = [
        MisconceptionCandidate("add_instead_subtract_q", s_cable + Q_comp, "補償リアクトル容量を減算でなく加算"),
        MisconceptionCandidate("omit_q_comp", s_cable, "補償リアクトル Q_comp の差し引きを忘却"),
        MisconceptionCandidate("use_vn_instead_vt", abs(Vn * ic / 1000 - Q_comp), "試験電圧でなく公称電圧 V_n で容量算出"),
        MisconceptionCandidate("use_vmax_instead_vt", abs(Vn * s.Rational(115, 110) * ic / 1000 - Q_comp), "最大使用電圧で容量算出"),
        MisconceptionCandidate("extra_sqrt3_s", s_src * s.sqrt(3), "単相試験電源容量に √3 を誤って乗算"),
        MisconceptionCandidate("div_sqrt3_s", s_src / s.sqrt(3), "試験電源容量を √3 で除算"),
        MisconceptionCandidate("double_q_comp", abs(s_cable - 2 * Q_comp), "補償容量を二重に差し引き"),
        MisconceptionCandidate("omit_115_110_both", abs((Vn * s.Rational(3, 2)) * (ic / s.Rational(115, 110)) / 1000 - Q_comp), "1.15/1.1 換算を電流・電圧の両方で欠落"),
        MisconceptionCandidate("triple_s_cable", abs(3 * s_cable - Q_comp), "3相分と誤認しケーブル容量を3倍"),
        MisconceptionCandidate("half_s_src", s_src / 2, "容量計算で 1/2 係数を誤用"),
    ]
    return _dedup_and_filter(exact[1], raw)


MISCONCEPTION_BUILDERS: dict[tuple[str, int], Callable[[dict[str, Any], tuple[s.Expr, ...]], list[MisconceptionCandidate]]] = {
    ("mag", 0): _mag_part0,
    ("rlc", 0): _rlc_part0,
    ("rlc", 1): _rlc_part1,
    ("bjt", 0): _bjt_part0,
    ("bjt", 1): _bjt_part1,
    ("drop", 0): _drop_part0,
    ("drop", 1): _drop_part1,
    ("sharing", 0): _sharing_part0,
    ("sharing", 1): _sharing_part1,
    ("fuel", 0): _fuel_part0,
    ("ground", 0): _ground_part0,
    ("ground", 1): _ground_part1,
    ("withstand", 0): _withstand_part0,
    ("withstand", 1): _withstand_part1,
}


def generate_misconception_pool(
    figure: str,
    part_idx: int,
    data: dict[str, Any],
    exact: tuple[s.Expr, ...],
) -> list[MisconceptionCandidate]:
    """Return all valid, positive, distinct formula-based misconception candidates."""
    builder = MISCONCEPTION_BUILDERS.get((figure, part_idx))
    if builder is None:
        raise ValueError(f"no misconception builder for ({figure}, {part_idx})")
    return builder(data, exact)


def select_four_distractors(
    pool: Sequence[MisconceptionCandidate],
    exact: s.Expr,
    rng: Random,
    *,
    max_attempts: int = 24,
) -> tuple[list[MisconceptionCandidate], list[str]]:
    """Select 4 distractors from `pool` via RNG without fixed rank forcing or blanket 0.8/1.25 ban.

    Validates each attempt directly through `compat.labels(exact, alternatives)`.
    Returns `(selected_4_candidates, displayed_labels_with_correct_at_0)`.
    """
    from .compat import CandidateRejection, labels

    if len(pool) < 4:
        raise CandidateRejection("INSUFFICIENT_MISCONCEPTION_POOL", f"only {len(pool)} valid candidates")

    pool_list = list(pool)
    last_err: Exception | None = None
    for _ in range(max_attempts):
        chosen = rng.sample(pool_list, 4)
        try:
            presented = labels(exact, [c.value for c in chosen])
            return chosen, presented
        except CandidateRejection as exc:
            last_err = exc
            continue

    raise CandidateRejection(
        "DISTRACTOR_SELECTION_EXHAUSTED",
        f"pool={len(pool_list)}, last_error={last_err}",
    )
