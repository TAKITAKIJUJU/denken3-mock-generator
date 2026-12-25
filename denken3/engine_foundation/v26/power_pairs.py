"""CP27 private candidates; NEW-06 remains audit_pending until independent reapproval."""
from random import Random
from xml.etree import ElementTree as ET
import sympy as sp
from .numeric import check_chain, display, nearest
from .explanations import _attach
from .knowledge import digest

KIND = "pw_b_dist_1ph3w_unbalanced"
SHARED = ("図は単相3線式配電線路である。電源の上線―中性点と中性点―下線の向きに測った電圧は同相で、それぞれ105 Vである。"
          "上線・中性線・下線の各線路抵抗は図のrに等しいものとする。"
          "上下の負荷は純抵抗（力率1）で、線路のインダクタンスは無視する。"
          "電流I₁、I₂は図の矢印方向に流れる実効値である。")

def _figure(r,i1,i2):
    # The neutral voltage rise follows from KCL, not an assumed direction.
    # No hidden auxiliary inputs: the three displayed numeric labels are read back.
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 190" width="320" height="190" role="img" aria-label="単相3線式不平衡負荷回路" font-size="12">'
    '<g fill="none" stroke="#222" stroke-width="1.8">'
    '<path d="M24 32H82 m50 0H265 V54 M265 76V95H132 m-50 0H24 '
    'M265 95V117 M265 139V157H132 m-50 0H24 V130 M24 108V83 M24 61V32"/>'
    '<path d="M82 32l5 -5 10 10 10 -10 10 10 10 -10 5 5 M82 95l5 -5 10 10 10 -10 10 10 10 -10 5 5 '
    'M82 157l5 -5 10 10 10 -10 10 10 10 -10 5 5"/>'
    '<circle cx="24" cy="72" r="11"/><circle cx="24" cy="119" r="11"/>'
    '<path d="M17 72q4 -7 7 0t7 0 M17 119q4 -7 7 0t7 0 M24 95V83 M24 95V108"/>'
    '<path d="M265 54l-5 4 10 5 -10 5 5 4 V76 M265 117l-5 4 10 5 -10 5 5 4 V139"/>'
    '<path d="M180 32h28m-5 -4 5 4 -5 4 M208 157h-28m5 -4 -5 4 5 4 M208 95h-28m5 -4 -5 4 5 4"/>'
    '</g><g fill="#222"><circle cx="24" cy="95" r="3"/><circle cx="265" cy="95" r="3"/>'
    f'<text x="81" y="20" data-quantity="r">{display(r)} Ω</text>'
    '<text x="106" y="83" text-anchor="middle">r</text><text x="106" y="181" text-anchor="middle">r</text>'
    f'<text x="173" y="20" data-quantity="i1">{i1} A (I₁)</text>'
    f'<text x="173" y="181" data-quantity="i2">{i2} A (I₂)</text>'
    '<text x="176" y="83">Iₙ</text><text x="5" y="51">105 V</text><text x="5" y="145">105 V</text>'
    '<text x="276" y="69">負荷1</text><text x="276" y="132">負荷2</text></g></svg>')

def _read(image):
    rows = {e.attrib["data-quantity"]:sp.Rational(e.text.split()[0])
            for e in ET.fromstring(image).iter() if "data-quantity" in e.attrib}
    if set(rows)!={"r","i1","i2"}: raise ValueError("malformed NEW-06 inputs")
    return rows["r"],rows["i1"],rows["i2"]

def generate(seed):
    rng=Random(seed)
    valid=[(sp.Rational(r),i,j)
           for r in ("0.1","0.2","0.25","0.3") for i in range(15,41) for j in range(5,26)
           if i-j>=5 and 2*(i-j)!=i+j]
    r,i,j=rng.choice(valid)
    img=_figure(r,i,j)
    r,i,j=_read(img)    # independent of author-side values
    n=i-j
    a=n; b=r*(i*i+j*j+n*n)
    vn=r*n; v1=105-r*i-vn; v2=105-r*j+vn
    if min(v1,v2)<=0 or sp.simplify(105*(i+j)-v1*i-v2*j-b)!=0:
        raise ValueError("NEW-06 energy balance")
    alts_a=[(i+j,"上下の電流を加算した。中性線では向きが逆なので差を求める。"),
            ((i+j)/2,"上下の電流を平均した。キルヒホッフの電流則では平均ではなく差になる。"),
            (i,"上側の全電流だけを用いた。下側の戻り電流が中性線電流を打ち消す。"),
            (sp.S.Zero,"平衡負荷と誤認した。上下電流が異なるので中性線にも電流が流れる。")]
    alts_b=[(r*(i*i+j*j),"上下線だけの損失を合計し、中性線の損失 rIₙ² を忘れた。"),
            (2*r*(i*i+j*j),"各負荷電流に往復2線分の抵抗を掛けた。共有中性線の電流は上下電流の差である。"),
            (r*(i+j)**2,"上下電流を加えて一つの抵抗で発熱すると誤認した。実際は三つの抵抗それぞれで発熱する。"),
            (r*n*n,"中性線だけの損失を求めた。上下線にもそれぞれ電流が流れ発熱する。")]
    def part(stem,value,alts,correct,**kwargs):
        data=sorted([(display(value),correct)]+[(display(v),reason) for v,reason in alts],
                    key=lambda x:sp.Rational(x[0]))
        labels=[x[0] for x in data]
        idx=nearest(value,labels)
        p=dict(stem=stem,svg=img,choices=[dict(id=str(k+1),text=t) for k,t in enumerate(labels)],answer_index=idx)
        p=_attach(p,result=value,**kwargs)
        reasons=[f"{text} {kwargs['unit']}。{reason}" for text,reason in data]
        p.update(rationales=reasons,distractor_reasons={c["id"]:reasons[k] for k,c in enumerate(p["choices"]) if k!=idx},
                 status="candidate",gates_passed=True)
        return p
    p=part(SHARED+" 中性線を流れる電流の大きさ[A]に最も近いものを選べ。",a,alts_a,
           "向きが逆の二つの負荷電流の差が中性線電流となる。",
           unit="A",look="上線と下線の電流の差を読む。",steps=["Iₙ = I₁ − I₂"],shortcut="純抵抗負荷なので電流のスカラ差でよい。",
           conditions=SHARED,pitfalls="電流の向きを確認して和ではなく差を使う。",
           intuition="負荷の中性点へ上側から流入する電流のうち下側へ流出しなかった分が電源の中性点へ戻る。",
           symbols=[("I₁","上線電流"),("I₂","下線電流"),("Iₙ","中性線電流")],
           working=[("負荷中性点に電流則を適用する。", "I₁ = I₂ + Iₙ"),
                    ("中性線電流について移項する。",f"Iₙ = I₁ − I₂ = {i} − {j} = {n} A")])
    q=part(SHARED+" (a)の結果を用いて、3本の線路抵抗での総電力損失[W]に最も近いものを選べ。",b,alts_b,
           "各線のジュール損を合計した値である。",
           unit="W",look="上下線・中性線の3つにそれぞれ電流の二乗を掛ける。",
           steps=["I₁² + I₂² + Iₙ² を計算する。","各線の抵抗 r を掛ける。"],
           shortcut="抵抗は3本とも同じなので二乗和を先に計算する。",
           conditions=SHARED,pitfalls="中性線も抵抗があり不平衡時には損失が生じる。",
           intuition="各線の抵抗で消費される電力は P=VI と V=rI から P=rI²。共有中性線では差の電流で計算する。",
           symbols=[("r","各線の抵抗"),("P_L","3線の電力損失"),("Iₙ","中性線電流")],
           working=[("各線の電圧降下はオームの法則で表す。","V = rI"),
                    ("電力の式に代入すると各線の電力損失は次式になる。","P = VI = rI²"),
                    ("三つの電力損失を足す。","P_L = r(I₁² + I₂² + Iₙ²)"),
                    ("図の値と(a)の電流を代入する。",f"P_L = {display(r)} × ({i}² + {j}² + {n}²)"),
                    ("電流の二乗から計算する。",f"P_L = {display(r)} × ({i*i} + {j*j} + {n*n}) = {display(b)} W")])
    check_chain(a,p["choices"][p["answer_index"]]["text"],lambda v:r*(i*i+j*j+v*v),
                b,[x["text"] for x in q["choices"]],q["answer_index"])
    return dict(id=digest([KIND,seed]),family=KIND,topic=KIND,subject="power",section="B",
                source_type="calculation",domain="distribution",minutes=8,difficulty="standard",
                shared_stem=SHARED,dependency={"from":"a","to":"b","rounded_verified":True},
                sparse_verified=False,approval=False,status="audit_pending",parts=[p,q],
                verification={"method":"exact KCL/KVL and source-load energy balance; not pandapower",
                              "v1":str(v1),"v2":str(v2),"loss":str(b)})


def relay_candidate(seed):
    """CP25 unused relay: retain authored circuit/stem, replace generic distractors.
    Reapproval required due to new choices and associated reasons.
    """
    from .diagrams import reading, _values
    base=reading("power","relay",seed)
    p=base["parts"][0]
    x=_values(p["svg"]); up,down=x["up"],x["down"]; result=up-down
    # Every displayed wrong answer must be a concrete identifiable calculation.
    possibilities=[
      (down,"負荷側だけの動作時間を答えた。"),
      (up,"電源側だけの動作時間を答えた。"),
      (up+down,"二つの動作時間を合計した。"),
      ((up+down)/2,"動作時間差ではなく二つの時間の平均を求めた。"),
      (result/1000,"動作時間差を秒へ換算した値を、msの欄に答えた。"),
      (result*1000,"msで読んだ値を秒と誤認してさらに1000倍した。"),
    ]
    # Keep the physically meaningful named mistakes; do not manufacture values.
    uniq={display(v):reason for v,reason in possibilities if display(v)!=display(result)}
    low=[(t,w) for t,w in uniq.items() if sp.Rational(t)<result]
    high=[(t,w) for t,w in uniq.items() if sp.Rational(t)>result]
    positions=[k for k in range(5) if k<=len(low) and 4-k<=len(high)]
    rng=Random(seed);pos=rng.choice(positions)
    pairs=sorted(rng.sample(low,pos)+[(display(result),"電源側の動作時間から負荷側の動作時間を引いた。")]+rng.sample(high,4-pos),
                 key=lambda pair:sp.Rational(pair[0]))
    labels=[t for t,_ in pairs];idx=nearest(result,labels)
    assert idx==pos
    choices=[{"id":str(i+1),"text":t} for i,t in enumerate(labels)]
    reasons=[f"{t} ms：{reason} 実際の動作時間差は {up}−{down}={result} ms。" for t,reason in pairs]
    p.update(choices=choices,answer_index=idx,answer_id=choices[idx]["id"],rationales=reasons,
             distractor_reasons={c["id"]:reasons[i] for i,c in enumerate(choices) if i!=idx})
    base.update(approval=False,status="audit_pending",source_receipt="CP25 unused:power:relay ADOPT; options changed, review pending")
    return base
