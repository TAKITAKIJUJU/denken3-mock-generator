"""Four original, static Schemdraw fixtures for the isolated theory smoke.

SI values and the RMS/current convention are given in the figure captions.
No external renderer, font asset, TeX, network, or browser script is needed.
"""
from __future__ import annotations

from html import escape
from xml.etree import ElementTree as ET

from schemdraw import Drawing, elements as el


DIAGRAMS = {
    "parallel_rlc": ("並列RLC回路", "抵抗・コイル・コンデンサが同じ二つの節点に接続。",
                     (("R", "4 Ω"), ("L", "20 mH"), ("C", "2500 µF"),
                      ("交流源", "8 V rms ∠0°"), ("ω", "100 rad/s"))),
    "series_rl_parallel_c": ("直並列交流回路", "直列のR–L枝と、独立したC枝が並列。",
                             (("R", "4 Ω"), ("L", "20 mH"), ("C", "2500 µF"),
                              ("交流源", "8 V rms ∠0°"), ("ω", "100 rad/s"))),
    "inverting_opamp": ("反転増幅回路", "非反転入力は接地。出力から反転入力へ負帰還。",
                        (("Vin", "0.5 V"), ("Rin", "10 kΩ"), ("Rf", "40 kΩ"),
                         ("電源（図では省略）", "±12 V"), ("モデル", "理想・線形領域"))),
    "npn_fixed_bias": ("NPN固定バイアス", "エミッタ接地。ベース抵抗とコレクタ抵抗は同じ電源へ。",
                       (("VCC", "10 V"), ("RB", "930 kΩ"), ("RC", "2 kΩ"),
                        ("β", "100"), ("VBE", "0.7 V"))),
}


def render_theory_svg(kind: str) -> str:
    """Return standalone, vector/text SVG. Only fixed synthetic diagrams exist."""
    if kind not in DIAGRAMS:
        raise ValueError("unknown theory diagram")
    d = Drawing(canvas="svg", show=False)
    d.config(unit=2.5, inches_per_unit=0.48, fontsize=16, font="sans-serif",
             color="#243746", lw=1.8, margin=0.24, bgcolor="white")

    def wire(a, b):
        d.add(el.Line().at(a).to(b))

    def dot(pt):
        d.add(el.Dot(radius=.067).at(pt))

    def text(pt, label, **kwargs):
        d.add(el.Label().at(pt).label(label, fontsize=16, **kwargs))

    def entry(pt):
        d.add(el.Dot(open=True, radius=.075).at(pt))

    if kind in ("parallel_rlc", "series_rl_parallel_c"):
        # Vertical source polarity: top node is +V, bottom node is reference.
        # Parallel RLC has three branches; the mixed network has exactly two.
        top = 3.6 if kind == "parallel_rlc" else 4.6
        xs = [0., 2.05, 4.1, 6.15] if kind == "parallel_rlc" else [0., 2.75, 5.5]
        d.add(el.SourceSin().at((0, 0)).to((0, top)))
        text((-.65, top*.5+.78), "+")
        text((-.65, top*.5-.78), "−")
        for a, b in zip(xs, xs[1:]):
            wire((a, top), (b, top))
            wire((a, 0), (b, 0))
        for x in xs[1:-1]:
            dot((x, top))
            dot((x, 0))
        if kind == "parallel_rlc":
            for x, E, label in zip(xs[1:], (el.ResistorIEC, el.Inductor, el.Capacitor), ("R","L","C")):
                d.add(E().at((x, top)).to((x, 0)))
                text((x+.58, top/2), label, halign="left")
        else:
            x, y = xs[1:]
            d.add(el.ResistorIEC().at((x, top)).to((x, top/2)))
            d.add(el.Inductor().at((x, top/2)).to((x, 0)))
            text((x+.6, .75*top), "R", halign="left")
            text((x+.6, .25*top), "L", halign="left")
            d.add(el.Capacitor().at((y, top)).to((y, 0)))
            text((y+.58, top/2), "C", halign="left")
        d.add(el.Ground().at((0,0)))
        dot((0,0))
    elif kind == "inverting_opamp":
        amp = d.add(el.Opamp().anchor("in1").at((4.0,1.5)).right())
        xn, yn = amp.in1
        xp, yp = amp.in2
        xo, yo = amp.out
        # An explicit T junction at x=3.35 prevents feedback wire confusion.
        summ = (3.35, yn)
        vin = (.7, yn)
        d.add(el.ResistorIEC().at(vin).to(summ))
        entry(vin)
        wire(summ, (xn,yn))
        dot(summ)
        text((.65, yn-.55), "Vin")
        text(((.7+3.35)/2, yn+.52), "Rin")
        wire(summ, (summ[0],3.75))
        d.add(el.ResistorIEC().at((summ[0],3.75)).to((6.9,3.75)))
        text(((summ[0]+6.9)/2,4.30), "Rf")
        wire((6.9,3.75), (6.9,yo))
        wire((xo,yo), (7.75,yo))
        dot((6.9,yo))
        entry((7.75,yo))
        text((7.55,yo-.6), "Vout")
        wire((xp,yp), (3.3,yp))
        wire((3.3,yp), (3.3,yp-.7))
        d.add(el.Ground().at((3.3,yp-.7)))
    else:
        q = d.add(el.BjtNpn().anchor("base").at((2.7, 1.5)).right())
        xb, yb = q.base
        xc, yc = q.collector
        xe, ye = q.emitter
        rail = 5.0
        feed = .95
        d.add(el.ResistorIEC().at((feed,rail)).to((feed,yb)))
        wire((feed,yb), (xb,yb))
        d.add(el.ResistorIEC().at((xc,rail)).to((xc,yc)))
        wire((feed,rail), (xc,rail))
        mid = (feed+xc)/2
        wire((mid,rail), (mid,rail+.45))
        dot((mid,rail))
        entry((mid,rail+.45))
        text((mid,rail+1), "VCC")
        wire((xe,ye), (xe,ye-.6))
        d.add(el.Ground().at((xe,ye-.6)))
        text((feed-.44,(rail+yb)/2), "RB", halign="right")
        text((xc+.44,(rail+yc)/2), "RC", halign="left")
        text((xc+.55,yb), "Q1", halign="left")

    node = ET.fromstring(d.get_imagedata("svg"))
    ns = "http://www.w3.org/2000/svg"
    ET.register_namespace("", ns)
    node.set("role","img")
    node.set("aria-label", DIAGRAMS[kind][0])
    node.set("lang","ja")
    title = ET.Element(f"{{{ns}}}title")
    title.text = DIAGRAMS[kind][0]
    node.insert(0, title)
    return ET.tostring(node, encoding="unicode")


def render_theory_preview(kind: str) -> str:
    """Isolated, white 360px-capable render of the data passed to the fixture."""
    svg = render_theory_svg(kind)
    title, summary, values = DIAGRAMS[kind]
    details = "".join("<div><dt>"+escape(k)+"</dt><dd>"+escape(v)+"</dd></div>" for k,v in values)
    return ('<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" '
            'content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'">'
            '<title>'+escape(title)+'</title><style>*{box-sizing:border-box}body{margin:0;background:white;'
            'color:#243746;font:16px/1.5 sans-serif}main{max-width:38rem;margin:auto;padding:16px}'
            'small{color:#42607d;font-size:12px}h1{font-size:23px;margin:.3rem 0 .25rem}'
            'p{font-size:15px;margin:.2rem 0 .8rem}figure{margin:0;border-block:1px solid #d9e1e9;'
            'padding:12px 0}svg{display:block;width:100%;height:auto;max-height:410px}'
            'dl{margin:8px 0}dl div{display:flex;justify-content:space-between;gap:10px;'
            'padding:4px 0}dd{margin:0;font-variant-numeric:tabular-nums}dt{color:#41556a}'
            '</style><main><small>理論　／　合成回路</small><h1>'+escape(title)+'</h1><p>'+escape(summary)+
            '</p><figure>'+svg+'</figure><dl>'+details+'</dl></main></html>')
