"""NEW11 candidate-only engineering exercise. No statutory rating or release grant."""
from random import Random
from xml.etree import ElementTree as ET
import sympy as sp
from .numeric import display,nearest,check_chain
from .explanations import _attach,_projection
from .knowledge import digest
FAMILY="law_b_overhead_sag_length"
VERSION="cp27-new11-engineering-only/v1"
SHARED=("図の等高支持点間の架空電線を放物線で近似する。自重と水平方向の風荷重は直交し、"
        "径間方向に一様である。張力の径間方向成分を一定とみなし、図の与値を使う。"
        "風荷重の値はこの問題の与条件であり、法令上の荷重値の判定は行わない。")
def image(S,T,wv,wh):
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 200" role="img" aria-label="架空電線のたるみと合成荷重"><g fill="none" stroke="#34495e" stroke-width="2"><path d="M28 25H292 M28 25Q160 102 292 25 M28 16v18 M292 16v18 M160 25v38" stroke="#235789"/><path d="M241 113v53 M241 113h51 M241 113l51 53 M236 159l5 7 5-7 M285 108l7 5-7 5" /></g><g font-size="13" fill="#25354a" text-anchor="middle"><text x="160" y="17" data-quantity="S">{S} m（径間）</text><text x="174" y="49">D</text><text x="160" y="91" data-quantity="T">{T} N（張力成分）</text><text x="109" y="127">自重と風荷重</text><text x="124" y="147" data-quantity="wv">{wv} N/m（自重）</text><text x="124" y="169" data-quantity="wh">{wh} N/m（風荷重）</text><text x="255" y="192">模式図</text></g></svg>'
def vals(svg):
    return {e.get('data-quantity'):sp.Integer(e.text.split()[0]) for e in ET.fromstring(svg).iter() if e.get('data-quantity')}
def part(stem,svg,ans,alts,work,look,shortcut,conditions,pitfalls,intuition,symbols):
    data=sorted([(display(ans),"正答。")]+[(display(x),r) for x,r in alts],key=lambda a:sp.Rational(a[0]))
    labels=[l for l,r in data];idx=nearest(ans,labels)
    assert labels[idx]==display(ans)
    p=_attach(dict(stem=stem,svg=svg,choices=[dict(id=str(i+1),text=v) for i,v in enumerate(labels)],answer_index=idx),
       result=ans,unit="m",look=look,steps=[shortcut],shortcut="長さは最後に表示桁へ丸める。",conditions=conditions,pitfalls=pitfalls,
       intuition=intuition,symbols=symbols,working=work)
    p=_projection(p,p['explanation2way'],[f'{r} 計算上の正答は {display(ans)} m。' for l,r in data])
    p.update(status="audit_pending",gates_passed=False,approval=False,exact_answer=str(ans))
    return p
def generate(seed):
    rng=Random(seed)
    for _ in range(100):
        S=rng.choice((80,100,120,150));k=rng.choice((1,2,3,4));T=rng.choice((1000,1250,1500,1750,2000,2500));wv,wh=3*k,4*k
        svg=image(S,T,wv,wh);v=vals(svg);S,T,wv,wh=(v[x] for x in ('S','T','wv','wh'))
        w=sp.sqrt(wv**2+wh**2);d=w*S**2/(8*T)
        if not sp.Rational(3,100)<=d/S<=sp.Rational(8,100):continue
        length=lambda a:S+8*a*a/(3*S);L=length(d)
        try:
            a=part(SHARED+" (a) 合成荷重方向の中央たるみ D [m] に最も近い値を選べ。",svg,d,
              [(wv*S*S/(8*T),"風荷重を無視して自重のみで求めた値。"),(wh*S*S/(8*T),"風荷重だけで求めた値。"),((wv+wh)*S*S/(8*T),"直交荷重を単純加算した値。"),(w*S*S/(4*T),"分母を8Tではなく4Tにした値。")],
              [("二つの荷重は直交するので三平方の定理を使う。",f"w = √({wv}² + {wh}²) = {w} N/m"),
               ("合成荷重を放物線近似のたるみ式に代入する。",f"D = {w} × {S}² ÷ (8 × {T}) ≈ {display(d)} m")],
              "荷重は電線の自重方向と風圧方向に分かれる。","w = √(wv² + wh²)、D = w S² ÷ (8 T)。",
              "等高支持点、荷重一定、径間方向張力一定の放物線近似。","自重と風荷重は直交するため、単純加算しない。",
              "合成荷重を受ける電線はその方向にたわみ、径間が長いほどたるみは二乗で増える。",[("w","合成荷重 N/m"),("S","径間 m"),("T","径間方向張力 N")])
            b=part(SHARED+" (b) (a)の結果から、放物線近似の電線実長 L [m] に最も近い値を選べ。",svg,L,
              [(S,"たるみを無視して径間を実長とした値。"),(S+4*d*d/(3*S),"実長補正項の係数を半分にした値。"),(S+8*d*d/S,"分母の3を落とした値。"),(S+8*d/3,"補正項に D²/S ではなく D を入れた値。")],
              [("実長は径間に、放物線の長さの二次近似補正を加えたもの。",f"L = {S} + (8 × D²) ÷ (3 × {S})"),
               ("丸める前のたるみを代入する。",f"L = {S} + 8 × ({w} × {S}² ÷ (8 × {T}))² ÷ (3 × {S}) ≈ {display(L)} m")],
              "たるみから径間に加える長さを求める。","L = S + 8D² ÷ (3S)。",
              "たるみが径間に比べて小さい放物線近似。","径間と電線実長を同じとみなさない。補正項の次元は m。",
              "弧の長さは水平距離より長く、浅いたるみでは二次の補正で近似できる。",[("L","電線実長 m"),("D","中央たるみ m"),("S","径間 m")])
            check_chain(d,a['choices'][a['answer_index']]['text'],length,L,[c['text'] for c in b['choices']],b['answer_index'])
        except (ValueError,AssertionError):continue
        return dict(dependency={"from":"a","to":"b","rounded_verified":True},id=digest([VERSION,seed,S.__str__(),T.__str__(),wv.__str__(),wh.__str__()]),family=FAMILY,topic=FAMILY,subject="law",section="B",source_type="calculation",domain="facility_management",difficulty="standard",minutes=8,shared_stem=SHARED,parts=[a,b],approval=False,status="HOLD_PENDING_INDEPENDENT_REAPPROVAL",evidence={"kind":"principle","as_of":"2026-04-01","scope":"given-load engineering exercise only; METI interpretation Article 58 relevance, no assertion of statutory load values","source_status":"HOLD","publication":"NB09 Run4 NEW11; METI interpretation Article 58 for context","locator":"NEW11 engineering parabolic approximation","formula":"D=wS²/(8T); L≈S+8D²/(3S)"})
    raise ValueError("no unique rounded NEW11 candidate")
