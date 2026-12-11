"""Versioned teaching corrections for the frozen theory problem presentation."""

from ..circuits import MATH
from ..exam import trusted
from latex2mathml.converter import convert

VERSION = 2


def revise(item, part, teaching):
    lines, reasons, formula = teaching["lines"], teaching["rationales"], teaching["formula"]
    if item.id == "symbolic-gap-ratio":
        lines = ["端効果を無視すると C = εS/d。変更後は誘電率、面積、間隔がそれぞれ k、a、b 倍なので C′/C = ak/b。",
                 "電源を切った後は自由電荷 Q = CV が一定。したがって V′/V = C/C′ = b/(ak)。設問で指定された量の比を選ぶ。"]
        formula = trusted(convert(r"\frac{C'}{C}=\frac{ak}{b},\quad\frac{V'}{V}=\frac{b}{ak}"), MATH, "math")
        labels = {"choice-1":"容量比。", "choice-2":"容量比の逆である電圧比。",
                  "choice-3":"面積の増加を容量の減少として扱っている。",
                  "choice-4":"誘電率の増加を容量の減少として扱っている。",
                  "choice-5":"間隔の増加を容量の増加として扱っている。"}
        reasons = [labels[c.id] + (" 設問が求める比である。" if c.id == part.answer else
                   " 設問が求める比と一致しない。") for c in part.choices]
    elif item.id == "rc-trace-comparison":
        answer = next(c.text for c in part.choices if c.id == part.answer).split("｜")
        lines = ["放電波形は初期値 V₀ からゼロへ近づく。時定数は回路1が RC、回路2が 2RC。"
                 f"速く低下する {answer[0]} が回路1、遅い {answer[1]} が回路2。ウは初期値から上昇するので除外する。",
                 "コンデンサ電圧は切替直後も V₀。抵抗電流の大きさは回路1で V₀/R、回路2で V₀/(2R)。"]
        formula = trusted(convert(r"v(t)=V_0e^{-t/(RC)},\quad |i(0^+)|=\frac{V_0}{R}"), MATH, "math")
        reasons = []
        for choice in part.choices:
            row = choice.text.split("｜")
            errors = []
            if row[0] == "ウ":
                errors.append("回路1に立ち上がる波形を割り当てている。")
            elif row[:2] != answer[:2]:
                errors.append("時定数が小さい回路と大きい回路に対応する波形が逆。")
            if row[2] != answer[2]:
                errors.append("同じ電圧では小さい抵抗の方が初期電流が大きい。")
            reasons.append(" ".join(errors) or "時定数と初期電流の大小の両方が一致する。")
    elif item.id == "carrier-completion":
        correct = next(c.text for c in part.choices if c.id == part.answer).split("｜")
        lines = ["Siの価電子は4個。5価のPがSi位置を置換すると余分な電子を供与できるのでドナーとなり、"
                 "電子が多数キャリア、電子を放出した固定イオンは正となる。"
                 "3価のアクセプターの場合は電子を受け取り、正孔が多数キャリア、固定イオンは負となる。",
                 f"設問の組合せは {correct[0]}・{correct[1]}・{correct[2]}。"]
        labels = ("不純物の種類", "多数キャリア", "固定イオンの電荷")
        reasons = ["、".join(label for label, value, expected in zip(labels, c.text.split("｜"), correct, strict=True)
                               if value != expected) + "が設問の添加条件と一致しない。" if c.id != part.answer
                   else "添加元素の価電子数から決まる3項目がすべて一致する。" for c in part.choices]
    elif item.id == "ideal-circuit-statements":
        lines = ["設問は誤っている記述を選ぶ。有限の正の内部抵抗 Rₐ にゼロでない電流 I が流れると、"
                 "ジュール損 P = I²Rₐ は正。理想電流計の内部抵抗ゼロの仮定を実計器に適用できない。"]
        formula = trusted(convert(r"P=I^2 R_a>0"), MATH, "math")
        reasons_by_id = {"ideal-entry":"理想電流計の内部抵抗はゼロ。",
            "series-entry":"実電流計の正の内部抵抗が直列和に加わる。",
            "voltmeter-path":"並列では正のコンダクタンスが加わるので合成抵抗が下がる。",
            "open-entry":"理想電圧計の内部抵抗は無限大なので枝電流はゼロ。",
            "meter-heating":"電流がゼロでなく内部抵抗が正なので消費電力は正。この記述は誤り。"}
        reasons = [reasons_by_id[c.id] for c in part.choices]
    elif item.id == "delta-identify-reconnect" and part.id == "resistance":
        reasons = ["相電圧 V_L/√3 を使い、さらに三相分の係数3を省いた値。" if c.id == "voltage-basis"
                   else reason for c, reason in zip(part.choices, reasons, strict=True)]
    elif item.id == "summing-amplifier-limit" and part.id == "second-input":
        lines = ["Vlow は符号付きの下限（負）、Vo₀ は入力2がゼロのときの符号付き出力。",
                 "線形範囲では入力2を増やすと出力は −Rf/R₂ の傾きで低下する。"
                 "Vo₀ − (Rf/R₂)V₂ = Vlow を V₂ について解く。"
                 "前小問の値を使う代わりに Vo₀ = −(Rf/R₁)V₁ を与条件から計算できる。"]
        formula = trusted(convert(r"V_2=(V_{o0}-V_{\mathrm{low}})\frac{R_2}{R_f}"), MATH, "math")
    return {"lines": lines, "rationales": reasons, "formula": formula}
