"""Schemdraw topology and parameter-bound, offline figures for original theory candidates."""
from __future__ import annotations

from decimal import Decimal, localcontext
from fractions import Fraction
from functools import lru_cache
from html import escape
from xml.etree import ElementTree as ET

from schemdraw import Drawing, elements as e
from .theory_diagrams import render_theory_svg

NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", NS)
def _tag(name):
    return f"{{{NS}}}{name}"

TITLES = {
    "opamp_inv": "反転増幅回路", "opamp_noninv": "非反転増幅回路",
    "npn_fixed": "固定バイアス回路", "npn_divider": "分圧バイアス回路", "zener": "定電圧回路",
    "parallel_rlc": "並列 RLC 回路", "series_rl_parallel_c": "直列 RL 枝と C の並列回路",
    "series_rc_parallel_l": "直列 RC 枝と L の並列回路", "parallel_resonance": "並列共振回路",
}
PARAMS = {
    "vin": ("Vin","V"), "rin": ("Rin","Ω"), "rf": ("Rf","Ω"), "rail": ("Vs","V"),
    "vcc": ("VCC","V"), "vbe": ("VBE","V"), "rb": ("RB","Ω"), "rc": ("RC","Ω"),
    "re": ("RE","Ω"), "r1": ("R1","Ω"), "r2": ("R2","Ω"), "beta": ("β",""),
    "vs": ("VS","V"), "vz": ("VZ","V"), "rs": ("RS","Ω"), "rl": ("RL","Ω"), "pmax": ("Pmax","W"),
    "r_ohm": ("R","Ω"), "l_h": ("L","H"), "c_f": ("C","F"), "v_rms": ("V rms","V"),
    "omega_rad_s": ("ω","rad/s"),
}
REQUIRED = {
    "opamp_inv": "vin rin rf rail", "opamp_noninv": "vin rin rf rail",
    "npn_fixed": "vcc vbe rb rc beta", "npn_divider": "vcc vbe r1 r2 rc re beta",
    "zener": "vs vz rs rl pmax", "parallel_resonance": "r_ohm l_h c_f v_rms",
    **{k: "r_ohm l_h c_f v_rms omega_rad_s" for k in
       ("parallel_rlc","series_rl_parallel_c","series_rc_parallel_l")},
}
TARGET = {
    "gain": ("A","v"),"vout": ("V","out"),"iin": ("I","in"), "ib": ("I","B"),
    "ic": ("I","C"), "vce": ("V","CE"), "iz": ("I","Z"), "il": ("I","L"),
    "is": ("I","S"), "pz": ("P","Z"), "z_ohm": ("Z",""), "i_rms_a": ("I","rms"),
    "p_w": ("P",""), "q_var": ("Q",""), "pf": ("cos φ",""), "f0_hz": ("f","0"),
}
FIXTURES = {"opamp_inv":"inverting_opamp", "npn_fixed":"npn_fixed_bias", "parallel_rlc":"parallel_rlc",
            "series_rl_parallel_c":"series_rl_parallel_c","parallel_resonance":"parallel_rlc"}


@lru_cache(maxsize=len(TITLES))
def _topology(kind):
    # Only the value-free drawing is reused. Do not use the smoke fixture captions.
    if kind in FIXTURES:
        return render_theory_svg(FIXTURES[kind])
    if kind not in TITLES:
        raise ValueError("unknown topology")
    d=Drawing(canvas="svg",show=False)
    d.config(unit=2.5,inches_per_unit=.48,fontsize=16,font="sans-serif",color="#243746",lw=1.8,margin=.25,bgcolor="white")
    def wire(a,b): d.add(e.Line().at(a).to(b))
    def dot(a): d.add(e.Dot(radius=.067).at(a))
    def pin(a): d.add(e.Dot(open=True,radius=.075).at(a))
    def t(x,y,s,ha="center"): d.add(e.Label().at((x,y)).label(s,fontsize=16,halign=ha))
    if kind=="opamp_noninv":
        amp=d.add(e.Opamp().anchor("in1").at((4,1)).right())
        xn,yn=amp.in1; xp,yp=amp.in2; xo,yo=amp.out
        # + input Vin is independent of the resistive feedback divider at –.
        wire((1,yp),(xp,yp)); pin((1,yp)); t(1,yp-.58,"Vin")
        junction=(3,yn)
        wire(junction,(xn,yn)); dot(junction)
        # Rin goes to ground, on the negative input side.
        d.add(e.ResistorIEC().at(junction).to((.45,yn))); t(1.7,yn+.78,"Rin")
        wire((.45,yn),(-.15,yn)); wire((-.15,yn),(-.15,yn-.5)); d.add(e.Ground().at((-.15,yn-.5)))
        wire(junction,(3,3.4)); d.add(e.ResistorIEC().at((3,3.4)).to((6.95,3.4))); t(5,3.94,"Rf")
        wire((6.95,3.4),(6.95,yo)); dot((6.95,yo))
        wire((xo,yo),(7.75,yo));pin((7.75,yo));t(7.48,yo-.55,"Vout")
    elif kind=="npn_divider":
        q=d.add(e.BjtNpn().anchor("base").at((3,1.65)).right())
        xb,yb=q.base; xc,yc=q.collector; xe,ye=q.emitter
        x=1; top=4.95; bot=-1.15
        d.add(e.ResistorIEC().at((x,top)).to((x,yb))); d.add(e.ResistorIEC().at((x,yb)).to((x,bot)))
        wire((x,yb),(xb,yb)); dot((x,yb))
        d.add(e.ResistorIEC().at((xc,top)).to((xc,yc))); d.add(e.ResistorIEC().at((xe,ye)).to((xe,bot)))
        wire((x,top),(xc,top)); mid=(x+xc)/2; wire((mid,top),(mid,top+.42));dot((mid,top));pin((mid,top+.42))
        wire((x,bot),(xe,bot)); wire((mid,bot),(mid,bot-.22)); dot((mid,bot)); d.add(e.Ground().at((mid,bot-.22)))
        t(mid,top+.96,"VCC");t(x-.48,(top+yb)/2,"R1","right");t(x-.48,(bot+yb)/2,"R2","right")
        t(xc+.48,(top+yc)/2,"RC","left");t(xe+.48,(bot+ye)/2,"RE","left");t(xc+.52,yb,"Q1","left")
    elif kind=="zener":
        x,y=3.1,2.7
        # Vertical Zener anode at ground, cathode at regulated positive node.
        d.add(e.ResistorIEC().at((0,y)).to((x,y))); pin((0,y)); t(0,y+.6,"VS"); t(1.55,y+.55,"RS")
        wire((x,y),(5.5,y)); dot((x,y));d.add(e.Zener().at((x,0)).to((x,y))); t(x-.42,y/2,"DZ","right")
        d.add(e.ResistorIEC().at((5.5,y)).to((5.5,0)));t(5.96,y/2,"RL","left")
        wire((x,0),(5.5,0)); dot((x,0)); d.add(e.Ground().at((x,0)))
    else:  # (R-C) || L, not an RL branch with renamed symbols.
        top=4.6
        d.add(e.SourceSin().at((0,0)).to((0,top)))
        t(-.65,top/2+.78,"+");t(-.65,top/2-.78,"−")
        for a,b in ((0,2.75),(2.75,5.5)):
            wire((a,top),(b,top));wire((a,0),(b,0))
        dot((2.75,top));dot((2.75,0))
        d.add(e.ResistorIEC().at((2.75,top)).to((2.75,top/2)))
        d.add(e.Capacitor().at((2.75,top/2)).to((2.75,0)))
        d.add(e.Inductor().at((5.5,top)).to((5.5,0)))
        t(3.35,.75*top,"R","left");t(3.35,.25*top,"C","left");t(6.08,top/2,"L","left")
        d.add(e.Ground().at((0,0)));dot((0,0))
    raw=d.get_imagedata("svg")
    return raw.decode("utf8") if isinstance(raw,bytes) else raw


def _number(value, unit):
    x=Fraction(value)
    factor,prefix=1,""
    if unit in {"Ω","V","F","H","W"} and x:
        if abs(x)>=1000 and unit=="Ω": factor,prefix=Fraction(1000),"k"
        elif abs(x)<Fraction(1,1000): factor,prefix=Fraction(1,10**6),"µ"
        elif abs(x)<1: factor,prefix=Fraction(1,1000),"m"
    a=x/factor
    rem=a.denominator
    for n in (2,5):
        while rem%n==0: rem//=n
    if rem==1:
        with localcontext() as c:
            c.prec=max(40,len(str(abs(a.numerator)))+len(str(a.denominator))+5)
            val=format(Decimal(a.numerator)/Decimal(a.denominator),"f")
            if "." in val: val=val.rstrip("0").rstrip(".")
    else: val=str(a)
    return val+(" "+prefix+unit if unit else "")


def render_svg(case):
    """Return a standalone SVG. All displayed component values come from this case."""
    kind=case["kind"]; params=case["params"]; keys=REQUIRED[kind].split()
    if set(params)!=set(keys): raise ValueError(f"missing/unknown SVG parameters for {kind}")
    src=ET.fromstring(_topology(kind))
    x,y,w,h=map(float,src.attrib["viewBox"].split())
    width=320
    scale=min(312/w,(305 if kind.startswith("npn") else 240)/h)
    drawing_h=h*scale
    first_y=drawing_h+22
    height=first_y+22*((len(keys)-1)//2)+11
    svg=ET.Element(_tag("svg"),{"viewBox":f"0 0 {width} {height:.4f}","width":str(width),
        "height":f"{height:.4f}","role":"img","aria-label":TITLES[kind],"lang":"ja","data-topology":kind})
    ET.SubElement(svg,_tag("title")).text=TITLES[kind]
    grp=ET.SubElement(svg,_tag("g"),{"transform":f"translate({(width-scale*w)/2:.8f} 0) scale({scale:.10f}) translate({-x:.10f} {-y:.10f})"})
    for child in list(src):
        if child.tag!=_tag("title"):grp.append(child)
    for i,k in enumerate(keys):
        name,unit=PARAMS[k]; a=ET.SubElement(svg,_tag("text"),{"x":str(8+160*(i%2)), "y":f"{first_y+22*(i//2):.5f}",
             "font-family":"sans-serif","font-size":"13.5","fill":"#263743","data-quantity":k,
             "data-si":str(Fraction(params[k]))})
        a.text=name+" = "+("±" if k=="rail" else "")+_number(params[k],unit)
    return ET.tostring(svg,encoding="unicode")


def _target_math(code):
    base,sub=TARGET[code]
    atom="<mi>"+escape(base)+"</mi>"
    if sub: atom="<msub>"+atom+"<mi>"+escape(sub)+"</mi></msub>"
    return '<math aria-label="'+escape(base+sub)+'"><mrow>'+atom+'</mrow></math>'


def render_preview(problem, svg):
    """Safe single-question document for review; never includes the key or solution."""
    if svg!=render_svg(problem): raise ValueError("unbound circuit SVG")
    opts=problem["choices"]
    if len(opts)!=5: raise ValueError("preview requires five choices")
    def label(c):
        if isinstance(c,dict): return str(c["text"])
        return str(c)
    choices="".join('<button type="button"><span class="n">'+str(i)+'</span><span class="answer">'
                    +escape(label(c))+'</span></button>' for i,c in enumerate(opts,1))
    return ('<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" '
       'content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" '
       'content="default-src \'none\'; style-src \'unsafe-inline\'; base-uri \'none\'">'
       '<title>理論・オリジナル候補</title><style>*{box-sizing:border-box}body{margin:0;background:#fff;color:#192c3b;'
       'font:16px/1.55 system-ui,sans-serif}main{max-width:36rem;margin:auto;padding:14px 16px 30px}header{font-size:13px;'
       'color:#365384;letter-spacing:.03em}h1{margin:4px 0 10px;font-size:22px}p{margin:0 0 10px;white-space:pre-line;'
       'overflow-wrap:anywhere}figure{margin:8px 0 12px;padding-block:8px;border-block:1px solid #d2dce2}svg{display:block;'
       'width:100%;height:auto}fieldset{margin:0;padding:0;border:0;min-width:0}legend{padding:0 0 6px;color:#365384;font-size:14px}'
       'button{display:flex;width:100%;text-align:left;align-items:center;gap:12px;min-height:48px;padding:7px 10px;'
       'border:1px solid #aebfcd;border-radius:6px;color:inherit;background:#fff;margin:0 0 6px;font:inherit}'
       '.n{flex:none;font-weight:600;color:#375485}.answer{min-width:0;overflow-wrap:anywhere}math{font-size:1.4em}'
       '</style><main><header>理論　／　オリジナル候補</header><h1>'+escape(TITLES[problem['kind']])+
       '</h1><p class="stem">'+escape(str(problem["stem"]))+'</p><figure>'+svg+'</figure><fieldset><legend>求める量　'+
       _target_math(problem['target'])+'</legend>'+choices+'</fieldset></main></html>')


def render_learner_svg(case):
    """Render a symbol-only schematic: numerical givens live once, in the stem.

    Retain the proven circuit geometry but not the audit-only SI attributes or
    the second copy of all the givens. No generated code or external resources
    are accepted as an SVG input.
    """
    kind = case["kind"]
    if kind not in REQUIRED or set(case["params"]) != set(REQUIRED[kind].split()):
        raise ValueError("HOLD: incomplete schematic inputs")
    topology = ET.fromstring(_topology(kind))
    x, y, w, h = map(float, topology.attrib["viewBox"].split())
    scale = min(312 / w, (305 if kind.startswith("npn") else 240) / h)
    height = h * scale
    root = ET.Element(_tag("svg"), {
        "viewBox": f"0 0 320 {height:.4f}", "width": "320", "height": f"{height:.4f}",
        "role": "img", "aria-label": TITLES[kind], "lang": "ja",
    })
    ET.SubElement(root, _tag("title")).text = TITLES[kind]
    group = ET.SubElement(root, _tag("g"), {
        "transform": f"translate({(320 - scale*w)/2:.8f} 0) scale({scale:.10f}) translate({-x:.10f} {-y:.10f})"
    })
    for child in topology:
        if child.tag != _tag("title"):
            group.append(child)
    return ET.tostring(root, encoding="unicode")


def _learner_stem_html(stem):
    """Inline semantic MathML for stock circuit designators; escape all prose."""
    import re
    # The input never becomes markup. Restrict substitution to exact symbol
    # tokens, not characters inside prose, units or identifiers like RLC.
    from .bank_learner import SYMBOLS
    symbols = set(SYMBOLS.values()) | {"Vout", "VCE", "IB", "IC", "IL", "IZ", "IS", "PZ", "Iin", "Irms", "Z", "Q", "P", "f0"}
    names = "|".join(sorted(map(re.escape, symbols), key=len, reverse=True))
    unit = r"(?:[yzafpnµmkMGTPEZY]?(?:Ω|V|A|H|F|W|Hz)|rad/s)"
    numeric = r"[±-]?[0-9]+(?:[./][0-9]+)?(?: "+unit+r")?"
    tokens = re.compile(r"(?<![A-Za-z0-9_])(?:(?P<symbol>"+names+r")(?:＝(?P<value>"+numeric+r"))?|(?P<alone>"+numeric+r"))(?![A-Za-z0-9_])")
    def math(s):
        if len(s) > 1 and s[0] in "RVIPf":
            return ('<math aria-label="'+escape(s)+'"><msub><mi>'+s[0]+'</mi><mtext>'+
                    escape(s[1:])+'</mtext></msub></math>')
        return '<math aria-label="'+escape(s)+'"><mi>'+escape(s)+'</mi></math>'
    out = []
    last = 0
    for match in tokens.finditer(stem):
        out.append(escape(stem[last:match.start()]))
        symbol, value, standalone = match.groups()
        run = (math(symbol) + ("＝"+escape(value) if value else "")) if symbol else escape(standalone)
        out.append('<span class="quantity">'+run+'</span>' if value or standalone else run)
        last = match.end()
    return "".join(out)+escape(stem[last:])


def render_learner_preview(problem, svg):
    """Standalone public-face preview; no answer keys or private audit metadata."""
    from .bank_learner import render_learner
    if svg != render_learner_svg(problem) or problem["stem"] != render_learner(problem):
        raise ValueError("HOLD: learner drawing or stem differs from the accepted projection")
    opts = problem["choices"]
    if len(opts) != 5:
        raise ValueError("HOLD: preview requires five choices")
    labels = [c["text"] if isinstance(c,dict) else c for c in opts]
    if not all(isinstance(x,str) and x.strip() for x in labels) or len(set(labels))!=5:
        raise ValueError("HOLD: invalid learner alternatives")
    choices = "".join(
        '<label class="option"><input type="radio" name="q" value="'+str(i)+'"><span class="num">('+
        str(i)+')</span><span class="answer">'+escape(label)+'</span></label>'
        for i,label in enumerate(labels,1)
    )
    return ('''<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<title>理論｜分野別演習</title><style>
*{box-sizing:border-box}html{color-scheme:light}body{margin:0;background:#fff;color:#192c3b;font:16px/1.55 system-ui,sans-serif}
main{max-width:37rem;margin:auto;padding:10px 16px 16px}header{color:#435571;font-size:13px;font-weight:650}
p{margin:7px 0 6px;white-space:pre-line;overflow-wrap:anywhere}math{font-size:1.05em}.quantity{white-space:nowrap}
figure{margin:0 0 5px}svg{display:block;width:100%;height:auto}
fieldset{padding:0;border:0;margin:0;min-width:0}legend{padding:0 0 3px;color:#425578;font-size:13px}
.option{display:flex;align-items:center;gap:.6em;min-height:44px;padding:6px 4px;border-top:1px solid #d9dfe7;cursor:pointer}
.option:last-child{border-bottom:1px solid #d9dfe7}.option:has(:checked){background:#eef2ff;color:#11287b}
input{flex:none;margin:0;width:18px;height:18px;accent-color:#2849b9}.num{color:#42516a;font-variant-numeric:tabular-nums}
.answer{min-width:0;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}.option:focus-within{outline:2px solid #2448b8;outline-offset:-2px}
</style></head><body><main><header>理論　／　分野別演習</header><p class="stem">'''
        + _learner_stem_html(problem["stem"]) + '</p><figure>'+svg+
        '</figure><fieldset><legend>解答を一つ選択</legend>'+choices+'</fieldset></main></body></html>')
