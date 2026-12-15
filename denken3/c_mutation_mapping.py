"""Private, read-only C authoring leads. Not a source of parameterSpec or approval.

Only the named projection is read. AI prose supplies review cues, NEVER numbers,
equations, code, or constraints for execution. Stem offsets refer to the restricted plain-text projection (_plain).
"""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
from pathlib import Path
import re
import time
from unicodedata import normalize

from . import c_source
from .catalog.adapt import AUTHORING_FIELDS
from .models import canonical, digest


_CUES = {
    "resistance": r"抵抗|Ω|R[1-3]\b", "potential": r"電圧|電位|電源|[0-9]V",
    "current": r"電流", "polarity": r"極性|符号|向き", "node": r"ミルマン|節点|キルヒホッフ",
    "positive": r">\s*0(?!\.)|正の", "loss": r"損失|水頭", "power": r"電力|出力|入力",
    "power-factor": r"力率|cos[φθ]", "power-ratio": r"電力比|[PW]1/[PW]2|[PW]2/[PW]1",
    "balance": r"平衡|収支", "constant": r"一定|不変|変化しない", "ceiling": r"(?:<=|≦|≤)\s*1",
    "flow": r"流量|水量|揚水量|Q[PG]|蒸気量|蒸気流量", "head": r"(?<!熱)落差|揚程", "heat-drop": r"熱落差",
    "efficiency": r"効率|η", "duration": r"時間|TG", "enthalpy": r"エンタルピー|h1|h2",
    "reciprocal": r"逆数|割らず|逆に|取り違え", "square": r"2乗|二乗", "square-root": r"平方根",
    "omission": r"忘れ|見落|無視", "conversion": r"換算|変換", "inversion": r"逆算|逆問",
    "capacitor": "電荷|静電容量|コンデンサ", "frequency": "周波数|角速度",
    "phase": "位相|進み|遅れ", "rms": "実効値|最大値", "impedance": "インピーダンス|リアクタンス",
    "topology": r"並列|直列|短絡|開放|同型|類題|同系統|同一公式|接続",
}
_UNCERTAIN = r"不明|未確認|不確|判読|曖昧|推測|推定|かもしれ|おそらく|[?□�]"
_NEGATION = r"ない|なく|否定|不可|禁止|不可能|誤り|該当せず|除外|できず|ではな|[≠]"
_KINDS = ("skill", "check-method", "precondition", "editable", "limit", "misconception",
          "alternative", "inverse", "wire-review", "similarity")
_FAMILIES = {
    "theory:単相交流": ("ac", r"^(?=.*(?:抵抗|R))(?=.*(?:コンデンサ|静電容量))(?=.*(?:直列|周波数))", "series-rc"),
    "theory:静電気": ("cap", r"^(?=.*(?:コンデンサ|C_?1))(?=.*(?:並列|接続|スイッチ))"
                   r"(?=.*(?:電荷|充電|電気量))(?=.*(?:エネルギー|熱|端子間電圧))", "charge-balance"),
    "theory:直流回路": ("dc", r"直流|抵抗|電流|電圧", "node-balance"),
    "power:水力発電": ("hydro", r"揚水", "cycle-energy"),
    "power:送電": ("line", r"線路損失", "line-loss"),
    "power:配電": ("line", r"線路損失", "line-loss"),
    "power:汽力発電": ("steam-turbine", r"タービン", "enthalpy-balance"),
}


def _leaves(obj, depth=0):
    if depth > 3:
        raise ValueError("depth")
    if type(obj) is str and len(obj) <= 4096:
        yield normalize("NFKC", obj)
    elif type(obj) in (list, dict) and len(obj) <= 40:
        # Never disclose arbitrary AI dictionary keys.
        for child in obj.values() if isinstance(obj, dict) else obj:
            yield from _leaves(child, depth + 1)
    else:
        raise ValueError("unsafe-shape")


def analyze(hints):
    """Field-aware leads; uncertainty and negative contexts are kept out of proposals."""
    result = {}
    for field, kind in zip(AUTHORING_FIELDS, _KINDS, strict=True):
        obj = hints.get(field) if type(hints) is dict else None
        try:
            texts = [] if obj is None else list(_leaves(obj))
            if sum(map(len, texts)) > 8192:
                raise ValueError("size")
        except ValueError:
            result[field] = dict(kind=kind, state="ambiguous", cues=[])
            continue
        signs = defaultdict(set)
        for text in texts:
            for clause in re.split(r"[。;\n]", text):
                sign = ("uncertain" if re.search(_UNCERTAIN, clause) else
                        "negative" if re.search(_NEGATION, clause) else "mention")
                for tag, pattern in _CUES.items():
                    if re.search(pattern, clause):
                        signs[tag].add(sign)
        cues = [{"category": k, "context": sorted(signs[k])} for k in sorted(signs)]
        if not any(t.strip() for t in texts):
            state = "missing"
        elif any({"mention", "negative"} <= s for s in signs.values()) or any("矛盾" in t for t in texts):
            state = "conflict"
        elif any(re.search(_UNCERTAIN, t) for t in texts):
            state = "uncertain"
        elif any(re.search(_NEGATION, t) for t in texts):
            state = "negation-review"
        else:
            state = "unverified" if signs else "unresolved"
        result[field] = dict(kind=kind, state=state, cues=cues)
    return result


# Strict label + unit grammars. No generic "nearest number" match. The denominator
# of a ratio and the direction of an efficiency conversion are part of the label.
_STEAM = [
    ("generator_mw", "MW", r"発電機出力(?:が|は)?"),
    ("shaft_mw", "MW", r"タービン出力(?:が|は)?"),
    ("generator_pct", "%", r"発電機の?効率(?:が|は)?"),
    ("turbine_pct", "%", r"タービンの?効率(?:が|は)?"),
    ("inlet_kjkg", "kJ/kg", r"タービン入口(?:における蒸気の)?比?エンタルピー(?:が|は)?"),
    ("outlet_kjkg", "kJ/kg", r"(?:復水器入口|タービン出口)(?:における蒸気の)?比?エンタルピー(?:が|は)?"),
    ("flow_th", "t/h", r"使用蒸気量(?:が|は)?"),
]
_HYDRO = [
    ("gross_m", "m", r"総落差(?:\s*:\s*H0\s*=|は)?"),
    ("loss_percent", "%", r"損失水頭(?:は揚水・発電共に総落差の|:\s*h[GP]\s*=\s*H0\s*の)"),
    ("flow_m3s", "m3/s", r"共に流量は"),
    ("gen_m3s", "m3/s", r"発電使用水量:\s*QG\s*="),
    ("pump_m3s", "m3/s", r"揚水量:\s*QP\s*="),
    ("gen_combined_pct", "%", r"発電運転時の効率:[^\n=]{1,60}="),
    ("pump_combined_pct", "%", r"ポンプ運転時の効率:[^\n=]{1,60}="),
    ("gen_hours", "h", r"発電運転時間:\s*TG\s*="),
    ("pump_pct turbine_pct", "%", r"ポンプ効率・水車効率共に"),
    ("generator_pct motor_pct", "%", r"発電効率・電動機効率共に"),
]
_DC = {
    "left_v": (r"左側直流電(?:圧源|源)(?:\(上正極\))?", "V"),
    "right_v": (r"右側直流電(?:圧源|源)(?:\([上下]正極\))?", "V"),
    "left_ohm": ("左上抵抗", "Ω"), "right_ohm": ("右上抵抗", "Ω"),
    "center_ohm": ("中央縦抵抗", "Ω"),
}


# Bounded, exact numeric grammar for *review leads*. Parse before NFKC folds
# superscripts into digits. Do not interpret algebra, dimensionless powers,
# or missing units as engineering quantities.
_SUP = "⁺⁻⁰¹²³⁴⁵⁶⁷⁸⁹"
_DEC = r"[0-9]{1,10}(?:\.[0-9]{1,10})?"
_LIT = rf"[+-]?{_DEC}(?:\s*/\s*[0-9]{{1,10}}|(?:[eE]|[×*]\s*10\^)[+-]?[0-9]{{1,2}})?"
_BASE = {"V": "voltage", "A": "current", "Ω": "resistance", "Hz": "frequency",
         "F": "capacitance", "C": "charge", "H": "inductance", "W": "power", "J": "energy",
         "J/kg": "specific-energy", "m": "length", "s": "time", "rad": "angle", "%": "percent",
         "W·h": "electric-energy", "kg/s": "mass-flow", "m3/s": "flow", "kg": "mass",
         "rad/s": "angular-frequency", "h": "duration", "V/m": "electric-field"}
_UNITS = {k: (k, Fraction(1)) for k in _BASE}
_UNITS.update({"t/h": ("kg/s", Fraction(5, 18)), "t": ("kg", Fraction(1000)),
               "Wh": ("W·h", Fraction(1))})
for _prefix, _power in (("M", 6), ("k", 3), ("m", -3), ("μ", -6), ("u", -6), ("n", -9), ("p", -12)):
    for _key in ("V", "A", "Ω", "Hz", "F", "C", "H", "W", "J", "J/kg", "m", "s", "Wh", "V/m"):
        _UNITS[_prefix + _key] = (_UNITS[_key][0], Fraction(10)**_power)
_UNIT = "(?:" + "|".join(map(re.escape, sorted(_UNITS, key=len, reverse=True))) + r")(?![A-Za-z0-9/^Ωμ·])"
_INLINE = re.compile(r"(?<![+*/.0-9a-zA-Z_×^-])(" + _LIT + r")\s*(" + _UNIT + r")")
_VARIABLE = re.compile(r"([A-Za-z](?:_?[a-zA-Z0-9]{1,3})?)\s*\[(" + _UNIT + r")\]")


def _plain(s):
    # Offsets in the typed trace refer to this projection, not original bytes.
    s = re.sub(r"(?<=[1１][0０])([" + _SUP + r"]+)", lambda m: "^" + m[1], s)
    s = normalize("NFKC", s).replace("−", "-").replace("⁄", "/")
    s = re.sub(r"\\(?:mathrm|text)\{([a-zA-Z/%]+)\}", r"\1", s)
    s = re.sub(r"\\(?:d?frac)\{([0-9]+)\}\{([0-9]+)\}", r"\1/\2", s)
    s = re.sub(r"\^\{([+-]?[0-9]+)\}", r"^\1", s)
    return (s.replace("\\times", "×").replace("\\Omega", "Ω").replace("\\mu", "μ")
            .replace("\\,", " ").replace("\\%", "%").replace("$", "").replace("m^3/s", "m3/s"))


def _read_value(raw):
    if type(raw) not in (str, int, float) or len(str(raw)) > 96:
        return None
    s = _plain(str(raw)).strip()
    if not re.fullmatch(_LIT, s):
        return None
    s = re.sub(r"\s+", "", s)
    parts = re.split(r"[×*]10\^|[eE]", s)
    if len(parts) > 1 and abs(int(parts[1])) > 15:
        return None
    try:
        return Fraction(parts[0]) * (Fraction(10)**int(parts[1]) if len(parts) > 1 else 1)
    except (ValueError, ZeroDivisionError):
        return None


def _quantities(stem, conditions, flags):
    # Leave variable bindings unresolved whenever more than one interpretation
    # exists. Fractions are emitted as strings, never evaluated by a client.
    rows, grouped = [], defaultdict(list)

    def emit(source, symbol, raw, unit, unknown=False, hint=""):
        if unit not in _UNITS:
            if raw is not None:
                flags.add("unit-review")
            return
        base, scale = _UNITS[unit]
        number = _read_value(raw)
        state = "unknown" if unknown else "ambiguous" if number is None else "given"
        if re.search(_UNCERTAIN + r"|未知|矛盾|ではない|でない", hint):
            state = "ambiguous"
        if not re.fullmatch(r"[A-Za-z](?:_?[A-Za-z0-9]{1,4})?", symbol):
            symbol = None
        row = dict(source=source, symbol=symbol, unit=base, printedUnit=unit,
                   value=str(number * scale) if number is not None else None,
                   state=state, role=_BASE[base])
        qualifiers = {"maximum": "最大値|波高", "rms": "実効値", "lag": "遅れ", "lead": "進み",
                      "upper-positive": "上正極", "lower-positive": "下正極",
                      "down": "下向き", "up": "上向き", "reactance": "リアクタンス"}
        row["qualifiers"] = [key for key, pat in qualifiers.items() if re.search(pat, hint)]
        if "reactance" in row["qualifiers"] and base == "Ω":
            row["role"] = "reactance"
        if symbol:
            grouped[symbol.replace("_", "")].append(row)
        rows.append(row)

    for i, c in enumerate(conditions):
        symbol, unit = _plain(c.get("symbol") or ""), _plain(c.get("unit") or "")
        hint = _plain(c.get("meaning") or "")
        raw = c.get("value")
        if unit:
            emit(f"conditions[{i}]", symbol, raw, unit, raw is None and not c.get("exact_expression"), hint)
        elif raw is not None:
            flags.add("unit-review")
    for match in _INLINE.finditer(stem):
        label = re.search(r"(?<![A-Za-z0-9])([CQIERVf]_?[12]?)\s*=\s*$", stem[max(0, match.start(1)-16):match.start(1)])
        emit(f"stem:{match.start(1)}", label[1] if label else "", match[1], match[2])
    for match in _VARIABLE.finditer(stem):
        if not re.search(r"の値|を求め|の大きさ|として|を計算", stem[match.end():match.end()+14]):
            continue
        emit(f"stem:{match.start(1)}", match[1], None, match[2], True)
    for entries in grouped.values():
        if len({(r["unit"], r["value"]) for r in entries}) > 1:
            flags.add("inconsistent-symbol")
            for r in entries:
                r["state"] = "ambiguous"
    return rows


def _decimal(raw, mul, flags):
    # Never turn a repeating quantity into an apparently exact float.
    val = _read_value(raw)
    if val is not None:
        val *= mul
        if val.denominator == 1:
            return int(val)
        if Fraction(str(float(val))) == val:
            return float(val)
    flags.add("precision-review")


def _new_family(family, stem, quantities, diagrams, add, flags):
    # Only unit-explicit conditions and narrow, labelled capacitor clauses
    # can bind these roles. No computed figure labels are consulted.
    if family == "ac":
        rules = {"R": ("r_ohm", "Ω", 1, "Ω"), "E": ("v_rms", "V", 1, "V"),
                 "V": ("v_rms", "V", 1, "V"), "I": ("i_mA", "A", 1000, "mA"),
                 "f": ("frequency_hz", "Hz", 1, "Hz"), "f1": ("frequency_hz", "Hz", 1, "Hz"),
                 "f2": ("next_hz", "Hz", 1, "Hz"), "C": ("cap_uF", "F", 10**6, "μF")}
        flags.add("verify-phasor-convention")
        if "直列" not in stem or re.search("並列|コイル|誘導", stem):
            flags.add("unsupported-connection")
        if re.search("最大値|波高|瞬時値", stem):
            flags.add("rms-conflict")
        if re.search("周波数.{0,50}(?:変え|変更|変化|にした)", stem):
            wanted, sought = {"frequency_hz", "next_hz", "r_ohm", "v_rms", "i_mA"}, ["current"]
        else:
            wanted = {"frequency_hz", "cap_uF", "v_rms", "i_mA"}
            sought = ["resistance"] if re.search(r"抵抗(?:値)?\s*R?.{0,10}(?:の値|求め|として)", stem) else []
    else:
        rules = {"C1": ("c1_mf", "F", 1000, "mF"), "C2": ("c2_mf", "F", 1000, "mF"),
                 "Q1": ("q1_mc", "C", 1000, "mC"), "Q2": ("q2_mc", "C", 1000, "mC")}
        flags.add("verify-charge-and-switch-state")
        reconnect = "直列" in stem and "並列" in stem and "切り離" in stem
        if (("並列" not in stem and "スイッチ" not in stem)
                or re.search("3個|三つ", stem) or ("直列" in stem and not reconnect)):
            flags.add("unsupported-connection")
        wanted = {"c1_mf", "c2_mf", "q1_mc", "q2_mc", "target"}
        sought = []
        for label, cue in (("loss", r"失われ|消費|損失|減少"), ("stored", r"蓄えられ.{0,16}エネルギー")):
            if re.search(cue, stem):
                sought.append(label)
                add("target", label, "quantity", "stem:energy-change")
        if reconnect and "端子間電圧" in stem:
            wanted = {"c1_uf", "c2_uf", "series_v", "target"}
            sought.append("final")
            add("target", "final", "quantity", "stem:terminal-voltage")
            if not re.search("同じ極性|同極性", stem):
                flags.add("verify-plate-polarity")
            for m in re.finditer(r"直流電圧\s*(" + _LIT + r")\s*(" + _UNIT + ")", stem):
                base, scale = _UNITS[m[2]]
                if base == "V":
                    add("series_v", _decimal(m[1], scale, flags), "V", f"stem:{m.start(1)}")
        if sought == ["stored"]:
            wanted = {"ratio_n", "ratio_d", "q2_mc", "target"}
            # Inverted ratios exist in legacy catalog entries. A missing
            # denominator, contradictory order, or unknown state must NOT
            # be filled from the official reference here.
            flags.add("verify-capacitance-ratio")
            for m in re.finditer(r"充電されていない静電容量\s*\(([1-9])/([1-9])\)C\[F\]", stem):
                if re.search(r"充電された静電容量\s*C\[F\]", stem[:m.start()]):
                    add("ratio_n", int(m[1]), "ratio", f"stem:{m.start(1)}")
                    add("ratio_d", int(m[2]), "ratio", f"stem:{m.start(2)}")
                    add("q2_mc", 0, "mC", f"stem:{m.start()}:uncharged")
        for m in re.finditer(r"(?<![A-Za-z0-9])([CQ])_?([12])\s*=\s*(" + _LIT + r")\s*(" + _UNIT + ")", stem):
            base, scale = _UNITS[m[4]]
            if (m[1], base) in (("C", "F"), ("Q", "C")):
                if reconnect and base == "F":
                    add("c" + m[2] + "_uf", _decimal(m[3], scale * 10**6, flags),
                        "μF", f"stem:{m.start(3)}")
                else:
                    name = ("c" + m[2] + "_mf") if base == "F" else ("q" + m[2] + "_mc")
                    add(name, _decimal(m[3], scale * 1000, flags), "m" + base, f"stem:{m.start(3)}")
        zero = re.search(r"C_?2(?:の|は|には)(?:初期)?(?:電気量|電荷)(?:は|が)?(?:ゼロ|0(?![.0-9])|ない)", stem)
        if zero:
            add("q2_mc", 0, "mC", f"stem:{zero.start()}")
    if family == "ac":
        conditions = [q for q in quantities if q["source"].startswith("conditions[") and q["state"] == "given"]
        if "next_hz" in wanted and {"f1", "f2"} <= {(q["symbol"] or "").replace("_", "") for q in conditions}:
            rules["I1"] = rules["I"]
        for u in ("V", "A"):
            if sum(q["unit"] == u for q in conditions) > 1:
                flags.add("multiple-operating-points")
                for label in list(rules):
                    if rules[label][1] == u:
                        del rules[label]
    for r in quantities:
        symbol = (r["symbol"] or "").replace("_", "")
        if symbol not in rules or r["state"] != "given" or not r["source"].startswith("conditions["):
            continue
        key, base, scale, unit = rules[symbol]
        if base != r["unit"] or "reactance" in r["qualifiers"]:
            flags.add("unit-mismatch")
            continue
        if key in ("i_mA", "v_rms") and ("rms-conflict" in flags or "maximum" in r["qualifiers"]):
            flags.add("rms-conflict")
            continue
        number = Fraction(r["value"]) * scale
        if number.denominator != 1:
            flags.add("non-integral-spec")
            continue
        add(key, int(number), unit, r["source"])
    if len(diagrams) > 1:
        flags.add("multiple-figures")
    if family == "ac" and len(diagrams) == 1:
        g = diagrams[0]["evidence"]
        parts = g["components"] + g["sources"]
        # Closed, single-loop series RC: no extra edge or switch, no self-loop,
        # both source terminals distinct. Not a general topology recognizer.
        links = [frozenset(p["connected_nodes"]) for p in parts]
        if (sorted(p["type"] for p in g["components"]) != ["capacitor", "resistor"]
                or g.get("switches") or len(g["sources"]) != 1
                or g["sources"][0]["type"] != "ac_voltage_source"
                or any(len(n) != 2 for n in links) or len(set(links)) != 3
                or len(set().union(*links)) != 3):
            flags.add("unsupported-connection")
    return wanted, sought


def _shape(family, diagrams, stem):
    # This is an editorial triage of the old 93 misses, not proof of support
    # or a declaration about the original PDF's completeness.
    if family == "dc":
        originals = [d.get("evidence") for d in diagrams if d.get("role", "original") == "original"]
        if len(originals) != 1:
            return "missing-figure" if not originals else "multiple-originals"
        graph = originals[0]
        if graph.get("switches"):
            return "switching"
        types = Counter(e.get("type") for e in graph["sources"] + graph["components"])
        if types != {"dc_voltage_source": 2, "resistor": 3}:
            return "component-mismatch"
        if not all(e.get("value") is not None for e in graph["sources"] + graph["components"]):
            return "unknown-or-symbolic-component"
        return "verify-incidence"
    if re.search(r"式として|式を選|式を表", stem):
        return "symbolic-target"
    if family == "steam-turbine" and re.search(r"ランキン|ボイラ効率|コンバインド", stem):
        return "other-heat-cycle"
    if family == "hydro" and re.search(r"核分裂", stem):
        return "mixed-energy-chain"
    return "check-conditions"


def _dc(conditions, diagrams, stem, add, flags):
    roles = {}
    for i, c in enumerate(conditions):
        for name, (label, unit) in _DC.items():
            meaning = normalize("NFKC", c.get("meaning") or "")
            if not re.fullmatch(label, meaning):
                continue
            if c.get("unit") != unit:
                flags.add("unit-mismatch")
                continue
            if name in roles:
                flags.add("ambiguous-components")
            roles[name] = c
            add(name, c.get("value"), unit, f"conditions[{i}]")
            if name == "right_v" and "正極" in meaning:
                add("right_positive_top", "上正極" in meaning, "polarity", f"conditions[{i}].meaning")
    if "端子間電圧" in stem:
        add("target", "voltage", "quantity", "stem:terminal-voltage")
    if "電流" in stem and "電流を図" in stem:
        add("target", "current", "quantity", "stem:branch-current")
        flags.add("review-current-reference")
    if len(diagrams) != 1:
        flags.add("missing-or-ambiguous-figure")
        return
    if set(roles) != set(_DC):
        flags.add("unresolved-topology")
        return
    figure = diagrams[0]["evidence"]
    parts = figure["components"] + figure["sources"]
    by_symbol = {p["symbol"]: p for p in parts}
    if (figure.get("switches") or len(parts) != 5 or len(by_symbol) != 5
            or set(by_symbol) != {r["symbol"] for r in roles.values()}):
        flags.add("unresolved-topology")
        return
    nodes = {}
    for name, c in roles.items():
        p = by_symbol[c["symbol"]]
        if (p.get("type") != ("resistor" if name.endswith("_ohm") else "dc_voltage_source")
                or c["value"] != p["value"] or c["unit"] != p["unit"]):
            flags.add("figure-mismatch")
        nodes[name] = set(p["connected_nodes"])
    # Node names are not role identifiers; locate junction and return by incidence.
    junction, = nodes["center_ohm"] & nodes["right_ohm"] & nodes["left_ohm"]
    common, = nodes["center_ohm"] & nodes["right_v"] & nodes["left_v"]
    if junction == common or len(set.union(*nodes.values())) != 4 or any(len(n) != 2 for n in nodes.values()):
        flags.add("unresolved-topology")
        return
    for side in ("left", "right"):
        source = side + "_v"
        terminal, = nodes[source] & nodes[side + "_ohm"]
        if (terminal in (junction, common) or nodes[source] != {terminal, common}
                or nodes[side + "_ohm"] != {terminal, junction}):
            flags.add("unresolved-topology")
            continue
        polarity = by_symbol[roles[source]["symbol"]]["polarity_reference"]
        if polarity == f"{terminal}(+) / {common}(-)":
            positive = True
        elif polarity == f"{common}(+) / {terminal}(-)":
            positive = False
        else:
            flags.add("unknown-polarity")
            continue
        if side == "right":
            add("right_positive_top", positive, "polarity", "circuits[0].evidence.sources:incidence")
        elif not positive:
            flags.add("unsupported-polarity")


def _line(stem, add, flags):
    numeric = "(" + _LIT + ")"
    for name, cue in {"three-wire": "三相3線", "loss": r"線路損失は変わらなかった",
                      "voltage": r"端子電圧は変わらない"}.items():
        if not re.search(cue, stem):
            flags.add("check-" + name)
    # A % is not a fraction. Bind unindexed factors to their explicit W subscripts.
    for match in re.finditer(r"力率\s*" + numeric + r"\s*%\s*[,、]\s*W_?([12])\b", stem):
        add("pf" + match[2] + "_pct", _decimal(match[1], 1, flags), "%", f"stem:{match.start(1)}")
    for match in re.finditer(r"力率\s*cosφ([12])\s*=\s*" + numeric + r"(?=\s*\(遅れ\))", stem):
        add("pf" + match[1] + "_pct", _decimal(match[2], 100, flags), "%", f"stem:{match.start(2)}:ratio-to-pct")
    for match in re.finditer(r"P_?1がP_?2の" + numeric + "倍", stem):
        add("p1_over_p2", _decimal(match[1], 1, flags), "ratio", f"stem:{match.start(1)}")


def _wanted(family, stem):
    if family == "dc":
        return set(_DC) | {"right_positive_top", "target"}
    if family == "line":
        return {"pf1_pct", "p1_over_p2" if "倍であった" in stem else "pf2_pct"}
    if family == "hydro":
        return {"gross_m", "loss_percent"} | (
            {"gen_m3s", "pump_m3s", "gen_combined_pct", "pump_combined_pct", "gen_hours"}
            if "発電運転時間" in stem else {"flow_m3s", "pump_pct", "turbine_pct", "generator_pct", "motor_pct"})
    if family == "steam-turbine":
        return {"inlet_kjkg", "outlet_kjkg"} | (
            {"generator_mw", "generator_pct", "flow_th"} if "発電機出力" in stem
            else {"shaft_mw", "turbine_pct"})
    return set()


def propose(topic, section, stem, conditions, diagrams, hints):
    """Extract review candidates, never an executable plan; no access to answer/solution."""
    leads = analyze(hints)
    flags, values = set(), defaultdict(list)
    row = dict(delivery="HOLD", family=None, analysis=leads, offers={}, notes=[], quantities=[],
               missing=[], ambiguous=[], state="unsupported")
    if not isinstance(stem, str) or not stem.strip() or len(stem) > 4096:
        return {**row, "state": "missing", "notes": ["stem"]}
    stem = _plain(stem)
    if topic not in _FAMILIES or section != "A":
        return row
    family, marker, check = _FAMILIES[topic]
    if not re.search(marker, stem, re.S) or (family == "line" and "力率" not in stem):
        return row
    row.update(family=family, suggestedCheck=check)
    if re.search(r"[�□?]|判読不能|OCR欠損", stem):
        flags.add("ocr-review")
    if re.search(r"(?:ではな|でない|未確定|不明|矛盾|と異なる|とは限ら|否定|でなく|未確認|変わったとする|一定でない)", stem):
        flags.add("negation-or-conflict")
    if re.search(r"(?:変わらない|一定).{0,24}(?:ではな|でな|とは限ら)|(?:ではな|でな)く", stem):
        flags.add("check-condition-scope")
    if re.search("図|表[にの]", stem) and not diagrams:
        flags.add("check-missing-figure")
    if any(x["state"] in ("conflict", "uncertain") for x in leads.values()):
        flags.add("review-analysis")

    def add(name, val, unit, pointer):
        if unit == "polarity":
            valid = type(val) is bool
        elif unit == "quantity":
            valid = val in ("current", "voltage", "loss", "stored", "final")
        else:
            valid = type(val) in (int, float) and (0 < val <= (100 if unit == "%" else 1e7)
                                                   or (name == "q2_mc" and val == 0))
            if valid and int(val) == val:
                val = int(val)
        if not valid:
            flags.add("invalid-value")
            return
        values[name].append(dict(unit=unit, value=val, source=pointer))

    wanted = _wanted(family, stem)
    try:
        row["quantities"] = _quantities(stem, conditions, flags)
        row["shape"] = _shape(family, diagrams, stem)
        if family in ("ac", "cap"):
            wanted, row["sought"] = _new_family(family, stem, row["quantities"], diagrams, add, flags)
        elif family == "dc":
            _dc(conditions, diagrams, stem, add, flags)
        elif family == "line":
            _line(stem, add, flags)
        else:
            for keys, unit, label in (_HYDRO if family == "hydro" else _STEAM):
                for match in re.finditer(label + r"\s*(" + _LIT + r")\s*(" + _UNIT + ")", stem):
                    if _UNITS[match[2]][0] != _UNITS[unit][0]:
                        flags.add("unit-mismatch")
                        continue
                    scale = _UNITS[match[2]][1] / _UNITS[unit][1]
                    for name in keys.split():
                        add(name, _decimal(match[1], scale, flags), unit, f"stem:{match.start(1)}")
            if family == "steam-turbine" and any(v["value"] > 5000 for k, vals in values.items()
                                                   if k.endswith("_kjkg") for v in vals):
                # A trigger for checking the printed scale, not a replacement value.
                flags.add("review-enthalpy-scale")
    except (KeyError, ValueError, TypeError, AttributeError, IndexError):
        flags.add("missing-or-malformed-structure")
    if family == "hydro":
        row["sought"] = [key for key, label in (("generation", "発電機?出力|発電出力"),
                          ("pump", "電動機入力|揚水入力"), ("duration", "揚水所要時間"),
                          ("efficiency", "揚水総合効率")) if re.search(label, stem)]
    elif family == "line":
        row["sought"] = (["power-ratio"] if re.search(r"W_?2\s*は\s*W_?1\s*の何倍", stem)
                         else ["power-factor"] if re.search(r"力率cosφ2.{0,6}の値", stem) else [])
    elif family == "steam-turbine":
        row["sought"] = [key for key, label in (("turbine-efficiency", "タービン効率の値"),
                          ("steam-flow", "蒸気量の値")) if label in stem]
    elif family == "dc":
        row["sought"] = [v["value"] for v in values.get("target", [])]
    row.setdefault("sought", [])
    if family == "cap" and "q2_mc" in values and any(v["value"] for v in values["q2_mc"]):
        flags.add("not-initially-uncharged")
    if family == "ac" and "next_hz" in values and "next_hz" not in wanted:
        # A second frequency alone does not tell us which quantity is being asked.
        flags.add("check-frequency-change")
    if not row["sought"]:
        flags.add("unknown-target")
    ambiguous = [name for name, vals in values.items()
                 if len({v["value"] for v in vals}) > 1]
    if ambiguous:
        flags.add("multiple-values")
    nums = [v[0]["value"] for v in values.values() if type(v[0]["value"]) in (int, float)]
    if len(set(nums)) != len(nums):
        flags.add("repeated-number-check-roles")
    if set(values) - wanted:
        flags.add("unexpected-role")
    missing = sorted(wanted - values.keys())
    row.update(offers=dict(values), missing=missing, notes=sorted(flags), ambiguous=sorted(ambiguous),
               state="missing" if missing else "ambiguous" if flags else "proposed")
    row["review"] = sorted(flags | {"official-paper", "sought-and-conditions", "printed-units"}
                           | ({"graphic-bindings"} if diagrams else set()))
    return row


_SELECT = """
    SELECT d.subject||':'||d.topic, json_extract(i.body,'$.category'),
           json_extract(i.body,'$.stem'), json_extract(i.body,'$.conditions'),
           json_extract(i.body,'$.circuits'),
           json_extract(i.body,'$.ai_analysis.original_question_generation'),
           i.id, i.revision, i.content_hash{location}
    FROM current_items i JOIN documents d ON i.document=d.id
"""


def _read(row):
    if any(not isinstance(s, str) or len(s) > 65536 for s in row[3:]):
        return propose(row[0], row[1], None, [], [], {})
    return propose(*row[:3], *(json.loads(s) for s in row[3:]))


def suggest(db, ref):
    if (type(ref) is not dict or set(ref) != {"item", "revision", "hash", "ordinal"}
            or any(type(ref[k]) is not int or ref[k] < 1 for k in ("revision", "ordinal"))):
        raise ValueError("reference")
    row = db.execute(_SELECT.format(location=",o.year,o.session,o.original_number") + """
        JOIN occurrences o ON (i.id,i.revision)=(o.item,o.revision)
        WHERE i.id=? AND i.revision=? AND i.content_hash=? AND o.ordinal=?""",
                     (ref["item"], ref["revision"], ref["hash"], ref["ordinal"])).fetchone()
    if not row:
        raise ValueError("missing-or-changed-reference")
    return dict(_read(row[:6]), ref=ref, topic=row[0], db_sha256=c_source.DATABASE,
                occurrence=dict(year=row[-3], session=row[-2], number=row[-1]))


def compare(proposal, confirmed):
    """Score unambiguous fields independently of item-wide cautions, never amend input."""
    fields = {k: [] for k in ("matched", "mismatch", "missing", "ambiguous", "extra")}
    for k, target in confirmed.items():
        if k in proposal["ambiguous"]:
            fields["ambiguous"].append(k)
        elif k not in proposal["offers"]:
            fields["missing"].append(k)
        else:
            value = proposal["offers"][k][0]["value"]
            numeric = type(value) in (int, float) and type(target) in (int, float)
            same = (numeric or type(value) is type(target)) and value == target
            fields["matched" if same else "mismatch"].append(k)
    fields["extra"] = sorted(set(proposal["offers"]) - set(confirmed))
    return fields


def survey(db, include=()):
    """Count independent items once. Avoid extracting unrelated stems/choices/keys."""
    topics, families, selected = defaultdict(Counter), defaultdict(Counter), []
    for topic, count in db.execute("""
            SELECT d.subject||':'||d.topic, count(*) FROM current_items i
            JOIN documents d ON d.id=i.document GROUP BY 1"""):
        topics[topic].update(items=count, unsupported=count)
    markers = ",".join("?" for _ in _FAMILIES)
    for row in db.execute(_SELECT.format(location="") + f" WHERE d.subject||':'||d.topic IN ({markers}) ORDER BY i.id",
                          tuple(_FAMILIES)):
        lead = _read(row[:6])
        topics[row[0]]["unsupported"] -= 1
        topics[row[0]][lead["state"]] += 1
        if lead["family"]:
            families[lead["family"]].update(["items", lead["state"]])
            if lead["family"] in include:
                item, revision, pin = row[6:]
                events = [dict(ordinal=o, year=y, session=t, number=n)
                          for o, y, t, n in db.execute("""
                              SELECT ordinal, year, session, original_number FROM occurrences
                              WHERE item=? AND revision=? ORDER BY ordinal""", (item, revision))]
                selected.append(dict(item=item, revision=revision, hash=pin, occurrences=events,
                                     topic=row[0], proposal=lead))
    counts = {table: db.execute(f"SELECT count(*) FROM {table} t JOIN current_items i "
                                "ON (t.item,t.revision)=(i.id,i.revision)").fetchone()[0]
              for table in ("occurrences", "targets")}
    return dict(db_sha256=c_source.DATABASE, topics=dict(topics), candidates=dict(families),
                items=sum(t["items"] for t in topics.values()), selected=selected, **counts)


def report(db, jobs, include=()):
    from .c_mutation import _source
    start = time.perf_counter()
    index = survey(db, include)
    scanned = time.perf_counter()
    samples, seen, totals = [], set(), Counter()
    for job in jobs:
        status, head, slot, *_ = _source(job, db)
        if status is not None:
            raise ValueError("not-a-mapped-job")
        ref = head["source"]["ref"]
        identity = digest([head["sitting"], job["number"], job["source_sha256"]])
        if identity in seen:
            continue
        seen.add(identity)
        if ref is None and "paperOnly" in head["source"] and len(slot["candidates"]) == 1:
            ref = {k: slot["candidates"][0][k] for k in ("item", "revision", "ordinal", "hash")}
        if ref is not None:
            proposal = suggest(db, ref)
            if head["source"]["ref"] is None:
                proposal["notes"].append("paper-only-review-index")
                proposal["state"] = "ambiguous"
        else:
            proposal = dict(family=None, offers={}, ambiguous=[], state="no-catalog-lead",
                            notes=["unscorable"], delivery="HOLD")
        scored = compare(proposal, job["spec"])
        if scored["mismatch"]:
            proposal["notes"].append("confirmed-input-disagreement")
            proposal["state"] = "ambiguous"
        totals.update({k: len(v) for k, v in scored.items()})
        samples.append(dict(proposal=proposal, comparison=scored, mapped_family=job["family"],
                            sitting=head["sitting"], number=job["number"], mapping_pin=job["source_sha256"]))
    return dict(schema="authoring-leads-v1", index=index, samples=samples, comparison=dict(totals),
                scope="purposive, non-random pinned mappings only; not an independent official ruling",
                delivery="HOLD", survey_seconds=scanned-start, sample_seconds=time.perf_counter()-scanned)


def main():
    from .c_producer import _json
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--manifest", action="append", type=Path, default=[])
    parser.add_argument("--family", action="append", choices=sorted({v[0] for v in _FAMILIES.values()}),
                        default=[], help="include private, unconfirmed leads before mapping; repeatable")
    args = parser.parse_args()
    jobs = []
    for path in args.manifest:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024**2:
            raise ValueError("manifest")
        entries = _json(path.read_bytes())
        if not isinstance(entries, list) or len(entries) + len(jobs) > 64:
            raise ValueError("job-count")
        jobs.extend(entries)
    with c_source.readonly(args.database) as db:
        result = report(db, jobs, args.family)
    with c_source._new_file(args.output) as stream:
        stream.write(canonical(result))


if __name__ == "__main__":
    main()
