"""Theory paper two families, including new field and circuit calculations."""

from fractions import Fraction as F

from .power import target
from .subject_candidates import NumericFamily
from .theory.figures import Branch, Canvas, network


def _line_voltage_diagram(p):
    canvas = Canvas(height=130)
    nodes = {"a":(35,46),"b":(160,46),"c":(320,46),"d":(320,95),"e":(35,95)}
    network(canvas,nodes,[Branch("a","b","resistor",f"{p['feed']} Ω",label_at=(75,29)),
                          Branch("b","c"),Branch("c","d","resistor",f"{p['load']} Ω",label_at=(267,79)),
                          Branch("d","e"),Branch("e","a","source")])
    canvas.text(53,74,f"{p['v']} V")
    return canvas.svg()


EXTRAS = {
    "opposing-wire-fields": NumericFamily("electromagnetism","重ね合わせと磁界の消失位置",
        "平行な二本の長い直線導体に、同じ向きの電流 {a} A と {b} A が流れる。導体間距離は {gap} mm。"
        "他の磁界を無視し、両導体を結ぶ線分上で合成磁界の大きさがゼロになる点を考える。",
        {"a":(2,3,4),"b":(7,8,9),"gap":(45,50,60)},
        (target("location","mm","小さい方の電流が流れる導体から消失点までの距離",
            "導体の間では二つの円周方向の磁界が逆向き。各磁界は電流に比例、導体からの距離に反比例する。"
            "二つの大きさを等しく置き、二距離の和を導体間距離とする。",(
            ("二つの導体から等距離とした値。",lambda p,x:F(p["gap"],2)),
            ("大きい電流が流れる導体から測った距離。",lambda p,x:p["gap"]-x),
            ("距離の逆数ではなく電流比を距離差にそのまま適用した値。",lambda p,x:F(p["gap"]*p["a"],p["b"])),
            ("二電流の差を全電流と取り違えた値。",lambda p,x:F(p["gap"]*p["a"],p["b"]-p["a"])))),),
        lambda a,b,gap:(F(a*gap,a+b),), lambda a,b,gap:(F(gap)-F(gap*b,a+b),)),
    "feeder-measurement-drop": NumericFamily("dc","遠端電圧の許容差から電源を再設定",
        "図の電源は理想直流電圧源で、直列抵抗と負荷抵抗は表示値のとおり。配線抵抗は図のほかにない。"
        "同じ負荷の端子電圧を現状より {rise} V 高くするため、電源電圧を設定し直す。",
        {"v":(36,42,48),"feed":(2,4,6),"load":(10,14,18),"rise":(3,5,7)},
        (target("setting","V","設定し直す電源電圧",
            "両抵抗を同じ電流が流れる。負荷電圧を上げる分だけ電流が増えるので、"
            "電源は負荷で増える分と直列抵抗で増える分を両方供給する。",(
            ("直列抵抗の降下の変化を無視した値。",lambda p,x:p["v"]+p["rise"]),
            ("負荷電圧そのものを電源設定値とした値。",lambda p,x:F(p["v"]*p["load"],p["load"]+p["feed"])+p["rise"]),
            ("増加分の電圧を逆向きに加えた値。",lambda p,x:2*p["v"]-x),
            ("直列部分と負荷の抵抗を取り違えた値。",lambda p,x:p["v"]+F(p["rise"]*(p["feed"]+p["load"]),p["feed"])))),),
        lambda v,feed,load,rise:(v+F(rise*(feed+load),load),),
        lambda v,feed,load,rise:((F(v,feed+load)+F(rise,load))*(feed+load),),
        figure=_line_voltage_diagram),
}

A = (
    "plate-gap","charge-sharing-loss","induction-turns","opposing-wire-fields",
    "loaded-source-inference","feeder-measurement-drop","ac-compensation","ac-branch",
    "delta-open-branch","rc-polarity-switch","semiconductor-carriers","diode-direction",
    "opamp-saturation-criterion","meter-shunt",
)
B = ("floating-star-fault","separate-meter-adapters","dielectric-two-boundaries","opamp-inverting")


def supplement(item):
    """Represent the supplied electrical topology for the second paper."""
    p=item.parameters
    if item.id == "delta-open-branch":
        canvas=Canvas(height=170)
        nodes={"la":(18,66),"a":(66,66),"b":(178,125),"c":(278,66),"lc":(336,66),"lb":(178,151)}
        network(canvas,nodes,[Branch("la","a"),Branch("lc","c"),Branch("lb","b"),
                              Branch("a","b","resistor",f"{p['r']} Ω",label_at=(92,119)),
                              Branch("a","c","resistor",f"{p['r']} Ω",label_at=(147,42)),
                              Branch("b","c","switch")],terminals=("la","lb","lc"))
        for x,y,label in ((15,52,"A"),(173,165,"B"),(331,52,"C"),(262,111,"BC断線")):
            canvas.text(x,y,label)
        return canvas.svg()
    if item.id == "floating-star-fault":
        canvas=Canvas(height=171)
        nodes={"a":(33,35),"n":(215,85),"b":(33,137),"c":(335,85)}
        network(canvas,nodes,[Branch("a","n","resistor",f"{p['a']} Ω",label_at=(97,38)),
                              Branch("b","n","resistor",f"{p['b']} Ω",label_at=(102,145)),
                              Branch("n","c","switch")],terminals=("a","b","c"))
        canvas.dot(nodes["n"])
        for x,y,label in ((24,21,"A"),(24,154,"B"),(331,69,"C"),(190,110,"中性点"),(263,58,"開放")):
            canvas.text(x,y,label)
        return canvas.svg()
    if item.id == "opamp-inverting":
        canvas=Canvas(height=187)
        n={"in":(20,83),"sum":(148,83),"neg":(190,83),"plus":(190,119),
           "ground":(151,119),"tip":(244,101),"out":(280,101),"term":(335,101),
           "fb-left":(148,34),"fb-right":(280,34),"sink":(335,154)}
        network(canvas,n,[Branch("in","sum","resistor",f"{p['g']} kΩ",label_at=(64,67)),
             Branch("sum","neg"),Branch("plus","ground"),
             Branch("sum","fb-left"),Branch("fb-left","fb-right","resistor",f"{p['f']} kΩ",label_at=(190,21)),
             Branch("fb-right","out"),Branch("tip","out"),Branch("out","term"),
             Branch("term","sink","resistor",f"{p['r']} kΩ",label_at=(281,130))],
             terminals=("in",),ground=("ground","sink"))
        canvas.path((190,64),(190,139),(244,101),(190,64))
        canvas.path((199,83),(208,83))
        canvas.text(196,120,"+")
        canvas.text(14,107,f"{p['v']} V")
        return canvas.svg()
    return ""
