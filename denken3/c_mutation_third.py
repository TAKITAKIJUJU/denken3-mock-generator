"""One-stage steam turbine, constant mass flow. Offline drafts; not a steam-table solver.

The two printed energy boundaries (shaft, generator terminals) differ. Use
the specified fraction of the enthalpy drop, *not* a Rankine cycle efficiency
or an additional isentropic correction. No extraction, reheating or storage.
"""
from fractions import Fraction as F
from math import isfinite
import re

from .c_mutation_common import bounded_search, rounded, scalar_choices

TOPICS = ("power:汽力発電",)
MODES = ("numeric", "inverse")
_BASE = {"inlet_kjkg", "outlet_kjkg"}
_GRID = _BASE | {"generator_mw", "generator_pct", "flow_th"}
_SHAFT = _BASE | {"shaft_mw", "turbine_pct"}


def _valid_source(s):
    # Absolute printed values can have an unusual *common* reference.
    # Never repair them by guessing an OCR scale. Only differences drive generation.
    if (type(s) is not dict or set(s) not in (_GRID, _SHAFT)
            or any(type(v) is not int or not 1 <= v <= 40000 for v in s.values())):
        return False
    dh = s["inlet_kjkg"] - s["outlet_kjkg"]
    if not 600 <= dh <= 1800:
        return False
    if "shaft_mw" in s:
        return 10 <= s["shaft_mw"] <= 500 and 75 <= s["turbine_pct"] <= 96
    if not (10 <= s["generator_mw"] <= 500 and 90 <= s["generator_pct"] <= 99
            and 30 <= s["flow_th"] <= 2000):
        return False
    implied = F(360000 * s["generator_mw"], s["flow_th"] * dh * s["generator_pct"])
    return F(3, 4) <= implied <= F(24, 25)


def _draw(s, mode, token):
    # Limits for conventional single-stage exam arithmetic, not claims about
    # real fluid state, rated machine envelope or universal efficiency ranges.
    grid = "generator_pct" in s
    drop = s["inlet_kjkg"] - s["outlet_kjkg"]
    dh = min(1300, max(950, drop)) + (token[1] % 9 - 4) * 25
    tail = 2250 + token[2] % 13 * 25
    if dh == drop or not 3150 <= tail + dh <= 3650:
        return None
    p = dict(inlet_kjkg=tail + dh, outlet_kjkg=tail)
    if grid:
        p["generator_pct"] = s["generator_pct"] + token[3] % 5 - 2
        p["flow_th"] = s["flow_th"] + token[4] % 11 - 5
        if not 90 <= p["generator_pct"] <= 99 or p["flow_th"] == s["flow_th"]:
            return None
        if mode == "numeric":
            p["generator_mw"] = s["generator_mw"] + token[5] % 9 - 4
            if p["generator_mw"] == s["generator_mw"] or not _valid_source(p):
                return None
        else:
            p["turbine_pct"] = 79 + token[5] % 15
    else:
        p["turbine_pct"] = s["turbine_pct"] + token[3] % 7 - 3
        if not 75 <= p["turbine_pct"] <= 96:
            return None
        if mode == "numeric":
            p["shaft_mw"] = s["shaft_mw"] + token[4] % 19 - 9
            if p["shaft_mw"] == s["shaft_mw"] or not _valid_source(p):
                return None
            if not 30 <= F(360000*p["shaft_mw"], dh*p["turbine_pct"]) <= 2000:
                return None
        else:
            p["flow_th"] = (360000*s["shaft_mw"]) // (dh*p["turbine_pct"]) + token[4] % 31 - 15
    if mode == "inverse":
        el = F(p["flow_th"] * dh * p["turbine_pct"] * p.get("generator_pct", 100), 36000000)
        if not 30 <= p["flow_th"] <= 2000 or not 10 <= el <= 500:
            return None
    return p


def _teaching(p):
    """Rate formulation, using t/h × kJ/kg ÷ 3600 to obtain MW."""
    h, l = p["inlet_kjkg"], p["outlet_kjkg"]
    dh = h - l
    g = F(p.get("generator_pct", 100), 100)
    t = F(p.get("turbine_pct", 100), 100)
    m = p.get("flow_th")
    lines = [
        "出口に残るエネルギーは軸では使えない。蒸気1 kgの減少分だけを数える。",
        f"比エンタルピー差は {h} − {l} = {dh} kJ/kg。",
        "流量 m t/h は m × 1000 ÷ 3600 kg/s。kJ/s は kW なので、MW へ直すときの ÷1000 と相殺する。",
    ]
    if "generator_pct" in p:
        lines.append(f"軸から発電端に届く割合は {p['generator_pct']}/100。発電端から逆にたどるなら、この割合で割る。")
    if "generator_mw" in p:
        target, unit = "タービン効率", "%"
        w = p["generator_mw"]
        rate = F(m * dh, 3600)
        x = 100 * w / g / rate
        lines.extend([f"軸動力は {w} ÷ ({p['generator_pct']}/100) MW。蒸気側の減少分は {m} × {dh} ÷ 3600 MW。",
                      "軸動力を蒸気側の減少分で割り、100倍して百分率にする。"])
        options = [
            (x*g, "発電機での損失を戻さず、発電機出力を軸動力とした。"),
            (x*g*g, "発電機効率で割るところで逆に掛けた。"),
            (100-x, "軸動力にならない損失側の割合を選んだ。"),
            (x*dh/h, "復水器に向かう蒸気の比エンタルピーを差し引かなかった。"),
            (x/g, "発電機効率を二度割り戻した。"),
            (x*F(10, 9), "1時間を3600秒でなく4000秒として流量を過小にした。"),
        ]
    elif "shaft_mw" in p:
        target, unit = "使用蒸気量", "t/h"
        w = p["shaft_mw"]
        x = 3600 * w / (t * dh)
        lines.extend([f"毎秒失うエネルギーのうち {p['turbine_pct']}/100 が軸動力。"
                      f"したがって {w} = (m × {dh} ÷ 3600) × ({p['turbine_pct']}/100)。",
                      f"両辺に3600を掛け、{dh} と効率で割ると m が残る。"])
        options = [
            (x*t, "蒸気のエネルギー減少がすべて軸動力になると仮定した。"),
            (x*t*t, "必要な蒸気量を逆算するのに効率で割らず掛けた。"),
            (x*F(5, 18), "kg/s の値をそのまま t/h と読んだ。"),
            (x*dh/h, "出口に残るエネルギーまで使えるとした。"),
            (x/t, "軸動力を蒸気のエネルギーに戻す際、効率を二度割った。"),
            (x*F(18, 5), "kg/s から t/h への換算を二度行った。"),
            (x*F(10, 9), "kg/s を t/h に直すとき3.6倍ではなく4倍した。"),
        ]
    else:
        target, unit = ("発電機出力" if "generator_pct" in p else "軸動力"), "MW"
        x = F(m * dh, 3600) * t * g
        lines.append(f"軸動力は {m} × {dh} ÷ 3600 × ({p['turbine_pct']}/100) MW。")
        if "generator_pct" in p:
            lines.append(f"発電機出力はさらに {p['generator_pct']}/100 倍。")
        options = [
            (x/t, "タービンの損失を無視し、蒸気の減少分を軸動力とした。"),
            (x/t/t, "軸動力を求める際、効率を掛けずに割った。"),
            (x*h/dh, "入口の比エンタルピーすべてが利用可能とした。"),
            (x*t, "タービン効率を二重に掛けた。"),
            (x*(1-t)/t, "タービンの効率と損失率を逆にした。"),
            (x*F(18, 5), "t/h の値を kg/s と誤読した。"),
            (x*F(5, 18), "t/h から kg/s への変換を二度行った。"),
            (x*F(9, 10), "t/h を kg/s に換算する際、3.6ではなく4で割った。"),
        ]
    lines.append(f"途中で丸めず、{target}は約 {rounded(x)} {unit}。")
    return target, unit, lines, x, options


def _render(p, mode, token):
    target, unit, lines, value, errors = _teaching(p)
    values = [value]
    reasons = ["エネルギーの減少分と出力の境界をそろえて換算している。"]
    lower, upper = [], []
    for i in sorted(range(len(errors)), key=lambda n: token[8+n]):
        val, reason = errors[i]
        if (val < 1 or rounded(val) is None or (unit == "%" and val >= F(1999, 20))
                or any(abs(val-v) < max(F(1, 4), value/50) for v in values)):
            continue
        values.append(val)
        (lower if val < value else upper).append((val, reason))
    if len(values) < 5 or rounded(value) is None:
        return None
    # Vary rank in the monotone choice list where the justified errors permit.
    lo, hi = max(4-len(upper), 0), min(len(lower), 4)
    n = lo + token[6] % (hi-lo+1)
    selected = lower[:n] + upper[:4-n]
    answers = scalar_choices([value] + [x for x, _ in selected],
                             reasons + [why for _, why in selected], unit, token)
    if not answers:
        return None
    h, l = p["inlet_kjkg"], p["outlet_kjkg"]
    stem = (f"定常運転の汽力発電設備で、入口と出口の比エンタルピーは同一基準で {h} kJ/kg と {l} kJ/kg。"
            "抽気・再熱はなく、運動・位置エネルギーの変化は無視する。タービン効率は蒸気のエネルギー減少に対する軸動力の割合とする。")
    records = [("タービン入口 [kJ/kg]", h), ("復水器入口（タービン出口） [kJ/kg]", l)]
    for k, label in (("flow_th", "使用蒸気量 [t/h]"), ("turbine_pct", "タービン効率 [%]"),
                     ("generator_pct", "発電機効率 [%]"), ("generator_mw", "発電機出力 [MW]"),
                     ("shaft_mw", "軸動力 [MW]")):
        if k in p:
            records.append((label, p[k]))
    table = "<table><tbody>" + "".join(
        f'<tr><th scope="row">{k}</th><td>{v}</td></tr>' for k, v in records) + "</tbody></table>"
    part = dict(number="", columns=[], formula="", lines=lines, **answers,
                prompt=f"{target} [{unit}] を小数第2位で四捨五入した値を選べ。")
    return dict(row=dict(stem=stem, figure=table, solution_figure="", parts=[part]),
                target=target, params=p, unit=unit, rounding="小数第2位で四捨五入（中間丸めなし）")


def generate(family, mutation, spec, seed, max_attempts, deadline):
    if family != "steam-turbine" or mutation not in MODES:
        return dict(hold="unsupported", attempts=0, physical=0)
    if (not _valid_source(spec) or type(deadline) not in (int, float) or (type(deadline) is float and not isfinite(deadline))):
        return dict(hold="invalid-input", attempts=0, physical=0)
    return bounded_search(family, mutation, spec, seed, max_attempts, deadline, _draw, _render)


def _require(ok):
    if not ok:
        raise ValueError("steam-display")


def _read(visible):
    """Closed grammar, not an arbitrary HTML interpreter or a topology checker."""
    _require(set(visible) == {"id", "subject", "sitting", "day", "row"}
             and visible["subject"] == "power" and visible["day"] is None)
    r = visible["row"]
    _require(set(r) == {"number", "stem", "figure", "parts"} and len(r["parts"]) == 1)
    a, = r["parts"]
    _require(set(a) == {"number", "columns", "points", "prompt", "formula", "choices"}
             and a["number"] == a["formula"] == "" and a["columns"] == []
             and type(a["points"]) is int and a["points"] > 0 and len(a["choices"]) == 5)
    match = re.fullmatch(
        r"定常運転の汽力発電設備で、入口と出口の比エンタルピーは同一基準で ([0-9]{4}) kJ/kg と ([0-9]{4}) kJ/kg。"
        r"抽気・再熱はなく、運動・位置エネルギーの変化は無視する。タービン効率は蒸気のエネルギー減少に対する軸動力の割合とする。",
        r["stem"])
    _require(match)
    hi, lo = map(int, match.groups())
    _require(3150 <= hi <= 3650 and 2250 <= lo <= 2550 and 850 <= hi-lo <= 1400)
    match = re.fullmatch(r"(タービン効率|使用蒸気量|軸動力|発電機出力) \[(%|t/h|MW)\] を小数第2位で四捨五入した値を選べ。", a["prompt"])
    _require(match)
    label, unit = match.groups()
    layouts = {
        "タービン効率": ("%", ["flow_th", "generator_pct", "generator_mw"]),
        "使用蒸気量": ("t/h", ["turbine_pct", "shaft_mw"]),
        "軸動力": ("MW", ["flow_th", "turbine_pct"]),
        "発電機出力": ("MW", ["flow_th", "turbine_pct", "generator_pct"]),
    }
    labels = {"inlet_kjkg": "タービン入口 [kJ/kg]", "outlet_kjkg": "復水器入口（タービン出口） [kJ/kg]",
              "flow_th": "使用蒸気量 [t/h]", "generator_pct": "発電機効率 [%]", "turbine_pct": "タービン効率 [%]",
              "shaft_mw": "軸動力 [MW]", "generator_mw": "発電機出力 [MW]"}
    expected_unit, tail = layouts[label]
    _require(unit == expected_unit)
    fields = ["inlet_kjkg", "outlet_kjkg"] + tail
    pattern = "<table><tbody>" + "".join(
        '<tr><th scope="row">' + re.escape(labels[k]) + r'</th><td>([1-9][0-9]{0,3})</td></tr>'
        for k in fields) + "</tbody></table>"
    m = re.fullmatch(pattern, r["figure"])
    _require(m)
    d = dict(zip(fields, map(int, m.groups()), strict=True))
    _require(hi == d["inlet_kjkg"] and lo == d["outlet_kjkg"])
    return d, a, unit


def _balance(visible):
    # Invert each proposed rounding interval against ONE HOUR of energy
    # in joules. The two streams are accounted for separately. No use of the
    # author's solution, parameters, comparison key, jitter or distractors.
    d, a, unit = _read(visible)
    if "generator_pct" in d:
        _require(90 <= d["generator_pct"] <= 99)
    if "flow_th" in d:
        _require(30 <= d["flow_th"] <= 2000)
    if "turbine_pct" in d:
        _require(75 <= d["turbine_pct"] <= 96)
    if unit != "MW":
        _require(10 <= d.get("shaft_mw", d.get("generator_mw")) <= 500)

    def residual(trial):
        kg = 1000 * d.get("flow_th", trial)
        incoming = kg * d["inlet_kjkg"] * 1000
        outgoing = kg * d["outlet_kjkg"] * 1000
        dissipated = (incoming - outgoing) * F(100 - d.get("turbine_pct", trial), 100)
        shaft = incoming - outgoing - dissipated
        electrical_loss = shaft * F(100 - d.get("generator_pct", 100), 100)
        required = d.get("generator_mw", d.get("shaft_mw", trial)) * 10**6 * 3600
        return shaft - electrical_loss - required

    low, high = {"%": (75, 96), "MW": (10, 500), "t/h": (30, 2000)}[unit]
    _require(residual(low) * residual(high) <= 0)
    verdicts, seen = [], []
    for i, c in enumerate(a["choices"], 1):
        _require(set(c) == {"text", "math", "id", "cells"} and c["id"] == f"c{i}"
                 and c["math"] == "" and c["cells"] == [])
        cell = re.fullmatch(r"([1-9][0-9]{0,4}\.[0-9]) " + re.escape(unit), c["text"])
        _require(cell)
        x = F(cell[1])
        _require(all(abs(x-v) >= F(1, 5) for v in seen) and (unit != "%" or x < 100))
        seen.append(x)
        test = residual(x-F(1, 20)) * residual(x+F(1, 20))
        _require(test != 0)
        verdicts.append(test < 0)
    _require(sum(verdicts) == 1)
    return dict(choice=verdicts.index(True)+1, option_verdicts=verdicts, unique=True, unit=unit,
                method="blind: one-hour joule balance, residual signs at both rounding bounds",
                judgements=["1時間収支の零点を区間内に含む" if v else "区間両端で収支が同符号" for v in verdicts])


def verify_visible(visible):
    try:
        return _balance(visible)
    except (ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError):
        raise ValueError("display-check-failed") from None


def verify_opened(visible, check, part):
    # Post-solve template consistency, NOT a second independent solver or
    # editorial review. Rebuild only from the givens seen by the learner.
    data, a, unit = _read(visible)
    _, _, lines, exact, errors = _teaching(data)
    _require(part["lines"] == lines and part["correct"] == check["choice"]
             and part["choices"] == a["choices"] and len(part["rationales"]) == 5)
    for i, (c, reason) in enumerate(zip(a["choices"], part["rationales"], strict=True), 1):
        if i == check["choice"]:
            _require(c["text"] == f"{rounded(exact)} {unit}"
                     and reason == "エネルギーの減少分と出力の境界をそろえて換算している。")
        else:
            _require(any(c["text"] == f"{rounded(x)} {unit}" and reason == why for x, why in errors))
