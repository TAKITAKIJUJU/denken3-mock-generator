"""Charge sharing between two isolated ideal capacitors via a resistor.

Fixed linear capacitances. No impressed source, geometry changes, leakage,
inductance, radiation or extra paths. Energy cases use mF, mC, V, mJ;
series precharge uses μF, μC and V; independent solver uses SI and transferred charge. Drafts only.
"""
from fractions import Fraction as F
from math import isfinite
import re

from . import display_choices
from .c_mutation_common import bounded_search, rounded, scalar_choices

TOPICS = ("theory:静電気",)
MODES = ("numeric", "condition", "inverse")
VERSION_DEPS = (display_choices,)


def _valid(s):
    if (type(s) is not dict or "target" not in s
            or any(type(v) is not int for k, v in s.items() if k != "target")
            or s.get("q2_mc", 0) != 0):
        return False
    if set(s) == {"c1_uf", "c2_uf", "series_v", "target"}:
        return (s["target"] == "final" and 1 <= s["c1_uf"] <= 12
                and 1 <= s["c2_uf"] <= 12 and 1 <= s["series_v"] <= 60)
    if set(s) == {"c1_mf", "c2_mf", "q1_mc", "q2_mc", "target"}:
        return (s["target"] == "loss" and 1 <= s["c1_mf"] <= 12
                and 1 <= s["c2_mf"] <= 12 and 10 <= s["q1_mc"] <= 120*s["c1_mf"])
    return (set(s) == {"ratio_n", "ratio_d", "q2_mc", "target"}
            and s["target"] == "stored" and 1 <= s["ratio_n"] <= 6
            and 1 <= s["ratio_d"] <= 6 and s["ratio_n"] != s["ratio_d"])


def _draw(s, mode, token):
    if s["target"] == "final":
        x = s["c1_uf"] + token[0] % 7 - 3
        y = s["c2_uf"] + token[1] % 7 - 3
        e = s["series_v"] + token[2] % 13 - 6
        if (not (1 <= x <= 15 and 1 <= y <= 15 and 3 <= e <= 66)
                or e == s["series_v"] or x == y):
            return None
        return dict(c1_uf=x, c2_uf=y, series_v=e, target="final")
    if s["target"] == "loss":
        x = s["c1_mf"] + token[0] % 7 - 3
        y = s["c2_mf"] + token[1] % 7 - 3
        if not (1 <= x <= 12 and 1 <= y <= 12) or x == s["c1_mf"]:
            return None
        u = min(90, max(30, s["q1_mc"] // s["c1_mf"])) + token[2] % 31 - 15
    else:
        # Instantiate the symbolic ratio; the scale and voltage are new.
        k = 1 + token[0] % (12 // max(s["ratio_n"], s["ratio_d"]))
        x, y = k*s["ratio_d"], k*s["ratio_n"]
        u = 25 + token[2] % 70
    v = -(5 + token[3] % 26) if mode == "condition" else 0
    if mode == "inverse":
        u -= u % (x+y)  # exact whole-volt observation; no hidden rounding
    if x == y or u < 10 or x*u+y*v <= 5*(x+y) or x*u == s.get("q1_mc"):
        return None
    return dict(c1_mf=x, c2_mf=y, q1_mc=x*u, q2_mc=y*v,
                target="initial" if mode == "inverse" else s["target"])


def _explain(x, y, q, r, target):
    """Conservation of charge followed by field-energy accounting."""
    u = F(q+r, x+y)
    intro = ["電源につながっていないので、上側の極板間で電荷が移っても、その合計は変わらない。",
             "電流が止まると抵抗の電圧降下は0。下側も共通なので、両方の電圧が同じ U になる。",
             "Q = CV より、mF と V で計算した電荷は mC。上側の電荷は符号付きで足す。"]
    if target == "initial":
        lines = intro + [
            f"最終状態の上側の電荷は {x} × {u} + {y} × {u} = {q} mC。",
            f"接続前の右側が0 mCなので、初めに左側だけにあった電荷も {q} mC。"]
        errors = [(x*u, "左側に最後に残る分だけを数えた。"),
                  (y*u, "右側へ移動した分だけを数えた。"),
                  (abs(x-y)*u, "二つの容量を足す代わりに差を取った。"),
                  (F(x*y, x+y)*u, "十分時間が経過した回路を直列接続とみなした。"),
                  (2*x*u, "両方の容量を左側の値として計算した。"),
                  (2*y*u, "両方の容量を右側の値として計算した。"),
                  (q*F(x+y, x), "電荷を合計した後、もう一度左側への分配率で割った。")]
        return F(q), lines, errors
    initial = F(q*q, 2*x)+F(r*r, 2*y)
    final = (x+y)*u*u/2
    loss = initial-final
    lines = intro + [
        f"({x} + {y}) × U = {q} + ({r})。容量の和で割ると U = {u} V。",
        "充電中の電圧は電荷に比例する。平均電圧は最終値の半分なので、蓄えるエネルギーは QV/2 = CV²/2。mC × V は mJ。",
        f"接続後は両方を合わせて ({x} + {y}) × ({u})² ÷ 2 mJ。"]
    if target == "loss":
        value = loss
        lines += [f"接続前は Q²/(2C) を別々に足し、{q}²/({2*x}) + ({r})²/({2*y}) = {initial} mJ。",
                  f"外部の仕事はなく、減った分だけが熱。{initial} − ({final}) mJ が抵抗に移る。"]
    else:
        value = final
        lines += ["途中で熱が出るので、電荷が保存されても蓄積エネルギーは保存されない。今回は接続後に残る分だけを求める。"]
    lines += [f"1000 mJ = 1 J。途中で丸めずに換算すると約 {rounded(value/1000, 2)} J。"]
    errors = [(loss if target == "stored" else final, "発熱と、接続後に蓄えられる分を取り違えた。"),
              (initial, "接続前の全エネルギーをそのまま使った。"),
              (value*2, "エネルギーの式で平均電圧に由来する係数を落とした。"),
              (value/2, "エネルギーを求めた後、さらに2で割った。"),
              (x*u*u/2, "最終状態の左側の蓄積分だけを選んだ。"),
              (y*u*u/2, "最終状態の右側の蓄積分だけを選んだ。"),
              (F(q*q, 2*y), "左側の初めの電荷と右側の容量から求めた。")]
    if r:
        bad = F((q-r)**2, 2*(x+y))
        errors.insert(0, (bad if target == "stored" else initial-bad,
                          "上側の負電荷を正として合計した。"))
    return value/1000, lines, [(z/1000, why) for z, why in errors]


_OK = "上側全体の電荷保存と、最終電圧が共通になる条件を満たす。"


def _diagram(x, y, left, right):
    labels = [(70, 22, "R"), (190, 22, "S"), (78, 85, f"{x} mF"),
              (222, 85, f"{y} mF"), (78, 110, left), (222, 110, right)]
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 160" role="img" aria-label="接続前の回路と上側の初期電荷">'
            '<g stroke="currentColor" stroke-width="2" fill="none">'
            '<path d="M24 82V44H50M90 44H170L204 31M210 44H276V82M24 94V142H276V94"/>'
            '<path d="M8 82H40M8 94H40M260 82H292M260 94H292"/>'
            '<rect x="50" y="37" width="40" height="14"/>'
            '<circle cx="170" cy="44" r="2"/><circle cx="210" cy="44" r="2"/></g>'
            '<g font-size="14" text-anchor="middle" fill="currentColor">'
            + "".join(f'<text x="{i}" y="{j}">{v}</text>' for i, j, v in labels)
            + '</g></svg>')


def _render(p, mode, token):
    if p["target"] == "final":
        return _series_render(p, token)
    x, y, q, r, target = (p[k] for k in ("c1_mf", "c2_mf", "q1_mc", "q2_mc", "target"))
    value, lines, errors = _explain(x, y, q, r, target)
    inverse = target == "initial"
    unit = "mC" if inverse else "J"
    if value < F(1, 5):
        return None
    lower, upper, seen = [], [], [value]
    for i in sorted(range(len(errors)), key=lambda j: token[5+j]):
        z, desc = errors[i]
        if (z < F(1, 10) or rounded(z, 2) is None
                or any(abs(z-v) < max(F(1, 20), value/30) for v in seen)):
            continue
        seen.append(z)
        (lower if z < value else upper).append((z, desc))
    a, b = max(0, 4-len(upper)), min(4, len(lower))
    if a > b:
        return None
    n = a + token[4] % (b-a+1)
    chosen = lower[:n]+upper[:4-n]
    answers = scalar_choices([value]+[z for z, _ in chosen],
                             [_OK]+[w for _, w in chosen], unit, token, places=2)
    if not answers:
        return None
    if display_choices.inspect_choices([c["text"] for c in answers["choices"]],
                                       mode="C", correct=answers["correct"])["warnings"]:
        return None
    left = "?" if inverse else f"{q} mC"
    right = f"{r} mC"
    stem = (f"図の理想コンデンサは左 {x} mF、右 {y} mF。上側極板の初期電荷は左 {left}、右 {right}。"
            "下側同士は直結され、外部電源はない。上側同士を正の有限抵抗 R を介してスイッチ S でつなぎ、"
            "十分時間が経過した。損失は R の発熱だけとする。")
    if inverse:
        stem += f"接続後、下側を基準とした上側の電位は {q//(x+y)} V である。"
    label = {"initial":"左の上側極板の初期電荷", "loss":"抵抗で消費したエネルギー",
             "stored":"接続後に両方に蓄えられた全静電エネルギー"}[target]
    part = dict(number="", columns=[], formula="", lines=lines, **answers,
                prompt=f"{label} [{unit}] を小数第3位で四捨五入して選べ。")
    return dict(row=dict(stem=stem, figure=_diagram(x, y, left, right), solution_figure="", parts=[part]),
                params=p, target=target, unit=unit, rounding="小数第3位で四捨五入（中間丸めなし）")


def generate(family, mutation, spec, seed, max_attempts, deadline):
    if family != "cap" or mutation not in MODES:
        return dict(hold="unsupported", attempts=0, physical=0)
    if (not _valid(spec) or type(deadline) not in (int, float)
            or (type(deadline) is float and not isfinite(deadline))):
        return dict(hold="invalid-input", attempts=0, physical=0)
    if spec["target"] == "final" and mutation != "numeric":
        return dict(hold="unsupported", attempts=0, physical=0)
    return bounded_search(family, mutation, spec, seed, max_attempts, deadline, _draw, _render)


def _require(ok):
    if not ok:
        raise ValueError("cap-display")


def _read(v):
    """Recognize only this visible, open-switch topology and electrode orientation."""
    _require(set(v) == {"id", "subject", "sitting", "day", "row"}
             and v["subject"] == "theory" and v["day"] is None)
    row = v["row"]
    _require(set(row) == {"number", "stem", "figure", "parts"} and len(row["parts"]) == 1)
    part, = row["parts"]
    _require(set(part) == {"number", "columns", "points", "prompt", "formula", "choices"}
             and part["columns"] == [] and part["formula"] == part["number"] == ""
             and type(part["points"]) is int and part["points"] > 0 and len(part["choices"]) == 5)
    if row["stem"].startswith("初めは"):
        return _series_read(row, part)
    data = re.fullmatch(
        r"図の理想コンデンサは左 ([1-9][0-9]?) mF、右 ([1-9][0-9]?) mF。"
        r"上側極板の初期電荷は左 (\?|[1-9][0-9]{0,3} mC)、右 (0|-[1-9][0-9]{0,2}) mC。"
        r"下側同士は直結され、外部電源はない。上側同士を正の有限抵抗 R を介してスイッチ S でつなぎ、"
        r"十分時間が経過した。損失は R の発熱だけとする。"
        r"(?:接続後、下側を基準とした上側の電位は ([1-9][0-9]?) V である。)?", row["stem"])
    _require(data)
    sx, sy, left, right, voltage = data.groups()
    # Template checked independently, including the switch gap, resistor,
    # separate plates, common bottom node and label positions. No hidden markup.
    _require(row["figure"] == (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 160" role="img" aria-label="接続前の回路と上側の初期電荷">'
        '<g stroke="currentColor" stroke-width="2" fill="none">'
        '<path d="M24 82V44H50M90 44H170L204 31M210 44H276V82M24 94V142H276V94"/>'
        '<path d="M8 82H40M8 94H40M260 82H292M260 94H292"/>'
        '<rect x="50" y="37" width="40" height="14"/>'
        '<circle cx="170" cy="44" r="2"/><circle cx="210" cy="44" r="2"/></g>'
        '<g font-size="14" text-anchor="middle" fill="currentColor">'
        '<text x="70" y="22">R</text><text x="190" y="22">S</text>'
        f'<text x="78" y="85">{sx} mF</text><text x="222" y="85">{sy} mF</text>'
        f'<text x="78" y="110">{left}</text><text x="222" y="110">{right} mC</text></g></svg>'))
    x, y, r = int(sx), int(sy), int(right)
    _require(max(x, y) <= 12 and x != y and -30*y <= r <= 0)
    label = {
        "左の上側極板の初期電荷 [mC]": "initial",
        "抵抗で消費したエネルギー [J]": "loss",
        "接続後に両方に蓄えられた全静電エネルギー [J]": "stored",
    }
    prompt = part["prompt"]
    suffix = " を小数第3位で四捨五入して選べ。"
    _require(prompt.endswith(suffix))
    target = label[prompt.removesuffix(suffix)]
    _require((left == "?") == (voltage is not None) == (target == "initial"))
    if voltage:
        _require(r == 0 and 5 < int(voltage) < 100)
        q = None
    else:
        q = int(left.split()[0])
        _require(10*x <= q <= 105*x and q+r > 5*(x+y))
    return part, x, y, q, r, target, int(voltage) if voltage else None


def _solve(v):
    part, x, y, q, r, target, obs = _read(v)
    if target == "final":
        # Series capacitors had equal positive charge: a*v1=b*v2,
        # v1+v2=obs. Test the proposed common voltage by requiring
        # that half the final total charge restores the series emf.
        def emf_difference(trial):
            half_charge = (x*trial + y*trial)/2
            return half_charge/x + half_charge/y - obs
        return _judge(part, emf_difference, "V", "blind: restore series emf from trial voltage bounds")
    a, b, z = F(x, 1000), F(y, 1000), F(r, 1000)
    if obs is not None:
        # Charge that crossed R equals the increase on the right electrode.
        crossed = b*obs - z
        answer = (a*obs + crossed)*1000
        _require(10*x <= answer <= 105*x)
        unit = "mC"
    else:
        # Voltage across R decreases linearly in transferred charge.
        # Integral of the differential voltage over charge gives heat;
        # no common final voltage or sum-capacitance expression needed.
        left, right = F(q, 1000)/a, z/b
        gap = left-right
        crossed = gap / (1/a+1/b)
        heat = gap*crossed/2
        before = (a*left**2+b*right**2)/2
        _require(0 < heat < before)
        answer = heat if target == "loss" else before-heat
        unit = "J"
    return _judge(part, lambda trial: trial-answer, unit,
                  "blind: transferred charge on right plate + final left charge" if obs else
                  "blind: voltage-gap area over transferred charge in SI")


def _judge(part, residual, unit, method):
    seen, verdicts = [], []
    for i, c in enumerate(part["choices"], 1):
        _require(set(c) == {"text", "id", "math", "cells"} and c["id"] == f"c{i}"
                 and c["math"] == "" and c["cells"] == [])
        m = re.fullmatch(r"((?:0|[1-9][0-9]{0,4})\.[0-9]{2}) " + unit, c["text"])
        _require(m)
        n = F(m[1])
        _require(n > 0 and all(abs(n-t) >= F(1, 25) for t in seen))
        seen.append(n)
        sign = residual(n-F(1, 200))*residual(n+F(1, 200))
        _require(sign != 0)
        verdicts.append(sign < 0)
    _require(sum(verdicts) == 1 and (seen == sorted(seen) or seen == sorted(seen, reverse=True)))
    return dict(choice=verdicts.index(True)+1, option_verdicts=verdicts, unique=True, unit=unit,
                method=method,
                judgements=["表示の丸め範囲内" if v else "表示の丸め範囲外" for v in verdicts])


def verify_visible(visible):
    try:
        return _solve(visible)
    except (TypeError, KeyError, IndexError, ValueError, ArithmeticError, AttributeError):
        raise ValueError("display-check-failed") from None


def verify_opened(visible, check, part):
    """Template integrity only. Called after the display-only answer is locked."""
    a, x, y, q, r, target, obs = _read(visible)
    if target == "final":
        value, lines, errors = _series_teaching(x, y, obs)
        unit = "V"
    else:
        if obs is not None:
            q = (x+y)*obs-r
        value, lines, errors = _explain(x, y, q, r, target)
        unit = "mC" if obs else "J"
    _require(part["lines"] == lines and part["correct"] == check["choice"]
             and part["choices"] == a["choices"] and len(part["rationales"]) == 5)
    for i, (c, reason) in enumerate(zip(a["choices"], part["rationales"], strict=True), 1):
        refs = [(value, _OK)] if i == check["choice"] else errors
        _require(any(c["text"] == f"{rounded(n, 2)} {unit}" and reason == w for n, w in refs))


def _series_teaching(x, y, e):
    q = F(x*y*e, x+y)
    value = 2*q/(x+y)
    lines = [
        "直列で充電すると中央の導体には外から電荷が出入りしない。初めに電荷がないため、両コンデンサの電荷の大きさは同じ Q。",
        f"直列合成容量は {x} × {y} ÷ ({x} + {y}) μF。これに {e} V を掛け、Q = {q} μC。",
        "電源を外してから正極板同士を結ぶので、正極板側の合計は 2Q。発熱があってもこの電荷の和は失われない。",
        f"最終電圧は共通。電荷の和を並列合成容量で割ると、2 × ({q}) ÷ ({x} + {y}) ≈ {rounded(value, 2)} V。"]
    errors = [(q/(x+y), "一方の正極板の電荷だけを合計に使った。"),
              (q/x, "切り離し直前の左の電圧で止めた。"),
              (q/y, "切り離し直前の右の電圧で止めた。"),
              (F(e, 2), "容量が異なるのに初めの二つの電圧を単純平均した。"),
              (F(e), "並列接続後も電源がつながっているとした。"),
              (abs(q/x-q/y), "接続前の両電圧の差を最終電圧とした。")]
    return value, lines, errors


def _series_render(p, token):
    x, y, e = p["c1_uf"], p["c2_uf"], p["series_v"]
    value, lines, errors = _series_teaching(x, y, e)
    accepted = [value]
    reasons = [_OK]
    for i in sorted(range(len(errors)), key=lambda j: token[5+j]):
        z, reason = errors[i]
        if min(abs(z-v) for v in accepted) >= max(value/30, F(1, 20)) and rounded(z, 2):
            accepted.append(z)
            reasons.append(reason)
        if len(accepted) == 5:
            break
    if len(accepted) != 5:
        return None
    answers = scalar_choices(accepted, reasons, "V", token, places=2)
    if not answers or display_choices.inspect_choices([c["text"] for c in answers["choices"]],
                                                       mode="C", correct=answers["correct"])["warnings"]:
        return None
    stem = (f"初めは無電荷の理想コンデンサ（左 {x} μF、右 {y} μF）を直列にし、"
            f"全体に直流 {e} V を加えて十分充電した。電源と配線を外し、電荷を保ったまま図のように負極板同士を直結する。"
            "正極板同士は正の有限抵抗 R とスイッチ S を介して結ぶ。漏れはない。")
    fig = _diagram(x, y, "+", "+").replace(" mF", " μF")
    part = dict(number="", columns=[], formula="", lines=lines, **answers,
                prompt="S を閉じて十分時間が経過した後の両端電圧の大きさ [V] を小数第3位で四捨五入して選べ。")
    return dict(row=dict(stem=stem, figure=fig, solution_figure="", parts=[part]),
                params=p, target="final", unit="V", rounding="小数第3位で四捨五入（中間丸めなし）")


def _series_read(row, part):
    m = re.fullmatch(
        r"初めは無電荷の理想コンデンサ（左 ([1-9][0-9]?) μF、右 ([1-9][0-9]?) μF）を直列にし、"
        r"全体に直流 ([1-9][0-9]?) V を加えて十分充電した。電源と配線を外し、電荷を保ったまま図のように負極板同士を直結する。"
        r"正極板同士は正の有限抵抗 R とスイッチ S を介して結ぶ。漏れはない。", row["stem"])
    _require(m and part["prompt"] == "S を閉じて十分時間が経過した後の両端電圧の大きさ [V] を小数第3位で四捨五入して選べ。")
    x, y, e = map(int, m.groups())
    _require(x != y and max(x, y) <= 15 and 3 <= e <= 66)
    _require(row["figure"] == (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 160" role="img" aria-label="接続前の回路と上側の初期電荷">'
        '<g stroke="currentColor" stroke-width="2" fill="none">'
        '<path d="M24 82V44H50M90 44H170L204 31M210 44H276V82M24 94V142H276V94"/>'
        '<path d="M8 82H40M8 94H40M260 82H292M260 94H292"/>'
        '<rect x="50" y="37" width="40" height="14"/>'
        '<circle cx="170" cy="44" r="2"/><circle cx="210" cy="44" r="2"/></g>'
        '<g font-size="14" text-anchor="middle" fill="currentColor">'
        '<text x="70" y="22">R</text><text x="190" y="22">S</text>'
        f'<text x="78" y="85">{x} μF</text><text x="222" y="85">{y} μF</text>'
        '<text x="78" y="110">+</text><text x="222" y="110">+</text></g></svg>'))
    return part, x, y, None, None, "final", e
