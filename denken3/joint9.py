"""Limited joint-authoring families. Historical campaigns use their original verifier."""

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import isclose, pi, sqrt
from random import Random
from typing import Callable

import sympy as s

from .choices import displayed
from .exam import ENV
from .models import digest
from .theory.figures import Branch, Canvas, network

DATE = "2026-04-01"


@dataclass(frozen=True)
class Skill:
    domain: str
    mechanism: str
    dedup_group: str
    max_per_paper: int = 1

    @classmethod
    def parse(cls, signature):
        if not isinstance(signature,str):
            raise ValueError("expected a textual skill signature")
        fields = signature.split("::")
        if len(fields)!=3 or any(not field.isascii() or not field.replace("_","").isalnum() for field in fields):
            raise ValueError("invalid skill signature")
        return cls(*fields)


def settle_law(reference_date, *, citation, evidence_verified=False):
    if not citation or citation.startswith(("この条","同条","当該条")):
        return "REJECT_DANGLING_CITATION"
    if reference_date is None:
        return "HOLD_PENDING_REFERENCE_DATE"
    if reference_date != DATE or not evidence_verified:
        return "HOLD_UNCONFIRMED_PROVISION"
    return "AUDIT_ONLY"


def validate_scope(phase, resistance):
    if (phase,resistance)!=("three_phase_3wire","per_conductor_per_km"):
        raise ValueError("line values must be three-phase and per conductor")


def mag(N,l_Fe,l_g_mm,S_cm2,mu_r,B):
    area=S_cm2/10000
    rel=(l_Fe/mu_r+l_g_mm/1000)/(4*s.pi/10**7*area)
    return B*area*rel/N,1000*N*N/rel


def mag_alt(N,l_Fe,l_g_mm,S_cm2,mu_r,B):
    k=4*pi*1e-7
    mmf=(B/(k*mu_r))*l_Fe+(B/k)*(l_g_mm/1000)
    i=mmf/N
    return i,1e3*N*B*(S_cm2*1e-4)/i


def rlc(V,f,R,XL):
    return 10**6*XL/((R*R+XL*XL)*2*s.pi*f),V*R/(R*R+XL*XL)


def rlc_alt(V,f,R,XL):
    current=V/complex(R,XL)
    return -current.imag/V/(2*pi*f)*1e6,current.real


def bjt(Vcc,R1_k,R2_k,Rc_k,Re_k,RL_k,hfe,k_hie,Vbe):
    ic=(Vcc*R2_k/(R1_k+R2_k)-Vbe)/Re_k
    ce=Vcc-ic*(Rc_k+Re_k)
    if ic<=0 or ce<=s.Rational(1,2) or Vcc-ic*Rc_k<=Vcc*R2_k/(R1_k+R2_k):
        raise ValueError("active-region approximation does not hold")
    return ce,hfe*ic*Rc_k*RL_k/((Rc_k+RL_k)*k_hie)


def bjt_alt(Vcc,R1_k,R2_k,Rc_k,Re_k,RL_k,hfe,k_hie,Vbe):
    emitter=(Vcc/R1_k)/(1/R1_k+1/R2_k)-Vbe
    collector=Vcc-emitter*Rc_k/Re_k
    return collector-emitter,hfe/(1/Rc_k+1/RL_k)/(k_hie*Re_k/emitter)


def drop(Vr_kV,P_kW,pf1,pf2,r,x,L):
    if not 0<pf1<pf2<=1:
        raise ValueError("power factor must improve")
    reactive=lambda c:P_kW*s.sqrt(1-c*c)/c
    return (P_kW*r+reactive(pf1)*x)*L/Vr_kV,reactive(pf1)-reactive(pf2)


def drop_alt(Vr_kV,P_kW,pf1,pf2,r,x,L):
    current=P_kW/(sqrt(3)*Vr_kV*pf1)
    reactive=lambda c:sqrt((P_kW/c)**2-P_kW**2)
    return sqrt(3)*current*(r*pf1+x*sqrt(1-pf1**2))*L,reactive(pf1)-reactive(pf2)


def sharing(Sa,pZa,Sb,pZb,pf):
    z=min(pZa,pZb)
    total=Sa*z/pZa+Sb*z/pZb
    return total,total*pf


def sharing_alt(Sa,pZa,Sb,pZb,pf):
    a,b=Sa/pZa,Sb/pZb
    capacity=min(Sa/(a/(a+b)),Sb/(b/(a+b)))
    return capacity,pf*capacity


def fuel(Pg_MW,aux_pct,eta_B,eta_T,eta_G,H,h):
    return (Pg_MW*3600*h/(eta_B*eta_T*eta_G*H*1000),)


def fuel_alt(Pg_MW,aux_pct,eta_B,eta_T,eta_G,H,h):
    thermal=(Pg_MW/eta_G/eta_T)/eta_B
    return (thermal/H*(h*3.6),)


def ground(Vn_kV,f,C_uF,trip_s):
    ig=s.sqrt(3)*2*s.pi*f*C_uF*Vn_kV/1000
    return ig,(150 if trip_s is None or trip_s>2 else 300 if trip_s>1 else 600)/ig


def ground_alt(Vn_kV,f,C_uF,trip_s):
    ig=3*(2*pi*f*C_uF*1e-6)*(Vn_kV*1000/sqrt(3))
    allowed=next(v for limit,v in ((1,600),(2,300),(float("inf"),150))
                 if (float("inf") if trip_s is None else trip_s)<=limit)
    return ig,allowed/ig


def withstand(Vn_kV,f,C_total_uF,Q_comp_kvar):
    vt=Vn_kV*1000*s.Rational(115,110)*s.Rational(3,2)
    ic=2*s.pi*f*C_total_uF*vt/10**6
    return ic,abs(vt*ic/1000-Q_comp_kvar)


def withstand_alt(Vn_kV,f,C_total_uF,Q_comp_kvar):
    vt=Vn_kV*1.5*115/110
    q=2*pi*f*C_total_uF*vt**2/1000
    return q/vt,abs(q-Q_comp_kvar)


@dataclass(frozen=True)
class Family:
    solver: Callable
    independent: Callable
    units: tuple
    keys: tuple
    # Each complete value column defines a finite, dimensionally scoped pool.
    values: tuple
    stem: str
    prompts: tuple
    figure: str

    def solve(self, *, phase="three_phase_3wire", resistance_scope="per_conductor_per_km", **data):
        if self.figure=="drop":
            validate_scope(phase,resistance_scope)
        if set(data)!=set(self.keys):
            raise ValueError("missing or unexpected inputs")
        if any(v is not None and (type(v) not in (int,float) or v<0 or
                (v==0 and k!="Q_comp_kvar")) for k,v in data.items()):
            raise ValueError("nonphysical input")
        exact=self.solver(**{k:s.Rational(str(v)) if v is not None else None for k,v in data.items()})
        check=self.independent(**data)
        if not all(isclose(float(a),float(b),rel_tol=1e-11,abs_tol=1e-11)
                   for a,b in zip(exact,check,strict=True)):
            raise ValueError("independent calculation differs")
        return exact


SPECS={
"TH_MAG_GAP_IND_A": Family(mag,mag_alt,("A",),("N","l_Fe","l_g_mm","S_cm2","mu_r","B"),
 ((400,500,250),(.5,.4,.6),(2,1,3),(10,12,8),(1000,800,1200),(.8,.6,.5)),
 "巻数 {N} 回、鉄心の磁路長 {l_Fe} m、断面積 {S_cm2} cm²、比透磁率 {mu_r}、空隙長 {l_g_mm} mm。"
 "空隙の磁束密度を {B} T とする。漏れ・端効果は無視し、μ₀＝4π×10⁻⁷ H/m とする。",
 ("必要な直流電流の最近値を選べ。",),"mag"),
"TH_AC_RLC_RES_B": Family(rlc,rlc_alt,("μF","A"),("V","f","R","XL"),
 ((100,200),(50,60),(6,9,12),(8,12,16)),
 "実効電圧 {V} V、周波数 {f} Hz の電源に、抵抗 {R} Ω と誘導リアクタンス {XL} Ω の直列枝を接続する。並列に理想コンデンサを追加する。",
 ("入力力率が1となる容量の最近値を選べ。","同じ状態で電源から流れる実効電流の最近値を選べ。"),"rlc"),
"TH_BJT_BIAS_AMP_B": Family(bjt,bjt_alt,("V",""),("Vcc","R1_k","R2_k","Rc_k","Re_k","RL_k","hfe","k_hie","Vbe"),
 ((12,15),(30,40),(10,12),(2,2.4),(1,1.2),(2.8,4),(80,100),(2,2.5),(.7,)),
 "電流帰還バイアスの共通エミッタ回路。電源 {Vcc} V、分圧抵抗は上側 {R1_k} kΩ・下側 {R2_k} kΩ、"
 "コレクタ抵抗 {Rc_k} kΩ、エミッタ抵抗 {Re_k} kΩ、交流負荷 {RL_k} kΩ。VBE＝{Vbe} V。"
 "直流でベース電流を無視し、交流で電源を接地、結合・バイパス容量を短絡、出力抵抗を無限大とする。"
 "入力はベース端子電圧。小信号電流増幅率 {hfe}、入力抵抗は {k_hie}/IC kΩ（IC は mA）。",
 ("無信号時のコレクタ・エミッタ間電圧の最近値を選べ。","出力電圧と入力電圧の振幅比の最近値を選べ。"),"bjt"),
"PW_DIST_VDROP_PF_B": Family(drop,drop_alt,("V","kvar"),("Vr_kV","P_kW","pf1","pf2","r","x","L"),
 ((6.6,),(528,660,990),(.75,.8),(.95,.96,1),(.3,.4),(.35,.4),(3,4,5)),
 "平衡三相3線式、受電端線間電圧 {Vr_kV} kV、有効電力（三相合計）{P_kW} kW、遅れ力率 {pf1}。"
 "線路長 {L} km、1線1 km当たり R＝{r} Ω、X＝{x} Ω。並列進相設備で受電端総合力率を {pf2} とする。"
 "受電端電圧と負荷有効電力は一定とし、電圧降下は受電端電圧と同相の成分で近似する。",
 ("補償前の線間電圧降下の最近値を選べ。","必要な三相合計進相容量の最近値を選べ。"),"drop"),
"PW_SUB_TRF_PAR_B": Family(sharing,sharing_alt,("kVA","kW"),("Sa","pZa","Sb","pZb","pf"),
 ((500,600,1000),(4,4.5,5),(300,400,500),(4,6),(.8,.85,.9)),
 "同じ二次母線に二台の三相変圧器を並列接続。容量は A＝{Sa} kVA・B＝{Sb} kVA。"
 "各自容量ベースの短絡インピーダンスは A＝{pZa} %・B＝{pZb} %。電圧比、極性、位相差、X/R は同じ。負荷力率は {pf}。",
 ("いずれも定格を超えない最大の合計皮相電力の最近値を選べ。","同じ負荷状態の有効電力の最近値を選べ。"),"sharing"),
"PW_THERM_EFF_FUEL_A": Family(fuel,fuel_alt,("t",),("Pg_MW","aux_pct","eta_B","eta_T","eta_G","H","h"),
 ((500,600,700),(3.5,4,5),(.88,.9,.91),(.45,.46,.47),(.98,.99),(26,42,54),(1,24)),
 "発電端出力 {Pg_MW} MW、所内率 {aux_pct} %。ボイラからタービン、発電機までの効率は順に {eta_B}、{eta_T}、{eta_G}。"
 "発熱量 {H} MJ/kg の燃料を用い、{h} 時間運転する。効率は各段の入口に対する出口の比とする。",
 ("燃料消費質量の最近値を選べ。",),"fuel"),
"LW_TECH_BGROUND_B": Family(ground,ground_alt,("A","Ω"),("Vn_kV","f","C_uF","trip_s"),
 ((6.6,),(50,60),(1.39,1.7,2.22),(.5,1.5,3)),
 "HOLD・条項適用未確認の検算案。非接地三相3線、公称線間電圧 {Vn_kV} kV、{f} Hz、"
 "1線あたり対地容量 {C_uF} μF。完全1線地絡とする。後段の仮定では遮断 {trip_s} 秒、"
 "限度電位を1秒以下600 V、1秒超2秒以下300 V、その他150 Vとし、電流の切上げを行わない。",
 ("容量性の地絡電流の最近値を選べ。","この仮定で電位限度を守る抵抗上限の最近値を選べ。"),"ground"),
"LW_TECH_WITHSTAND_B": Family(withstand,withstand_alt,("A","kVA"),("Vn_kV","f","C_total_uF","Q_comp_kvar"),
 ((6.6,),(50,60),(.45,.6,.8),(0,5,10)),
 "HOLD・条項適用未確認の検算案。公称電圧 {Vn_kV} kV、最大使用電圧を公称値の1.15/1.1倍、"
 "試験電圧をその1.5倍と仮定する。{f} Hz、三線一括対地容量 {C_total_uF} μF。"
 "補償リアクトルの容量は試験電圧で {Q_comp_kvar} kvar。損失は無視する。",
 ("ケーブル側充電電流の最近値を選べ。","補償を差し引いた試験電源容量の最近値を選べ。"),"withstand"),
}


def diagram(kind,p):
    c=Canvas(height=154)
    if kind=="rlc":
        n={"a":(35,48),"b":(155,48),"d":(325,48),"e":(325,115),"f":(35,115),"g":(232,48),"h":(232,115)}
        network(c,n,[Branch("a","b","resistor",f"{p['R']} Ω",label_at=(78,31)),
          Branch("b","g","inductor",f"{p['XL']} Ω",label_at=(165,31)),Branch("g","d"),
          Branch("d","e","capacitor","C",label_at=(342,85)),Branch("e","h"),Branch("h","f"),Branch("f","a","ac-source")])
    elif kind=="bjt":
        n={"rail":(65,28),"top":(241,28),"bt":(65,78),"base":(170,78),"sink":(65,124),
           "col":(241,65),"em":(241,101),"ground":(241,143)}
        network(c,n,[Branch("rail","top"),Branch("rail","bt","resistor","R₁",( ),(29,56)),
          Branch("bt","sink","resistor","R₂",(),(29,112)),Branch("bt","base"),
          Branch("top","col","resistor","Rc",(),(251,50)),Branch("em","ground","resistor","Re",(),(259,122)),
          Branch("sink","ground")])
        c.path((180,56),(180,102));c.path((170,78),(180,78))
        c.path((180,68),(241,65));c.path((180,88),(241,101),(233,94));c.path((241,101),(229,101))
        c.text(88,18,"VCC")
        c.text(274,77,"Rc ∥ RL")
    elif kind=="mag":
        c.path((187,37),(285,37),(285,121),(62,121),(62,37),(163,37))
        for x in (82,95,108,121):
            c.path((x,107),(x,135))
        c.path((163,32),(163,44));c.path((187,32),(187,44))
        c.text(155,22,"空隙")
        c.text(71,95,"巻線")
        c.text(195,101,"鉄心の磁路")
    elif kind=="sharing":
        c.path((24,78),(75,78),(75,46),(274,46),(274,78),(337,78))
        c.path((75,78),(75,115),(274,115),(274,78))
        c.dot((75,78));c.dot((274,78))
        c.text(115,29,f"A  {p['Sa']} kVA")
        c.text(115,100,f"B  {p['Sb']} kVA")
    elif kind=="withstand":
        c.path((28,50),(88,50),(88,35),(310,35))
        c.path((88,50),(310,50))
        c.path((88,50),(88,65),(310,65))
        c.dot((88,50))
        c.path((225,65),(225,87));c.path((210,87),(240,87));c.path((210,97),(240,97));c.ground(225,97)
        c.text(251,96,"対地容量")
        c.text(35,103,"交流試験電源")
    else:
        labels={"drop":("送電端","配電線 R・X","受電端"),"fuel":("ボイラ","タービン","発電機"),
                "ground":("高圧三相側","変圧器","低圧側")}[kind]
        for x,label in zip((23,128,248),labels,strict=True):
            c.path((x,52),(x+85,52),(x+85,95),(x,95),(x,52))
            c.text(x+8,79,label)
        c.path((108,73),(128,73));c.path((213,73),(248,73))
        if kind=="ground":
            c.path((313,95),(313,121));c.ground(313,121)
        if kind=="drop":
            c.text(87,126,f"{p['L']} km ・ 受電端 {p['Vr_kV']} kV")
    return c.svg()


# Authored option transformations, kept out of the blind projection.
FACTORS = {
 "mag": ((.5,.75,1.5,2),), "rlc": ((.5,.8,1.25,2),(.5,.8,1.25,2)),
 "bjt": ((.5,.8,1.25,1.6),(.5,.8,1.25,2)),
 "drop": ((.577,.8,1.25,1.732),(.5,.8,1.25,1.732)),
 "sharing": ((.5,.8,1.25,1.5),(.5,.8,1.25,1.5)),
 "fuel": ((.46,.8,1.25,1.45),),
 "ground": ((.577,.8,1.25,1.732),(.5,.8,1.25,2)),
 "withstand": ((.666,.8,1.25,1.5),(.444,.8,1.25,2.25)),
}


def labels(exact, alternatives):
    if len(alternatives)!=4:
        raise ValueError("four distinct distractors required")
    digits=3 if abs(exact)<10 else 2
    presented=[displayed(str(value.evalf(40)),digits) for value in (exact,*alternatives)]
    options=list(map(Fraction,presented))
    if len(set(options))!=5 or any(abs(exact-s.Rational(options[0]))>=abs(exact-s.Rational(other))
                                for other in options[1:]):
        raise ValueError("displayed alternatives are not uniquely nearest")
    return presented


CLOZE = "LW_BIZ_FACILITY_CLOZE_A"
# Standard statutory terms and their contrasting categories. Compose each
# alternative from condition changes rather than embedding a source question.
CLOZE_TERMS = (("小規模事業用電気工作物","一般用電気工作物"),("使用","工事"),
               ("届け出","認可を受け"),("誠実","公平"))
CLOZE_VARIANTS = (0,2,5,12,11)
ROWS = [tuple(pair[(mask >> bit) & 1] for bit,pair in enumerate(CLOZE_TERMS))
        for mask in CLOZE_VARIANTS]


def cloze(seed):
    from .knowledge.logic import Bindings,Boolean,Junction,Signature,prove
    names=["scope","time","procedure","duty"]
    expr=Junction(op="and",arguments=[Boolean(op="bool",name=n) for n in names])
    truth=[prove(Signature(booleans=names),[],expr,Bindings(booleans=dict(zip(names,
           [value==ref for value,ref in zip(row,ROWS[0],strict=True)],strict=True)))).truth
           for row in ROWS]
    if truth.count("TRUE")!=1 or any(x=="UNKNOWN" for x in truth):
        raise ValueError("formalized cloze is not unique")
    order=list(range(len(ROWS)));Random(seed).shuffle(order)
    stem="HOLD・基準日時点の適用未確認。電気事業法（昭和39年法律第170号）第42条第1項と第43条第4項の対照案。"
    stem+="事業用電気工作物から（ア）を除く。保安規程は原則として（イ）の開始前に（ウ）なければならない。"
    stem+="法定の自主検査を伴うものは工事の開始前。主任技術者は監督の職務を（エ）に行う。"
    return {"stem":stem,"figure":"","parts":[{"number":"","prompt":"空欄の組合せを選べ。",
            "columns":["ア","イ","ウ","エ"],"choices":[{"cells":ROWS[i]} for i in order]}]},[order.index(truth.index("TRUE"))+1]


def stable_second(kind,data,result,rows):
    """Check nearest-choice stability with a rounded intermediate."""
    if kind in {"drop","mag","fuel"}:
        return
    center=s.Rational(rows[0][0])
    step=s.Rational(1,10**(3 if abs(result[0])<10 else 2))/2
    p={k:s.Rational(str(v)) if v is not None else None for k,v in data.items()}
    match kind:
        case "ground":
            constant=result[0]*result[1]
            inputs=(constant/(center-step),constant/(center+step),constant/s.ceiling(result[0]))
        case "withstand":
            vt=p["Vn_kV"]*s.Rational(115,110)*s.Rational(3,2)
            inputs=tuple(abs(vt*n-p["Q_comp_kvar"]) for n in (center-step,center+step))
        case "sharing":
            inputs=tuple(p["pf"]*n for n in (center-step,center+step))
        case "bjt":
            scale=p["hfe"]/(1/p["Rc_k"]+1/p["RL_k"])/p["k_hie"]/(p["Rc_k"]+p["Re_k"])
            inputs=tuple((p["Vcc"]-n)*scale for n in (center-step,center+step))
        case "rlc":
            g=result[1]/p["V"]
            inputs=tuple(p["V"]*s.sqrt(g*g+(2*s.pi*p["f"]*(n-result[0])/10**6)**2)
                         for n in (center-step,center+step))
        case _:
            raise ValueError("unknown second-answer contract")
    good,*wrong=map(s.Rational,rows[1])
    if any(abs(value-good)>=abs(value-other) for value in inputs for other in wrong):
        raise ValueError("rounded intermediate changes nearest choice")


def candidate(name, seed):
    if name==CLOZE:
        return cloze(seed)
    family=SPECS[name]
    rng=Random(f"{name}:{seed}")
    for _ in range(64):
        data={key:rng.choice(pool) for key,pool in zip(family.keys,family.values,strict=True)}
        try:
            result=family.solve(**data)
            rows=[]
            for exact,factors in zip(result,FACTORS[family.figure]):
                rows.append(labels(exact,[exact*s.Rational(str(factor)) for factor in factors]))
            stable_second(family.figure,data,result,rows)
        except ValueError:
            continue
        if len(rows)!=len(family.units):
            raise ValueError("incomplete answer targets")
        parts,answers=[],[]
        for i,(row,unit,prompt) in enumerate(zip(rows,family.units,family.prompts,strict=True)):
            order=list(range(5));rng.shuffle(order)
            parts.append({"number":f"({chr(97+i)})" if len(rows)>1 else "",
                          "prompt":prompt,"columns":None,
                          "choices":[{"text":f"{row[n]} {unit}".rstrip(),"math":None} for n in order]})
            answers.append(order.index(0)+1)
        return {"stem":family.stem.format(**data),"figure":diagram(family.figure,data),"parts":parts},answers
    raise ValueError("bounded authoring search exhausted")


def render(subject,seed):
    from .circuits import SVG
    from .exam import trusted
    prefix={"theory":"TH","power":"PW","law":"LW"}[subject]
    names=[name for name in (*SPECS,CLOZE) if name.startswith(prefix)]
    questions=[];private={}
    for n,name in enumerate(names,1):
        view,answers=candidate(name,seed)
        key=digest(["joint9-v1",name,seed,view])
        view["figure"]=trusted(view["figure"],SVG,"svg")
        questions.append(view | {"number":f"Q{n}","hash":key})
        private[f"Q{n}"]={"family":name,"hash":key,"answer":answers,"status":"hold"}
    return ENV.get_template("blind.html.j2").render(questions=questions),private


def joint_skills(design):
    """Filter before adapting provisional skill metadata; only known IDs are executable."""
    selected={row["family_id"]:Skill.parse(row["skill_signature"]) for row in design["families"]
              if row["priority_tier"]=="priority_9"}
    if set(selected)!={*SPECS,CLOZE}:
        raise ValueError("priority family set differs")
    return selected


def validate_joint_audit(receipt, frozen):
    """Reject stale, partial, duplicate or structurally invalid audit inputs."""
    if [r["question"] for r in receipt]!=list(frozen):
        raise ValueError("audit question order or coverage differs")
    for record in receipt:
        expected=frozen[record["question"]]
        answers=record["independent_answer"]
        if (record["audit_input_hash"]!=expected["hash"] or len(answers)!=len(expected["answer"])
                or any(type(index) is not int or not 1<=index<=5 for index in answers)):
            raise ValueError("audit hash or answer shape differs")
    return sum(sum(a==b for a,b in zip(r["independent_answer"],frozen[r["question"]]["answer"],strict=True))
               for r in receipt)
