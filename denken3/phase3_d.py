"""Isolated, synthetic theory-D structural probes and a fixed-paper review.

No source question is used as a template. The two new families are individual
lab fixtures, *not* replacements in the current R4 sitting or a delivery bank.
Only the private review pack contains generated instances or result positions.
"""
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
from random import Random
import re
from tempfile import TemporaryDirectory
from time import monotonic

from latex2mathml.converter import convert
import sympy as sp

from . import paper_two, phase2_review
from .choices import normalized, numeric_issue, shown_number
from .circuits import MATH, SVG, diagram, quantity_label, solve, validate_markup
from .exam import VerifiedItem, public_item
from .display_choices import numeric_draft, projection_checks
from .exam_session import THEORY
from .job import save_json
from .models import Circuit, Item, digest, hashes
from .paper_two_theory import EXTRAS
from .power import target
from .recipes import decimal_string
from .subject_candidates import NumericFamily, _numeric
from .theory import fixed, skills
from .theory.figures import Branch, Canvas, network
from .theory.generate import HISTORICAL_ONLY, IMPLEMENTATIONS, generate
from .theory.release import load_items
from .theory.similarity import compare, lexical_similarity
from .theory.source import Analyzer, TOPICS

DC = "synthetic-return-path-loss"
AC = "synthetic-reactance-retrofit"
REVISION = "isolated-d-1"
MAX_ATTEMPTS = 16


def _currents(v, f, t, a, b, c):
    # Terminal voltage from reduction, then branch current.
    load = F(a * (b+c), a+b+c)
    return F(v) * load / (load + f+t) / a, F(v, a+f+t)


def _dc_answer(**p):
    first, last = _currents(**p)
    return (last-first,)


def _dc_check(v, f, t, a, b, c):
    # KCL gives (v-u)/(f+t) = u/a + u/(b+c). Difference in left current.
    k = f+t
    return (F(v*k*a, (k+a) * (k*a + (k+a)*(b+c))),)


def _ac_answer(v, i, l, c):
    z = F(v, i)
    r2 = z*z-l*l
    if r2 <= 0 or r2.denominator != 1 or (r := math.isqrt(int(r2)))**2 != r2:
        raise ValueError("non-integral resistance fixture")
    return r, F(v*v*r, r*r+(l-c)**2)


def _ac_check(v, i, l, c):
    real_drop = sp.sqrt(v**2-(i*l)**2)
    resistance = real_drop / i
    current = v / (resistance + sp.I*(l-c))
    return resistance, sp.simplify(v * sp.re(current))


# Synthetic micro-domain: entirely generated prompts; no item/key instances.
FAMILIES = {
    DC: NumericFamily(
        "dc", "共有する往復線の電圧降下と分岐の消失を二状態で比較",
        "図は理想直流電源 V1＝{v} V から、往路 R0＝{f} Ω と復路 R4＝{t} Ω を介して給電する回路である。"
        "R1＝{a} Ω の枝と、R2＝{b} Ω・R3＝{c} Ω の直列枝を接続している。"
        "R3 だけが断線して開放になった。表示以外の抵抗と抵抗値の温度変化は無視する。",
        {"v": (24, 36, 48), "f": (2, 3, 4), "t": (1, 2, 3),
         "a": (8, 10, 12), "b": (3, 4, 5), "c": (4, 6, 8)},
        (target("current-rise", "A", "断線前と比べた R1 の電流の増加分",
                "断線すると電源の負担は減る。往復線で失う電圧も減るので、残った枝の電流は逆に増える。", (
            ("断線後の電流そのもの。差をとっていない。", lambda p, _: _currents(**p)[1]),
            ("断線前の電流そのもの。変化量ではない。", lambda p, _: _currents(**p)[0]),
            ("消えた枝の電流が全て R1 に移ると考えた。電源電流は一定ではない。",
             lambda p, _: _currents(**p)[0]*p["a"]/(p["b"]+p["c"])),
            ("断線後だけ往復線の電圧降下を無視した。開放されたのは R3 だけ。",
             lambda p, _: F(p["v"], p["a"])-_currents(**p)[0]))),),
        _dc_answer, _dc_check),
    AC: NumericFamily(
        "ac", "初期の実効値測定から抵抗を同定し直列挿入後の有効電力を求める",
        "正弦波の単相理想電源 {v} V に、正の抵抗 R と誘導性リアクタンス {l} Ω の理想コイルを直列接続すると、"
        "電流は {i} A だった。次に容量性リアクタンスの大きさ {c} Ω の理想コンデンサを直列に追加する。"
        "電源電圧・周波数・抵抗値は一定。電圧・電流は実効値とし、各状態とも定常状態を考える。", {},
        (target("infer-r", "ohm", "抵抗 R の値",
                "測った電圧は二つの素子の合成電圧。抵抗とコイルでは電圧の向きが直交する。", (
            ("電圧を電流で割っただけ。これは直列全体のインピーダンスの大きさ。",
             lambda p, _: F(p["v"], p["i"])),
            ("同じ向きの成分だと考えてリアクタンスを直接引いた。",
             lambda p, _: F(p["v"], p["i"])-p["l"]),
            ("直交する二辺を取り違え、コイルのリアクタンスを答えた。",
             lambda p, _: p["l"]),
            ("インピーダンスの大きさにコイル分を再加算した。抵抗は斜辺より短い。",
             lambda p, _: F(p["v"], p["i"])+p["l"]))),
         target("new-power", "W", "（a）の R を用いた追加後の回路全体の有効電力",
                "コイルとコンデンサの電圧は逆向き。電力を消費するのは抵抗だけだが、電流には両方が効く。", (
            ("リアクタンスが完全に打ち消し合うと仮定した。",
             lambda p, _: F(p["v"]**2, _ac_answer(**p)[0])),
            ("追加前の電流をそのまま用いた。電源電圧一定でも電流は変わる。",
             lambda p, _: p["i"]**2*_ac_answer(**p)[0]),
            ("誘導性と容量性のリアクタンスの大きさを同符号で加算した。",
             lambda p, _: _power(_ac_answer(**p)[0], p["v"], p["l"]+p["c"])),
            ("コンデンサを追加したときコイルを外したと考えた。",
             lambda p, _: _power(_ac_answer(**p)[0], p["v"], p["c"]))))),
        _ac_answer, _ac_check, lambda r, v, i, l, c: _power(r, v, l-c)),
}


def _power(r, v, x):
    return F(v*v*r, r*r+x*x)


def _parameters(name, seed):
    if name not in FAMILIES or type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("recipe or seed")
    rng = Random(f"{REVISION}:{name}:{seed}")
    if name == DC:
        return {k: rng.choice(pool) for k, pool in FAMILIES[name].pools.items()}
    # Pythagorean triples avoid hiding a rounded resistance in part (b).
    z, l = rng.choice(((25, 15), (25, 20), (50, 30), (50, 40), (65, 60), (65, 25)))
    current = rng.choice((2, 3, 4))
    return {"v": z*current, "i": current, "l": l, "c": rng.choice((10, 18, 24, 35, 48, 64))}


def _dc_graph(p, *, after=False):
    """Branch topology; drawing routes are deliberately separate from KCL."""
    nodes = {"s": (0, 5), "g": (0, 0), "n": (5, 5), "m": (5, 0)}
    edges = [("v1", "s", "g", "v", "left"), ("r0", "s", "n", "f", "top"),
             ("r1", "n", "m", "a", "right"), ("r4", "m", "g", "t", "bottom")]
    routes = {}
    if not after:
        nodes["k"] = (10, 5)
        edges.extend((("r2", "n", "k", "b", "top"), ("r3", "k", "m", "c", "right")))
        routes["r3"] = {"bends": [{"x": 10, "y": 0}]}
    return Circuit(
        ground="g", voltage_basis="dc", frequency_hz="0", routes=routes,
        layout={name: dict(x=x, y=y) for name, (x, y) in nodes.items()},
        label_locations={key: side for key, _, _, _, side in edges},
        components=[dict(id=key, kind="source" if key == "v1" else "resistor",
                         plus=start, minus=end, value=str(p[field]))
                    for key, start, end, field, _ in edges])


def _ac_svg(p, *, after):
    """Single loop, labels denote reactances, not inductance/capacitance."""
    canvas = Canvas(width=320, height=152)
    nodes = {"s": (27, 47), "r": (112, 47), "l": (204, 47), "c": (291, 47),
             "z": (291, 124), "g": (27, 124)}
    branches = [Branch("s", "r", "resistor", "R", label_at=(62, 25)),
                Branch("r", "l", "inductor", f"XL＝{p['l']} Ω", label_at=(123, 25)),
                Branch("l", "c", "capacitor", f"XC＝{p['c']} Ω", label_at=(214, 25)) if after
                else Branch("l", "c"),
                Branch("c", "z"), Branch("z", "g"), Branch("g", "s", "ac-source")]
    network(canvas, nodes, branches)
    canvas.text(48, 88, f"{p['v']} V")
    canvas.text(151, 88, "追加後（直列）" if after else f"追加前：{p['i']} A")
    return canvas.svg()


def _bounds(name, index, p, exact):
    """Outward 1e-8 enclosure; propagate *all* of the shown B(a) rounding cell."""
    values = [F(exact)]
    if name == AC and index:
        r = _ac_answer(**p)[0]
        # All allowed R are in [10,100): 3 significant digits means 0.1 Ω.
        if not 10 <= r < 100:
            raise ValueError("rounding cell unsupported")
        x = abs(p["l"]-p["c"])
        lo, hi = r-F(1, 20), r+F(1, 20)
        values.extend(_power(a, p["v"], x) for a in (lo, hi))
        if lo <= x <= hi:  # dP/dR has its only positive zero at R=|X|.
            values.append(_power(x, p["v"], x))
    scale = 10**8
    return [decimal_string(sp.Rational(fn(edge*scale), scale))
            for fn, edge in ((math.floor, min(values)), (math.ceil, max(values)))]


def _show(x):
    value = F(x)
    return str(value.numerator) if value.denominator == 1 else f"({value.numerator}/{value.denominator})"


def _teaching(name, p, values):
    if name == DC:
        f, t, a, b, c, v = (p[k] for k in ("f", "t", "a", "b", "c", "v"))
        before, after = _currents(**p)
        k, h = f+t, b+c
        load = F(a*h, a+h)
        return [([
            f"分岐の外側を流れる電流は往路と復路で同じ。両方を足して K＝{f}＋{t}＝{k} Ω。"
            f"もう一方の枝は途中に分岐がなく H＝{b}＋{c}＝{h} Ω。",
            f"断線前の並列部では電圧が共通。各枝の電流を足すので 1/L＝1/{a}＋1/{h}＝{a+h}/{a*h}。"
            f"逆数を取り、合成抵抗 L＝{_show(load)} Ω。",
            f"並列部の電圧は全電流に L を掛けたもの。R1 の電流はさらに {a} Ω で割る。"
            f"断線前：{v}×{_show(load)}÷({k}＋{_show(load)})÷{a}＝{_show(before)} A。",
            f"断線後：R2 にも電流は流れず、解説図ではその枝を除いた。"
            f"{v}÷({k}＋{a})＝{_show(after)} A。",
            f"増加分は {_show(after)}－{_show(before)}＝{_show(values[0])} A。正で、断線後の電流より小さい。"
        ], r"\Delta I=\frac{V}{K+R_1}-\frac{V L}{(K+L)R_1}")]
    v, i, l, c = (p[k] for k in ("v", "i", "l", "c"))
    r, w = values
    z = v//i
    x = l-c
    return [
        ([f"直列では同じ電流が流れる。電圧を電流で割ると、斜辺に相当する |Z|＝{v}÷{i}＝{z} Ω。",
          f"|Z|²＝R²＋XL² の両辺から XL² を引き、R²＝{z}²－{l}²＝{r*r} Ω²。",
          f"正の抵抗なので正の平方根を選び、R＝{_show(r)} Ω。斜辺より短い。"],
         r"R=\sqrt{(V/I)^2-X_L^2}"),
        ([f"追加後も直列なので、リアクタンスは XL－XC＝{l}－{c}＝{x} Ω。"
          + ("負号は容量性を表し、電力が負になる意味ではない。" if x < 0 else "誘導性が残る。"),
          f"電流の二乗は I′²＝{v}²÷({r}²＋({x})²)＝{_show(F(w)/r)} A²。",
          f"有効電力は I′²R＝{_show(F(w)/r)}×{r}＝{_show(w)} W。"
          f"完全に打ち消すときの上限 {v}²÷{r} W を超えない。"],
         r"P=\frac{V^2R}{R^2+(X_L-X_C)^2}"),
    ]


@dataclass(frozen=True)
class Probe:
    item: Item
    figure: str
    solution: str
    formula: tuple[str, ...]

    def blind(self):
        # Internal option IDs such as "correct" must never cross this boundary.
        visible = public_item(VerifiedItem(self.item, {"figure": self.figure}))
        projection_checks(self.item, visible, "D")
        return {"stem": visible["stem"], "figure": str(visible["figure"]), "parts": [
            {"number": p["number"], "prompt": p["prompt"],
             "choices": [c["text"] for c in p["choices"]]} for p in visible["parts"]]}


def build_probe(name, seed):
    """Generate one synthetic instance. No retries inside this entry point."""
    p = _parameters(name, seed)
    family = FAMILIES[name]
    values = family.forward(**p)
    item = _numeric("theory", name, family, seed, [5]*len(values), p)
    item.recipe_version = REVISION
    if name == DC:
        item.circuit = _dc_graph(p)
        item.parts[0].measurement = "r1"
        item.parts[0].metric = "current"
        figure = diagram(item.circuit)
        solution = diagram(_dc_graph(p, after=True), solution=True)
    else:
        figure, solution = (_ac_svg(p, after=x) for x in (False, True))
    formula = []
    for j, (part, value, (steps, latex)) in enumerate(zip(item.parts, values, _teaching(name, p, values), strict=True)):
        part.interval = _bounds(name, j, p, value)
        part.margin = "0.00001"
        part.min_rel_gap = "0.05"
        part.explanation.extend(steps)
        formula.append(convert(latex))
        if error := numeric_issue(part):
            raise ValueError(error)
    if any(skills.quality_flags(item).values()):
        raise ValueError("editorial_outlier")
    return Probe(numeric_draft(item), figure, solution, tuple(formula))


def _read(name, blind):
    """Parse the displayed Japanese, not the parameter bag, answer or seed."""
    family = FAMILIES[name]
    if len(blind["parts"]) != len(family.targets) or any(
        part["prompt"] != spec.prompt for part, spec in zip(blind["parts"], family.targets)
    ):
        raise ValueError("wrong target")
    fields = re.findall(r"\{([a-z])\}", family.stem)
    pattern = re.escape(family.stem)
    for field in fields:
        pattern = pattern.replace(re.escape("{"+field+"}"), rf"(?P<{field}>[1-9][0-9]{{0,2}})")
    match = re.fullmatch(pattern, blind["stem"])
    if not match:
        raise ValueError("conditions/units")
    p = {k: int(v) for k, v in match.groupdict().items()}
    labels = _svg_text(blind["figure"])
    if name == DC:
        if any(v not in family.pools[k] for k, v in p.items()):
            raise ValueError("outside synthetic DC domain")
        expected_labels = [quantity_label(e) for e in _dc_graph(p).components]
    else:
        v, i, l, c = (p[k] for k in ("v", "i", "l", "c"))
        if v <= i*l or c == l or v % i:
            raise ValueError("infeasible AC observation")
        expected_labels = ["R", f"XL＝{l} Ω", f"{v} V", f"追加前：{i} A"]
    if labels != expected_labels:
        raise ValueError("displayed labels")
    return p


def _svg_text(svg):
    root = validate_markup(svg, SVG, "svg")
    bounds = [float(s) for s in root.attrib["viewBox"].split()]
    if len(bounds) != 4 or not all(map(math.isfinite, bounds)) or min(bounds[-2:]) <= 0:
        raise ValueError("viewBox")
    return ["".join(node.itertext()).strip() for node in root.iter(f"{{{SVG}}}text")]


def _independent(name, p):
    """Correct and distractor model values in source units, without any options."""
    if name == DC:
        before, after = _dc_graph(p), _dc_graph(p, after=True)
        initial, final = solve(before), solve(after)
        delta = final["r1"]["current"]-initial["r1"]["current"]
        # Recover the exact node potential without a series-parallel reduction.
        u = sp.Symbol("u")
        k = p["f"]+p["t"]
        v, a, h = p["v"], p["a"], p["b"]+p["c"]
        voltage, = sp.solve((v-u)/k - u/a - u/h, u)
        first, last = F(voltage)/a, F(v, k+a)
        if not (0 < delta < float(last)
                and math.isclose(delta, last-first, rel_tol=1e-12)
                and math.isclose(initial["r2"]["current"], F(voltage)/h, rel_tol=1e-12)
                and math.isclose(initial["r0"]["current"], initial["r4"]["current"], rel_tol=1e-12)
                and math.isclose(sum(m["power"] for m in initial.values()),
                                 v*initial["r0"]["current"], rel_tol=1e-12)):
            raise ValueError("MNA or energy balance")
        return ((last-first, last, first, F(voltage)/h, F(v-voltage)/a),)
    # Real and quadrature KVL with measured current as initial phase reference.
    v, i, l, c = (p[k] for k in ("v", "i", "l", "c"))
    resistance = sp.Symbol("R", positive=True)
    r, = sp.solve((i*resistance)**2+(i*l)**2-v*v, resistance)
    if not r.is_Integer or not 10 <= r < 100:
        raise ValueError("unsupported root")
    r = int(r)

    def active(x):
        current = sp.simplify(v / (r+sp.I*x))
        if sp.simplify(abs(current)**2*r-v*sp.re(current)) != 0:
            raise ValueError("complex power balance")
        return F(sp.re(current)*v)

    z = F(v, i)
    return ((F(r), z, z-l, F(l), z+l),
            (active(l-c), active(0), active(l), active(l+c), active(c)))


def _difficulty(item):
    # Editorial estimates; not probabilities or acceptance thresholds.
    stages = ({
        DC: ["往復抵抗", "並列合成と分圧", "開放後の経路", "差の向き"],
        AC: ["計測値から斜辺", "正根の選択", "符号付き合成", "電流二乗", "有効電力"],
    })[item.id]
    gaps = []
    for part in item.parts:
        values = sorted(F(shown_number(c, part.places, part.significant)) for c in part.choices)
        gaps.append(round(float(min((b-a)/b for a, b in zip(values, values[1:]))), 4))
    return {"stages": stages, "stateCount": 2, "diagramCount": 2,
            "knowledge": ["KCL", "オームの法則"] if item.id == DC else ["実効値", "複素インピーダンス", "有効電力"],
            "arithmetic": "fraction" if item.id == DC else "root-and-signed-squares",
            "linked": len(item.parts) == 2, "minRelativeChoiceGaps": gaps,
            "budgetSeconds": 270*len(item.parts), "basis": "90 min / 20 units, not measured",
            "actualSeconds": None, "levelMatch": "HOLD"}


def check_probe(probe):
    item = probe.item
    Item.model_validate(item.model_dump())
    if item.id not in FAMILIES:
        raise ValueError("unsupported structure")
    blind = probe.blind()
    p = _read(item.id, blind)
    expected = _independent(item.id, p)
    if p != _parameters(item.id, item.seed) or p != {k: int(v) for k, v in item.parameters.items()}:
        raise ValueError("seed/display drift")
    if item.id == DC:
        if item.circuit != _dc_graph(p) or _svg_text(probe.solution) != [
                quantity_label(e) for e in _dc_graph(p, after=True).components]:
            raise ValueError("DC edge or polarity")
    elif item.circuit or _svg_text(probe.solution) != [
            "R", f"XL＝{p['l']} Ω", f"XC＝{p['c']} Ω", f"{p['v']} V", "追加後（直列）"]:
        raise ValueError("AC diagram")
    ids = ("correct", "model-1", "model-2", "model-3", "model-4")
    traces = []
    for index, (part, visible, models, formula) in enumerate(zip(
            item.parts, blind["parts"], expected, probe.formula, strict=True)):
        validate_markup(formula, MATH, "math")
        unit = FAMILIES[item.id].targets[index].unit
        if numeric_issue(part) or part.unit != unit or any(c.unit != unit for c in part.choices):
            raise ValueError("unit/choice integrity")
        if part.interval is None or not F(part.interval[0]) <= models[0] <= F(part.interval[1]):
            raise ValueError("answer enclosure")
        by_id = dict(zip(ids, models, strict=True))
        distances = {}
        for choice, text in zip(part.choices, visible["choices"], strict=True):
            digits, suffix = text.split()
            suffix = {"Ω": "ohm"}.get(suffix, suffix)
            if suffix != unit or choice.id not in by_id or not choice.rationale.strip():
                raise ValueError("choice model")
            quantity = normalized(digits, suffix, unit)
            ideal = by_id[choice.id]
            if ideal <= 0 or abs(quantity-ideal) > ideal/200:
                raise ValueError("displayed misconception")
            distances[choice.id] = abs(quantity-models[0])
        winners = [k for k, d in distances.items() if d == min(distances.values())]
        if winners != [part.answer]:
            raise ValueError("solution")
        traces.append({"exact": [str(m) for m in models], "nearest": winners[0],
                       "interval": part.interval, "choiceModelOrder": ids})
    # Canonical reconstruction additionally binds wording, figures (incl.
    # junctions), intermediate explanation lines, option IDs and distractors.
    if probe != build_probe(item.id, item.seed):
        raise ValueError("stale structural probe")
    pins = hashes(item, [probe.figure, probe.solution], {"status": "synthetic", "points": 5})
    pins.update({"formula": digest(probe.formula), "blind": digest(blind), "version": REVISION,
                 "verifier": sha256(Path(__file__).read_bytes()).hexdigest()})
    return {"binding": digest(pins), "hashes": pins, "trace": traces,
            "difficulty": _difficulty(item), "status": "HOLD", "approved": False}



# Pair exclusions are for *assembly*, not a claim of semantic identity.  An
# upstream answer or very similar state change could prime the downstream one.
ENEMIES = (
    frozenset((DC, "series-parallel")), frozenset((DC, "loaded-divider")),
    frozenset((AC, "rlc-frequency-change")), frozenset((AC, "rl-loop")),
    frozenset(("charge-sharing-loss", "capacitor-reconnection")),
)
CUES = re.compile(r"カソード|アノード|直列|並列|逆向き|ただし|除く|誤って|正しい|ない|開放|短絡|直流|実効値|最大値|無視")


def _cues(item):
    return Counter(CUES.findall(item.stem+"".join(p.prompt for p in item.parts)))


def screen(left, right):
    """Evidence for editorial triage. Missing structure is never a negative."""
    known = set(IMPLEMENTATIONS) | set(EXTRAS) | set(FAMILIES) | {"rl-loop", "series-parallel"}
    if any(not isinstance(it, Item) or it.recipe not in known or it.subject != "theory"
           or not it.stem.strip() or not it.objective.strip() or not it.parts
           or any(not p.prompt.strip() or len(p.choices) != 5 for p in it.parts)
           or (it.recipe in {DC, "rl-loop", "series-parallel"} and not it.circuit)
           for it in (left, right)):
        return {"class": "unknown", "hold": True}
    result = compare(left, right)
    label = result["class"]
    changed_cues = _cues(left) != _cues(right)
    same_family = left.family == right.family
    same_task = left.recipe == right.recipe
    enemy = frozenset((left.recipe, right.recipe)) in ENEMIES
    explicit_graph_diff = bool((left.circuit or right.circuit) and not result["topology"])
    if label != "exact":
        if enemy or (same_task and (changed_cues or explicit_graph_diff or not result["same_targets"])):
            label = "review"
        elif same_family or same_task:
            label = "variant"
        elif result["masked_text"] >= .70 or result["topology"]:
            label = "review"
    return result | {"class": label, "hold": label != "distinct", "sameFamily": same_family,
                     "enemy": enemy, "conditionCuesDiffer": changed_cues}


def experiment():
    """Small designed controls, not sampled accuracy or evidence of novelty."""
    dc, dc2 = (build_probe(DC, s).item for s in (1, 2))
    ac, ac2 = (build_probe(AC, s).item for s in (1, 2))
    reverse = dc.model_copy(deep=True)
    source = reverse.circuit.components[0]
    source.plus, source.minus = source.minus, source.plus
    metric = dc.model_copy(deep=True)
    metric.parts[0].measurement = "r2"
    missing = dc.model_copy(update={"circuit": None})
    exception = ac.model_copy(update={"stem": ac.stem+"ただし、例外を除く。"})
    controls = (
        ("copy", dc, dc, "positive"),
        ("masked-dc", dc, dc2, "positive"),
        ("masked-ac", ac, ac2, "positive"),
        ("source-polarity", dc, reverse, "positive"),
        ("target-terminal", dc, metric, "positive"),
        ("qualifier", ac, exception, "positive"),
        ("same-knowledge-opposite-bias", generate("diode-direction", 1), generate("diode-direction", 5), "positive"),
        ("enemy", ac, generate("rlc-frequency-change", 1), "positive"),
        ("same-unit-different-goal", ac, generate("pulse-resistor-power", 1), "negative"),
        ("different-domains", dc, ac, "negative"),
        ("different-skills", dc, generate("magnetic-force", 1), "negative"),
        ("same-topic-other-task", ac, generate("ac-compensation", 1), "negative"),
        ("unstructured", dc, missing, "unknown"),
    )
    rows = [{"case": title, "label": expected, **screen(a, b)} for title, a, b, expected in controls]
    tally = Counter(r["label"] for r in rows)
    # A hold is neither an automatic rejection nor a proven negative. Include
    # it in the denominator and report deferred outcomes by truth class too.
    deferred = Counter(r["label"] for r in rows if r["class"] in {"review", "unknown"})
    false_negative = sum(r["label"] == "positive" and r["class"] == "distinct" for r in rows)
    false_positive = sum(r["label"] == "negative" and r["class"] in {"exact", "variant"} for r in rows)
    return rows, {"syntheticPairs": len(rows), "truth": dict(tally),
                  "prediction": dict(Counter(r["class"] for r in rows)),
                  "falseNegative": false_negative, "falsePositive": false_positive,
                  "missRateAllPositives": false_negative/tally["positive"],
                  "falseAlarmAllNegatives": false_positive/tally["negative"],
                  "deferred": dict(deferred), "deferredRate": sum(deferred.values())/len(rows)}


def _catalog_screen(catalog, items):
    """Compare only current pinned theory rows. No PDF/semantic verification."""
    if catalog is None:
        return {"scope": "absent", "novelty": "HOLD", "truthLabels": 0}, {}
    from .phase3_source import open_readonly

    analyzer = Analyzer(catalog)  # quiescent database guard
    if analyzer.path != Path(catalog).resolve():
        raise ValueError("catalog path")
    with closing(open_readonly(catalog)) as db:
        rows = db.execute("""
            SELECT d.id,d.latest_version,d.latest_input,c.id,c.revision,c.content_hash,c.body,
                   i.input_sha256,c.structure_verified,c.official_verified,d.topic
            FROM current_items c JOIN documents d ON c.document=d.id
            LEFT JOIN imports i ON i.document=d.id AND i.revision=d.latest_version
            WHERE d.subject='theory' ORDER BY c.id
        """).fetchall()
    if not rows:
        return {"scope": "empty", "novelty": "HOLD", "truthLabels": 0}, {}
    refs = {}
    for doc, rev, fingerprint, ident, n, body_pin, body, imported, structural, official, topic in rows:
        if (rev < 1 or n < 1 or fingerprint != imported or ident in refs
                or not all(re.fullmatch("[a-f0-9]{64}", x) for x in (doc, fingerprint, ident, body_pin))):
            raise ValueError("catalog revision mismatch")
        payload = json.loads(body)
        stem = payload.get("stem") or ""
        prompts = " ".join(t.get("prompt") or "" for t in payload.get("targets", []))
        refs[ident] = {"text": stem, "prompts": prompts, "pin": digest([doc, rev, fingerprint, ident, n,
            body_pin, digest(payload)]), "structural": bool(structural), "official": bool(official),
            "topic": topic, "skills": skills.observe(payload)}
    # Include both masked stem-only and combined wording. A low score cannot
    # distinguish a novel circuit from a close paraphrase. Save leads privately.
    leads, totals = {}, Counter()
    for item in items:
        prompt = " ".join(p.prompt for p in item.parts)
        signatures = skills.observe({"stem": item.stem, "targets": [{"prompt": prompt}]})
        ranked = []
        for row in refs.values():
            if not row["text"].strip():
                totals["noStem"] += 1
                continue
            masked = max(lexical_similarity(item.stem, row["text"], mask=True),
                         lexical_similarity(item.stem+prompt, row["text"]+row["prompts"], mask=True))
            common = sorted(signatures & row["skills"])
            label = ("strong" if masked >= .85 else "review" if masked >= .70 or
                     (row["topic"] == item.topic and len(common) >= 3) else "unresolved")
            totals[label] += 1
            ranked.append({"pin": row["pin"], "signal": label, "score": round(masked, 5), "shared": common})
        ranked.sort(key=lambda r: r["score"], reverse=True)
        leads[item.id] = {"top": ranked[:3], "review": [r for r in ranked if r["signal"] != "unresolved"]}
    return {"scope": "theory-current-wording-and-skill-screen", "sources": len(refs),
            "sourceVersions": digest([r["pin"] for r in refs.values()]),
            "officialFlags": sum(r["official"] for r in refs.values()),
            "structureFlags": sum(r["structural"] for r in refs.values()),
            "pairs": dict(totals), "truthLabels": 0, "missRate": None, "falseAlarmRate": None,
            "novelty": "HOLD"}, leads


def _inventory(first, second):
    bank, matrix = [], []
    for name in dict.fromkeys((*IMPLEMENTATIONS, *EXTRAS)):
        item = first.get(name) or second.get(name) or generate(name, 1, revision=4)
        bank.append(item)
        try:
            demand = skills.demand(name)
        except KeyError:
            demand = None
        matrix.append({"recipe": name, "topic": item.topic, "kind": item.kind, "section": item.section,
                       "method": item.objective, "skills": list(demand.skills) if demand else None,
                       "stages": demand.stages if demand else None, "skillReview": "indexed" if demand else "HOLD",
                       "historyOnly": name in HISTORICAL_ONLY, "fixed": name in first, "paperTwo": name in second})
    return bank, matrix


def _pick(name, seed, *, budget=MAX_ATTEMPTS):
    if type(budget) is not int or not 1 <= budget <= MAX_ATTEMPTS:
        raise ValueError("attempt budget")
    if type(seed) is not int or not 0 <= seed < 2**32 or name not in FAMILIES:
        raise ValueError("seed or recipe")
    rejected, pending, visited = Counter(), [], set()
    attempts = 0
    started = monotonic()
    for n in range(budget):
        attempts += 1
        trial = (seed+n) % 2**32
        try:
            probe = build_probe(name, trial)
            evidence = check_probe(probe)
        except ValueError as exc:
            # Never disguise an independent-check failure as a mere bad draw.
            if not str(exc).startswith("E_DIST_") and str(exc) != "editorial_outlier":
                raise
            rejected[str(exc)] += 1
            continue
        fingerprint = evidence["hashes"]["blind"]
        if fingerprint in visited:
            rejected["repeat"] += 1
            continue
        visited.add(fingerprint)
        pending.append((probe, evidence))
        if len(pending) == 2:
            break
    # Compare usable alternatives. Only one per structure is staged, not a
    # bundle of numeric substitutions claimed as distinct families.
    chosen = max(pending, key=lambda r: min(r[1]["difficulty"]["minRelativeChoiceGaps"]), default=None)
    return chosen, {"startSeed": seed, "attempts": attempts, "limits": budget, "valid": len(pending),
                    "rejected": dict(rejected), "chosenSeed": chosen[0].item.seed if chosen else None,
                    "elapsedSeconds": round(monotonic()-started, 6), "paidApiCalls": 0}



def _fixed_check(directory):
    outcome = fixed.prepare(directory, seed=phase2_review.FIXED_SEED, revision=4)
    if fixed.ACTIVE_REVISION != 4 or outcome["revision"] != 4:
        raise ValueError("current blueprint changed")
    pack = phase2_review.check_fixed_pack(directory)
    items = load_items(directory)
    if (len(items) != 18 or sum(len(i.parts) for i in items.values()) != THEORY.targets
            or len(pack["routes"]) != len(THEORY.optional_b) or THEORY.minutes != 90):
        raise ValueError("fixed paper shape")
    for route, optional in zip(pack["routes"], fixed.RULES_V4.select_one, strict=True):
        path = {key: items[key] for key in (*fixed.RULES_V4.mandatory, optional)}
        topics = Counter(i.topic for i in path.values())
        profile = skills.assembly_profile(path)
        conflict = any(frozenset((a.recipe, b.recipe)) in ENEMIES for a, b in combinations(path.values(), 2))
        if (len(path) != 17 or set(topics) != set(TOPICS) or not profile["skills"] or conflict
                or route["maximum"] != 100 or route["graded"] != 20 or route["warnings"]
                or route["longestRun"] >= 3 or any(n >= 4 and n*5 > route["graded"]*2 for n in route["counts"])):
            raise ValueError("fixed route review")
        route.update({"items": len(path), "topics": dict(topics), "demand": profile})
    pack["binding"] = digest({"inputs": [digest(i.model_dump(mode="json")) for i in items.values()],
                              "dependencies": pack["components"], "profile": pack["profile"]})
    return items, pack


def prepare_d(directory, seed: int = 0, *, catalog=None) -> dict:
    """Run once in an empty private workspace. Return aggregate diagnostics only."""
    base = Path(directory)
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("seed")
    if base.is_symlink() or (base.exists() and any(base.iterdir())):
        raise ValueError("fresh private directory required")
    base.mkdir(exist_ok=True, parents=True, mode=0o700)
    fixed_items, fixed_pack = _fixed_check(base/"fixed-r4")
    _, entries, _, paper_attempt = paper_two.candidates("theory", phase2_review.FIXED_SEED)
    second = {k: e.item for k, e in entries.items()}
    bank, matrix = _inventory(fixed_items, second)
    controls, labeled = experiment()
    if any(r["label"] == "unknown" and not r["hold"] for r in controls):
        raise ValueError("unknown not held")
    blind, private, diag = [], [], []
    selected = []
    for name in FAMILIES:
        picked, diagnostics = _pick(name, seed)
        diag.append(diagnostics)
        if not picked:
            continue
        probe, evidence = picked
        pairs = [{"other": other.id, **screen(probe.item, other)} for other in (*bank, *selected)]
        if any(row["class"] in {"exact", "variant"} for row in pairs):
            diagnostics["disposition"] = "duplicate-rejected"
            continue
        diagnostics["disposition"] = "independent-review"
        blind.append(probe.blind())
        selected.append(probe.item)
        private.append({"item": probe.item.model_dump(mode="json"), "solutionFigure": probe.solution,
                        "formula": probe.formula, "evidence": evidence, "pairs": pairs})
    corpus, leads = _catalog_screen(catalog, [*fixed_items.values(), *selected])
    # Coverage inventory is distinct from certification. Staging a candidate,
    # including one with collision leads, never makes it available to a learner.
    summary = {
        "scope": "synthetic-structural-probes-and-local-fixed-r4", "status": "HOLD", "approved": 0,
        "realDelivery": "HOLD", "novelty": "HOLD", "difficultyMeasured": False,
        "candidateStructures": len(FAMILIES), "locallyChecked": len(selected),
        "reviewPending": len(private), "missing": len(FAMILIES)-len(selected),
        "selectedBindings": digest([p["evidence"]["binding"] for p in private]),
        "attempts": sum(d["attempts"] for d in diag),
        "validAlternatives": sum(d["valid"] for d in diag),
        "rejections": dict(sum((Counter(d["rejected"]) for d in diag), Counter())),
        "inventory": {"recipes": len(matrix), "topics": len({r["topic"] for r in matrix}),
                      "indexedSkills": sum(bool(r["skills"]) for r in matrix),
                      "skillHold": sum(not r["skills"] for r in matrix),
                      "paperTwoItems": len(second), "paperTwoAttempt": paper_attempt},
        "bankPairs": dict(Counter(row["class"] for p in private for row in p["pairs"])),
        "fixed": {"revision": 4, "items": len(fixed_items), "targets": THEORY.targets,
                  "routes": len(fixed_pack["routes"]), "minutes": THEORY.minutes,
                  "gradedItems": fixed_pack["routes"][0]["items"], "gradedTargets": THEORY.graded_targets,
                  "maximum": THEORY.maximum, "positionWarnings": 0, "binding": fixed_pack["binding"],
                  "review": "independent-review-pending", "approved": 0},
        "experiment": labeled, "catalog": corpus,
    }
    review = {"summary": summary, "fixed": fixed_pack, "matrix": matrix, "controls": controls,
              "items": private, "diagnostics": diag, "leads": leads, "seed": seed,
              "rubric": [
                  "別担当が blind のみで両状態の接続・単位・符号・一意解を立式し、回答を固定してから照合。",
                  "全誤答の成立過程、条件・途中式・図の整合、数式と添字の小画面表示を個別に確認。",
                  "類似候補の解法と図の同型性を原典で照合。無一致でも新規性は保証されない。",
                  "初回受験後のみ、実測時間、根拠あり正答、推測、つまずきと想定負荷を技能別に比較する。",
              ]}
    save_json(base/"blind.json", blind, immutable=True)
    save_json(base/"expert.json", review, immutable=True)
    staged_blind = json.loads((base/"blind.json").read_bytes())
    staged_expert = json.loads((base/"expert.json").read_bytes())
    if digest(staged_expert) != digest(review) or digest(staged_blind) != digest(blind):
        raise ValueError("private pack mismatch")
    for shown, key in zip(staged_blind, staged_expert["items"], strict=True):
        entry = Probe(Item.model_validate(key["item"]), shown["figure"], key["solutionFigure"], tuple(key["formula"]))
        if entry.blind() != shown or check_probe(entry)["binding"] != key["evidence"]["binding"]:
            raise ValueError("staged evidence mismatch")
    return summary


def d_summary(seed: int = 0, *, catalog=None) -> dict:
    with TemporaryDirectory() as directory:
        return prepare_d(directory, seed, catalog=catalog)

