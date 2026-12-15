"""Closed C family: two load states of the same balanced three-wire AC feeder.

Reviewed inputs only: two lagging power factors as integer percentages, OR
the initial percentage and an exact decimal P1/P2. Same line-line receiving
voltage, positive fixed series resistance, no charging/leakage currents. No
voltage-drop approximation. A change of loss adds a current-ratio step.
The visible checker compares five implied loss intervals, not the authored key.
"""
from fractions import Fraction as F
import math
import re

from .c_mutation_common import bounded_search, rounded, scalar_choices

TOPICS = ("power:配電",)
MODES = ("numeric", "condition", "inverse")


def _source(spec):
    if type(spec) is not dict:
        return
    a = spec.get("pf1_pct")
    if type(a) is not int or not 50 <= a <= 99:
        return
    if set(spec) == {"pf1_pct", "pf2_pct"}:
        b = spec["pf2_pct"]
        if type(b) is not int or not 50 <= b <= 99 or a == b:
            return
        return {"a": a, "other": b, "seek_ratio": True}
    if set(spec) == {"pf1_pct", "p1_over_p2"}:
        ratio = spec["p1_over_p2"]
        if type(ratio) is not float or not 0.6 <= ratio <= 1.5 or ratio == 1:
            return
        q = 100 * F(str(ratio))
        if q.denominator == 1 and 50 <= 100 * a / q <= 99:
            return {"a": a, "other": int(q), "seek_ratio": False}


def _draw(source, mutation, token):
    a0, x0 = source["a"], source["other"]
    seek_ratio = source["seek_ratio"]
    if mutation == "inverse":
        # On the unchanged-loss baseline b = 100*a/q and q = 100*a/b,
        # with b the second PF in % and q = 100*(P1/P2).
        x0 = round(F(100 * a0, x0))
        seek_ratio = not seek_ratio
    a, x = a0 + token[0] % 31 - 15, x0 + token[1] % 39 - 19
    k = (8, 9, 11, 12)[token[2] % 4] if mutation == "condition" else 10
    if a == a0 or x == x0 or not 50 <= a <= 98:
        return
    if seek_ratio:
        if not 50 <= x <= 98 or abs(x - a) < 5:
            return
        if abs(F(k * x, 10 * a) - 1) < F(1, 20):
            return
    else:
        if not 60 <= x <= 150 or abs(x - 100) < 6:
            return
        b = F(1000 * a, k * x)
        if not 50 <= b <= 98 or abs(b - a) < 5:
            return
    return {"pf1_pct": a, "loss2_over_loss1_pct": k*k,
            ("pf2_pct" if seek_ratio else "p1_over_p2_hundredths"): x}


_STEM = ("同じ三相3線式の配電線で、平衡した遅れ力率の負荷が変化した。"
         "受電端の線間電圧の実効値は一定で、各線の片道抵抗は同じ正の一定値とする。"
         "正弦波の定常状態とし、分岐・漏れ・充電電流はなく、線路損失は3線の抵抗損だけである。"
         "変化前を1、変化後を2とし、P₁、P₂は受電端の三相有効電力（いずれも正）とする。")
_RATIO = "P₂ は P₁ の何倍か。小数第2位までの値として最も近いものを選べ。"
_FACTOR = "変化後の力率は何 % か。小数第1位までの値として最も近いものを選べ。"


def _lines(a, x, loss, k, seek_ratio, answer):
    steps = [
        "電線1本で熱になる電力は I²R。各線の電流実効値は等しいから、3本では 3I²R となる。",
        f"抵抗は変わらないので、損失の比を取ると 3R が消え、(I₂/I₁)²＝{loss}/100。"
        f"電流の大きさを比べるので正の平方根を取り、I₂/I₁＝{k}。",
        "三相有効電力は √3×線間電圧×線電流×力率。力率は皮相電力のうち有効電力になる割合である。"
        "前後で電圧が共通だから、電力比は電流比と力率比の積になる。"]
    if seek_ratio:
        steps.append(f"力率の比では百分率を直す係数も消える。P₂/P₁＝{k}×{x}/{a} ≈ {answer}。")
    else:
        steps.append(f"表の比は P₁/P₂ なので、逆数を取ると P₂/P₁＝1/{x}。"
                     f"これを電流比 {k} で割れば力率の比になる。"
                     f"変化後の力率は {a}÷{x}÷{k} ≈ {answer}。")
    return steps


def _misconceptions(a, x, k, seek_ratio):
    # Factors a and b use the percent scale. For the inverse target x = P1/P2.
    if seek_ratio:
        return [
            (k*a/x, "変化後を分子とすべき力率の比を逆にしている。"),
            (k, "電流の比だけを使い、力率の変化を落としている。"),
            (k*x/100, "変化前の力率を100 %としており、変化前の有効電力を大きく見積もっている。"),
            (k*100/a, "変化後の力率を100 %とみなしている。"),
            (k*x*x/(a*a), "抵抗損の二乗則を力率の比にも適用している。"),
            (k*(1+(x-a)/100), "力率の差をそのまま増減率としている。比を求める基準は変化前の力率である。"),
            (k*k*x/a, "損失の比を電流の比と取り違えている。"),
            (x/(k*a), "電流比を逆数にしている。有効電力は同じ電圧・力率なら電流に比例する。"),
            (x/a, "電流が一定としている。抵抗損の変化を反映する必要がある。")]
    return [
        (a*x/k, "電力比を逆に用いている。表では変化前の電力が分子にある。"),
        (a/k, "負荷の有効電力が変わったことを反映していない。"),
        (a/(k*x*x), "有効電力の比を二乗している。二乗則を使うのは抵抗損と電流の関係である。"),
        (a*(2-x)/k, "電力の逆比を差で近似している。1を表の比で割る必要がある。"),
        ((a+100*(1-x))/k, "百分率の差と倍率を混同し、力率の値に電力の相対差を直接加えている。"),
        (a/(x*k*k), "電流比で割るところを損失比で割っている。"),
        (a*k/x, "電流比を掛けている。力率を取り出すには電力比を電流比で割る。"),
        (a/x, "電流の変化を無視している。線路損失の比から電流比を求める必要がある。")]


def _render(p, mutation, token):
    seek = "pf2_pct" in p
    a, loss = p["pf1_pct"], p["loss2_over_loss1_pct"]
    k = F(math.isqrt(loss), 10)
    if seek:
        x = F(p["pf2_pct"])
        label, shown, exact, unit, places = "変化後の力率 [%]", str(x), k*x/a, "倍", 2
    else:
        x = F(p["p1_over_p2_hundredths"], 100)
        label, shown, exact, unit, places = "有効電力比 P₁/P₂", rounded(x, 2), a/(x*k), "%", 1
    right = rounded(exact, places)
    if not right:
        return
    pool = _misconceptions(a, x, k, seek)
    values, errors = [exact], ["電力比と抵抗損の比の両方を満たす。"]
    used = {right}
    for idx in sorted(range(len(pool)), key=lambda i: token[3+i]):
        value, reason = pool[idx]
        mark = rounded(value, places)
        if not mark or mark in used or (not seek and not 25 <= F(mark) < 100):
            continue
        if abs(F(mark)-exact) < (F(2, 100) if seek else 1):
            continue
        used.add(mark)
        values.append(value)
        errors.append(reason)
        if len(values) == 5:
            break
    if len(values) != 5:
        return
    choices = scalar_choices(values, errors, unit, token, places=places)
    if not choices:
        return
    figure = ('<table><tbody>'
              f'<tr><th scope="row">変化前の力率 [%]</th><td>{a}</td></tr>'
              f'<tr><th scope="row">{label}</th><td>{shown}</td></tr>'
              f'<tr><th scope="row">線路損失の比（後/前）[%]</th><td>{loss}</td></tr>'
              '</tbody></table>')
    steps = _lines(a, shown, loss, rounded(k, 1), seek, right+" "+unit)
    part = dict(number="", columns=[], prompt=_RATIO if seek else _FACTOR,
                formula="", lines=steps, **choices)
    return {"row": dict(stem=_STEM, figure=figure, solution_figure="", parts=[part]),
            "params": p, "unit": unit, "target": "power_ratio" if seek else "power_factor_pct",
            "rounding": f"小数第{places}位まで、半刻み境界は不採用"}


def generate(family, mutation, spec, seed, max_attempts, deadline):
    if family != "line" or mutation not in MODES:
        return dict(hold="unsupported", attempts=0, physical=0)
    normalized = _source(spec)
    if (not normalized or type(deadline) not in (float, int)
            or (type(deadline) is float and not math.isfinite(deadline))):
        return dict(hold="invalid-input", attempts=0, physical=0)
    return bounded_search(family, mutation, normalized, seed, max_attempts, deadline, _draw, _render)


def _check(ok):
    if not ok:
        raise ValueError("display-check-failed")


def _parse(visible):
    _check(set(visible) == {"id", "subject", "sitting", "day", "row"}
           and visible["subject"] == "power" and visible["day"] is None)
    row = visible["row"]
    _check(set(row) == {"number", "stem", "figure", "parts"} and row["stem"] == _STEM)
    part, = row["parts"]
    _check(set(part) == {"number", "columns", "points", "prompt", "formula", "choices"}
           and part["number"] == part["formula"] == "" and part["columns"] == []
           and type(part["points"]) is int and part["points"] > 0)
    seek = part["prompt"] == _RATIO
    _check(seek or part["prompt"] == _FACTOR)
    table = row["figure"]
    _check(len(table) <= 640)
    second = (r"変化後の力率 \[%\]</th><td>([0-9]{2})" if seek else
              r"有効電力比 P₁/P₂</th><td>([01]\.[0-9]{2})")
    fields = re.fullmatch(
        r'<table><tbody><tr><th scope="row">変化前の力率 \[%\]</th><td>([0-9]{2})</td></tr>'
        r'<tr><th scope="row">' + second + r'</td></tr>'
        r'<tr><th scope="row">線路損失の比（後/前）\[%\]</th><td>(64|81|100|121|144)</td></tr>'
        r'</tbody></table>', table)
    _check(fields)
    one, other, loss = map(F, fields.groups())
    _check(50 <= one <= 98)
    if seek:
        _check(50 <= other <= 98 and abs(one-other) >= 5)
    else:
        _check(F(3, 5) <= other <= F(3, 2) and abs(1-other) >= F(3, 50))
    return part, seek, one, other, loss


def _solve(visible):
    # Trial each displayed rounding cell against a fictitious normalized
    # 3-phase circuit (phase V=1, R=1, P1=3). Receiving voltage and R cancel.
    part, seek, one, other, loss = _parse(visible)
    i1 = 100 / one
    base_watts = 3 * i1**2
    observed = base_watts * loss / 100
    def watts(trial):
        # Reconstruct the second real power and current for this option only.
        p2, pf2 = (3 * trial, other / 100) if seek else (3 / other, trial / 100)
        i2 = (p2 / 3) / pf2
        return 3 * i2**2

    if not seek:
        _check(watts(F(98)) <= observed <= watts(F(50)))
        _check(observed <= watts(one+5) or observed >= watts(one-5))
    else:
        _check(observed <= watts(F(95, 100)) or observed >= watts(F(105, 100)))
    choices = part["choices"]
    _check(type(choices) is list and len(choices) == 5)
    values, verdicts, reasons = [], [], []
    pattern = r"([0-4]\.[0-9]{2}) 倍" if seek else r"([0-9]{2}\.[0-9]) %"
    radius = F(1, 200 if seek else 20)
    for j, entry in enumerate(choices, 1):
        _check(set(entry) == {"id", "cells", "text", "math"}
               and entry["id"] == f"c{j}" and entry["cells"] == [] and entry["math"] == "")
        m = re.fullmatch(pattern, entry["text"])
        _check(m)
        value = F(m[1])
        _check(value > radius and value not in values)
        values.append(value)
        lo, hi = sorted((watts(value-radius), watts(value+radius)))
        _check(observed != lo and observed != hi)
        ok = lo < observed < hi
        verdicts.append(ok)
        reasons.append("表示精度内で指定の三相抵抗損と一致" if ok else "指定の三相抵抗損から外れる")
    _check(sum(verdicts) == 1)
    return dict(choice=verdicts.index(True)+1, option_verdicts=verdicts, unique=True,
                method="blind: per-phase load reconstruction and three-wire loss interval",
                judgements=reasons, unit="倍" if seek else "%")


def verify_visible(visible):
    try:
        return _solve(visible)
    except (KeyError, IndexError, ArithmeticError, AttributeError, TypeError, ValueError):
        raise ValueError("display-check-failed") from None


def verify_opened(visible, check, part):
    # After blind scoring only. Reconcile text with displayed givens and
    # independent winning cell, including each labelled misconception.
    projected, seek, one, other, loss = _parse(visible)
    _check(type(part["correct"]) is int and part["correct"] == check["choice"]
           and all(projected[k] == part[k] for k in projected))
    marked = part["choices"][check["choice"]-1]["text"]
    scale = math.isqrt(int(loss))
    x = str(other) if seek else f"{int(100*other)//100}.{int(100*other)%100:02d}"
    _check(part["lines"] == _lines(one, x, loss, f"{scale//10}.{scale%10}", seek, marked))
    _check(len(part["rationales"]) == 5)
    pairs = _misconceptions(one, other, F(scale,10), seek)
    for j, (entry, rationale) in enumerate(zip(part["choices"], part["rationales"], strict=True), 1):
        if j == check["choice"]:
            _check(rationale == "電力比と抵抗損の比の両方を満たす。")
        else:
            number = F(entry["text"].split()[0])
            _check(any(why == rationale and abs(value-number) < F(1, 200 if seek else 20)
                       for value, why in pairs))
