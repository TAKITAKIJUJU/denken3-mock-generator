"""Original reading exercises. Diagram values are generated once and read back from SVG."""
from math import exp
from random import Random
from xml.etree import ElementTree as ET

import sympy as sp

from .knowledge import Source, digest
from .numeric import check_chain, comparison, numeric

A = {"power": {"single": "distribution", "load": "thermal", "sending": "transmission",
               "relay": "protection"},
     "theory": {"transient": "dc", "phasor": "ac"}}
FORMULAS = {
    "transformer": "Pavg=E/T;LF=Pavg/Pmax",
    "network": "P=sum(Pi);I=P/U",
    "loss": "Ploss=I^2*R;E=Ploss*t",
}


def svg(kind, seed):
    rng = Random(seed)
    k = rng.randint(2, 8)
    els = []

    def line(points, arrow=False):
        marker = ' marker-end="url(#tip)"' if arrow else ""
        els.append(f'<polyline fill="none" stroke="#16304b" stroke-width="2" points="{points}"{marker}/>')

    def text(x, y, s, key=None):
        attr = f' data-key="{key}"' if key else ""
        els.append(f'<text x="{x}" y="{y}" text-anchor="middle"{attr}>{s}</text>')

    if kind in ("load", "transformer"):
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
            '<defs><marker id="tip" markerWidth="5" markerHeight="5" refX="5" refY="2.5" '
            'orient="auto"><path d="M0 0 L5 2.5 L0 5Z"/></marker></defs>'
            + "".join(els) + "</svg>")


def _part(stem, image, result, seed, position=None):
    alternatives = [result * ratio for ratio in map(sp.Rational, ("1/2", "2", "4/5", "5/4"))]
    return dict(stem=stem, svg=image, **numeric(result, alternatives, seed, position=position))


def reading(subject, kind, seed):
    domain = A[subject][kind]
    image = svg(kind, seed)
    x = _values(image)
    if kind == "single":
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
    else:
        stem = ("送電端電圧の同相・直交成分" if kind == "sending" else "直列RL回路の抵抗・リアクタンスの電圧")
        stem += "を図に示す。合成電圧の大きさ [V] に最も近いものを選べ。"
        result = sp.sqrt(x["x"]**2 + x["y"]**2)
    part = (dict(stem=stem, svg=image, **pair) if kind == "transient"
            else _part(stem, image, result, seed))
    basic = kind in ("single", "relay")
    return dict(id=digest([kind, seed]), family=kind, topic=kind, subject=subject,
                section="A", source_type="calculation", domain=domain, minutes=3 if basic else 5,
                difficulty="stretch" if kind == "transient" else "basic" if basic else "standard",
                parts=[part])


def _values(image):
    return {e.get("data-key"): sp.Integer(e.text.split()[0])
            for e in ET.fromstring(image).iter() if e.get("data-key")}


def facility(kind, seed, registry, as_of, *, variant=0):
    source = Source.model_validate(registry[kind])
    if (source.kind != "principle" or source.as_of != as_of
            or FORMULAS[kind] not in source.excerpt):
        raise ValueError("unverified facility formula")
    # Cover every key position in a five-draw cycle. Stagger (b) by family
    # and cycle so three distinct B families need not share a position pair.
    order = list(range(5))
    Random(seed).shuffle(order)
    offset = 1 + list(FORMULAS).index(kind) + variant // 5
    first_pos, second_pos = order[variant % 5], order[(variant + offset) % 5]
    seed += variant
    image = svg(kind, seed)
    x = _values(image)
    if kind == "transformer":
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
    p = _part(f"図より、{first}に最も近いものを選べ。", image, a, seed, first_pos)
    q = _part(f"(a) の結果を用いて、{second}に最も近いものを選べ。", image, b, seed+17, second_pos)
    check_chain(a, p["choices"][p["answer_index"]]["text"], transform, b,
                [c["text"] for c in q["choices"]], q["answer_index"])
    return dict(id=digest([kind, seed, first_pos, second_pos, source.model_dump()]), family=kind, topic=kind,
                subject="law", domain="facility_management", section="B", minutes=8,
                source_type="calculation", difficulty="standard", evidence=source.model_dump(),
                dependency={"from": "a", "to": "b", "rounded_verified": True}, parts=[p, q])
