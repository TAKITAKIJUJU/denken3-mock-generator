"""Backward parameter design and executable misconception catalog for Phase 0."""

from dataclasses import dataclass
from decimal import Decimal
from random import Random
from typing import Callable

import sympy as sp

from .choices import displayed, numeric_issue
from .models import Circuit, Choice, Item, Part

VERSION = "1"


@dataclass(frozen=True)
class Misconception:
    id: str
    reason: str
    evaluate: Callable[[sp.Expr, sp.Expr, sp.Expr, sp.Expr], sp.Expr]


CURRENT = (
    Misconception("r-only", "コイルや並列部の影響を省き、直列抵抗だけで割っています。", lambda v, r, z, i: v/r),
    Misconception("impedance-times-two", "回路全体のインピーダンスを二度数えています。", lambda v, r, z, i: v/(2*z)),
    Misconception("impedance-plus-r", "全体に含まれる直列抵抗を再び足しています。", lambda v, r, z, i: v/(z+r)),
    Misconception("subtract-r", "全体から測定抵抗を外した回路に置き換えています。", lambda v, r, z, i: v/(z-r)),
)
POWER = (
    Misconception("apparent-power", "電源の電圧を使って回路全体への供給量を求めています。", lambda v, r, z, i: v*i),
    Misconception("peak-power", "実効値の代わりにピーク値を使うと抵抗の電力が倍になります。", lambda v, r, z, i: 2*i*i*r),
    Misconception("divide-by-two", "平均電力への換算をもう一度適用しています。", lambda v, r, z, i: i*i*r/2),
    Misconception("linear-current", "ジュール熱の式で電流を二乗していません。", lambda v, r, z, i: i*r),
)
CATALOG = {"current": CURRENT, "power": POWER}


def decimal_string(number):
    return format(Decimal(str(number.evalf(32))).quantize(Decimal("0.00000001")), "f").rstrip("0").rstrip(".") or "0"


def circuit_for(recipe, params):
    ac = recipe == "rl-loop"
    if not ac and recipe != "series-parallel":
        raise ValueError("unknown recipe")
    if set(params) != ({"v", "r", "l", "f"} if ac else {"v", "r", "p", "q", "s"}):
        raise ValueError("unexpected parameter set")
    layout = {"gnd": (0, 0), "supply": (0, 4), "junction": (4, 4)}
    edges = [("v1", "source", "supply", "gnd", params["v"], "left"),
             ("r1", "resistor", "supply", "junction", params["r"], "top")]
    if ac:
        edges.append(("l1", "inductor", "junction", "gnd", params["l"], "bottom"))
    else:
        layout["branch"] = (4, 0)
        edges.extend([("r2", "resistor", "junction", "gnd", params["p"], "top"),
                      ("r3", "resistor", "junction", "branch", params["q"], "right"),
                      ("r4", "resistor", "branch", "gnd", params["s"], "bottom")])
    return Circuit(
        ground="gnd", voltage_basis="rms" if ac else "dc", frequency_hz=params.get("f", "0"),
        components=[dict(id=id_, kind=kind, plus=a, minus=b, value=value)
                    for id_, kind, a, b, value, _ in edges],
        layout={node: dict(x=x, y=y) for node, (x, y) in layout.items()},
        label_locations={edge[0]: edge[-1] for edge in edges},
    )


def recipe_inputs(recipe, params):
    v, r = (sp.Rational(params[k]) for k in ("v", "r"))
    if recipe == "rl-loop":
        x = 2 * sp.pi * sp.Rational(params["f"]) * sp.Rational(params["l"])
        z = sp.sqrt(r*r + x*x)
    elif recipe == "series-parallel":
        p, q, s = (sp.Rational(params[k]) for k in ("p", "q", "s"))
        z = r + 1 / (1/p + 1/(q+s))
    else:
        raise ValueError("unknown recipe")
    if v <= 0 or r <= 0 or z <= r:
        raise ValueError("parameter constraints not satisfied")
    return v, r, z, v/z


def stem_for(recipe, params):
    if recipe == "rl-loop":
        return f"図の理想コイルと抵抗の直列回路に、周波数 {params['f']} Hz の正弦波交流を加える。定常状態とし、電圧・電流は実効値で扱う。"
    return "図の直流回路を考える。電源と導線は理想的であり、各抵抗の値は図のとおりである。"


def prompt_for(metric, rounded):
    term = {"current": "R1を流れる電流の大きさ", "power": "R1で消費される平均電力"}[metric]
    return f"{term}を求めよ。" + ("最も近い値を選べ。" if rounded else "")


def build_numeric(recipe, seed, *, limit=64):
    rng = Random(seed)
    ac = recipe == "rl-loop"
    for _ in range(limit):
        if ac:
            # Start with a target current. Round the supply to an integer voltage.
            r = rng.randrange(8, 15)
            l = str(rng.choice((0.045, 0.052, 0.067)))
            target = rng.randrange(3, 7)
            z = (r*r + (100 * sp.pi * sp.Rational(l))**2)**sp.Rational(1, 2)
            params = dict(v=str(round(float(z)*target)), r=str(r), l=l, f="50")
        else:
            p = rng.choice((8, 10, 12))
            r = rng.randrange(6, 12)
            target = rng.randrange(3, 7)
            params = dict(v=str((r+p//2)*target), r=str(r), p=str(p), q=str(p//2), s=str(p//2))
        v, r, z, i = args = recipe_inputs(recipe, params)
        parts = []
        for metric, unit, expected in (("current", "A", i), ("power", "W", i*i*r)):
            values = [Choice(id="correct", value=decimal_string(expected), unit=unit,
                             rationale="回路全体の関係と測定対象の条件を満たします。")]
            for model in CATALOG[metric]:
                values.append(Choice(id=model.id, value=decimal_string(model.evaluate(*args)),
                                     unit=unit, model_id=model.id, rationale=model.reason))
            rng.shuffle(values)
            procedure = (
                "コイルのリアクタンスは周波数とインダクタンスの積に 2π を掛けて求める。"
                "抵抗分とリアクタンス分は位相が直交するので、二乗和の平方根で全体の大きさを得る。"
                if ac else
                "右下の直列枝の抵抗を足す。その枝と斜めの抵抗は同じ二節点につながるため、逆数を足して並列部の合成抵抗を求める。"
                "最後に R1 を直列に足す。"
            )
            explanation = [procedure, f"全体のインピーダンスの大きさは約 {displayed(decimal_string(z), 3)} Ω。電源電圧 {v} V をこの値で割ると、R1 の電流は約 {displayed(decimal_string(i), 3)} A。途中の計算は丸めずに進める。"]
            if metric == "power":
                explanation.append(f"この電流を二乗し、抵抗 {r} Ω を掛ける。実効電流を使っているので、さらに平均化する必要はない。")
            explanation.append(f"表示する値は {displayed(decimal_string(expected), 1)} {unit}。")
            parts.append(Part(
                id=metric, prompt=prompt_for(metric, ac), choices=values, answer="correct", points=10,
                expected=decimal_string(expected), unit=unit, measurement="r1", metric=metric,
                mode="nearest" if ac else "exact", explanation=explanation,
            ))
        if not any(numeric_issue(part) for part in parts):
            return Item(id="ac-loop" if ac else "dc-network", kind="numeric", section="B",
                        topic="ac" if ac else "dc", family=recipe, objective="等価回路から測定対象の量を求める。",
                        stem=stem_for(recipe, params), circuit=circuit_for(recipe, params),
                        recipe=recipe, recipe_version=VERSION, seed=seed, parameters=params, parts=parts)
    raise ValueError("parameter trial limit reached")
