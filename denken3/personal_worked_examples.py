"""Worked calculations for the frozen first power and facility papers."""

from fractions import Fraction as F

from latex2mathml.converter import convert

from .circuits import MATH, validate_markup
from .subject_candidates import NumericFamily
from .verify import shown_number


def _hydro(q, h, loss, eta):
    head = h - loss
    water = 9800 * q * head
    return [(r"P=\rho gQ(h-h_L)\eta", F(water * eta, 100),
             f"有効落差は {h} − {loss} = {head} m。効率を掛ける前の水力は 1000 × 9.8 × {q} × {head} = {water:,} W。水車と発電機の合成効率 {eta}/100 をここで一度だけ掛けます。")]


def _fuel(p, aux, e):
    gross = p + aux
    return [(r"P_{\mathrm{in}}=\frac{P_{\mathrm{net}}+P_{\mathrm{aux}}}{\eta}", F(gross * 100, e),
             f"送電端出力 {p:,} W に所内電力 {aux:,} W を戻すと、効率の分子となる発電端出力は {gross:,} W。これを無次元の熱効率 {e}/100 で割ります。")]


def _balance(a, b, total):
    value = F(total * (100 - b), a - b)
    return [(r"ax+b(T-x)=100T", value,
             f"通常時の再生可能電源を x W と置くと、調整用電源は ({total:,} − x) W。変化後の合計に100を掛けると、{a}x ＋ {b}({total:,} − x) = 100 × {total:,}。x の係数 {a-b} で右辺の差 ({100-b}) × {total:,} を割ります。")]


def _phase(r, i):
    one = i*i*r
    return [(r"P_{\mathrm{loss}}=3I^2R", F(3*one),
             f"片道抵抗 {r} Ω には線電流の実効値 {i} A が流れます。1線の熱損失は {i}² × {r} = {one:,} W。図は1線分なので3線分を加えます。")]


def _peak(p, q, f, limit):
    coincident = F(q*f, 100)
    return [(r"P_{\mathrm{reserve}}=P_{\mathrm{limit}}-(P_1+\alpha P_2)", limit-p-coincident,
             f"同時点での後者は {q:,} × {f}/100 = {coincident} W。前者の {p:,} W と足し、設備上限の {limit:,} W から引きます。")]


def _storage(p, eta, back, factor, aux):
    available = F(p*eta,100)
    gross = available * F(back,factor)
    return [(r"P_{\mathrm{store}}=P_{\mathrm{pump}}\eta_p", available,
             f"揚水入力 {p:,} W に揚水効率 {eta}/100 を掛け、位置エネルギーの増加率を求めます。発電側の効率はこの段階では使いません。"),
            (r"P_{\mathrm{net}}=P_{\mathrm{store}}\eta_g\frac{t_p}{t_g}-P_{\mathrm{aux}}", gross-aux,
             f"揚水時間を t 時間とすると蓄積量は {available} × t Wh。発電効率 {back}/100 を掛け、発電時間 {factor}/100 × t で割れば t は消えます。得た発電端出力から所内負荷 {aux:,} W を引きます。")]


def _transformer(p, i, u, v):
    resistance = F(p,i*i)
    return [(r"R=\frac{P_{\mathrm{Cu}}}{I^2}", resistance,
             f"測定時の銅損 {p} W は二次側換算した直列抵抗の I²R です。二次電流 {i} A を二乗した {i*i} A² で割ります。"),
            (r"I_{\max}=\frac{V_0-V_{\min}}{R}", F(u-v) / resistance,
             f"力率1の抵抗モデルでは許容降下は {u} − {v} = {u-v} V。等価抵抗 {resistance} Ω で割ります。これは端子電圧だけから決まる上限です。")]


def _export(p, q, k, added, available):
    cap = F(p*k,100)
    revised_cap = F((p+available)*k,100)
    revised_flow = q+added-available
    return [(r"C=\max(0,P_{\mathrm{export}}-P_{\mathrm{cap}})", max(0,q-cap),
             f"送出上限は構内負荷 {p:,} W の {k}%、すなわち {cap} W。現在の送出量 {q:,} W がこの上限を超えた分だけ抑制します。"),
            (r"C'=\max(0,P'_{\mathrm{export}}-P'_{\mathrm{cap}})", max(0,revised_flow-revised_cap),
             f"抑制前の送出量は {q:,} ＋ {added} − {available} = {revised_flow:,} W。構内負荷も増えたので上限は ({p:,} ＋ {available}) × {k}/100 = {revised_cap} W に更新します。差が新しい最小抑制量です。")]


def _feeder(u, r, p, cap):
    current = F(p,u)
    return [(r"I=\frac{P}{V}", current,
             f"負荷端の {p:,} W を同じ端子間の {u} V で割ります。設計上限 {cap} A は制約で、実際の電流値の代わりに使いません。"),
            (r"P_{\mathrm{loss}}=I^2 R", current*current*r,
             f"往路と復路には同じ {current} A が流れます。問題の {r} Ω はすでに往復合計なので、{current}² × {r} の一回で配線損失が求まります。")]


def _daily(p, q, h, off):
    total = p*h + q*(24-h)
    removed = q*off
    return [(r"P_{\mathrm{avg}}=\frac{P_h t_h+P_l t_l}{24}", F(total,24),
             f"高負荷の電力量は {p:,} × {h} = {p*h:,} Wh、低負荷は {q:,} × {24-h} = {q*(24-h):,} Wh。それらの和 {total:,} Wh を24時間で割ります。"),
            (r"P_{\mathrm{avg}}'=\frac{E-P_l t_{\mathrm{off}}}{24}", F(total-removed,24),
             f"停止は低負荷時だけなので、減るのは {q:,} × {off} = {removed:,} Wh。従来の総電力量 {total:,} Wh から引いて24時間で割ります。")]


def _demand(first, second, peak, extra):
    load = peak-first
    return [(r"\Delta P=P_{2,\max}-(P_{\mathrm{sum}}-P_1)", F(second-load),
             f"施設がピークの時、後者は {peak:,} − {first:,} = {load:,} W。後者の個別最大 {second:,} W からこの値を引きます。"),
            (r"P'_{\max}=P_{\max}+P_{\mathrm{extra}}", F(peak+extra),
             f"どの時刻にも {extra:,} W が同じだけ追加されるので、最大となる時刻は変わりません。従来の同時最大 {peak:,} W に追加分を直接足します。")]


STEPS = {
    "hydro-net-head": _hydro, "steam-fuel-input": _fuel, "renewable-share": _balance,
    "transmission-phase-loss": _phase, "distribution-peak": _peak, "hydro-pumped-cycle": _storage,
    "substation-transformer-resistance": _transformer, "substation-export-limit": _export,
    "facility-feeder-limit": _feeder, "facility-load-shutdown": _daily, "coincident-demand": _demand,
}


def worked(item, family, positions):
    if not isinstance(family, NumericFamily):
        return []
    params = {k: int(F(v)) for k, v in item.parameters.items()}
    if any(F(item.parameters[k]) != v for k, v in params.items()):
        raise ValueError("worked examples require the frozen integral inputs")
    derived = STEPS[item.id](**params)
    values = family.independent(**params)
    results = []
    for part, index, independent, (latex, value, line) in zip(item.parts, positions, values, derived, strict=True):
        differences = [abs(F(shown_number(c, part.places, part.significant)) - value) for c in part.choices]
        if F(value) != F(independent) or differences.index(min(differences)) != index - 1 or differences.count(min(differences)) != 1:
            raise ValueError("worked calculation disagrees with the audited display")
        formula = convert(latex)
        validate_markup(formula, MATH, "math")
        explicit = shown_number(part.choices[index - 1], part.places, part.significant)
        unit = {"ohm": "Ω"}.get(part.unit, part.unit)
        answers = [choice.rationale for choice in part.choices]
        answers[index - 1] = f"計算結果は選択肢の表示精度で {explicit} {unit} です。"
        results.append(([*part.explanation, line], answers, formula))
    return results
