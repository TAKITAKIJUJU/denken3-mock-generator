"""Bounded design calculations. Only public rules and synthetic parameters."""
from dataclasses import dataclass

import sympy as sp

from .explanations import _attach
from .numeric import display

DAY = "2026-04-01"
ORDINANCE = "409M50000400052_20230320_504M60000400096"
INTERPRETATION = "20251104保局第2号"


@dataclass(frozen=True)
class Rule:
    locator: str
    formula: str
    scope: str
    inputs: tuple[str, str]
    targets: tuple[str, str]
    principle: str
    caution: str

    @property
    def version(self):
        return ORDINANCE if self.locator == "省令58条" else ORDINANCE + "/" + INTERPRETATION


RULES = {
    "cable_test": Rule("省令5条・解釈15条1号及び2号、15-1表", "A=1.5X;B=2A",
        "交流高圧の単心ケーブル電路で、解釈13条各号・16条の対象外とする。対地試験時間は各10分とする。",
        ("最大使用電圧 V", "試験時間 min"), ("交流試験電圧 V", "交流試験に代わる直流試験電圧 V"),
        "最大使用電圧が7000 V以下の交流電路では1.5倍を基準とし、ケーブルの直流試験ではその倍を使う。",
        "直流への換算倍率を最大使用電圧に直接掛けない。"),
    "earth_bank": Rule("省令10・11条・解釈17条2項、17-1表", "A=150/X;B=AY",
        "高低圧変圧器のB種接地で混触時の遮断による緩和を用いない。同じ抵抗の接地極を相互干渉なく並列に接続する。",
        ("実測一線地絡電流 A", "並列極数 本"), ("合成接地抵抗の上限 Ω", "各極単独の抵抗の上限 Ω"),
        "基本式では一線地絡電流と合成抵抗の積を150 V以内に抑える。並列極には電流が等分される。",
        "並列にすると合成抵抗は各極の抵抗より小さくなる。"),
    "interrupt": Rule("省令14条・解釈33条1項", "A=1000X/Y;B=10000-A",
        "低圧直流回路の遮断器設置点で完全短絡を想定する。電源を含む往復抵抗のみを考え、定格遮断容量は当該電圧で10 kAとする。",
        ("電源電圧 V", "全抵抗 mΩ"), ("最大短絡電流 A", "必要遮断電流に対する定格の余裕 A"),
        "短絡時は電源電圧が全抵抗に加わる。遮断できる電流から想定短絡電流を引くと余裕が分かる。",
        "定格通電電流と短絡時の遮断能力を区別し、抵抗はΩに直す。"),
    "motor_trunk": Rule("省令63条・解釈148条2号イ", "A=5X/4;B=A+Y",
        "低圧幹線に電動機と電熱器だけを接続する。需要率等による修正は行わない。",
        ("電動機定格合計 A", "電熱器定格合計 A"), ("補正後の電動機分 A", "幹線の許容電流の下限 A"),
        "電動機分が他の負荷より大きく50 A以下なら、始動を見込んで電動機分を25 %増しにする。",
        "電熱器分には始動電流の割増しをしない。"),
    "branch_span": Rule("省令63条・解釈149条1号ロ", "A=0.35X;B=Y-A",
        "低圧幹線の分岐点から分岐用過電流遮断器までの電線長は8 mとする。解釈149条第一号ロの条件を検討する。",
        ("幹線遮断器定格 A", "分岐線許容電流 A"), ("分岐線の必要許容電流 A", "実際の許容電流の余裕 A"),
        "8 m以下の条件では幹線保護用の遮断器の定格の35 %を確保し、実際の許容電流との差を調べる。",
        "比率の基準は分岐側の遮断器の定格ではない。"),
    "insulation": Rule("省令58条", "A=X/Y;B=A/0.4",
        "電気使用場所の400 V低圧電路で、開閉器で区切れる一区間の対地絶縁を直流で測る。定常電流は抵抗性のみとする。",
        ("測定電圧 V", "測定電流 μA"), ("対地絶縁抵抗 MΩ", "法定下限に対する測定抵抗の倍率 倍"),
        "測定電圧を漏れ電流で割って絶縁抵抗を求め、使用電圧が300 Vを超える区分の下限0.4 MΩと比べる。",
        "基準の区分には測定器の電圧ではなく電路の使用電圧を使う。"),
}


def inputs(kind, k):
    return {
        "cable_test": (3000+500*k, 10), "earth_bank": (10+k, 2+k%3),
        "interrupt": (100+10*k, 25+k), "motor_trunk": (10+5*k, 6+k),
        "branch_span": (60+5*k, 35+2*k), "insulation": (500, 200+50*k),
    }[kind]


def solve(kind, x, y):
    # Direct result, dependency, independent result by balance or inverse relation.
    if kind == "cable_test":
        return 3*x/2, lambda a: 2*a, 3*x, f"{x} × 1.5", "A × 2"
    if kind == "earth_bank":
        return 150/x, lambda a: a*y, 150/(x/y), f"150 ÷ {x}", f"A × {y}"
    if kind == "interrupt":
        return x/(y/1000), lambda a: 10000-a, 1000*(10*y-x)/y, f"{x} ÷ ({y} ÷ 1000)", "10000 − A"
    if kind == "motor_trunk":
        return 5*x/4, lambda a: a+y, x+y+x/4, f"{x} × 1.25", f"A + {y}"
    if kind == "branch_span":
        return 35*x/100, lambda a: y-a, (20*y-7*x)/20, f"{x} × 35 ÷ 100", f"{y} − A"
    if kind == "insulation":
        return x/y, lambda a: a/sp.Rational(2,5), 5*x/(2*y), f"{x} ÷ {y}", "A ÷ 0.4"
    raise ValueError("unsupported design rule")


def explain(rule, part, index, x, a, b, expr_a, expr_b):
    label, unit = rule.targets[index].rsplit(" ", 1)
    value = (a, b)[index]
    first = f"A = {expr_a} ≈ {display(a)} {rule.targets[0].split()[-1]}"
    final = f"B = {expr_b} ≈ {display(b)} {unit}"
    return _attach(part, result=value, unit=unit, look=f"図の条件を{rule.locator}に照らす。",
        steps=[f"{label}には {expr_b if index else expr_a} を使う。"],
        shortcut=rule.principle, conditions=rule.scope, pitfalls=rule.caution,
        intuition=f"{label}の計算では、図の量と基準が定める量を同じ単位で比較する。",
        symbols=list(zip("AB"[:index+1], rule.targets)),
        working=[("先に求めた量を丸めずに使う。", first), ("依存する量を計算する。", final)]
        if index else [(rule.locator+"の適用範囲を確認する。", f"{rule.inputs[0].split()[0]} = {x} {rule.inputs[0].split()[1]}"),
                       ("単位をそろえて数値を代入する。", first)])
