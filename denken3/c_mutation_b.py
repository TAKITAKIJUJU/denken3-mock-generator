"""Private two-part experiment only. Not in the family registry.

A required power B with identical hydro capacity factor and system load factor.
Annual energy balances only, not dispatch or feasibility of a general time series.
The two cells are indivisible, with an exact energy transfer (not an answer
position). No optional groups, follow-through grading, proofs or registration.
"""
from fractions import Fraction as F
import math
import re

from .c_mutation_common import bounded_search, rounded, scalar_choices
from .c_producer import projection, _screen
from .models import digest

_BOUNDS = {"flow_m3s": (10, 35), "gross_m": (100, 300), "loss_m": (1, 20),
           "hydro_pct": (75, 95), "factor_pct": (45, 80), "peak_mw": (80, 160),
           "thermal_pct": (30, 47), "fuel_kjl": (35000, 42000)}
_LABELS = ("最大使用流量 [m³/s]", "総落差 [m]", "損失水頭 [m]", "水車と発電機の総合効率 [%]",
           "年間設備利用率と年負荷率（共通）[%]", "最大需要 [MW]", "発電端熱効率 [%]",
           "燃料の発熱量 [kJ/L]")
_STEM = ("水力と重油火力だけで需要を賄う。年8760時間、水の密度1000 kg/m³、重力加速度9.8 m/s²。"
         "水力の定格出力は表の最大使用流量での出力とする。水力の年間設備利用率と需要の年負荷率は同じ。"
         "熱効率は一定で、所内損失と送電損失はない。")
_PROMPTS = ("水力の年間発電電力量 [GWh] を小数第1位に丸めた値を選べ。",
            "(a) の丸め前の電力量を使い、年間の重油消費量 [m³] を整数に丸めた値を選べ。")
_REASONS = (("有効落差と機器の効率、年間設備利用率をすべて反映している。",
             "総落差のままでは損失水頭まで利用できることになる。",
             "水が失ったエネルギーがすべて電気になるとしている。",
             "年中ずっと定格出力で発電した値になっている。",
             "総合効率を二度掛けている。",
             "損失水頭を二度引いている。"),
            ("火力が受け持つ電力量を熱効率で割り、必要な燃料の体積に直している。",
             "需要の全量を火力で供給するとしている。",
             "火力発電に変換損失がないとしている。",
             "熱効率を掛けている。必要な熱入力は電気出力より大きい。",
             "水力の分を引く代わりに足している。",
             "最大需要が続くとしている。需要から電力量に直す際に年負荷率が必要である。"))


def _valid(p):
    return (type(p) is dict and p.keys() == _BOUNDS.keys() and
            all(type(p[k]) is int and lo <= p[k] <= hi for k, (lo, hi) in _BOUNDS.items()))


def _frame(sitting, slot):
    return (type(sitting) is str and re.fullmatch(r"power:[0-9]{4}:(first|second|annual)", sitting)
            and type(slot) is dict and type(slot.get("number")) is int and slot["number"] > 0
            and slot.get("section") == "B" and "group" in slot and slot["group"] is None
            and slot.get("points") == [5, 5] and all(type(x) is int for x in slot["points"]))


def _draw(src, mutation, token):
    p = src.copy()
    for i, (name, step) in enumerate((("flow_m3s", 1), ("gross_m", 5), ("loss_m", 1),
                                      ("peak_mw", 5), ("thermal_pct", 1))):
        p[name] += step * (-3, -2, -1, 1, 2, 3)[token[i] % 6]
    if _valid(p) and 98*p["flow_m3s"]*p["gross_m"] < 10000*p["peak_mw"]:
        return p


def _explain(p, energy, fuel):
    q, h, loss, eff, rate, peak, heat, cal = (p[k] for k in _BOUNDS)
    return [
        ["水が落ちるときの位置エネルギーのうち、損失水頭の分は発電に使えない。",
         f"毎秒の水の質量に重力加速度と有効落差を掛け、電気に変わる割合を掛ける。"
         f"定格出力は 1000×{q}×9.8×({h}−{loss})×{eff}/100 W。",
         f"設備利用率は平均出力と定格出力の比。定格出力に {rate}/100 と8760時間を掛け、"
         f"Wh を10億で割ると {energy} GWh。"],
        [f"年間需要は {peak}×8760×{rate}/100÷1000 GWh。"
         "ここから (a) の丸め前の発電電力量を引くと、火力の分だけが残る。",
         f"1 GWh は36億 kJ。電気になるのは熱入力の {heat} % なので、火力の電力量を"
         f" kJ に直して {heat}/100 で割る。さらに {cal} kJ/L で割ると L、"
         f"1000で割ると {fuel} m³。"]]


def _plan(p, energy):
    # Keep a rational numerator/denominator in the private sidecar only.
    return dict(dependencies=[[], [1]], units=["GWh", "m³"], rounding=["0.1 GWh", "1 m³"],
                carry=dict(quantity="hydro", unit="GWh", stage="before-rounding",
                           numerator=energy.numerator, denominator=energy.denominator),
                assumptions=digest(p))


def _render(p, mutation, token):
    q, h, loss, eff, rate, peak, heat, cal = (p[k] for k in _BOUNDS)
    mw = F(98*q*(h-loss)*eff, 10*1000*100)
    hours = F(8760*rate, 100)
    energy, demand = mw*hours/1000, peak*hours/1000
    if not 0 < energy < demand:
        return
    per_gwh = F(3600000*100, heat*cal)
    fuel = (demand-energy)*per_gwh
    a, b = rounded(energy, 1), rounded(fuel, 0)
    # Require observable sensitivity to an erroneous intermediate rounding.
    if not a or not b or abs((demand-F(a))*per_gwh-F(b)) <= F(1, 2):
        return
    values = [[energy, energy*h/(h-loss), energy*100/eff, energy*100/rate, energy*eff/100,
               energy*(h-2*loss)/(h-loss)],
              [fuel, demand*per_gwh, fuel*heat/100, fuel*(F(heat, 100)**2), (demand+energy)*per_gwh,
               (demand*100/rate-energy)*per_gwh]]
    parts = []
    for i, lines in enumerate(_explain(p, a, b)):
        # Sample misconceptions independently of the winning rank.
        chosen = [0] + sorted(range(1, 6), key=lambda k: token[8+5*i+k])[:4]
        answers = scalar_choices([values[i][j] for j in chosen], [_REASONS[i][j] for j in chosen],
                                 ("GWh", "m³")[i], token[6+i:], places=1-i)
        if not answers:
            return
        parts.append(dict(number=("(a)", "(b)")[i], columns=[], points=5, formula="",
                          prompt=_PROMPTS[i], lines=lines, **answers))
    table = "<table><tbody>" + "".join(
        f'<tr><th scope="row">{name}</th><td>{p[key]}</td></tr>'
        for key, name in zip(_BOUNDS, _LABELS, strict=True)) + "</tbody></table>"
    for part in parts:
        screen = _screen(part, table)
        if screen["errors"] or screen["warnings"]:
            return
    return dict(row=dict(stem=_STEM, figure=table, parts=parts, solution_figure=""),
                plan=_plan(p, energy), delivery="HOLD")


def generate(spec, seed, *, sitting, slot, max_attempts, deadline):
    """Produce an experimental HOLD draft for a caller-pinned required slot."""
    if not _frame(sitting, slot):
        return dict(hold="unsupported-frame", attempts=0, physical=0)
    if not _valid(spec) or type(deadline) not in (float, int) or (
            type(deadline) is float and not math.isfinite(deadline)):
        return dict(hold="invalid-input", attempts=0, physical=0)
    result = bounded_search("experimental-required-b", "numeric", spec, seed, max_attempts,
                            deadline, _draw, _render)
    if "row" in result:
        result["row"]["number"] = slot["number"]
        result.update(id=digest([sitting, result["row"]]), subject="power", day=None, sitting=sitting)
    return result


def _check(ok):
    if not ok:
        raise ValueError("required B pair HOLD")


def _read(view, sitting, slot):
    _check(_frame(sitting, slot) and set(view) == {"id", "subject", "day", "sitting", "row"}
           and view["subject"] == "power" and view["day"] is None and view["sitting"] == sitting)
    row = view["row"]
    _check(set(row) == {"stem", "figure", "parts", "number"} and row["stem"] == _STEM
           and type(row["number"]) is int and row["number"] == slot["number"]
           and type(row["parts"]) is list and len(row["parts"]) == 2)
    pattern = "<table><tbody>" + "".join(
        '<tr><th scope="row">' + re.escape(name) + r'</th><td>([1-9][0-9]{0,4})</td></tr>'
        for name in _LABELS) + "</tbody></table>"
    match = re.fullmatch(pattern, row["figure"])
    _check(match)
    p = dict(zip(_BOUNDS, map(int, match.groups()), strict=True))
    _check(_valid(p))
    return p


def _solve(view, sitting, slot):
    p = _read(view, sitting, slot)
    # Reconstruct annual joules from the full-load equivalent annual volume.
    # Trial each fuel volume against annual demand, not a rounded answer from (a).
    seconds = F(365*86400*p["factor_pct"], 100)
    kg = 1000 * seconds * p["flow_m3s"]
    joules = kg * F(49, 5) * (p["gross_m"]-p["loss_m"]) * F(p["hydro_pct"], 100)
    load = seconds * 10**6 * p["peak_mw"]
    work_per_m3 = F(p["thermal_pct"], 100) * p["fuel_kjl"] * 10**6
    _check(0 < joules < load)
    gwh = 10**9 * 3600
    verdicts, labels = [], []
    for i, part in enumerate(view["row"]["parts"]):
        _check(set(part) == {"number", "prompt", "choices", "formula", "columns", "points"}
               and part["number"] == ("(a)", "(b)")[i] and part["prompt"] == _PROMPTS[i]
               and part["formula"] == "" and part["columns"] == []
               and type(part["points"]) is int and part["points"] == slot["points"][i]
               and type(part["choices"]) is list and len(part["choices"]) == 5)
        scale, radius = ((gwh, F(1, 20)), (work_per_m3, F(1, 2)))[i]
        codes, numbers = [], []
        for j, item in enumerate(part["choices"], 1):
            _check(set(item) == {"id", "text", "math", "cells"} and item["id"] == f"c{j}"
                   and item["cells"] == [] and item["math"] == "")
            m = re.fullmatch((r"([1-9][0-9]{0,4}[.][0-9]) GWh", r"([1-9][0-9]{0,7}) m³")[i], item["text"])
            _check(m)
            v = F(m[1])
            _check(v not in numbers)
            numbers.append(v)
            residual = v*scale-joules if i == 0 else v*scale+joules-load
            _check(abs(residual) != radius*scale)
            codes.append(abs(residual) < radius*scale)
        _check(sum(codes) == 1 and (numbers == sorted(numbers) or numbers == sorted(numbers, reverse=True)))
        labels.append(numbers[codes.index(True)])
        verdicts.append(dict(choice=codes.index(True)+1, option_verdicts=codes, unique=True,
                             visiblePartSha256=digest(part)))
    _check(abs(labels[1]*work_per_m3 + labels[0]*gwh-load) > work_per_m3/2)
    return dict(parts=verdicts, visibleHash=digest(view),
                method="annual SI residual intervals", delivery="HOLD"), p, joules/gwh


def verify_visible(view, *, sitting, slot):
    """No author parameters, plan, carry values or answer keys accepted."""
    try:
        return _solve(view, sitting, slot)[0]
    except (TypeError, ValueError, AttributeError, IndexError, KeyError, ArithmeticError):
        raise ValueError("required B pair HOLD") from None


def verify_opened(view, draft, *, sitting, slot):
    """Re-solve first. Check the entire disclosed pair, not two unbound parts."""
    try:
        result, p, energy = _solve(view, sitting, slot)
        _check(projection([draft]) == projection([view]) and draft["delivery"] == "HOLD"
               and draft["row"]["solution_figure"] == "" and digest(draft["plan"]) == digest(_plan(p, energy)))
        parts = draft["row"]["parts"]
        labels = [v["choices"][r["choice"]-1]["text"].split()[0]
                  for v, r in zip(parts, result["parts"], strict=True)]
        explanations = _explain(p, *labels)
        for i, part in enumerate(parts):
            screen = _screen(part, view["row"]["figure"])
            _check(type(part["correct"]) is int and part["correct"] == result["parts"][i]["choice"]
                   and part["lines"] == explanations[i] and not screen["errors"] and not screen["warnings"])
        # Check exact distractor label/value bindings after blind solving only.
        h, loss, eff, rate, heat = (p[k] for k in ("gross_m", "loss_m", "hydro_pct", "factor_pct", "thermal_pct"))
        demand = F(p["peak_mw"]*8760*rate, 100000)
        fuel = F((demand-energy)*360000000, heat*p["fuel_kjl"])
        expected = [[energy, energy*h/(h-loss), energy*100/eff, energy*100/rate, energy*eff/100,
                     energy*(h-2*loss)/(h-loss)],
                    [fuel, demand*fuel/(demand-energy), fuel*heat/100,
                     fuel*heat*heat/10000, (demand+energy)*fuel/(demand-energy),
                     (demand*100/rate-energy)*fuel/(demand-energy)]]
        for i, part in enumerate(parts):
            for choice, why in zip(part["choices"], part["rationales"], strict=True):
                v = F(choice["text"].split()[0])
                _check(abs(v-expected[i][_REASONS[i].index(why)]) < F(1, 20 if i == 0 else 2))
        _check(draft["id"] == digest([sitting, draft["row"]]))
        return result
    except (TypeError, ValueError, AttributeError, IndexError, KeyError, ArithmeticError):
        raise ValueError("required B pair HOLD") from None
