"""Synthetic DC electronics (linear op-amps, active NPNs, ideal Zeners).

Authoring uses dimensioned exact closed forms. Verification constructs actual
Lcapy MNA netlists and reads DC node voltages/branch currents. These paths
share the SI input contract, NOT answers, equations or solver functions.
This verifies declared ideal operating models, not a real device's data sheet.
"""
from __future__ import annotations

import re
from functools import lru_cache

import sympy as sp

from .theory_electronics import _quantity, _si

UNITS = {
    "vin": "V", "rail": "V", "vcc": "V", "vbe": "V", "vs": "V", "vz": "V",
    **dict.fromkeys(("rin", "rf", "rb", "rc", "re", "r1", "r2", "rs", "rl"), "ohm"),
    "beta": "", "pmax": "W",
}
SCHEMA = {
    "opamp_inv": ("vin rin rf rail", "gain vout iin"),
    "opamp_noninv": ("vin rin rf rail", "gain vout iin"),
    "npn_fixed": ("vcc vbe rb rc beta", "ib ic vce"),
    "npn_divider": ("vcc vbe r1 r2 rc re beta", "ib ic vce"),
    "zener": ("vs vz rs rl pmax", "iz il is pz"),
}
TARGET_UNITS = dict(gain="", vout="V", vce="V", **dict.fromkeys(
    ("iin", "ib", "ic", "iz", "il", "is"), "A"), pz="W")
_NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,12})(?:/[1-9][0-9]{0,12})?\Z")


def _read(case):
    k, t, p = case["kind"], case["target"], case["params"]
    contract = SCHEMA.get(k)
    if not contract or set(p) != set(contract[0].split()) or t not in contract[1].split():
        raise ValueError("unsupported or ambiguous electronics contract")
    q = {}
    for name, val in p.items():
        if type(val) not in (str, int) or not _NUMBER.fullmatch(str(val)):
            raise ValueError("exact SI integer/fraction required")
        a = sp.Rational(val)
        if name != "vin" and a <= 0:
            raise ValueError("positive component/supply magnitude required")
        q[name] = a
    return k, t, q


def make_case(kind, rng, index):
    """One seeded bank item; index chooses the requested quantity, not an answer."""
    pick = rng.choice
    if kind in ("opamp_inv", "opamp_noninv"):
        p = dict(vin=pick(["1/5", "1/4", "-1/4", "2/5", "-3/10", "1/2"]),
                 rin=pick([2000, 3000, 4000, 5000]), rf=pick([8200, 12000, 15000, 18000]),
                 rail=pick([9, 12, 15]))
    elif kind == "npn_fixed":
        p = dict(vcc=pick([9, 12, 15]), vbe=pick(["7/10", "13/20"]),
                 rb=pick([330000, 390000, 470000]), rc=pick([1000, 1200, 1500]),
                 beta=pick([75, 90, 100, 120]))
    elif kind == "npn_divider":
        p = dict(vcc=pick([12, 15, 18]), vbe=pick(["13/20", "7/10"]),
                 r1=pick([33000, 39000, 47000]), r2=pick([8200, 10000, 12000]),
                 rc=pick([1200, 1500, 1800]), re=pick([820, 1000, 1200]),
                 beta=pick([80, 100, 120]))
    elif kind == "zener":
        p = dict(vs=pick([9, 12, 15]), vz=pick(["47/10", "51/10", "31/5"]),
                 rs=pick([220, 270, 330]), rl=pick([1500, 2200, 2700]),
                 pmax=pick(["1/2", 1]))
    else:
        raise ValueError("unknown topology")
    targets = SCHEMA[kind][1].split()
    return {"kind": kind, "target": targets[index % len(targets)],
            "params": {k: str(v) for k, v in p.items()}}


def _display(q, unit):
    """Intermediate working values in engineering units (not used for marking)."""
    from .bank_engineering import format_choice
    kind = {"mA":("A","iin"),"uA":("A","iin"),"mW":("W","p_w"),
            "kohm":("ohm","z_ohm"),"V":("V","vout"),"":("","gain")}[unit]
    exact = sp.Rational(q.to(kind[0]).magnitude)
    rendered = format_choice(exact,kind[1])
    from .bank_engineering import parse_choice
    approx = "" if parse_choice(rendered,kind[1]) == exact else "約 "
    return approx+rendered


def _opamp(k, t, p):
    vi, ri, rf, rail = (p[x] for x in ("vin", "rin", "rf", "rail"))
    ratio = rf/ri
    inv = k == "opamp_inv"
    gain = -ratio if inv else 1+ratio
    vo = gain*vi
    if abs(vo) >= rail:
        raise ValueError("op-amp not strictly inside supply rails")
    iin = vi/ri if inv else 0*(vi/ri)
    modes = [
        ("反転・非反転の式の取り違え", 1+ratio if inv else -ratio),
        ("利得の抵抗比を逆にする", -1/ratio if inv else 1+1/ratio),
        ("帰還電圧を逆符号で加算", 1-ratio),
        ("入力と帰還を受動分圧回路とみなす", ri/(ri+rf)),
        ("帰還側の分圧率を利得とみなす", rf/(ri+rf)),
        ("符号または非反転の1を落とす", ratio),
        ("回路を電圧フォロワと取り違える", ratio/ratio),
    ]
    if t == "iin":
        modes = [
            ("入力端子電流と信号源の電流を混同", 0*vi/ri if inv else vi/ri),
            ("入力電圧を帰還抵抗に直接加える", vi/rf),
            ("出力電圧を入力抵抗に加える", vo/ri),
            ("出力電圧を帰還抵抗に直接加える", vo/rf),
            ("二抵抗を受動的な直列負荷とみなす", vi/(ri+rf)),
            ("出力負荷に流れる向きと混同", -vo/(ri+rf)),
            ("帰還電流の向きを逆にして入力とみなす", -vi/ri),
        ]
    elif t == "vout":
        modes = [(reason, g*vi) for reason, g in modes]
    if inv:
        step = ["負帰還が働き、反転入力は仮想接地となる。入力端子には電流が入らない。",
                f"入力抵抗の電流 Vin/Rin は {_display(iin,'mA')}。同じ電流が帰還抵抗を流れる。",
                f"Vout = −(Rf/Rin)Vin = {_display(vo,'V')}。電源範囲内なので線形仮定と整合する。"]
    else:
        step = ["入力端子に流れ込む電流はゼロ。負帰還により二つの入力端子は同電位になる。",
                "反転入力の抵抗分圧から Vin = Vout × Rin/(Rin+Rf)。電流ゼロなのは入力端子であり、分圧抵抗ではない。",
                f"Vout = (1+Rf/Rin)Vin = {_display(vo,'V')}。電源範囲内なので線形仮定と整合する。"]
    if t == "gain":
        step.append(f"求める符号付き利得 Vout/Vin は {_display(gain,'')}。")
    elif t == "iin":
        step.append(f"指定された向きの入力電流は {_display(iin,'mA')}。")
    return {"gain":gain,"vout":vo,"iin":iin}[t], modes, step


def _npn(k,t,p):
    vcc, vbe, rc, beta = (p[x] for x in ("vcc","vbe","rc","beta"))
    fixed = k == "npn_fixed"
    if fixed:
        vt, rt, re = vcc, p["rb"], 0*rc
        step = ["ベース抵抗の両端電圧は VCC−VBE。エミッタを接地しているため VE=0。"]
    else:
        r1, r2, re = p["r1"], p["r2"], p["re"]
        vt, rt = vcc*r2/(r1+r2), r1*r2/(r1+r2)
        step = [f"ベース分圧回路を等価電源に置き換える。開放電圧は {_display(vt,'V')}、等価抵抗は {_display(rt,'kohm')}。",
                "負荷電流を無視しない。IE=(β+1)IB を使うと IB=(Vth−VBE)/[Rth+(β+1)RE]。"]
    denom = rt+(beta+1)*re
    ib = (vt-vbe)/denom
    ic, ie = beta*ib, (beta+1)*ib
    ve, vc = ie*re, vcc-ic*rc
    vb, vce = ve+vbe, vc-ve
    if ib<=0 or vc<=vb:
        raise ValueError("cutoff or not strictly forward-active")
    if t in ("ib","ic"):
        target_factor = 1 if t=="ib" else beta
        bad_base = [
            ("ベース・エミッタ間の電圧を無視", vt/denom),
            ("ベース・エミッタ間の電圧を加算", (vt+vbe)/denom),
            ("電源電圧でなく接合電圧だけを使用", vbe/denom),
            ("コレクタ抵抗もベース電流に直列とする", (vt-vbe)/(denom+rc)),
        ]
        if not fixed:
            bad_base += [("エミッタ抵抗への電流帰還を無視", (vt-vbe)/rt),
                         ("分圧器の内部抵抗を省略", (vt-vbe)/((beta+1)*re))]
        modes = [(tag,b*target_factor) for tag,b in bad_base] + [
            ("コレクタ電流とベース電流を混同", ic if t=="ib" else ib),
            ("エミッタ電流を選ぶ", ie),
        ]
    else:
        modes = [("RC電圧降下を端子電圧とみなす", ic*rc),
                 ("RCの電流にベース電流を代入", vcc-ib*rc-ve),
                 ("RCの電流にエミッタ電流を代入", vcc-ie*rc-ve),
                 ("コレクタ・ベース間電圧を選ぶ", vc-vb),
                 ("接合降下を無視してベース電流を計算", vcc-(vt/denom)*(beta*rc+(beta+1)*re)),
                 ("ベース・エミッタ間電圧を選ぶ", vbe)]
        if not fixed:
            modes.append(("エミッタ電位を引かない", vc))
    step += [f"IB={_display(ib,'uA')}。IC=βIB={_display(ic,'mA')}、IE=IB+IC={_display(ie,'mA')}。",
             f"VC=VCC−IC RC={_display(vc,'V')}、VE={_display(ve,'V')}。よって VCE={_display(vce,'V')}。",
             f"VC は VB={_display(vb,'V')} より高く、能動領域にある。"]
    return {"ib":ib,"ic":ic,"vce":vce}[t], modes, step


def _zener(t,p):
    vs, vz, rs, rl, pm = (p[x] for x in ("vs","vz","rs","rl","pmax"))
    current = (vs-vz)/rs
    load = vz/rl
    iz = current-load
    power = vz*iz
    if iz<=0 or power>=pm:
        raise ValueError("Zener not strictly regulating below rated power")
    if t=="pz":
        modes = [("負荷の消費電力を選ぶ", vz*load),("直列抵抗の消費電力を選ぶ",(vs-vz)*current),
                 ("負荷分の電流を引かない",vz*current),("ツェナー電圧でなく電源電圧を使用",vs*iz),
                 ("電源の供給電力を選ぶ",vs*current),("電圧降下をツェナー電圧と混同",(vs-vz)*iz)]
    else:
        a={"is":current,"il":load,"iz":iz}
        modes = [(label, a[other]) for other,label in [
            ("is","直列抵抗の電流を選ぶ"),("il","負荷枝の電流を選ぶ"),("iz","ツェナー枝の電流を選ぶ")
        ] if other!=t] + [
            ("抵抗に電源電圧のすべてがかかると仮定",vs/rs),
            ("負荷を直接電源につなぐ",vs/rl),
            ("節点で差ではなく和を取る",current+load),
            ("二つの抵抗を単純な直列回路とみなす",vs/(rs+rl)),
            ("ツェナー電圧を直列抵抗で割る",vz/rs),
        ]
    step = [f"ツェナー導通の仮定で出力を {_display(vz,'V')} に固定する。RSには残りの電圧がかかる。",
            f"IS=(VS−VZ)/RS={_display(current,'mA')}、IL=VZ/RL={_display(load,'mA')}。",
            f"節点の電流則で IZ=IS−IL={_display(iz,'mA')} > 0。ツェナーの吸収電力は VZ IZ={_display(power,'mW')} で定格未満。"]
    return {"is":current,"il":load,"iz":iz,"pz":power}[t], modes, step


def author(case):
    k,t,vals = _read(case)
    p = {key:_quantity(v,UNITS[key]) for key,v in vals.items()}
    if k.startswith("opamp"):
        answer, modes, steps = _opamp(k,t,p)
    elif k.startswith("npn"):
        answer, modes, steps = _npn(k,t,p)
    else:
        answer, modes, steps = _zener(t,p)
    unit = TARGET_UNITS[t]
    return _si(answer,unit), [(tag,_si(v,unit)) for tag,v in modes], steps


@lru_cache(maxsize=5)
def _network(k):
    """Symbolic DC measurements from topological stamps; cache graph, not results.

    The ideal op amp is the Aol→+∞ limit of a four-terminal VCVS. A zero-volt
    ammeter samples the positive-pin current even when that pin draws no
    current. BJT gain is a CCCS driven by a separate base-current ammeter.
    """
    from lcapy import Circuit
    if k.startswith("opamp"):
        inv = k == "opamp_inv"
        lines = ["Vsrc 1 0 dc {kvin}", "RF 3 2 {krf}",
                 "RI 1 2 {krin}" if inv else "RI 2 0 {krin}",
                 "Eop 3 0 0 2 kloop" if inv else "Eop 3 0 4 2 kloop"]
        if not inv:
            lines.append("Vamm 1 4 0")
        c=Circuit("\n".join(lines))
        raw = {"vout":c["3"].V.dc.sympy, "iin":c["RI" if inv else "Vamm"].I.dc.sympy}
        loop, = [s for s in raw["vout"].free_symbols if s.name=="kloop"]
        result = {key:sp.limit(x,loop,sp.oo) for key,x in raw.items()}
        # Find the source symbol from the computed output, not from assumptions.
        vin, = [s for s in result["vout"].free_symbols if s.name=="kvin"]
        result["gain"]=sp.diff(result["vout"],vin)
    elif k.startswith("npn"):
        fixed = k=="npn_fixed"
        en = "0" if fixed else "5"
        lines = ["Vs 1 0 dc {kvcc}", "RC 1 4 {krc}", "Vamm 2 3 0",
                 f"VBE 3 {en} dc {{kvbe}}", f"Fcc 4 {en} Vamm kbeta"]
        lines += (["RB 1 2 {krb}"] if fixed else
                  ["RA 1 2 {kr1}", "RB 2 0 {kr2}", "RE 5 0 {kre}"])
        c = Circuit("\n".join(lines))
        vc,vb,ve=(c[n].V.dc.sympy for n in ("4","2",en))
        result={"ic":c["RC"].I.dc.sympy, "ib":c["Vamm"].I.dc.sympy,
                "vce":vc-ve,"vcb":vc-vb}
    else:
        c=Circuit("Vs 1 0 dc {kvs}\nRS 1 2 {krs}\nRL 2 0 {krl}\nVclamp 2 0 dc {kvz}")
        iz = c["Vclamp"].I.dc.sympy
        result = {"iz":iz, "il":c["RL"].I.dc.sympy, "is":c["RS"].I.dc.sympy,
                  "pz":c["2"].V.dc.sympy*iz}
    return {name:sp.factor(expr) for name,expr in result.items()}


def verify(case):
    """Independent netlist oracle for every target; invalid models fail closed."""
    k,t,p = _read(case)
    model = _network(k)
    resolved = {name:expr.xreplace({s:p[s.name[1:]] for s in expr.free_symbols})
                for name,expr in model.items()}
    if k.startswith("opamp") and abs(resolved["vout"])>=p["rail"]:
        raise ValueError("netlist: rail reached")
    if k.startswith("npn") and (resolved["ib"]<=0 or resolved["vcb"]<=0):
        raise ValueError("netlist: transistor not forward-active")
    if k=="zener" and (resolved["iz"]<=0 or resolved["pz"]>=p["pmax"]):
        raise ValueError("netlist: Zener outside working range")
    return resolved[t]
