"""Two seeded, original transistor equation-model candidates, offline HOLD only."""
from __future__ import annotations

from fractions import Fraction as F
from random import Random
from itertools import product
import argparse

from ..choices import numeric_issue, shown_number
from ..circuits import SVG, validate_markup
from ..models import digest, canonical
from ..power import target
from ..subject_candidates import NumericFamily, _numeric
from .figures import Branch, Canvas, network

REVISION = "transistor-probes-1"
BJT, FET = "bjt-current-limit", "mosfet-bias-and-region"


def _bjt(vb, rb, beta, vc, rc):
    ib=(F(vb)-F("0.7"))/rb
    return (min(beta*ib,(vc-F("0.2"))/rc),)


def _bjt_check(vb, rb, beta, vc, rc):
    # Reconstruct the collector terminal voltage for the active hypothesis,
    # then solve the clamp state if the hypothesis crosses the model threshold.
    vab=F("0.7")
    node=vc-rc*beta*(vb-vab)/rb
    vc_actual=max(node,F("0.2"))
    result=(vc-vc_actual)/rc
    if node>F("0.2") and node<=vab:
        raise ValueError("active hypothesis near region transition")
    return (result,)


def _fet(vd, vg, rt, rg, rd, vt, k):
    over=F(vg*rg,rt+rg)-vt
    current=F(k)*over*over
    if over<=0 or vd-rd*current<over:
        raise ValueError("outside declared square-law region")
    return (current,)


def _fet_check(vd, vg, rt, rg, rd, vt, k):
    # Independent KCL in the gate node and drain voltage drop cross-check.
    gate=F(vg)/(1+F(rt,rg))
    drop=(gate*gate-2*gate*vt+vt*vt)*rd*k
    drain=vd-drop
    if not (gate>vt and drain >= gate-vt):
        raise ValueError("model invalid at solved node")
    return ((vd-drain)/rd,)


FAMILIES = {
    BJT: NumericFamily("semiconductor","ベース電流とコレクタ側の上限を比較し動作領域を判断",
        "エミッタ接地の NPN トランジスタで、ベースを {rb} kΩ を介して {vb} V に、"
        "コレクタを {rc} kΩ を介して {vc} V に接続する。各電源の負端子は接地する。"
        "電流が流れるときベース・エミッタ間電圧を 0.7 V とする。簡易モデルとして、能動領域では"
        "電流増幅率 β＝{beta}、その仮定で求めたコレクタ電圧が 0.2 V を下回る場合は飽和し"
        "コレクタ・エミッタ間電圧が 0.2 V に固定されるとする。", {},
        (target("collector-current","mA","コレクタ電流［mA］の値",
            "β を掛けた値は能動領域の仮定。コレクタ抵抗と電源で供給できる電流の上限を先に確認する。",(
            ("0.7 V はベース側の降下。飽和時のコレクタ側は 0.2 V。",lambda d,_: (d["vc"]-F("0.7"))/d["rc"]),
            ("飽和してもトランジスタ両端を 0 V としてはならない。",lambda d,_:F(d["vc"],d["rc"])),
            ("能動領域を仮定した電流。これを流すと指定の飽和電圧を割る。",lambda d,_:d["beta"]*(d["vb"]-F("0.7"))/d["rb"]),
            ("ベース側の抵抗の電流であり、コレクタには別の経路がある。",lambda d,_:(d["vb"]-F("0.7"))/d["rb"])
            )),),_bjt,_bjt_check),
    FET: NumericFamily("semiconductor","絶縁ゲートの分圧、オーバードライブ、領域の確認",
        "エンハンスメント形 n チャネル MOSFET のソースを接地する。ゲートは {vg} V と接地の間の"
        "直列分圧器の中点に接続し、上側の抵抗を {rt} kΩ、下側を {rg} kΩ とする。"
        "ドレインは {rd} kΩ を介して {vd} V に接続する。ゲート電流は 0、しきい値電圧 Vth＝{vt} V。"
        "VGS＞Vth、VDS≧VGS−Vth の範囲で、I_D [mA]＝{k}(VGS−Vth)² とする"
        "（電圧の数値単位は V、チャネル長変調は無視）。この範囲で動作する。",{},
        (target("drain-current","mA","ドレイン電流［mA］の値",
            "絶縁ゲートに定常電流は流れないので分圧器は無負荷。ゲート電圧全体でなくしきい値を引いた値を使う。",(
            ("しきい値より上の電圧でなく、ゲート電圧そのものを二乗した。",lambda d,_:d["k"]*F(d["vg"]*d["rg"],d["rt"]+d["rg"])**2),
            ("電圧を二乗せず、指定と異なる線形式を使った。",lambda d,_:d["k"]*(F(d["vg"]*d["rg"],d["rt"]+d["rg"])-d["vt"])),
            ("分圧比の分子は接地側抵抗。上側の抵抗値を使うと別の電圧を得る。",lambda d,_:d["k"]*(F(d["vg"]*d["rt"],d["rt"]+d["rg"])-d["vt"])**2),
            ("ゲート回路と別のドレイン回路を短絡とみなした。指定のモデルではドレイン電圧が残る。",lambda d,_: F(d["vd"],d["rd"]))
            )),),_fet,_fet_check),
}

DOMAINS={
    BJT:[dict(vb=vb,rb=rb,beta=beta,vc=vc,rc=rc) for vb,rb,beta,vc,rc in
         product((3,5),(22,27),(90,120),(8,10),(2,3))],
    FET:[dict(vd=vd,vg=vg,rt=rt,rg=rg,rd=rd,vt=2,k=1) for vd,vg,rt,rg,rd in
         product((18,20,22),(10,12),(30,34),(15,18),(2,3))],
}


def _diagram(name,p):
    c=Canvas(300,170)
    n=name==BJT
    nodes={"bias":(30,54),"mid":(122,54),"input":(145,90),"mido":(122,90),
           "supply":(270,54),"top":(172,54),"out":(172,76),"base":(172,108),"gnd":(172,145)}
    branches=[Branch("bias","mid","resistor",f'{p["rb" if n else "rt"]} kΩ',label_at=(61,43)),
              Branch("mid","mido"),Branch("mido","input"),
              Branch("supply","top","resistor",f'{p["rc" if n else "rd"]} kΩ',label_at=(202,43)),
              Branch("top","out"),Branch("base","gnd")]
    grounds=["gnd"]
    if not n:
        nodes["gdiv"]=(122,145)
        branches.append(Branch("mido","gdiv","resistor",f'{p["rg"]} kΩ',label_at=(64,125)))
        grounds.append("gdiv")
    network(c,nodes,branches,terminals=("bias","supply"),ground=grounds)
    c.path((145,76),(199,76),(199,108),(145,108),(145,76))
    c.text(16,30,f'{p["vb" if n else "vg"]} V')
    c.text(235,30,f'{p["vc" if n else "vd"]} V')
    if not n:
        c.dot((122,90))
    c.text(72,85,"ベース" if n else "ゲート")
    c.path((172,66),(182,66),(197,72))
    c.text(201,76,"コレクタ" if n else "ドレイン")
    c.text(153,96,"NPN" if n else "MOS")
    c.text(180,128,"エミッタ" if n else "ソース")
    c.text(195,159,"接続模式図")
    return c.svg()


def generate_probe(name, seed):
    if name not in FAMILIES or type(seed) is not int or not 0<=seed<2**31:
        raise ValueError("invalid recipe or seed")
    family=FAMILIES[name]
    domain=DOMAINS[name][:]
    Random(f"{REVISION}:{name}:{seed}").shuffle(domain)
    rejected={}
    attempts=0
    for params in domain:
        attempts+=1
        try:
            if name==BJT and (
               F(params["vc"])-params["rc"]*params["beta"]*(params["vb"]-F("0.7"))/params["rb"]>=F("0.2")):
                raise ValueError("not_in_saturation_training_case")
            item=_numeric("theory",name,family,seed,[5],params)
        except ValueError as e:
            reason=str(e)
            if not reason.startswith("E_DIST_") and reason not in (
                "not_in_saturation_training_case","active hypothesis near region transition","outside declared square-law region","model invalid at solved node"):
                raise
            rejected[reason]=rejected.get(reason,0)+1
            continue
        item.recipe_version=REVISION
        part=item.parts[0]
        part.choices.sort(key=lambda choice:F(shown_number(choice,part.places,part.significant)))
        if numeric_issue(part):
            raise ValueError("invalid displayed answer")
        svg=_diagram(name,params)
        validate_markup(svg, SVG,"svg")
        exact=family.forward(**params)[0]
        if name==BJT:
            ib=(params["vb"]-F("0.7"))/params["rb"]
            part.explanation.extend([
                f"入力側：({params['vb']}−0.7) ÷ {params['rb']} ≒ {float(ib):.4g} mA。全ての電圧を V、抵抗を kΩ にそろえたので電流は mA。",
                f"β＝{params['beta']} を掛けると約 {float(ib*params['beta']):.4g} mA。しかしこれを流すとコレクタ電圧は 0.2 V 未満になり、能動領域の仮定と矛盾。",
                f"飽和電圧を残して抵抗にかかる電圧を求め、({params['vc']}−0.2) ÷ {params['rc']} ≒ {float(exact):.4g} mA。"])
        else:
            gate=F(params["vg"]*params["rg"],params["rt"]+params["rg"])
            drain=params["vd"]-params["rd"]*exact
            part.explanation.extend([
                f"接地側の抵抗を分子にして、ゲートは {params['vg']}×{params['rg']}÷({params['rt']}＋{params['rg']}) ≒ {float(gate):.4g} V。",
                f"しきい値 {params['vt']} V を引いて二乗し、電流は約 {float(exact):.4g} mA。",
                f"ドレイン電圧は電源から抵抗の降下を引いて約 {float(drain):.4g} V。VGS−Vth より低くないので、指定した二乗式を使える。"])
        # Blind options contain text only. No internal option ID or evidence.
        blind={"stem":item.stem,"figure":svg,"prompt":part.prompt,
               "options":[shown_number(c,part.places,part.significant) for c in part.choices]}
        opened={"input":digest(blind),"seed":seed,"recipe":name,"revision":REVISION,
                "choice":next(i for i,c in enumerate(part.choices,1) if c.id==part.answer),
                "steps":part.explanation,"rationales":[c.rationale for c in part.choices],
                "exact":str(exact),"attempts":attempts,"rejected":rejected,
                "itemSHA256":digest(item.model_dump(mode="json")),
                "release":"HOLD","method":"deterministic recipe; not new AI authorship"}
        return blind,opened
    raise ValueError("finite domain exhausted")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("recipe",choices=FAMILIES)
    cli.add_argument("seed",type=int)
    cli.add_argument("--opened",action="store_true")
    args=cli.parse_args()
    print(canonical(generate_probe(args.recipe,args.seed)[int(args.opened)]).decode())
