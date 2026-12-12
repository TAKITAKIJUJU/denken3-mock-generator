"""Explain the six frozen numeric joint9 instances from their verified inputs."""

from math import isclose, pi, sqrt
from latex2mathml.converter import convert

from .circuits import MATH, validate_markup
from .joint_next12_v1.presentation import normalized_parts
from .joint9_v2.families import SPECS

REVISION = 2


def _f(value):
    return f"{value:.5g}"


def _mag(N, l_Fe, l_g_mm, S_cm2, mu_r, B):
    gap = l_g_mm / 1000
    iron = l_Fe / mu_r
    current = (B * iron + B * gap) / (4 * pi * 1e-7 * N)
    return [(current, r"NI=\frac{B}{\mu_0}\left(\frac{l_{Fe}}{\mu_r}+l_g\right)",
             ["漏れ磁束を無視すると鉄心と空隙で磁束密度は共通です。各区間の磁界の強さに長さを掛け、起磁力を足します。",
              f"空隙を {_f(gap)} m に換算し、鉄心の長さを比透磁率で割ると {_f(iron)} m。",
              f"磁束密度 {B:g} T を掛け、真空の透磁率と巻数 {N:g} で割ると電流は約 {_f(current)} A です。"])]


def _rlc(V, f, R, XL):
    branch = 1 / complex(R, XL)
    w = 2 * pi * f
    capacitance = -branch.imag / w * 1e6
    current = V * branch.real
    return [(capacitance, r"Y=\frac{1}{R+jX_L}+j\omega C",
             ["並列接続なので電流の位相を比較するためにアドミタンスを加えます。電源電流が電圧と同相になるのは虚部がゼロのときです。",
              f"1/({R:g} + j{XL:g}) の虚部は {_f(branch.imag)} S。角周波数 {_f(w)} rad/s で必要な虚部の大きさを割り、10⁶倍すると約 {_f(capacitance)} μF。"]),
            (current, r"I=V\mathrm{Re}(Y)",
             [f"共振時にはコイル側とコンデンサ側の無効電流が打ち消し合います。電源に残る電流は実コンダクタンス {_f(branch.real)} S に実効電圧 {V:g} V を掛けた約 {_f(current)} A です。"])]


def _bjt(Vcc, R1_k, R2_k, Rc_k, Re_k, RL_k, hfe, k_hie, Vbe):
    vb = (Vcc / R1_k) / (1 / R1_k + 1 / R2_k)
    ve = vb - Vbe
    ic = ve / Re_k
    vc = Vcc - ic * Rc_k
    vce = vc - ve
    load = 1 / (1 / Rc_k + 1 / RL_k)
    hi = k_hie / ic
    gain = hfe * load / hi
    return [(vce, r"V_{CE}=V_C-V_E",
             [f"ベース電流無視の条件で、分圧からベース電圧は {_f(vb)} V。接合の電圧降下を引くとエミッタ電圧は {_f(ve)} V。",
              f"エミッタ抵抗 {Re_k:g} kΩ で割るとコレクタ電流の近似値は {_f(ic)} mA。コレクタ側の電圧降下を引くとコレクタは {_f(vc)} V。",
              f"端子間電圧は約 {_f(vce)} V。コレクタ電圧がベース電圧を上回るので仮定した能動動作とも整合します。"]),
            (gain, r"|A_v|=\frac{h_{fe}(R_C\parallel R_L)}{h_{ie}}",
             [f"交流等価回路では負荷とコレクタ抵抗が並列になり、合成抵抗は {_f(load)} kΩ。直流動作点の電流から入力抵抗は {_f(hi)} kΩ。",
              f"小信号電流増幅率 {hfe:g} と合成抵抗の積を入力抵抗で割ると、電圧増幅率の大きさは約 {_f(gain)} です。"])]


def _drop(Vr_kV, P_kW, pf1, pf2, r, x, L):
    current = P_kW / (sqrt(3) * Vr_kV * pf1)
    phase_projection = L * (r * pf1 + x * sqrt(1 - pf1**2))
    drop = sqrt(3) * current * phase_projection
    q1 = sqrt((P_kW / pf1)**2 - P_kW**2)
    q2 = sqrt(max(0., (P_kW / pf2)**2 - P_kW**2))
    return [(drop, r"\Delta V\approx\sqrt{3}I(R\cos\theta+X\sin\theta)",
             [f"三相平衡の受電電力を用いると補償前の線電流は {_f(current)} A。片相の抵抗・リアクタンスは区間長を掛けて求めます。",
              f"電圧と同相方向への電圧降下を近似するため、抵抗分とリアクタンス分の投影を加えた {_f(phase_projection)} Ω に線電流と√3を掛けます。線間降下は約 {_f(drop)} V。"]),
            (q1-q2, r"Q_c=Q_1-Q_2,\quad Q=\sqrt{S^2-P^2}",
             [f"補償で有効電力 {P_kW:g} kW は変わりません。各状態の皮相電力を有効電力÷力率で出し、電力三角形から無効電力を求めます。",
              f"前後の無効電力は {_f(q1)} kvar と {_f(q2)} kvar。差の約 {_f(q1-q2)} kvar を進み無効電力として補います。"])]


def _sharing(Sa, pZa, Sb, pZb, pf):
    ratio_a = Sa / pZa / (Sa / pZa + Sb / pZb)
    limit = min(Sa / ratio_a, Sb / (1 - ratio_a))
    return [(limit, r"S_{\max}=\min\left(\frac{S_A}{k_A},\frac{S_B}{1-k_A}\right)",
             [f"容量の異なる変圧器を共通電圧側から見ると、分担は容量÷％インピーダンスの比になります。Aの分担率は {_f(ratio_a)}。",
              f"それぞれの定格を分担率で割った上限のうち、小さい値で制限されます。全体で約 {_f(limit)} kVA。"]),
            (limit * pf, r"P_{\max}=S_{\max}\cos\theta",
             [f"先に求めた全体の皮相電力上限 {_f(limit)} kVA はどちらの変圧器も過負荷にしない値です。共通負荷の力率 {pf:g} を掛け、有効電力の上限を約 {_f(limit*pf)} kW とします。"])]


def _fuel(Pg_MW, aux_pct, eta_B, eta_T, eta_G, H, h):
    output_mj = Pg_MW * 3600 * h
    efficiency = eta_B * eta_T * eta_G
    tons = output_mj / efficiency / (H * 1000)
    return [(tons, r"m=\frac{3600P_gt}{1000H\eta_B\eta_T\eta_G}",
             [f"発電端出力から出発するので所内率で補正しません。運転時間の発電電力量を1 MWh = 3600 MJで換算すると {_f(output_mj)} MJ。",
              f"直列の変換段階の効率を掛けた {_f(efficiency)} で割り、燃料入力熱量を求めます。",
              f"低位発熱量を {_f(H*1000)} MJ/t にそろえて割ると、必要な燃料は約 {_f(tons)} t です。"])]


LESSONS = dict(zip(("TH_MAG_GAP_IND_A", "TH_AC_RLC_RES_B", "TH_BJT_BIAS_AMP_B",
                    "PW_DIST_VDROP_PF_B", "PW_SUB_TRF_PAR_B", "PW_THERM_EFF_FUEL_A"),
                   (_mag, _rlc, _bjt, _drop, _sharing, _fuel), strict=True))


def explanations(family, item):
    if family not in LESSONS:
        return ()
    record = item["private_meta"]
    computed = LESSONS[family](**record["inputs"])
    independently_checked = SPECS[family].solve(**record["inputs"])
    result = []
    for part, answer, check, expected, (value, latex, lines) in zip(
        normalized_parts(item), item["answer"], record["diagnostics"],
        independently_checked, computed, strict=True,
    ):
        distances = [abs(float(option["text"].split()[0]) - value) for option in part["choices"]]
        if (not isclose(value, float(expected), rel_tol=1e-9, abs_tol=1e-10)
                or distances.index(min(distances)) != answer - 1 or distances.count(min(distances)) != 1
                or check["display_position_1based"] != answer):
            raise ValueError("teaching result differs from validated options")
        reasons = [r["rationale"] for r in check["distractors"]]
        reasons[answer - 1] = "提示条件に対応する途中計算は上記のとおりです。"
        math = convert(latex)
        validate_markup(math, MATH, "math")
        result.append((lines, reasons, math))
    return result
