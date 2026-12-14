"""Offline AI-designed numerical family; produces review candidates, never admissions.

Authoring uses a network reduction. Independent verification forms exact node
equations from typed edges, without importing the reduction or its formula.
Only the bounded, authored recipe below is executable, never an uploaded script
or arbitrary symbolic expression. The production D profile still decides demand.
"""
from __future__ import annotations
from fractions import Fraction as Q
import hashlib
import itertools as it
import json

import sympy as s
from pint import UnitRegistry

from .circuits import SVG, validate_markup
from .power import target
from .subject_candidates import NumericFamily, generate, verify_candidate
from .theory.figures import Branch, Canvas, network

U = UnitRegistry()
KINDS = ("open", "finite", "bonded")
FAMILIES = {
    "open": "hybrid-dc-open-bridge-left",
    "finite": "hybrid-dc-loaded-bridge-left",
    "bonded": "hybrid-dc-bonded-bridge-left",
}

def _parallel(a,b):
    return Q(a*b,a+b)

def _validate(kind, u, a,b,c,d,r):
    if kind not in KINDS:
        raise ValueError("unsupported topology")
    if any(type(v) is not int or not 0 < v <= 1000 for v in (u,a,b,c,d,r)):
        raise ValueError("only positive bounded integers from local typed parameters")

def reduce(kind,u,a,b,c,d,r):
    """Primary answer by Thévenin network reduction, referred to return."""
    _validate(kind,u,a,b,c,d,r)
    u0,u1=Q(u*b,a+b),Q(u*d,c+d)
    rl,rr=_parallel(a,b),_parallel(c,d)
    if kind=="open":
        return u0
    if kind=="bonded":
        return u0 - rl*(u0-u1)/(rl+rr)
    return u0 - rl*(u0-u1)/(rl+r+rr)

def edges(kind,a,b,c,d,r):
    left=(("source","left",a),("left","return",b))
    j="left" if kind=="bonded" else "right"
    right=(("source",j,c),(j,"return",d))
    link=(("left","right",r),) if kind=="finite" else ()
    return (*left,*right,*link)

def _certify_dimensions():
    conductance = 1/U.ohm
    if ((U.volt*conductance).to("ampere").magnitude != 1
        or ((U.volt**2)*conductance).to("watt").magnitude != 1):
        raise ValueError("dimension contract changed")

def nodal(kind,u,a,b,c,d,r):
    """Independent KCL integer/ rational solver with power balance."""
    _validate(kind,u,a,b,c,d,r)
    return solve_edges(u,edges(kind,a,b,c,d,r))["left"]

def solve_edges(u,net):
    """Closed typed resistive network: arbitrary positive rational resistors."""
    _certify_dimensions()
    if type(u) is not int or not 0<u<=1000 or not 1<=len(net)<=12:
        raise ValueError("out of scope")
    for x,y,r in net:
        if (not all(isinstance(n,str) and n.isidentifier() and len(n)<=10 for n in (x,y))
            or x==y or type(r) not in (int,Q) or not 0<r<=10000):
            raise ValueError("invalid edge")
    net=tuple((x,y,s.Rational(r)) for x,y,r in net)
    if not {"source","return"}<={n for x,y,_ in net for n in (x,y)}:
        raise ValueError("source terminals absent")
    known={"source":s.Rational(u),"return":s.Integer(0)}
    nodes=sorted({i for a,b,_ in net for i in (a,b)} - known.keys())
    syms=s.symbols(" ".join(nodes),seq=True)
    volt={**known,**dict(zip(nodes,syms,strict=True))}
    equations={n:s.Integer(0) for n in nodes}
    for x,y,res in net:
        current=(volt[x]-volt[y])/res
        if x in equations:equations[x]+=current
        if y in equations:equations[y]-=current
    solutions=list(s.linsolve(list(equations.values()),syms))
    if len(solutions)!=1 or any(not z.is_Rational for z in solutions[0]):
        raise ValueError("network is not uniquely solved")
    result={**known,**dict(zip(nodes,solutions[0],strict=True))}
    if not all(0<result[i]<u for i in nodes):
        raise ValueError("invalid interior potential")
    inp=u*sum((result[x]-result[y])/res if x=="source" else
              (result[y]-result[x])/res if y=="source" else 0 for x,y,res in net)
    used=sum((result[x]-result[y])**2/res for x,y,res in net)
    if s.cancel(inp-used)!=0:
        raise ValueError("power balance failed")
    return {n:Q(int(v.p),int(v.q)) for n,v in result.items()}

def topology(kind):
    """Value-free structural key for this small, fixed graph vocabulary.

    Keep the measured/pinned nodes marked and minimize over internal labels.
    Different numerical seeds in one graph do not count as extra families.
    A wider cross-database similarity/human audit remains necessary.
    """
    graph=edges(kind,1,1,1,1,1)
    marked={"source":0,"return":1,"left":2}
    internals=sorted({q for a,b,_ in graph for q in (a,b)}-marked.keys())
    codes=[]
    for order in it.permutations(internals):
        dictionary=marked | {k:i+3 for i,k in enumerate(order)}
        codes.append(sorted(sorted((dictionary[a],dictionary[b])) for a,b,_ in graph))
    return hashlib.sha256(json.dumps(min(codes),separators=(",",":")).encode()).hexdigest()

def figure(kind,p):
    p={k:int(v) for k,v in p.items()}
    canvas=Canvas(height=185)
    nodes={"source":(178,28),"lt":(79,28),"rt":(276,28),"left":(79,94),"right":(276,94),
       "lb":(79,160),"rb":(276,160),"return":(178,160),"sl":(178,94)}
    branches=[
       Branch("source","lt"),Branch("source","rt"),Branch("return","lb"),Branch("return","rb"),
       Branch("lt","left","resistor",f"{p['a']} Ω",label_at=(97,58)),
       Branch("left","lb","resistor",f"{p['b']} Ω",label_at=(97,128)),
       Branch("rt","right","resistor",f"{p['c']} Ω",label_at=(291,58)),
       Branch("right","rb","resistor",f"{p['d']} Ω",label_at=(291,128))
    ]
    if kind=="finite":branches.append(Branch("left","right","resistor",f"{p['r']} Ω",label_at=(167,79)))
    if kind=="bonded":branches.append(Branch("left","right"))
    network(canvas,nodes,branches,terminals=("source","return","left","right"))
    for x,y,label in ((153,17,"＋"+str(p["u"])+" V"),(202,171,"0 V"),(49,97,"L"),(295,98,"R")):
        canvas.text(x,y,label)
    svg=canvas.svg()
    validate_markup(svg,SVG,"svg")
    return svg

def make_family(kind):
    relation={
      "open":"LとRの間が開いているので右枝からLへの電流はなく、左枝だけで分圧を計算する。",
      "finite":"中央抵抗には両中点の電位差で電流が流れ、Lの電圧が無負荷の分圧から変わる。"
        "電源を短絡して見た抵抗を各側で求めると、中央枝の電流＝無負荷の電位差÷（左の並列抵抗＋中央抵抗＋右の並列抵抗）。"
        "左の分圧からその電流による左側の電圧変化を引く。電位差の符号は電流の向きを示す。",
      "bonded":"LとRが導線で直結されて同じ電位になる。上の二抵抗どうし、下の二抵抗どうしを並列にまとめ、"
        "得られた上下の等価抵抗で電源電圧を分圧する。"
    }[kind]
    condition={
      "open":"中点LとRの間は開放。",
      "finite":"中点LとRの間は {r} Ω の抵抗で接続。",
      "bonded":"中点LとRの間は抵抗がゼロの導線で接続。"
    }[kind]
    return NumericFamily("dc","接続状態に応じた電位の求め方",
      "図の上下端を、電位差 {u} V の理想直流電源に接続した。下端を 0 V とする。"
      "左枝の上下の抵抗は {a} Ω、{b} Ω、右枝は {c} Ω、{d} Ω。"+condition+"図示していない漏れは無視する。",
      {"u":(48,60),"a":(15,18),"b":(24,30),"c":(33,36),"d":(10,12),"r":(14,22)},
      (target("left","V","Lの電位に最も近いものはどれか。",relation,(
        ("電源側を基準として測った電圧。",lambda p,x:p["u"]-x),
        ("測定値に電源電圧を重ねた値。",lambda p,x:p["u"]+x),
        ("二枝は同じ電位差に並列接続されるのに、電源電圧を二分した値。",lambda p,x:x/2),
        ("下端基準と極性を逆向きに取った値。",lambda p,x:-x),
      )),),
      lambda **p:(reduce(kind,**p),),lambda **p:(nodal(kind,**p),),figure=lambda p:figure(kind,p))

def build(kind, seed, rules):
    """Generate a review-only candidate; a change to a graph is not automatic N."""
    family=make_family(kind)
    item=generate("theory",FAMILIES[kind],family,seed,(5,))
    checked=verify_candidate(item,family,(5,),rules)
    return checked,topology(kind)
