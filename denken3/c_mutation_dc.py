"""Bounded two-source DC star. Candidate generation only, not a release check.

Author: signed node potential (exact). Blind: read a closed visible SVG
grammar, solve the two mesh equations, then cross-check by superposition
with the project's one-source MNA. Shared premise: ideal DC, wires and
constant positive resistances. No arbitrary diagram or prose recognition.
"""
from fractions import Fraction as F
from itertools import combinations
import math
import re

from . import circuits, models, display_choices
from .c_mutation_common import bounded_search, rounded, scalar_choices

VERSION_DEPS = (circuits, models, display_choices)
TOPICS = ("theory:直流回路",)
MODES = ("numeric", "condition", "inverse")
_FIELDS = ("left_v", "right_v", "left_ohm", "right_ohm", "center_ohm")
_LIMITS = (48, 48, 30, 30, 30)  # draft scope, not equipment ratings


def _valid(s):
    return (type(s) is dict and set(s) == {*_FIELDS, "right_positive_top", "target"}
            and type(s["right_positive_top"]) is bool
            and s["target"] in ("current", "voltage")
            and all(type(s[k]) is int and 1 <= s[k] <= bound
                    for k, bound in zip(_FIELDS, _LIMITS, strict=True)))


def _node(p):
    left, right, x, y, z = (p[k] for k in _FIELDS)
    right = right if p["right_positive_top"] else -right
    v = (F(left, x) + F(right, y)) / (F(1, x) + F(1, y) + F(1, z))
    return left, right, x, y, z, v


def _draw(source, mode, token):
    p = source.copy()
    for i, k in enumerate(_FIELDS):
        radius = max(2, (source[k]+2)//3)
        p[k] += token[i] % (2*radius+1) - radius
    if mode == "condition":
        p["right_positive_top"] = not p["right_positive_top"]
    if (not _valid(p) or p["left_v"] == source["left_v"]
            or p["center_ohm"] == source["center_ohm"]):
        return None
    a, b, x, y, z, v = _node(p)
    # Avoid zero/cancelling branches and measurements too small to compare.
    if min(abs((a-v)/x), abs((b-v)/y), abs(v/z)) < F(1, 50):
        return None
    if p["target"] == "voltage" and v <= 0:
        return None
    return p


def _diagram(a, b, x, y, z):
    plus, minus = ("+", "−") if b > 0 else ("−", "+")
    marks = [(81, 20, f"{x} Ω"), (219, 20, f"{y} Ω"), (183, 92, f"{z} Ω"),
             (28, 84, "+"), (28, 103, "−"), (272, 84, plus), (272, 103, minus),
             (75, 92, f"{a} V"), (226, 92, f"{abs(b)} V"), (150, 28, "a"), (150, 161, "b")]
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 166" role="img" aria-label="二電源の直流回路">'
            '<g fill="none" stroke="currentColor" stroke-width="2">'
            '<path d="M28 70V38H60M102 38H198M240 38H272V70M28 106V140H272V106M150 38V68M150 110V140"/>'
            '<circle cx="28" cy="88" r="18"/><circle cx="272" cy="88" r="18"/>'
            '<rect x="60" y="31" width="42" height="14"/><rect x="198" y="31" width="42" height="14"/>'
            '<rect x="143" y="68" width="14" height="42"/></g>'
            '<g fill="currentColor" text-anchor="middle" font-size="15">'
            '<circle cx="150" cy="38" r="3"/><circle cx="150" cy="140" r="3"/>'
            + "".join(f'<text x="{u}" y="{w}">{label}</text>' for u, w, label in marks) + '</g></svg>')


def _stem(a, b, x, y, z, target, measurement):
    side = "上" if b > 0 else "下"
    stem = (f"図の理想直流電源は左が {a} V（上が正極）、右が {abs(b)} V（{side}が正極）。"
            f"抵抗は左から順に {x} Ω、{z} Ω（a-b間）、{y} Ω である。導線の抵抗は無視する。")
    if measurement is not None:
        stem += (f"aからbへ流れる電流（aからb向きを正）は {measurement} A である。"
                 if target == "current" else f"bを基準にしたaの電位は {measurement} V である。")
    return stem


def _worked(a, b, x, y, z, v, current, inverse):
    # Called for deterministic explanation binding *after* blind verification too.
    lines = [f"下の共通線bを0 Vと置く。正極は負極より電位が高いので、左右の上端はそれぞれ {a if not inverse else 'E'} V、{b} V。"
             "中央の点aの電位をUとする。",
             "各枝の電流は両端の電位差を抵抗で割ったもの。流入を正にそろえると、"
             "点aに電荷は蓄積しないので三枝の合計は0になる。"]
    if inverse:
        if current:
            lines.append(f"中央の抵抗にオームの法則を使って U = ({v/z}) × {z} = {v} V。")
        lines += [f"(E − U)/{x} + ({b} − U)/{y} = U/{z}。右枝の流入分を引くと左枝に必要な電流が決まる。",
                  f"両辺に左の抵抗を掛け、Uを足す。E = U + {x} × [U/{z} − ({b} − U)/{y}] = {a} V。"]
    else:
        lines += [f"({a} − U)/{x} + ({b} − U)/{y} = U/{z}。負の流入は実際には流出を表す。",
                  f"Uの項を右辺に集めて係数で割ると U = ({a}/{x} + ({b})/{y}) ÷ "
                  f"(1/{x} + 1/{y} + 1/{z}) = {v} V。"]
        if current:
            lines.append(f"aからb向きの電流は U/{z} = {v/z} A。符号は基準方向に対する向き。")
    ans = F(a) if inverse else v/z if current else v
    lines.append(f"指定の精度で表すと {rounded(ans, 0 if inverse else 2)} {'V' if inverse or not current else 'A'}。")
    return lines


def _options(a, b, x, y, z, v, current, inverse):
    if inverse:
        return [
            (F(a), "左右の供給電流と中央の電流を釣り合わせている。"),
            (v + x*v/z, "右枝を取り外した値。接続中の右枝の電流を差し引く必要がある。"),
            (v + x*(v/z + v/y), "右電源を短絡した値。抵抗の右端は0 Vではない。"),
            (v + x*(v/z + (v+b)/y), "右電源の極性を逆に読んでいる。"),
            (v + x*(v-b)/y, "中央の抵抗に流れる電流を除いている。"),
            (v, "点aを左電源の正極と同じ電位とした値。間に抵抗がある。"),
            (v + y*(v/z + (v-b)/x), "左右の抵抗を逆に代入している。"),
            (F(a)-v, "左の抵抗の電圧降下だけでなく、点aの電位も加える。")]
    g = F(1, x) + F(1, y) + F(1, z)
    values = [(v, "三枝で電流の収支と各抵抗の電圧降下が一致する。"),
              (F(a*z, x+z), "右枝を開放した分圧。実際には右枝もつながっている。"),
              (F(b*z, y+z), "左枝を開放した分圧。左からの電流を除いている。"),
              (F(a, x)/g, "右電源の電圧を0とした寄与分だけになっている。"),
              (F(b, y)/g, "左電源を短絡したときの寄与しか含まない。"),
              ((F(a, x)-F(b, y))/g, "右電源の極性が反対になっている。"),
              ((F(a, y)+F(b, x))/g, "左右の抵抗を交換している。"),
              (F(a*y+b*x, x+y), "中央の負荷を外した開放電圧を使っている。")]
    return [(u/z if current else u, desc) for u, desc in values]


def _render(p, mode, token):
    a, b, x, y, z, v = _node(p)
    inverse, current = mode == "inverse", p["target"] == "current"
    unit = "V" if inverse or not current else "A"
    candidates = _options(a, b, x, y, z, v, current, inverse)
    groups = list(combinations(candidates[1:], 4))
    offset = token[7] % len(groups)
    for group in groups[offset:]+groups[:offset]:
        values, reasons = zip(candidates[0], *group, strict=True)
        if (any(abs(n) < F(1, 100) or abs(n) >= 100 or unit == "V" and n <= 0 for n in values)
                or min(abs(u-w) for u, w in combinations(values, 2)) < F(1, 40)):
            continue
        choices = scalar_choices(values, reasons, unit, token, places=0 if inverse else 2)
        if choices and all(c["text"] != "0 V" for c in choices["choices"]) and not display_choices.inspect_choices(
                [c["text"] for c in choices["choices"]], mode="C", correct=choices["correct"])["warnings"]:
            break
    else:
        return None
    given = str(v/z if current else v) if inverse else None
    left = "E" if inverse else a
    stem = _stem(left, b, x, y, z, p["target"], given)
    target = ("左電源の起電力 E" if inverse else
              "中央の抵抗をaからbへ流れる電流（aからb向きを正）" if current else "bを基準にしたaの電位")
    prompt = f"{target}を小数第{1 if inverse else 3}位で四捨五入し、単位 {unit} で示したものを選べ。"
    part = dict(number="", columns=[], prompt=prompt, formula="", **choices,
                lines=_worked(a, b, x, y, z, v, current, inverse))
    return dict(row=dict(stem=stem, figure=_diagram(left, b, x, y, z), solution_figure="", parts=[part]),
                params=p, unit=unit, target=target, rounding="整数、境界不採用" if inverse else "小数第2位、境界不採用")


def generate(family, mutation, spec, seed, max_attempts, deadline):
    if family != "dc" or mutation not in MODES:
        return dict(hold="unsupported", attempts=0, physical=0)
    if not _valid(spec) or type(deadline) not in (int, float) or not math.isfinite(deadline):
        return dict(hold="invalid-input", attempts=0, physical=0)
    return bounded_search(family, mutation, spec, seed, max_attempts, deadline, _draw, _render)


def _check(test):
    if not test:
        raise ValueError("display-check-failed")


def _read(visible):
    """Read fixed geometry and the labels at their actual display positions."""
    _check(set(visible) == {"id", "subject", "sitting", "day", "row"}
           and visible["subject"] == "theory" and visible["day"] is None)
    row = visible["row"]
    _check(set(row) == {"number", "stem", "figure", "parts"})
    part, = row["parts"]
    _check(set(part) == {"number", "columns", "points", "prompt", "formula", "choices"}
           and part["number"] == part["formula"] == "" and part["columns"] == []
           and type(part["points"]) is int and part["points"] == 5)
    s = row["figure"]
    _check(type(s) is str and len(s) <= 1800)
    # Exact path segments and contact coordinates; a missing, moved or extra
    # wire, incorrectly placed +/- mark, hidden label or unsupported SVG fails.
    svg = re.fullmatch(
        r'<svg xmlns="http://www\.w3\.org/2000/svg" viewBox="0 0 300 166" role="img" aria-label="二電源の直流回路">'
        r'<g fill="none" stroke="currentColor" stroke-width="2">'
        r'<path d="M28 70V38H60M102 38H198M240 38H272V70M28 106V140H272V106M150 38V68M150 110V140"/>'
        r'<circle cx="28" cy="88" r="18"/><circle cx="272" cy="88" r="18"/>'
        r'<rect x="60" y="31" width="42" height="14"/><rect x="198" y="31" width="42" height="14"/>'
        r'<rect x="143" y="68" width="14" height="42"/></g>'
        r'<g fill="currentColor" text-anchor="middle" font-size="15">'
        r'<circle cx="150" cy="38" r="3"/><circle cx="150" cy="140" r="3"/>'
        r'<text x="81" y="20">([1-9][0-9]?) Ω</text><text x="219" y="20">([1-9][0-9]?) Ω</text>'
        r'<text x="183" y="92">([1-9][0-9]?) Ω</text><text x="28" y="84">\+</text>'
        r'<text x="28" y="103">−</text><text x="272" y="84">([+−])</text>'
        r'<text x="272" y="103">([+−])</text><text x="75" y="92">(E|[1-9][0-9]?) V</text>'
        r'<text x="226" y="92">([1-9][0-9]?) V</text><text x="150" y="28">a</text>'
        r'<text x="150" y="161">b</text></g></svg>', s)
    _check(svg)
    l, r, c, high, low, left, right = svg.groups()
    text = re.fullmatch(
        r"図の理想直流電源は左が (E|[1-9][0-9]?) V（上が正極）、右が ([1-9][0-9]?) V（([上下])が正極）。"
        r"抵抗は左から順に ([1-9][0-9]?) Ω、([1-9][0-9]?) Ω（a-b間）、([1-9][0-9]?) Ω である。導線の抵抗は無視する。"
        r"(?:(aからbへ流れる電流（aからb向きを正）|bを基準にしたaの電位)は (-?[1-9][0-9]{0,5}(?:/[1-9][0-9]{0,5})?) ([AV]) である。)?",
        row["stem"])
    _check(text and high != low and text.groups()[:6] ==
           (left, right, "上" if high == "+" else "下", l, c, r))
    source, unit = text[7], text[9]
    inverse = left == "E"
    _check(bool(source) == inverse)
    if inverse:
        current = source.startswith("a")
        _check(unit == ("A" if current else "V"))
        prompt = "左電源の起電力 E"
    else:
        current = part["prompt"].startswith("中央")
        prompt = "中央の抵抗をaからbへ流れる電流（aからb向きを正）" if current else "bを基準にしたaの電位"
    expected_unit = "V" if inverse or not current else "A"
    _check(part["prompt"] == f"{prompt}を小数第{1 if inverse else 3}位で四捨五入し、単位 {expected_unit} で示したものを選べ。")
    x, y, z, b = map(int, (l, r, c, right))
    _check(max(x, y, z) <= 30 and b <= 48)
    return (None if inverse else int(left), b if high == "+" else -b, x, y, z,
            F(text[8]) if inverse else None, current, expected_unit)


def _single_mna(source, series, shunt, center):
    # The existing MNA contract permits one voltage source and no parallel
    # duplicate edge. With the other source shorted, split its resistor into
    # two equal series halves so the equivalent network satisfies that contract.
    net = models.Circuit.model_validate(dict(
        ground="b", frequency_hz="0", voltage_basis="dc",
        components=[dict(id=name, kind="source" if name == "e" else "resistor",
                         plus=u, minus=v, value=str(value)) for name, u, v, value in
                    (("e", "s", "b", source), ("r", "s", "a", series), ("c", "a", "b", center),
                     ("j", "a", "t", shunt/2), ("k", "t", "b", shunt/2))],
        layout=dict(s=dict(x=0, y=4), a=dict(x=4, y=4), b=dict(x=4, y=0), t=dict(x=8, y=4)),
        label_locations=dict(e="left", r="top", c="right", j="top", k="right")))
    return circuits.solve(net)["c"]["current"]


def _mesh(visible):
    left, b, x, y, z, measured, current, unit = _read(visible)
    # Two inward mesh currents i and j. (x+z)i + zj = L,
    # zi + (y+z)j = R. Positive resistances guarantee a nonzero determinant.
    det = (x+z)*(y+z)-z*z
    _check(det > 0)

    def branch(e):
        return F((y+z)*e-z*b, det), F((x+z)*b-z*e, det)

    if left is None:
        fixed = sum(branch(0))
        slope = sum(branch(1)) - fixed
        recovered = ((measured if current else measured/z)-fixed)/slope
        _check(recovered.denominator == 1)
        left = int(recovered)
    _check(1 <= left <= 48)
    i, j = branch(left)
    _check(min(abs(i), abs(j), abs(i+j)) >= F(1, 50))
    u = (i+j)*z
    _check(current or u > 0)
    mna = _single_mna(left, x, y, z) + math.copysign(_single_mna(abs(b), y, x, z), b)
    _check(abs(mna - float(i+j)) < 1e-10)
    return left, b, x, y, z, u, current, measured is not None, unit


def verify_visible(visible):
    try:
        a, _, _, _, z, u, current, inv, unit = _mesh(visible)
        exact = F(a) if inv else u/z if current else u
        scale = 1 if inv else 100
        _check((scale * exact).denominator != 2)
        options = visible["row"]["parts"][0]["choices"]
        _check(len(options) == 5)
        values = []
        for i, opt in enumerate(options, 1):
            _check(set(opt) == {"id", "text", "cells", "math"} and opt["id"] == f"c{i}"
                   and opt["cells"] == [] and opt["math"] == ""
                   and re.fullmatch(r"[1-9][0-9]? V" if inv else r"-?(?:0|[1-9][0-9]?)\.[0-9]{2} "+unit, opt["text"]))
            n = F(opt["text"].split()[0])
            _check(n != 0 and (unit != "V" or n > 0) and all(abs(n-v) >= F(1, 50) for v in values))
            values.append(n)
        verdicts = [abs(n-exact)*2*scale < 1 for n in values]
        _check(sum(verdicts) == 1)
        return dict(choice=verdicts.index(True)+1, option_verdicts=verdicts, unique=True,
                    method="blind: closed SVG geometry, KVL mesh + one-source MNA superposition",
                    judgements=["閉路方程式と丸め範囲が一致" if yes else "閉路方程式の丸め範囲外"
                                for yes in verdicts], unit=unit)
    except (AttributeError, ArithmeticError, IndexError, KeyError, TypeError, ValueError):
        raise ValueError("display-check-failed") from None


def verify_opened(visible, check, part):
    """Bind all opened strings to recovered data, not an editorial approval."""
    *args, unit = _mesh(visible)
    _check(type(part["correct"]) is int and part["correct"] == check["choice"]
           and part["lines"] == _worked(*args) and part["choices"] == visible["row"]["parts"][0]["choices"]
           and len(part["rationales"]) == 5)
    patterns = {(f"{rounded(n, 0 if args[-1] else 2)} {unit}", label) for n, label in _options(*args)}
    for item, reason in zip(part["choices"], part["rationales"], strict=True):
        _check((item["text"], reason) in patterns)
