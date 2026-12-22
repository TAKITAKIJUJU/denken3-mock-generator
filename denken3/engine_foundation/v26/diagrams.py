"""Original reading exercises. Diagram values are generated once and read back from SVG."""
from math import exp, hypot
from random import Random
from xml.etree import ElementTree as ET

import sympy as sp

from . import law_pairs
from .comparisons import SERIES, TABLES, readings, make_pair
from .explanations import facility_explanations, reading_explanation
from .knowledge import Source, digest
from .numeric import check_chain, comparison, numeric

A = {"power": {"single": "distribution", "load": "thermal", "sending": "transmission",
               "relay": "protection"},
     "theory": {"transient": "dc", "phasor": "ac"}}
for _subject, _series in SERIES.items():
    A[_subject].update({k: TABLES[k][0] for k in _series if k in TABLES})

ORIGINAL = {
    "transformer": "Pavg=E/T;LF=Pavg/Pmax",
    "network": "P=sum(Pi);I=P/U",
    "loss": "Ploss=I^2*R;E=Ploss*t",
}

FORMULAS = {**ORIGINAL, **{k: r.formula for k, r in law_pairs.RULES.items()}}

def svg(kind, seed):
    rng = Random(seed)
    k = rng.randint(2, 8)
    els = []

    def line(points, arrow=False):
        els.append(f'<polyline fill="none" stroke="#16304b" stroke-width="2" points="{points}"/>')
        if arrow:
            (x0, y0), (x1, y1) = [tuple(map(float, p.split(","))) for p in points.split()[-2:]]
            length = hypot(x1 - x0, y1 - y0)
            ux, uy = (x1 - x0) / length, (y1 - y0) / length
            cx, cy = x1 - 8*ux, y1 - 8*uy
            tip = (f"{x1:g},{y1:g} "
                   f"{cx-3*uy:.2f},{cy+3*ux:.2f} {cx+3*uy:.2f},{cy-3*ux:.2f}")
            els.append(f'<polygon fill="#16304b" points="{tip}"/>')

    def text(x, y, s, key=None):
        attr = f' data-quantity="{key}"' if key else ""
        els.append(f'<text x="{x}" y="{y}" text-anchor="middle"{attr}>{s}</text>')

    if kind in law_pairs.RULES:
        for i, (key, label, value) in enumerate(zip("xy", law_pairs.RULES[kind].inputs,
                                                     law_pairs.inputs(kind, k), strict=True)):
            name, unit = label.split()
            y = 58 + 62*i
            line(f"10,{y+24} 310,{y+24}")
            text(90, y, name)
            text(245, y, f"{value} {unit}", key)
    elif kind in TABLES:
        for y in (16, 60, 104, 148):
            line(f"10,{y} 310,{y}")
        for x in (10, 86, 192, 310):
            line(f"{x},16 {x},148")
        for x, label in zip((48, 139, 251), ("条件", *TABLES[kind][1:3])):
            text(x, 43, label)
        for i, (a, b) in enumerate(readings(kind, k)):
            y = 87 + 44*i
            text(48, y, "アイ"[i])
            text(139, y, a, "ac"[i])
            text(251, y, b, "bd"[i])
    elif kind in ("load", "transformer"):
        h, high, low = rng.choice([7, 9, 11]), 50 + k * 5, 12 + k
        line("36,10 36,139 308,139")
        line(f"36,{139-high} {36+h*11},{139-high} {36+h*11},{139-low} 300,{139-low}")
        text(20, 20, "kW")
        text(58, 132-high, high, "high")
        text(220, 132-low, low, "low")
        text(36, 157, "0")
        text(36+h*11, 157, h, "h")
        text(291, 157, "24 h")
    elif kind in ("single", "network"):
        line("34,87 163,87 163,42 244,42")
        line("163,87 163,130 244,130")
        text(72, 76, "直流母線")
        text(72, 108, f"{100+k*10} V", "u")
        for y, key, p in [(42, "p", 12+k), (130, "q", 27+k)]:
            els.append(f'<rect x="244" y="{y-15}" width="69" height="30" fill="none" stroke="black"/>')
            text(278, y+5, f"{p} kW", key)
    elif kind in ("sending", "phasor"):
        # In-phase and quadrature components to scale.
        x, y = 135 + 9*k, 6*k + 31
        line(f"28,139 {28+x},139", True)
        line(f"{28+x},139 {28+x},{139-y}", True)
        line(f"28,139 {28+x},{139-y}", True)
        text(100, 156, f"{x} V", "x")
        text(274, 117, f"{y} V", "y")
        text(24, 157, "O")
    elif kind == "relay":
        line("28,65 292,65")
        text(32, 48, "電源")
        text(285, 48, "負荷")
        for x, t, name in [(103, 700+k*30, "up"), (220, 200+k*10, "down")]:
            els.append(f'<circle cx="{x}" cy="65" r="10" fill="white" stroke="black"/>')
            line(f"{x},75 {x},105")
            text(x, 120, "過電流継電器")
            text(x, 142, f"{t} ms", name)
        text(160, 18, "同一事故時の動作時間")
    elif kind == "transient":
        tau = k + 1
        line("46,14 46,133 306,133")
        line(" ".join(f"{46+i},{133-100*exp(-i/60):.2f}" for i in range(241)))
        line("46,96.2 106,96.2 106,133")
        text(23, 38, "100")
        text(22, 100, "36.8")
        text(34, 15, "電圧 [%]")
        text(106, 153, f"{tau} ms", "tau")
        text(267, 153, "時間")
    elif kind == "loss":
        line("22,88 115,88 115,74 204,74 204,88 300,88")
        line("115,88 115,102 204,102 204,88")
        line("30,63 90,63", True)
        text(64, 50, f"{30+k} A", "i")
        text(159, 93, f"{10+k} mΩ", "r")
        text(160, 135, f"{k+1} h", "hours")
    else:
        raise ValueError("unsupported diagram")
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 168" font-size="14">'
            + "".join(els) + "</svg>")


def _part(stem, image, result, seed, position=None):
    # Order scalar choices before assembly: the release gate expects ascending
    # numeric labels, so sorting later would change the CP-SAT answer positions.
    if result <= 0:
        raise ValueError("positive SVG quantity required")
    pos = Random(seed).randrange(5) if position is None else position
    ratios = ("4/5", "3/5", "1/2", "2/5")[:pos] + ("5/4", "3/2", "2", "5/2")[:4-pos]
    raw = numeric(result, [result*sp.Rational(ratio) for ratio in ratios], seed)
    answer_id = raw["choices"][raw["answer_index"]]["id"]
    ordered = sorted(raw["choices"], key=lambda c: sp.Rational(c["text"]))
    if ordered[pos]["id"] != answer_id:
        raise ValueError("incorrect ordered SVG answer position")
    return dict(stem=stem, svg=image, choices=ordered, answer_index=pos)


def reading(subject, kind, seed):
    domain = A[subject][kind]
    image = svg(kind, seed)
    x = _values(image)
    if kind in TABLES:
        stem = TABLES[kind][4]
        pair = make_pair(kind, x, seed)
    elif kind == "single":
        stem = "図の直流系統で線路損失を無視するとき、母線の供給電流 [A] に最も近いものを選べ。"
        result = (x["p"] + x["q"]) * 1000 / x["u"]
    elif kind == "load":
        stem = "図の日負荷曲線から、発電所の日発電電力量 [kWh] に最も近いものを選べ。"
        result = x["high"]*x["h"] + x["low"]*(24-x["h"])
    elif kind == "relay":
        stem = "図の事故で両継電器の動作時間の差 [ms] に最も近いものを選べ。"
        result = x["up"] - x["down"]
    elif kind == "transient":
        stem = ("図はRC放電の電圧波形である。電圧が初期値の約13.5 %（exp(−2) 倍）になるまでの時間 [ms] は、"
                "（ア）図の回路、（イ）抵抗を3倍、静電容量を半分にした回路でそれぞれいくらか。")
        pair = comparison(((1, 1), (3, sp.S.Half)),
                          lambda rc: 2*x["tau"]*rc[0]*rc[1],
                          lambda rc: -sp.log(sp.exp(-2))*sp.prod(rc)*x["tau"], seed)
    elif kind == "sending":
        stem = ("送電端電圧の同相・直交成分を図に示す。合成電圧の大きさ [V] は、"
                "（ア）図の条件、（イ）同相成分はそのままで直交成分を半分にした条件でそれぞれいくらか。")
        pair = comparison((1, sp.S.Half),
                          lambda k: sp.sqrt(x["x"]**2 + (k*x["y"])**2),
                          lambda k: sp.Abs(x["x"] + sp.I*k*x["y"]), seed)
    else:
        stem = "直列RL回路の抵抗・リアクタンスの電圧を図に示す。合成電圧の大きさ [V] に最も近いものを選べ。"
        result = sp.sqrt(x["x"]**2 + x["y"]**2)
    part = (dict(stem=stem, svg=image, **pair) if kind in TABLES or kind in ("transient", "sending")
            else _part(stem, image, result, seed))
    part = dict(reading_explanation(kind, x, part), status="candidate", gates_passed=True)
    basic = kind in ("single", "relay")
    return dict(id=digest([kind, seed]), family=kind, topic=kind, subject=subject,
                section="A", source_type="calculation", domain=domain, minutes=3 if basic else 5,
                difficulty="stretch" if kind in ("transient", "coil_energy", "capacitor_charge") else "basic" if basic else "standard",
                parts=[part])


def _values(image):
    return {e.get("data-quantity"): sp.Integer(e.text.split()[0])
            for e in ET.fromstring(image).iter() if e.get("data-quantity")}


def facility(kind, seed, registry, as_of, *, variant=0):
    source = Source.model_validate(registry[kind])
    if (source.kind != "principle" or source.as_of != as_of
            or FORMULAS[kind] not in source.excerpt):
        raise ValueError("unverified facility formula")
    rule = law_pairs.RULES.get(kind)
    if as_of != law_pairs.DAY or rule and (source.version != rule.version or source.locator != rule.locator
                                          or source.excerpt != rule.formula):
        raise ValueError("unverified law version or scope")
    # Cover every key position in a five-draw cycle. Stagger (b) by family
    # and cycle so three distinct B families need not share a position pair.
    order = list(range(5))
    Random(seed).shuffle(order)
    offset = 1 + list(FORMULAS).index(kind) + variant // 5
    first_pos, second_pos = order[variant % 5], order[(variant + offset) % 5]
    seed += variant
    image = svg(kind, seed)
    x = _values(image)
    if rule:
        if tuple(x.values()) not in [law_pairs.inputs(kind, k) for k in range(2, 9)]:
            raise ValueError("outside reviewed design range")
        first, second = (f"{name} [{unit}]" for name, unit in (t.split() for t in rule.targets))
        a, transform, b, expr_a, expr_b = law_pairs.solve(kind, x["x"], x["y"])
    elif kind == "transformer":
        first, second = "変圧器の日平均有効電力 [kW]", "日負荷率 [%]"
        a = x["low"] + (x["high"]-x["low"])*x["h"]/24
        transform = lambda v: 100*v/x["high"]
        b = 100*(x["high"]*x["h"] + x["low"]*(24-x["h"]))/(24*x["high"])
    elif kind == "network":
        first, second = "直流系統の総負荷電力 [kW]", "線路損失を無視した母線の供給電流 [A]"
        a = x["p"] + x["q"]
        transform = lambda v: v*1000/x["u"]
        b = 1000*x["p"]/x["u"] + 1000*x["q"]/x["u"]
    else:
        first, second = "図の直流線路抵抗での電力損失 [W]", "図の時間にわたり同じ電流を流した場合の損失電力量 [Wh]"
        a = x["i"]**2*x["r"]/1000
        transform = lambda v: v*x["hours"]
        b = x["r"]*x["i"]/1000*(x["i"]*x["hours"])
    shared = rule.scope if rule else {"transformer": "図はある変圧器の日負荷曲線を示す。",
              "network": "図は二つの負荷を接続した直流母線を示す。",
              "loss": "図の直流線路に、示された電流が一定に流れる。"}[kind]
    p = _part(f"{shared} 図より、{first}に最も近いものを選べ。", image, a, seed, first_pos)
    q = _part(f"{shared} (a) の結果を用いて、{second}に最も近いものを選べ。", image, b, seed+17, second_pos)
    check_chain(a, p["choices"][p["answer_index"]]["text"], transform, b,
                [c["text"] for c in q["choices"]], q["answer_index"])
    if rule:
        fields = [law_pairs.explain(rule, part, i, x["x"], a, b, expr_a, expr_b)
                  for i, part in enumerate((p, q))]
    else:
        fields = facility_explanations(kind, x, p, q)
    p, q = (dict(field, status="candidate", gates_passed=True) for field in fields)
    return dict(id=digest([kind, seed, first_pos, second_pos, source.model_dump()]), family=kind, topic=kind,
                subject="law", domain="facility_management", section="B", minutes=8, shared_stem=shared,
                source_type="calculation", difficulty="standard", evidence=source.model_dump(),
                dependency={"from": "a", "to": "b", "rounded_verified": True}, parts=[p, q])
