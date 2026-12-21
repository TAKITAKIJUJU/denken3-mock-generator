"""Authored 2WAY traces for three-phase loads, bridges and RL switching.

The traces use exact Terms in their stated display units. The dispatcher
still compares the final result to its canonical answer independently.
"""

import sympy as s

from .practical_working import T, Term


_THREE_PHASE = {
    "star_rl_active_power": (
        "Y 結線で、有効電力を聞かれていることを先に確認する。",
        "線間電圧の二乗に R を掛け、R² と XL² の和で割る。",
        "V² ÷ Ω は W。有効分には R を使う。",
        "三相は平衡し、各相は抵抗と誘導リアクタンスの直列。電圧は線間実効値。",
        "線間電圧をそのまま枝に掛けると、Δ の値になって三倍ずれる。",
        "三相の各抵抗で発生する熱を合計する。コイルのリアクタンスは電流を変えるが、有効電力を直接消費しない。",
    ),
    "delta_rl_line_current": (
        "平衡 Δ 負荷の1辺を流れる相電流 Ip ではなく、供給線を流れる「線電流の実効値 IL」が問われている点を確認する。",
        "1相のインピーダンス Z ＝ √(R²＋XL²) から相電流 Ip ＝ V ÷ Z を求め、Δ 結線の関係 IL ＝ √3 × Ip [A] で線電流を出す。",
        "実効値の線間電圧 [V] ÷ インピーダンス [Ω] ＝ 相電流 [A]、さらに無次元の √3 を掛けてそのまま線電流 [A] になる。",
        "平衡 Δ 結線の3辺それぞれに等しい R・XL の直列負荷があり、対称三相の正弦波実効電圧が加わる場合。",
        "①相電流 Ip をそのまま線電流として答えない（Δ 結線は IL ＝ √3×Ip）。②インピーダンスを単純和 Z ＝ R＋XL としたり、リアクタンス XL を無視して √3×V÷R としない。③Y 結線と取り違えて √3 で割らない。",
        "Δ 結線の各辺には線間電圧 V がそのまま加わって相電流 Ip ＝ V÷Z が流れ、頂点で位相が 120° ずれた2辺の電流の差をとるため、供給線の線電流は相電流の √3 倍になる。",
    ),
    "star_reactive_power": (
        "遅れ無効電力を選ぶので、分子に使うのは抵抗ではなく XL。",
        "線間電圧の二乗に XL を掛け、R² と XL² の和で割る。",
        "無効電力は var。A² × Ω を有効電力の W と書き分ける。",
        "平衡 Y 結線で、各相に同じ抵抗と誘導リアクタンスが直列にある。",
        "分母から抵抗を除かない。抵抗も枝電流の大きさに効く。",
        "コイルは磁界にためたエネルギーを電源に返す。その行き来だけを三相分数える。",
    ),
    "delta_rl_active_power": (
        "Δ の各辺には線間電圧の実効値がそのまま掛かる。",
        "線間電圧の二乗に 3R を掛け、R² と XL² の和で割る。",
        "各相の I²R は W。三相合計にしてから kW に直せばよい。",
        "同じ直列負荷が Δ の三辺にあり、三相の電圧は対称。",
        "線電流を枝電流として I²R に代入すると、三倍大きくなる。",
        "Δ の辺ごとに消費する電力を求める。供給線で枝電流が合流することと、各抵抗の発熱は別の話。",
    ),
    "star_apparent_power": (
        "皮相電力なので、有効分だけを取り出す計算はしない。",
        "線間電圧の二乗を、一相のインピーダンスの大きさで割る。",
        "実効値の V × A で VA。問題の V や Ω を別単位へ直す必要はない。",
        "Y 結線の各相に同じ負荷があり、線間電圧は実効値。",
        "ここで力率を掛けると、皮相電力ではなく有効電力になる。",
        "皮相電力は、電源や設備が引き受ける電圧と電流の大きさを表す。熱になる分だけではない。",
    ),
}

KINDS = frozenset(_THREE_PHASE) | {
    "bridge_balance_rx", "two_wattmeter_pf", "rl_transient_current", "ac_bridge_inductance",
}


def _three_phase(k, v, Lesson):
    u, r, x = v
    l = Lesson(*_THREE_PHASE[k])
    z = l.line("Z", "一相のインピーダンスの大きさ", (r.sq() + x.sq()).root(), "Ω")
    root_three = T(3).root()
    if k.startswith("star_"):
        vp = l.line("Vp", "Y の一枝に掛かる相電圧", u / root_three, "V")
    else:
        # Delta branch voltage equals the supplied line-to-line voltage.
        vp = u
    ip = l.line("Ip", "一枝を通る電流の実効値", vp / z, "A")
    if k == "delta_rl_line_current":
        return l, l.line("IL", "供給線を通る電流の実効値", root_three * ip, "A"), 1
    if k == "star_apparent_power":
        sp = l.line("Sp", "一相で引き受ける皮相電力", vp * ip, "VA")
        return l, l.line("S", "三相合計の皮相電力", T(3) * sp, "VA"), 1
    if k == "star_reactive_power":
        qp = l.line("Qp", "一相のコイルが吸収する無効電力", ip.sq() * x, "var")
        return l, l.line("Q", "三相合計の無効電力", T(3) * qp, "var"), 1
    pp = l.line("Pp", "一相の抵抗で消費する有効電力", ip.sq() * r, "W")
    return l, l.line("P", "三相合計の有効電力", T(3) * pp, "W"), 1


def plan(k, v, Lesson):
    """Return (lesson, result Term, scale to canonical); v is in stem units."""
    if k in _THREE_PHASE:
        return _three_phase(k, v, Lesson)
    if k == "bridge_balance_rx":
        r1, r2, r3 = v
        l = Lesson(
            "検流計がゼロなので、平衡の対辺に印を付ける。",
            "R1×Rx＝R2×R3 と置き、左辺に残したい Rx のために両辺を R1 で割る。",
            "三つとも Ω のまま入れてよい。分圧比には単位がない。",
            "直流で、中央の検流計に電流が流れないときに使う。",
            "R1 と Rx が対辺。枝ごとの合計抵抗を同じにする必要はない。",
            "電源のマイナス側を基準に見ると、検流計がゼロなのは左右の中点が同じ電圧だから。上下が電圧を受け持つ割合も左右で一致する。",
        )
        # Solve via divider ratios rather than repeating the diagonal-product shortcut.
        lower = l.line("k下", "左の下側抵抗に掛かる電圧の割合", r3 / (r1 + r3), "")
        upper = l.line("k上", "右の上側抵抗に掛かる電圧の割合", T(1) - lower, "")
        return l, l.line("Rx", "右の下側の未知抵抗", r2 * lower / upper, "Ω"), 1
    if k == "two_wattmeter_pf":
        w1, w2 = v
        l = Lesson(
            "二電力計の正の指示値から、負荷の力率を求める。",
            "力率は (W1＋W2) ÷ [2√(W1²−W1×W2＋W2²)] に代入する。",
            "指示値の単位を W にそろえたら、力率の答えに単位は付かない。",
            "この二電力計法の式は平衡三相負荷で使う。指示値には実際の符号を付ける。",
            "片方の指示値を他方で割っても、力率にはならない。",
            "実際に消費する電力と、行き来する電力を直角に並べる。前者が斜めの長さの何割かが力率。",
        )
        p = l.line("P", "二つの指示を加えた有効電力", w1 + w2, "W")
        q = l.line("Q", "二つの指示の差から得る遅れ無効電力", T(3).root() * (w1 - w2), "var")
        apparent = l.line("S", "有効分と無効分を合わせた皮相電力", (p.sq() + q.sq()).root(), "VA")
        return l, l.line("cosφ", "皮相電力に対する有効電力の割合", p / apparent, ""), 1
    if k == "rl_transient_current":
        e, r, lm = v
        l = Lesson(
            "求める時刻が時定数ちょうど一つ分だと読み取る。",
            "最後に落ち着く電流 E÷R の約 63.2% を求める。",
            "mH ÷ Ω は ms。E を V、R を Ω で使った電流は A。",
            "初期電流がゼロで、一定の直流電圧を理想コイルと抵抗の直列回路へ急に加える場合。",
            "約 36.8% はまだ残っている差。流れ始めた電流はその分を引いたもの。",
            "コイルが急な電流の変化を妨げるので、最初は流れず、徐々に抵抗だけで決まる電流へ近づく。",
        )
        tau = l.line("τ", "L を R で割って求めた時定数", lm / r, "ms")
        final = l.line("I∞", "十分に時間がたったときの電流", e / r, "A")
        ratio = l.line("n", "経過時間を時定数で割った比", Term(tau.value, "t") / tau, "")
        fraction = Term(s.exp(-ratio.value), "e^(−" + ratio.text + ")")
        gap = l.line("ΔI", "定常値までに残っている電流の差", final * fraction, "A")
        return l, l.line("I", "時定数に等しい時刻の回路電流", final - gap, "A"), 1
    if k == "ac_bridge_inductance":
        r2, r3, c4 = v
        l = Lesson(
            "交流ブリッジが平衡し、未知コイルの Lx だけを聞いている。",
            "隣り合わない既知抵抗 R2 と R3 の積に C4 を掛ける。R4 や周波数は不要。",
            "Ω² × µF の数値を 1000 で割ると mH。",
            "指定の枝配置で、未知コイルは抵抗との直列、対向枝は R4 と C4 の並列。角周波数は正。",
            "R4 は抵抗成分の平衡に関わるが、Lx の計算に混ぜない。",
            "平衡時は Rx＋jωLx＝R2×R3×(1/R4＋jωC4)。抵抗の項には j が付かず、ずれた成分だけを両辺で合わせると jω を消せる。",
        )
        rr = l.line("K", "既知抵抗二つの積", r2 * r3, "Ω²")
        return l, l.line("Lx", "未知コイルの自己インダクタンス", rr * c4 / T(1000), "mH"), s.Rational(1, 1000)
    raise ValueError("HOLD:2WAY_FAMILY")
