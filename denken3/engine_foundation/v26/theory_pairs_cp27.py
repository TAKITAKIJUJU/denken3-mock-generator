"""CP27 NEW03: isolated versioned theory B candidate, never release admission."""
from random import Random
from xml.etree import ElementTree as ET
import sympy as sp
from .numeric import check_chain, display, nearest
from .explanations import _attach
from .knowledge import digest

VERSION="cp27-theory-pair/new03-v1"
FAMILY="th_b_es_multilayer_cap_pair"
EPS=sp.Rational(8854,10**15)
CONDITIONS=("端効果と誘電体界面の自由電荷を無視できる理想平行板コンデンサの極板間を、"
            "線形誘電体1と2が極板に平行な二層で完全に満たす。真空の誘電率は ε₀=8.854×10⁻¹² F/m とする。"
            "直流電源で図の全電圧を一定に保つ。")

def _figure(S,d1,d2,e1,e2,V):
    area=display(S) # area grid has at most two decimals, exact display
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 190" role="img" aria-label="二層誘電体平行板コンデンサ断面" font-size="13">'
            '<g stroke="#334155" stroke-width="1.5"><rect x="20" y="38" width="220" height="8" fill="#8b98a5"/>'
            '<rect x="20" y="46" width="220" height="48" fill="#e0f2fe"/>'
            '<rect x="20" y="94" width="220" height="48" fill="#fef3c7"/>'
            '<rect x="20" y="142" width="220" height="8" fill="#8b98a5"/>'
            '<path d="M240 42 H275 V70 M275 124 V146 H240 M263 70H287 M269 78H281 M275 78V124" fill="none"/>'
            '</g><g fill="#15263a" text-anchor="middle">'
            f'<text x="130" y="26" data-quantity="S">{area} m² (S)</text>'
            '<text x="130" y="65">誘電体1</text>'
            f'<text x="79" y="83" data-quantity="d1">{d1} mm</text>'
            f'<text x="178" y="83" data-quantity="er1">{e1} (εr1)</text>'
            '<text x="130" y="113">誘電体2</text>'
            f'<text x="79" y="131" data-quantity="d2">{d2} mm</text>'
            f'<text x="178" y="131" data-quantity="er2">{e2} (εr2)</text>'
            f'<text x="275" y="61" data-quantity="V">{V} V</text>'
            '<text x="130" y="172">模式図（縮尺不同）</text></g></svg>')

def _read(image):
    out={}
    for el in ET.fromstring(image).iter():
        k=el.attrib.get("data-quantity")
        if k:
            if k in out: raise ValueError("duplicate diagram input")
            out[k]=sp.Rational(el.text.split()[0])
    if set(out)!={"S","d1","d2","er1","er2","V"}:raise ValueError("diagram input mismatch")
    return tuple(out[k] for k in ("S","d1","d2","er1","er2","V"))

def _values(S,d1,d2,e1,e2,V):
    # Primary field route in V/mm; W in µJ. Independent voltage
    # division and separate dielectric volumes cross-check exact SI.
    if min(S,d1,d2,e1,e2,V)<=0 or e1==e2:raise ValueError("invalid dielectric conditions")
    a=V/(d1+(e1/e2)*d2)
    E1=1000*a; E2=(e1/e2)*E1
    Q=EPS*e1*E1*S;b=Q*V*10**6/2
    C1=EPS*e1*S/(d1/1000); C2=EPS*e2*S/(d2/1000)
    C=1/(1/C1+1/C2)
    via_c=C*V**2*10**6/2
    v1=V*(d1/e1)/(d1/e1+d2/e2)
    via_e=(EPS*e1*E1**2*S*d1/1000+EPS*e2*E2**2*S*d2/1000)*10**6/2
    if any(sp.simplify(x)!=0 for x in (a-v1/d1,b-via_c,b-via_e,E1*d1/1000+E2*d2/1000-V)):
        raise ValueError("independent energy or voltage mismatch")
    alts_a=[(V/(d1+(e2/e1)*d2),"比誘電率の比を逆にした式では誤る。電束密度連続なので E₂/E₁=εr1/εr2。"),
            (E2/1000,"誘電体2の電界を答えた値である。設問は誘電体1。"),
            (V/(d1+d2),"両層の電界が同じとした計算。異なる比誘電率では電界が異なる。"),
            (V/d1,"全電圧が誘電体1だけにかかるとした計算。実際は誘電体2にも電圧が分担される。")]
    alts_b=[(b/e1,"電束密度を求める際の誘電体1の比誘電率を落とすと、この値になる。"),
            (EPS*e1*(V/(d1+d2)*1000)*S*V*10**6/2,"全厚さで一様電界とした誤った誘電体1電界を用いた値である。"),
            (2*b,"充電エネルギーは QV の半分である。1/2を掛けないとこの値になる。"),
            ((C1+C2)*V**2*10**6/2,"二つの層を並列容量と見なした値である。極板に平行な二層は直列容量として扱う。")]
    return a,b,Q,C,alts_a,alts_b

def _sorted_part(stem,image,value,alts,correct,**kwargs):
    data=sorted([(display(value),correct)]+[(display(x),s) for x,s in alts],key=lambda x:sp.Rational(x[0]))
    labels=[t for t,_ in data]
    idx=nearest(value,labels)
    if labels[idx]!=display(value):raise ValueError("displayed correct mismatch")
    part=dict(stem=stem,svg=image,choices=[dict(id=str(i+1),text=t) for i,t in enumerate(labels)],answer_index=idx)
    part=_attach(part,result=value,**kwargs)
    reasons=[f"{label} {kwargs['unit']}：{reason}" for label,reason in data]
    part.update(rationales=reasons,distractor_reasons={c["id"]:reasons[i] for i,c in enumerate(part["choices"]) if i!=idx},
                status="candidate",gates_passed=True,approval=False,release_approval=False,exact_answer=str(value))
    return part

def generate(seed):
    """Generate an isolated B candidate; never a route or publication registry."""
    rng=Random(seed)
    for _ in range(100):
        S=rng.choice([sp.Rational(1,50),sp.Rational(1,20),sp.Rational(1,10),sp.Rational(1,5)])
        d1,d2=rng.choice((1,2,3,4,5)),rng.choice((1,2,3,4,5))
        e1,e2=rng.sample((2,3,4,6,8),2)
        V=rng.choice((100,200,300,400,600,800,1000))
        image=_figure(S,d1,d2,e1,e2,V)
        S,d1,d2,e1,e2,V=_read(image)
        a,b,Q,C,alts_a,alts_b=_values(S,d1,d2,e1,e2,V)
        try:
            la=sorted([display(a)]+[display(x) for x,_ in alts_a],key=sp.Rational)
            lb=sorted([display(b)]+[display(x) for x,_ in alts_b],key=sp.Rational)
            ai,bi=nearest(a,la),nearest(b,lb)
            check_chain(a,la[ai],lambda v:EPS*e1*v*1000*S*V*10**6/2,b,lb,bi)
        except ValueError:
            continue
        break
    else:raise ValueError("HOLD: no collision-free NEW03")
    givens=f"極板面積 S={display(S)} m²、厚さ d1={d1} mm、d2={d2} mm、比誘電率 εr1={e1}、εr2={e2}、全電圧 V={V} V。"
    shared=CONDITIONS+givens
    p=_sorted_part(shared+" (a) 誘電体1の電界強さ [V/mm] に最も近いものを選べ。",image,a,alts_a,
         "両層で電束密度が等しく、各層の電圧降下の和が全電圧となる。",unit="V/mm",
         look="電束密度連続の式から電界比を先に出す。",
         steps=["E₂/E₁ = εr1/εr2 を用いて E₂ を消去する。"],
         shortcut="全電圧を、誘電率比で補正した厚さの和で割る。厚さがmmなら結果はV/mm。",
         conditions=CONDITIONS,pitfalls="比誘電率の比は逆にしない。V/mmとV/mの換算に注意。",
         intuition="境界に自由電荷がないので両層を貫く電束密度は連続する。誘電率が小さいほど電界は強い。",
         symbols=[("E₁","誘電体1の電界"),("E₂","誘電体2の電界"),("d1,d2","各層厚さ"),("εr1,εr2","各層の比誘電率"),("V","全電圧")],
         working=[("電束密度を等置してE₂について整理する。","ε₀ εr1 E₁ = ε₀ εr2 E₂"),
                  ("共通の真空誘電率を約分し、さらにεr2で割る。","E₂ = (εr1 / εr2) E₁"),
                  ("各層電圧を加え、E₁をくくり出す。","V = E₁ d1 + E₂ d2 = E₁ (d1 + εr1 / εr2 × d2)"),
                  ("両辺を括弧内の厚さで割り、図のmm単位の値を代入する。",f"E₁ = {V} / ({d1} + {e1} / {e2} × {d2}) ≈ {display(a)} V/mm")])
    q=_sorted_part(shared+" (b) コンデンサ全体に蓄えられる静電エネルギー [μJ] に最も近いものを選べ。(a)の結果を利用してよい。",image,b,alts_b,
         "電束密度から電荷を求め、全電圧を用いた充電エネルギーの式で計算する。",unit="μJ",
         look="(a)で求めた電界から極板の電荷を計算する。",
         steps=["電荷は Q = ε₀ εr1 E₁ S。電界をV/mにそろえる。","全エネルギーは QV/2 であり、最後にμJへ直す。"],
         shortcut="(a)が分からなくても C₁、C₂ を直列合成して W=CV²/2 で求められる。",
         conditions=CONDITIONS,pitfalls="片側の層のエネルギー密度や蓄積エネルギーだけではない。比誘電率と係数1/2を忘れない。",
         intuition="二層の間に自由電荷はなく、直列コンデンサのように等量の電荷を蓄える。全電圧はそれぞれの電圧降下の和なので、全エネルギーは QV/2 となる。",
         symbols=[("Q","極板電荷の大きさ"),("S","極板面積"),("D","電束密度"),("W","全静電エネルギー"),("V","全電圧")],
         working=[("電界は真空の誘電率のSI単位に合わせて1000倍する。",f"E₁ = ({V} / ({d1} + {e1}/{e2} × {d2})) × 1000 V/m"),
                  ("電束密度の式を電荷の式に代入すると、Qは次の式になる。","Q = D × S = ε₀ × εr1 × E₁ × S"),
                  ("全エネルギーへ代入し、1 μJ=10⁻⁶ Jを用いて単位換算する。","W = Q × V / 2 × 10⁶ μJ"),
                  ("電界の未丸め値を使って数値を一括代入する。",f"W = 8.854 × 10⁻¹² × {e1} × ({V} / ({d1} + {e1}/{e2} × {d2})) × 1000 × {S} × {V} / 2 × 10⁶ ≈ {display(b)} μJ")])
    # Validate actual display after attachment, rather than assuming earlier key stays.
    check_chain(a,p["choices"][p["answer_index"]]["text"],lambda v:EPS*e1*v*1000*S*V*10**6/2,b,
                [x["text"] for x in q["choices"]],q["answer_index"])
    params={k:str(x) for k,x in zip(("S","d1","d2","er1","er2","V"),(S,d1,d2,e1,e2,V),strict=True)}
    item_id=digest([VERSION,params])
    for part,target,points in ((p,"E1_V_per_mm",5),(q,"total_W_uJ",5)):
        part.update(id=digest([item_id,target]),kind=FAMILY,domain="electrostatics",target=target,unit_target=target,params=params,points=points)
    return dict(id=item_id,family=FAMILY,topic=FAMILY,kind=FAMILY,subject="theory",section="B",source_type="calculation",
                domain="electrostatics",minutes=8,difficulty="standard",shared_stem=shared,
                dependency={"from":"a","to":"b","rounded_verified":True},sparse_verified=False,
                approval=False,release_approval=False,status="HOLD_PENDING_INDEPENDENT_REAPPROVAL",candidate_version=VERSION,
                parts=[p,q],verification={"method":"exact electric-displacement, series-capacitance and sum-of-dielectric-energy routes; rounded chain",
                "E1_Vmm":str(a),"W_uJ":str(b),"Q_C":str(Q),"C_F":str(C)})
