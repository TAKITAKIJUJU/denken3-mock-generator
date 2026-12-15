"""Offline C mutation: one pumped-storage family, two task shapes, no admissions.

The author side uses hydraulic power (SymPy Rational). The reviewer receives a
c_producer projection only. It accounts for the energy in a complete cycle,
using SI, fractions.Fraction, a separate parser and interval comparisons.
Shared assumptions: constant head, prescribed losses and efficiencies, water
balance. Not a checker of arbitrary diagrams, topologies or free text.
"""
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import math
import re
import time

from sympy import Rational as R

from .models import canonical


# Inclusive envelopes for this draft family, not general engineering limits.
# Percentages are integers except head losses, which use per mille internally.
_COMMON = {"gross_m": (100, 600, 10), "gen_m3s": (20, 150, 5),
           "pump_m3s": (20, 150, 5), "loss_g_permille": (10, 55, 5),
           "loss_p_permille": (10, 55, 5)}
_SPLIT = {"motor_pct": (95, 99, 1), "generator_pct": (95, 99, 1),
          "pump_pct": (80, 93, 1), "turbine_pct": (80, 93, 1)}
_CYCLE = {"gen_hours": (3, 10, 1), "gen_combined_pct": (78, 93, 1),
          "pump_combined_pct": (78, 93, 1)}
_SHORT = {"gross_m", "flow_m3s", "loss_percent", *_SPLIT}
_LONG = {"gross_m", "gen_m3s", "pump_m3s", "loss_percent", *_CYCLE}


def _source(spec):
    if type(spec) is not dict or set(spec) not in (_SHORT, _LONG):
        return None
    if any(type(v) is not int and not (k == "loss_percent" and type(v) is float
                                      and math.isfinite(v)) for k, v in spec.items()):
        return None
    p = spec.copy()
    loss = p.pop("loss_percent")
    if not 1 <= loss <= 5.5 or int(10 * loss) != 10 * loss:
        return None
    p["loss_g_permille"] = p["loss_p_permille"] = int(10 * loss)
    if "flow_m3s" in p:
        p["gen_m3s"] = p["pump_m3s"] = p.pop("flow_m3s")
        if p["turbine_pct"] != p["pump_pct"] or p["motor_pct"] != p["generator_pct"]:
            return None
    return p if _admissible(p) else None


def _admissible(p):
    long = "gen_hours" in p
    bounds = {**_COMMON, **(_CYCLE if long else _SPLIT)}
    if set(p) != set(bounds):
        return False
    for k, (lo, hi, step) in bounds.items():
        if type(p[k]) is not int or not lo <= p[k] <= hi or (p[k] - lo) % step:
            return False
    if long:
        # Require distinct discharges, equal cycle volumes and a feasible day.
        if (p["gen_m3s"] == p["pump_m3s"] or
                p["gen_hours"] * (p["gen_m3s"] + p["pump_m3s"]) > 24 * p["pump_m3s"]):
            return False
    elif p["gen_m3s"] != p["pump_m3s"]:
        return False
    ep, eg = _efficiencies(p)
    return R(3, 5) < ep * eg * (1000-p["loss_g_permille"]) / (1000+p["loss_p_permille"]) < R(4, 5)


def _efficiencies(p):
    if "gen_hours" in p:
        return R(p["pump_combined_pct"], 100), R(p["gen_combined_pct"], 100)
    return (R(p["pump_pct"] * p["motor_pct"], 10000),
            R(p["turbine_pct"] * p["generator_pct"], 10000))


def _draw(source, mutation, token):
    # Hash counter, not Python's process-dependent hash or environment RNG state.
    p = {}
    for k, (lo, hi, step) in {**_COMMON, **(_CYCLE if "gen_hours" in source else _SPLIT)}.items():
        offset = 3 if k.endswith("_m3s") else 5 if k == "gross_m" else 2
        v = int.from_bytes(sha256(token + k.encode()).digest()[:4], "big")
        p[k] = source[k] + (v % (2 * offset + 1) - offset) * step
    if "gen_hours" not in p:
        p.update(gen_m3s=p["pump_m3s"], turbine_pct=p["pump_pct"], generator_pct=p["motor_pct"])
    if mutation != "condition":
        p["loss_p_permille"] = p["loss_g_permille"]
    elif p["loss_p_permille"] == p["loss_g_permille"]:
        return None
    if p["gross_m"] == source["gross_m"] or p["pump_m3s"] == source["pump_m3s"]:
        return None
    return p if _admissible(p) else None


def _literal(x):
    # For given quantities only: refuse to put an approximate given on paper.
    x = R(x)
    with localcontext() as ctx:
        ctx.prec = 30
        value = str(Decimal(int(x.p)) / int(x.q))
        if R(value) != x:
            raise ValueError("non-terminating given")
        return value


def _tenths(x):
    # Use exact integers; reject exact half-way settings for any cell.
    x = R(x)
    q, r = divmod(10 * int(x.p), int(x.q))
    if 2*r == x.q or x <= 0:
        return None
    q += int(2*r > x.q)
    return f"{q//10}.{q%10}"


def _render(p, inverse, token):
    long = "gen_hours" in p
    h, qp, qg = p["gross_m"], p["pump_m3s"], p["gen_m3s"]
    lp, lg = R(p["loss_p_permille"], 1000), R(p["loss_g_permille"], 1000)
    ep, eg = _efficiencies(p)
    hp, hg = h*(1+lp), h*(1-lg)
    given = _literal(hg if inverse else h)
    head = "発電時の有効落差" if inverse else "総落差"
    stem = (f"揚水発電所の{head}は {given} m、揚水流量は {qp} m³/s。"
            "各運転中の流量・効率・損失水頭と両運転を通した総落差は一定とする。"
            "水の密度は 1000 kg/m³、重力加速度は 9.8 m/s² とし、表以外の損失は無視する。")
    records = [(head+" [m]", given), ("揚水流量 [m³/s]", qp), ("発電流量 [m³/s]", qg),
               ("揚水損失水頭 [総落差の%]", _literal(lp*100)),
               ("発電損失水頭 [総落差の%]", _literal(lg*100))]
    if long:
        records += [("電動機・ポンプ合成効率 [%]", p["pump_combined_pct"]),
                    ("水車・発電機合成効率 [%]", p["gen_combined_pct"]),
                    ("発電時間 [h]", p["gen_hours"])]
        stem += "1日1周期で発電に使った全水量を揚水する。自然流入・放流・漏水はない。"
    else:
        records += [("電動機効率 [%]", p["motor_pct"]), ("ポンプ効率 [%]", p["pump_pct"]),
                    ("水車効率 [%]", p["turbine_pct"]), ("発電機効率 [%]", p["generator_pct"])]
    figure = "<table><tbody>" + "".join(
        f'<tr><th scope="row">{k}</th><td>{v}</td></tr>' for k, v in records) + "</tbody></table>"
    scale = 1 if long else 1000
    pu = "kW" if long else "MW"
    fields = ["揚水入力", "発電出力"]
    units = [pu, pu]
    if long:
        fields.reverse()
        fields += ["揚水時間", "揚水総合効率"]
        units += ["h", "%"]
    if inverse:
        i = fields.index("発電出力")
        fields[i], units[i] = "総落差", "m"
    columns = [f"{k} [{u}]" for k, u in zip(fields, units, strict=True)]
    prompt = ("各欄の値を小数第2位で四捨五入した組合せを選べ。揚水入力は電動機の電気入力、"
              + ("発電出力は発電機の電気出力とする。" if not inverse else "総落差は水面間の高低差とする。")
              + ("揚水総合効率は発電電力量を揚水の消費電力量で割った値とする。" if long else ""))

    # Author calculation: multiply force per second of flow by head.
    a, b = R(49*qp, 5*scale), R(49*qg, 5*scale)
    pump, gen = a*hp/ep, b*hg*eg
    tg = p.get("gen_hours", 1)
    tp = R(qg*tg, qp)
    efficiency = 100 * gen*tg/(pump*tp)
    def vector(first, second, duration=tp, eta=efficiency):
        return ([second, first, duration, eta] if long else [first, second])
    good = vector(pump, h if inverse else gen)
    rows = [(good, "総落差に対する水路損失と機器の効率を、エネルギーが流れる向きに沿って扱った。")]
    if inverse:
        rows += [
            (vector(a*hg*(1+lp)/ep, hg),
             "有効落差を総落差と見なしている。発電側で失われた分を戻す必要がある。"),
            (vector(a*h/ep, h), "総落差までは正しいが、揚水側の損失を上乗せしていない。"),
            (vector(a*hg*(1+lg)*(1+lp)/ep, hg*(1+lg)),
             "損失率の基準は有効落差ではない。総落差を基準に割り戻す。"),
            (vector(pump, hg), "有効落差には発電時の水路損失分が含まれない。総落差の欄を見直す。")]
    else:
        rows += [
            (vector(a*h/ep, b*h*eg, eta=100*ep*eg),
             "水路での損失を両方向とも無視した値。機器効率には水路損失は含まれない。"),
            (vector(a*h*(1-lp)/ep, b*h*(1+lg)*eg, eta=100*ep*eg*(1+lg)/(1-lp)),
             "損失の符号が逆。揚水時は余分に仕事が必要で、発電時は使える仕事が減る。"),
            (vector(pump, b*h*eg, eta=100*ep*eg/(1+lp)),
             "揚水側だけ損失を見込んでいる。発電にも水路損失がある。"),
            (vector(a*h/ep, gen, eta=100*ep*eg*(1-lg)),
             "発電側だけ損失を見込んでいる。揚水時の必要揚程は総落差より大きい。")]
    if long:
        # Keep several rows with correct partial cells; neither duration nor
        # efficiency alone should identify the key by a distinctive format.
        rows[2] = (vector(pump, h if inverse else gen, R(tg*qp, qg)),
                   "流量の比が逆。発電流量×発電時間と揚水流量×揚水時間が等しくなる。")
        rows[4] = (vector(pump, h if inverse else gen, eta=100*eg*ep),
                   "水量は合っているが、総合効率に水路の損失を反映していない。")
    else:
        # One distractor focuses on the machine conversion, not another loss sign.
        rows[3] = (vector(a*hp*ep, h if inverse else gen),
                   "揚水入力から水に渡るのは効率を掛けた分。所要動力からは逆に割り戻す。")
    formatted = [list(map(_tenths, v)) for v, _ in rows]
    if (any(None in cells for cells in formatted) or
            any(all(abs(R(x)-R(y)) < R(1, 5) for x, y in zip(u, v, strict=True))
                for u, v in combinations(formatted, 2))):
        return None
    order = sorted(range(5), key=lambda i: sha256(token + bytes([i])).digest())
    choices = [dict(id=f"c{j}", text="", math="", cells=formatted[i]) for j, i in enumerate(order, 1)]
    lines = []
    if inverse:
        lines.append(f"有効落差は総落差の {_literal(100*(1-lg))} %。総落差を H とすれば、"
                     f"{given}＝H×{_literal(1-lg)}。両辺を同じ係数で割ると H＝{h} m。")
    lines += [
        f"水を押し上げるときは摩擦に逆らう仕事も必要。必要揚程は {h}×(1＋{_literal(lp)})＝{_literal(hp)} m。"
        f"発電時は摩擦の分を使えず、有効落差は {h}×(1−{_literal(lg)})＝{_literal(hg)} m。",
        "毎秒流れる水の質量は流量 Q の1000倍。高さ H での位置エネルギーを毎秒分求めると"
        " 1000×9.8×Q×H W、つまり 9.8×Q×H kW。" + ("" if long else "MWへはさらに1000で割る。")]
    if not long:
        lines.append(f"直列の変換を通るたびに一部を失う。揚水側の合成効率は {p['motor_pct']}/100×"
                     f"{p['pump_pct']}/100＝{_literal(ep)}、発電側は {p['turbine_pct']}/100×"
                     f"{p['generator_pct']}/100＝{_literal(eg)}。")
    scale_text = "" if long else "÷1000"
    lines.append(f"電気入力に効率を掛ければ水に渡る動力。水に必要な動力から逆算するので、"
                 f"揚水入力は 9.8×{qp}×{_literal(hp)}÷{_literal(ep)}{scale_text} ≈ {_tenths(pump)} {pu}。")
    if not inverse or long:
        lines.append(f"発電では水の動力のうち電力になる割合を掛ける。発電出力は "
                     f"9.8×{qg}×{_literal(hg)}×{_literal(eg)}{scale_text} ≈ {_tenths(gen) or _literal(gen)} {pu}。")
    if long:
        lines += [f"同じ水量を戻す。両側とも時間を秒に直す係数は共通なので、揚水時間は "
                  f"{qg}×{tg}÷{qp} ≈ {_tenths(tp)} h。",
                  "丸め前の電力×時間で比を取ると水量と重力の係数が消える。総合効率は "
                  f"{_literal(hg)}÷{_literal(hp)}×{_literal(eg)}×{_literal(ep)}×100 ≈ {_tenths(efficiency)} %。"]
    part = dict(number="", columns=columns, prompt=prompt, formula="", choices=choices,
                correct=order.index(0)+1, lines=lines, rationales=[rows[i][1] for i in order])
    return {"row": dict(stem=stem, figure=figure, solution_figure="", parts=[part]),
            "params": p, "unit": "/".join(units), "target": "+".join(fields),
            "rounding": "各欄小数第1位、四捨五入、半刻み境界は不採用"}


def generate(family, mutation, spec, seed, max_attempts, deadline):
    attempts = physical = 0
    def hold(reason):
        return dict(hold=reason, attempts=attempts, physical=physical)
    if family != "hydro" or mutation not in ("numeric", "condition", "inverse"):
        return hold("unsupported")
    if (type(seed) is not int or not 0 <= seed < 2**63 or type(max_attempts) is not int
            or not 0 <= max_attempts <= 1000 or type(deadline) not in (float, int)
            or not math.isfinite(deadline)):
        return hold("invalid-input")
    source = _source(spec)
    if not source:
        return hold("invalid-input")
    for n in range(max_attempts):
        if time.monotonic() >= deadline:
            return hold("deadline")
        attempts += 1
        token = sha256(canonical([family, source, mutation, seed, n])).digest()
        p = _draw(source, mutation, token)
        if p is None:
            continue
        physical += 1
        result = _render(p, mutation == "inverse", token)
        if time.monotonic() >= deadline:
            return hold("deadline")
        if result:
            return dict(result, attempts=attempts, physical=physical)
    return hold("search-exhausted" if physical else "physical-exhausted")


def _check(ok):
    if not ok:
        raise ValueError("display-check-failed")


def _solve_cycle(visible):
    # Separate, closed display grammar. Do not call any author helper, parse
    # data-* fields or trust digits in the generator's hidden parameter map.
    _check(set(visible) == {"id", "subject", "sitting", "day", "row"}
           and visible["subject"] == "power" and visible["day"] is None)
    row = visible["row"]
    _check(set(row) == {"number", "stem", "figure", "parts"} and len(row["parts"]) == 1)
    part, = row["parts"]
    _check(set(part) == {"number", "columns", "points", "prompt", "formula", "choices"}
           and part["number"] == part["formula"] == ""
           and type(part["points"]) is int and part["points"] > 0)
    info = re.fullmatch(
        r"揚水発電所の(発電時の有効落差|総落差)は ([0-9]{1,3}(?:\.[0-9]{1,3})?) m、揚水流量は ([0-9]{1,3}) m³/s。"
        r"各運転中の流量・効率・損失水頭と両運転を通した総落差は一定とする。"
        r"水の密度は 1000 kg/m³、重力加速度は 9\.8 m/s² とし、表以外の損失は無視する。"
        r"(1日1周期で発電に使った全水量を揚水する。自然流入・放流・漏水はない。)?", row["stem"])
    _check(info)
    kind, head, discharge, day = info.groups()
    inv = kind == "発電時の有効落差"
    table = row["figure"]
    _check(len(table) < 2048 and re.fullmatch(
        r'<table><tbody>(?:<tr><th scope="row">[^<>]{1,36}</th><td>[0-9]{1,3}(?:\.[0-9]{1,3})?</td></tr>){8,9}</tbody></table>', table))
    pairs = re.findall(r'<th scope="row">([^<>]+)</th><td>([0-9.]+)</td>', table)
    keys = [kind+" [m]", "揚水流量 [m³/s]", "発電流量 [m³/s]", "揚水損失水頭 [総落差の%]", "発電損失水頭 [総落差の%]"]
    keys += (["電動機・ポンプ合成効率 [%]", "水車・発電機合成効率 [%]", "発電時間 [h]"] if day else
             ["電動機効率 [%]", "ポンプ効率 [%]", "水車効率 [%]", "発電機効率 [%]"])
    _check([k for k, _ in pairs] == keys and pairs[0][1] == head and pairs[1][1] == discharge)
    base, qp, qg, p, g, *rest = [Fraction(v) for _, v in pairs]
    _check(all(20 <= q <= 150 and q % 5 == 0 for q in (qp, qg))
           and all(1 <= r <= Fraction(11, 2) and (2*r).denominator == 1 for r in (p, g))
           and all(x.denominator == 1 for x in rest))
    if day:
        motor_pump, turbine_gen, hours = rest
        _check(qp != qg and 3 <= hours <= 10 and
               78 <= motor_pump <= 93 and 78 <= turbine_gen <= 93)
        eff_up, eff_down = motor_pump/100, turbine_gen/100
    else:
        motor, pump, turbine, generator = rest
        _check(qp == qg and 95 <= motor == generator <= 99 and 80 <= pump == turbine <= 93)
        hours = Fraction(1)
        eff_up, eff_down = (motor/100)*(pump/100), (turbine/100)*(generator/100)

    # Water conservation fixes the pumped duration. Instead of the author's
    # power formula, track joules for this one body of water. Inverse: solve
    # available energy = stored energy less the loss on the way down.
    seconds = hours * 3600
    volume = seconds * qg
    refill = volume / qp
    _check(not day or seconds + refill <= 86400)
    weight = volume * 1000 * Fraction("9.8")
    stored = weight * base
    if inv:
        stored = 100 * stored / (100 - g)
    gross = stored / weight
    _check(100 <= gross <= 600 and gross % 10 == 0)
    in_joules = (stored + stored*p/100) / eff_up
    out_joules = (stored - stored*g/100) * eff_down
    _check(0 < out_joules < stored < in_joules and 60 < 100*out_joules/in_joules < 80)
    watts_in, watts_out = in_joules/refill, out_joules/seconds
    if day:
        expected = [gross if inv else watts_out/1000, watts_in/1000, refill/3600, 100*out_joules/in_joules]
        columns = ["総落差 [m]" if inv else "発電出力 [kW]", "揚水入力 [kW]", "揚水時間 [h]", "揚水総合効率 [%]"]
    else:
        expected = [watts_in/1000000, gross if inv else watts_out/1000000]
        columns = ["揚水入力 [MW]", "総落差 [m]" if inv else "発電出力 [MW]"]
    prompt = "各欄の値を小数第2位で四捨五入した組合せを選べ。揚水入力は電動機の電気入力、"
    prompt += "総落差は水面間の高低差とする。" if inv else "発電出力は発電機の電気出力とする。"
    if day:
        prompt += "揚水総合効率は発電電力量を揚水の消費電力量で割った値とする。"
    _check(part["columns"] == columns and part["prompt"] == prompt and len(part["choices"]) == 5)
    _check(all((10*v).denominator != 2 for v in expected))
    vectors, verdicts, reasons = [], [], []
    for i, c in enumerate(part["choices"], 1):
        _check(set(c) == {"text", "math", "id", "cells"} and c["id"] == f"c{i}"
               and c["text"] == c["math"] == "" and type(c["cells"]) is list
               and len(c["cells"]) == len(expected)
               and all(re.fullmatch(r"(?:0|[1-9][0-9]{0,7})\.[0-9]", v) for v in c["cells"]))
        cells = list(map(Fraction, c["cells"]))
        _check(all(v > 0 for v in cells) and
               all(any(abs(a-b) >= Fraction(1, 5) for a, b in zip(cells, other, strict=True))
                   for other in vectors))
        vectors.append(cells)
        mismatch = [k for k, a, b in zip(columns, cells, expected, strict=True) if abs(a-b)*20 >= 1]
        verdicts.append(not mismatch)
        reasons.append("水量・仕事収支による全欄の丸め区間に一致" if not mismatch else
                       "仕事・水量収支の丸め区間外：" + "、".join(mismatch))
    _check(sum(verdicts) == 1)
    return dict(choice=verdicts.index(True)+1, option_verdicts=verdicts, unique=True,
                method="blind: cycle volume and mechanical/electrical energy balance in SI",
                judgements=reasons, unit="/".join(k.split("[")[1][:-1] for k in columns))


def verify_visible(visible):
    """Check only the unsealed learner projection. A result is not a review receipt."""
    try:
        return _solve_cycle(visible)
    except (TypeError, KeyError, ValueError, IndexError, ArithmeticError, AttributeError):
        raise ValueError("display-check-failed") from None
