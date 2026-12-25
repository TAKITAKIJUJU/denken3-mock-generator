"""Isolated CP27 original-mock law facility generator; baseline v26 untouched."""
from random import Random
import sympy as sp
from xml.etree import ElementTree as ET
from . import diagrams as baseline, law_pairs_cp27 as law
from .knowledge import Source, digest
from .numeric import display, check_chain
from .explanations import facility_explanations, _projection

# The legacy network family is deliberately absent (literal semantic duplicate).
ORIGINAL={k:baseline.ORIGINAL[k] for k in ("transformer","loss")}
FORMULAS={**ORIGINAL,**{k:r.formula for k,r in law.RULES.items()}}

def svg(kind,seed):
    if kind in ORIGINAL:
        # CP24 confirmed live power Q14 and law Q11 literally share this
        # 90/20 kW, 9 h load curve. Avoid the exact conditions; semantic
        # similarity remains an independent-adoption HOLD.
        for n in range(32):
            image=baseline.svg(kind,seed+n)
            v=baseline._values(image)
            if kind!="transformer" or (v["high"],v["low"],v["h"])!=(90,20,9):
                return image
        raise ValueError("CP27 no noncolliding transformer variant")
    if kind not in law.RULES:raise ValueError("CP27 excluded facility family")
    k=Random(seed).randint(2,8)
    rows=law.RULES[kind].inputs;values=law.inputs(kind,k)
    els=[];top=8
    def line(points):
        els.append(f'<polyline fill="none" stroke="#16304b" stroke-width="2" points="{points}"/>')
    def text(x,y,s,key=None):
        attr=f' data-quantity="{key}"' if key else ""
        els.append(f'<text x="{x}" y="{y}" text-anchor="middle"{attr}>{s}</text>')
    if kind==law.STAY:
        line("20,104 298,104");line("65,104 65,20 229,104")
        line("65,20 17,20 24,16 17,20 24,24")
        text(34,16,"水平力");text(161,51,"支線");text(78,65,"高さ");text(150,119,"水平距離")
        top=130
    for i,(key,label,value) in enumerate(zip("xyztpqr"[:len(rows)],rows,values,strict=True)):
        name,unit=label.rsplit(" ",1);y=top+24+32*i
        line(f"10,{y+10} 310,{y+10}");text(112,y,name);text(263,y,f"{value} {unit}",key)
    height=max(100,top+32*len(rows)+12)
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 {height}" font-size="14">'+"".join(els)+"</svg>"

def facility(kind,seed,registry,as_of,*,variant=0):
    if kind not in FORMULAS: raise ValueError(f"CP27 excluded facility family: {kind}")
    source=Source.model_validate(registry[kind]);rule=law.RULES.get(kind)
    if source.kind!="principle" or source.as_of!=as_of or as_of!=law.DAY or FORMULAS[kind] not in source.excerpt:
        raise ValueError("unverified facility source")
    if rule and (source.version!=rule.version or source.locator!=rule.locator or source.excerpt!=rule.formula):
        raise ValueError("unverified law version or scope")
    order=list(range(5));Random(seed).shuffle(order)
    offset=1+list(FORMULAS).index(kind)+variant//5
    first_pos,second_pos=order[variant%5],order[(variant+offset)%5];seed+=variant
    image=svg(kind,seed);x=baseline._values(image)
    if rule:
        vals=tuple(x.values())
        if vals not in [law.inputs(kind,k) for k in range(2,9)]:raise ValueError("outside scoped parameters")
        first,second=(f"{name} [{unit}]" for name,unit in (t.rsplit(" ",1) for t in rule.targets))
        a,f,b,e1,e2=law.solve(kind,*vals);shared=rule.scope
    elif kind=="transformer":
        low,high,h=(x[t] for t in ("low","high","h"));vals=(low,high,h)
        shared="図はある変圧器の日負荷曲線を示す。"
        first,second="変圧器の日平均有効電力 [kW]","日負荷率 [%]"
        a=low+(high-low)*h/24;f=lambda v:100*v/high;b=100*(low*(24-h)+high*h)/(24*high)
    else:
        i,r,t=(x[key] for key in ("i","r","hours"));vals=(i,r,t)
        shared="図の直流線路に、示された電流が一定に流れる。"
        first,second="図の直流線路抵抗での電力損失 [W]","図の時間にわたり同じ電流を流した場合の損失電力量 [Wh]"
        a=i*i*r/1000;f=lambda v:v*t;b=r*i/1000*(i*t)
    p,p_reasons=law.part(kind,f"{shared} 図より、{first}に最も近いものを選べ。",image,vals,a,b,0,seed,first_pos)
    q,q_reasons=law.part(kind,f"{shared} (a) の結果を用いて、{second}に最も近いものを選べ。",image,vals,a,b,1,seed+17,second_pos)
    check_chain(a,p["choices"][p["answer_index"]]["text"],f,b,[c["text"] for c in q["choices"]],q["answer_index"])
    if rule:
        p,q=(law.explain(kind,part,j,vals,a,b,e1,e2,reasons) for j,(part,reasons) in enumerate(((p,p_reasons),(q,q_reasons))))
    else:
        p,q=facility_explanations(kind,x,p,q)
        def attach(part,reasons,expected,unit):
            rr=[f"正答。計算結果は{display(expected)} {unit}。" if j==part['answer_index'] else f"{reasons[c['text']]}と{c['text']} {unit}になるが、正しい式による結果は{display(expected)} {unit}。"
                for j,c in enumerate(part['choices'])]
            return _projection(part,part['explanation2way'],rr)
        units=("kW","%") if kind=="transformer" else ("W","Wh")
        p,q=attach(p,p_reasons,a,units[0]),attach(q,q_reasons,b,units[1])
    p,q=(dict(z,status="candidate",gates_passed=True) for z in (p,q))
    return dict(id=digest(["CP27",kind,seed,p['answer_index'],q['answer_index'],source.model_dump()]),family=kind,topic=kind,
                subject="law",domain="facility_management",section="B",minutes=8,shared_stem=shared,
                source_type="calculation",difficulty="standard",evidence=source.model_dump(),
                dependency={"from":"a","to":"b","rounded_verified":True}, parts=[p,q])
