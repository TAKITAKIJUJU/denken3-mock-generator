"""Deterministic schematics and plots, with topology addressed by named nodes."""

from dataclasses import dataclass
from math import exp, hypot, pi, sin
from xml.etree.ElementTree import Element, SubElement, tostring

from ..circuits import SVG, validate_markup


class Canvas:
    def __init__(self, width=360, height=164):
        self.root = Element("svg", xmlns=SVG, viewBox=f"0 0 {width} {height}", width=str(width),
                            height=str(height), **{"font-size": "12", "font-family": "sans-serif"})

    def path(self, *points, color="black"):
        SubElement(self.root, "polyline", points=" ".join(f"{x:.2f},{y:.2f}" for x, y in points),
                   stroke=color, fill="none", **{"stroke-width": "1.4"})

    def dot(self, point, *, radius=2.8, fill="black"):
        SubElement(self.root, "circle", cx=str(point[0]), cy=str(point[1]), r=str(radius),
                   fill=fill, stroke="black")

    def text(self, x, y, value):
        if not value.strip():
            raise ValueError("diagram label is empty")
        SubElement(self.root, "text", x=str(x), y=str(y)).text = value

    def ground(self, x, y):
        self.path((x, y), (x, y+7))
        for offset, half in ((7, 10), (11, 6), (15, 2)):
            self.path((x-half, y+offset), (x+half, y+offset))

    def svg(self):
        result = tostring(self.root, encoding="unicode")
        validate_markup(result, SVG, "svg")
        return result


@dataclass(frozen=True)
class Branch:
    first: str
    second: str
    symbol: str = "wire"
    label: str = ""
    bends: tuple[tuple[int, int], ...] = ()
    label_at: tuple[int, int] | None = None


def draw_branch(canvas, points, symbol, *, revision=3):
    if symbol == "wire":
        canvas.path(*points)
        return
    if symbol not in {"resistor", "variable", "capacitor", "source", "ac-source", "meter", "galvanometer", "switch", "inductor", "diode"}:
        raise ValueError("unsupported electrical symbol")
    if len(points) != 2:
        raise ValueError("a component needs a straight symbol segment")
    a, b = points
    center = ((a[0]+b[0])/2, (a[1]+b[1])/2)
    length = hypot(b[0]-a[0], b[1]-a[1])
    if length < 32:
        raise ValueError("component segment is too short")
    ux, uy = (b[0]-a[0])/length, (b[1]-a[1])/length

    def at(s, n=0):
        return center[0]+s*ux-n*uy, center[1]+s*uy+n*ux

    half = 12 if symbol in {"source", "ac-source", "meter", "galvanometer", "switch"} else 5 if symbol == "capacitor" else 14
    canvas.path(a, at(-half))
    canvas.path(at(half), b)
    if symbol in {"resistor", "variable"}:
        canvas.path(at(-14, -4), at(14, -4), at(14, 4), at(-14, 4), at(-14, -4))
        if symbol == "variable":
            canvas.path(at(-9, 9), at(9, -9), at(3, -9))
            if revision >= 4:
                canvas.path(at(9, -9), at(9, -3))
    elif symbol == "capacitor":
        for pos in (-5, 5):
            canvas.path(at(pos, -10), at(pos, 10))
    elif symbol == "inductor":
        canvas.path(*(at(step-14, -6*abs(sin(step*pi/7))) for step in range(29)))
    elif symbol == "diode":
        canvas.path(at(-8,-8), at(8,0), at(-8,8), at(-8,-8))
        canvas.path(at(8,-9), at(8,9))
    elif symbol == "switch":
        for pos in (-12, 12):
            canvas.dot(at(pos), radius=2, fill="white")
        canvas.path(at(-12), at(9, -10))
    else:
        canvas.dot(center, radius=12, fill="white")
        if symbol in {"meter", "galvanometer"}:
            canvas.text(center[0]-4, center[1]+4, "V" if symbol == "meter" else "G")
        elif symbol == "ac-source":
            canvas.path(*(at(0.7*i, 3*sin(i*pi/10)) for i in range(-10,11)))
        else:
            canvas.path(at(-4, -3), at(-4, 3))
            canvas.path(at(-7), at(-1))
            canvas.path(at(5, -3), at(5, 3))


def network(canvas, nodes, branches, *, terminals=(), ground=(), revision=3):
    """Project named connectivity into a diagram without inferring any wire junction."""
    counts = {name: 0 for name in nodes}
    for branch in branches:
        if branch.first == branch.second:
            raise ValueError("self-connected diagram branch")
        counts[branch.first] += 1
        counts[branch.second] += 1
        draw_branch(canvas, [nodes[branch.first], *branch.bends, nodes[branch.second]], branch.symbol, revision=revision)
        if branch.label:
            canvas.text(*branch.label_at, branch.label)
    for name, count in counts.items():
        if count > 2:
            canvas.dot(nodes[name])
    for name in terminals:
        canvas.dot(nodes[name], fill="white")
    for name in ground:
        canvas.ground(*nodes[name])


def composed_figure(name, p, *, revision=3):
    if name == "pulse-resistor-power":
        return waveform((int(p["a"]), -int(p["b"]), 0))
    canvas = Canvas(height=176 if revision >= 4 and name in {"diode-bias-transfer", "transistor-load-line"} else 164)
    if name == "rlc-frequency-change":
        n = {"tl":(38,60), "r":(132,60), "l":(218,60), "tr":(316,60),
             "br":(316,127), "bl":(38,127)}
        network(canvas,n,[Branch("tl","r","resistor",f"{p['r']} Ω",label_at=(64,35)),
                          Branch("r","l","inductor",f"{p['l']} Ω",label_at=(155,35)),
                          Branch("l","tr","capacitor",f"{p['c']} Ω",label_at=(246,35)),
                          Branch("tr","br"),Branch("br","bl"),Branch("bl","tl","ac-source")])
        canvas.text(58,98,"交流電源")
        if revision >= 4:
            canvas.text(96,15,"上段のリアクタンスは周波数 f の値")
    elif name == "diode-bias-transfer":
        n={"in":(25,47),"out":(175,47),"diode":(175,105),"return":(175,151),"tap":(298,47)}
        network(canvas,n,[Branch("in","out","resistor",f"{p['r']} kΩ",label_at=(77,27)),
                          Branch("out","diode","diode"),Branch("diode","return","source"),
                          Branch("out","tap")],terminals=("in","tap"))
        canvas.ground(175,151)
        canvas.text(16,72,"入力")
        canvas.text(282,72,"出力")
        canvas.text(199,132,f"{p['e']} V")
    elif name == "transistor-load-line":
        n={"supply":(250,23),"collector":(250,77),"base":(152,102),"body":(208,102),
           "emitter":(250,130),"return":(250,149)}
        network(canvas,n,[Branch("supply","collector","resistor",f"{p['r']} kΩ",label_at=(269,55)),
                          Branch("base","body"),Branch("emitter","return")],
                terminals=("supply","base"),ground=("return",))
        canvas.path((208,80),(208,123))
        canvas.path((208,92),(250,77))
        canvas.path((208,114),(250,130),(241,130))
        canvas.path((250,130),(244,123))
        canvas.text(236,15,f"+{p['v']} V")
        canvas.text(84,91,f"{p['i']} μA")
        canvas.path((111,102),(131,102),(125,96))
        if revision >= 4:
            canvas.path((131,102),(125,108))
    elif name == "loaded-divider":
        n={"st":(40,35),"sb":(40,149),"in":(132,35),"middle":(132,94),"lower":(132,149),
           "load-top":(257,94),"load-bottom":(257,149)}
        network(canvas,n,[Branch("st","sb","source",f"{p['v']} V",label_at=(60,93)),
                          Branch("st","in"),Branch("sb","lower"),
                          Branch("in","middle","resistor",f"{p['r']} Ω",label_at=(149,67)),
                          Branch("middle","lower","resistor",f"{p['s']} Ω",label_at=(149,123)),
                          Branch("middle","load-top"),Branch("lower","load-bottom"),
                          Branch("load-top","load-bottom","resistor",f"{p['l']} Ω",label_at=(276,123))],
                terminals=("load-top","load-bottom"))
        canvas.text(247,78,"負荷")
    elif name == "bridge-rebalanced":
        n={"st":(32,38),"sb":(32,142),"lt":(114,38),"lb":(114,142),"lm":(114,90),
           "rt":(268,38),"rb":(268,142),"rm":(268,90)}
        network(canvas,n,[Branch("st","lt"),Branch("lt","rt"),Branch("lb","rb"),Branch("sb","lb"),
                          Branch("st","sb","source",f"{p['v']} V",label_at=(48,92)),
                          Branch("lt","lm","resistor",f"{p['a']} Ω",label_at=(129,70)),
                          Branch("lm","lb","resistor",f"{p['b']} Ω",label_at=(129,126)),
                          Branch("rt","rm","resistor",f"{p['c']} Ω",label_at=(287,70)),
                          Branch("rm","rb","variable","可変",label_at=(287,126)),Branch("lm","rm","galvanometer")], revision=revision)
    elif name == "asymmetric-delta-line":
        n={"a":(77,111),"b":(179,42),"c":(282,111),"ta":(32,111),"tb":(179,5),"tc":(327,111)}
        network(canvas,n,[Branch("a","b","resistor",f"{p['a']} Ω",label_at=(91,62)),
                          Branch("b","c","resistor",f"{p['b']} Ω",label_at=(244,62)),
                          Branch("c","a","resistor",f"{p['c']} Ω",label_at=(166,137)),
                          Branch("ta","a"),Branch("tb","b"),Branch("tc","c")],
                terminals=("ta","tb","tc"))
        canvas.text(27,135,"A")
        canvas.text(192,18,"B")
        canvas.text(324,135,"C")
        canvas.text(28,19,"三相電源側")
    elif name == "magnetic-force":
        for y in (35,72,109):
            canvas.path((30,y),(315,y),(307,y-5),color="#475569")
            canvas.path((315,y),(307,y+5),color="#475569")
        canvas.path((100,132),(242,50),(230,52), color="#075985")
        canvas.path((242,50),(237,61), color="#075985")
        canvas.text(272,25,"磁束密度")
        canvas.text(94,151,"導体")
        canvas.text(208 if revision >= 4 else 229, 23 if revision >= 4 else 42, "電流")
        canvas.text(187,96,"30°")
    elif name == "coupled-ramp-heat":
        n={"i1":(68,37),"i2":(68,125),"s1":(190,37),"s2":(190,125),"r1":(298,37),"r2":(298,125)}
        network(canvas,n,[Branch("i1","i2","inductor"),Branch("s1","s2","inductor"),
                          Branch("s1","r1"),Branch("s2","r2"),
                          Branch("r1","r2","resistor",f"{p['r']} Ω",label_at=(268,147))],
                terminals=("i1","i2"))
        canvas.path((94,120),(94,43),(89,50),color="#075985")
        canvas.path((94,43),(99,50),color="#075985")
        canvas.path((130,58),(130,103))
        canvas.path((138,58),(138,103))
        canvas.text(27,19,"一次")
        canvas.text(175,19,"二次")
        canvas.text(103,129,f"{p['m']} mH")
        if revision >= 4:
            canvas.text(31,87,"i₁")
    elif name == "delta-identify-reconnect":
        network(canvas, {"a": (28,125),"b":(90,37),"c":(152,125)}, [
            Branch("a","b","resistor"), Branch("b","c","resistor"), Branch("c","a","resistor")],
            terminals=("a","b","c"))
        network(canvas, {"a":(206,125),"b":(270,36),"c":(334,125),"n":(270,102)}, [
            Branch("a","n","resistor"), Branch("b","n","resistor"), Branch("c","n","resistor")],
            terminals=("a","b","c"))
        for x, y, label in ((17,143,"A"),(86,24,"B"),(148,143,"C"),(196,143,"A"),(266,24,"B"),(330,143,"C"),(80,155,"Ⅰ"),(266,155,"Ⅱ")):
            canvas.text(x,y,label)
    elif name in {"meter-calibration-load", "capacitor-reconnection"}:
        for j, x in enumerate((26, 196)):
            n = {"top":(x,44), "top-r":(x+110,44), "bottom":(x,125), "bottom-r":(x+110,125)}
            if name == "meter-calibration-load":
                branches = [Branch("top","top-r","resistor","内部抵抗",label_at=(x+29,32)),
                            Branch("top","bottom","source"), Branch("bottom-r","bottom"),
                            Branch("top-r","bottom-r","meter" if not j else "resistor",
                                   f"{p['m' if not j else 'r']} Ω", label_at=((x+75,70) if revision >= 4 else (x+73,153)))]
            elif not j:
                branches = [Branch("top","top-r","capacitor",f"{p['a']} μF",label_at=(x+36,28)),
                            Branch("top-r","bottom-r","capacitor",f"{p['b']} μF",label_at=(x+57,87)),
                            Branch("bottom-r","bottom"), Branch("top","bottom","source")]
            else:
                branches = [Branch("top","top-r"), Branch("bottom-r","bottom"),
                            Branch("top","bottom","capacitor",f"{p['a']} μF",label_at=(x+12,110)),
                            Branch("top-r","bottom-r","capacitor",f"{p['b']} μF",label_at=(x+70,111))]
            network(canvas, n, branches)
            if j and name == "capacitor-reconnection":
                canvas.text(x+49,35,"＋")
                canvas.text(x+10,147,"−")
            if revision >= 4:
                if name == "meter-calibration-load" or not j:
                    canvas.text(x+16,88,f"{p.get('v',p.get('u'))} V")
            canvas.text(x+45, 153, "Ⅰ" if not j else "Ⅱ")
    elif name == "summing-amplifier-limit":
        n = {"u1":(18,52), "u2":(18,102), "j":(136,75), "minus":(196,75),
             "plus":(196,111), "ground":(161,111), "out":(278,92), "tip":(245,92),
             "f1":(136,27), "f2":(278,27)}
        network(canvas, n, [Branch("u1","j","wire",bends=((136,52),)),
                            Branch("u2","j","wire",bends=((136,102),)),
                            Branch("j","minus"), Branch("plus","ground"), Branch("tip","out"),
                            Branch("j","f1"), Branch("f1","f2","resistor",f"{p['f']} kΩ",label_at=(195,17)),
                            Branch("f2","out")],
                terminals=("u1","u2") if revision >= 4 else ("u1","u2","out"), ground=("ground",))
        if revision >= 4:
            canvas.path((278,92),(320,92))
            canvas.dot((278,92))
            canvas.dot((320,92),fill="white")
        # Put the two input resistors over the straight horizontal leads.
        for y, key in ((52,"a"),(102,"b")):
            a, b = (64, y), (105, y)
            SubElement(canvas.root, "rect", x="62", y=str(y-7), width="46", height="14", fill="white")
            draw_branch(canvas, [a, b], "resistor")
            canvas.text(68,y-10,f"{p[key]} kΩ")
        canvas.path((196,57),(196,128),(245,92),(196,57))
        for x, y, label in ((12,40,"入力1"),(12,90,"入力2"),(200,79,"−"),(201,112,"+") if revision >= 4 else (200,115,"＋"),(301,116,"出力") if revision >= 4 else (279,112,"出力")):
            canvas.text(x,y,label)
    else:
        return ""
    return canvas.svg()


def waveform(levels):
    """Equal-time piecewise waveform. Axis interpolation follows the given levels."""
    canvas = Canvas(height=160)
    canvas.path((40, 16), (40, 129), (326, 129))
    canvas.path((40, 82),(320,82),color="#64748b")
    canvas.text(6,18,"電圧")
    canvas.text(298,151,"時刻")
    for index, level in enumerate(levels):
        left = 40+index*87
        y = 82-level*5
        canvas.path((left,y),(left+87,y),color="#075985")
        canvas.text(left+27, y-8 if level >= 0 else y+16, f"{level} V")
        if index:
            canvas.path((left,82-levels[index-1]*5),(left,y),color="#075985")
        canvas.text(left+19,151,f"区間{index+1}")
    return canvas.svg()


def rc_curves(fast, slow, *, revision=3):
    canvas = Canvas(height=264)
    nodes = {"l1":(72,29),"s":(143,29),"r":(252,29),"rb":(252,88),"lb":(72,88)}
    network(canvas,nodes,[Branch("l1","s","switch","切替",label_at=(89,15)),
                          Branch("s","r","resistor","放電抵抗",label_at=(168,15)),
                          Branch("r","rb","capacitor"), Branch("rb","lb"), Branch("lb","l1")])
    canvas.text(272,59,"C")
    canvas.path((35, 121), (35, 233), (323, 233))
    canvas.path((35, 146), (42,146))
    canvas.text(5,124,"電圧")
    canvas.text(52,135,"初期値") if revision >= 4 else canvas.text(5,150,"初期値")
    canvas.text(295,254,"時刻")
    canvas.text(16,237,"0")
    # The horizontal axis represents 5 nominal time constants.
    traces = ((fast, 1, False), (slow, 2, False), ("ウ", 2, True))
    for label, tau, growing in traces:
        points = []
        for i in range(51):
            result = exp(-i/10/tau)
            height = 1-result if growing else result
            points.append((35+5.6*i,233-87*height))
        canvas.path(*points,color="#075985" if not growing else "#475569")
        label_y = 247 if tau == 1 else 214 if not growing else int(points[-1][1]+4)
        canvas.path(points[-1], (323, label_y-3), color="#64748b")
        canvas.text(328, label_y, label)
    return canvas.svg()
