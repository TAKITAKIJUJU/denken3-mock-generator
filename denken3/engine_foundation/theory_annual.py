"""Local annual-mutation prototype. Private evidence in, private preview out; no registration I/O.

The detached mapping pin is an operator trust root, not an input self-assertion.
No source text or source-specific parameter/answer tuples live in this module.
Example: python -m denken3.engine_foundation.theory_annual --help
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal, localcontext
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import random
import re
from xml.etree import ElementTree as ET

import sympy as s
from pint import UnitRegistry

from . import bank_corpus, theory_annual_blind
from .bank_engineering import format_choice
from .theory_bank import _format_learner_five, PAST_THRESHOLD, PEER_THRESHOLD

units=UnitRegistry()
KINDS={"coil":("電磁気","inductance_h"),"cell":("直流回路","vout"),"load":("単相交流","z_ohm")}
FIELDS={"coil":("turns","current_a","flux_wb"),"cell":("r1","i1","r2","i2"),"load":("voltage","i1","added_r","i2")}
WHY={"missing-recipe":"検算可能な型付き改変器が未対応","knowledge":"知識・文章問題は数値改変対象外",
     "figure-locked":"原図の幾何・波形・接続との連動を未確認","group":"連問・選択Bの全体検算が未対応"}
RAT=re.compile(r"(?:0|[1-9]\d{0,7})(?:\.\d{1,9}|/[1-9]\d{0,8})?\Z",re.ASCII)


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _pin(path, expected):
    b=Path(path).read_bytes()
    if not isinstance(expected,str) or len(expected)!=64 or _hash(b)!=expected:
        raise ValueError("HOLD: source pin mismatch")
    return b


def _pack(v):
    return json.dumps(v,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def _num(value):
    if type(value) not in (int,str) or not RAT.fullmatch(str(value)):
        raise ValueError("HOLD: invalid typed quantity")
    val=s.Rational(value)
    if val<=0: raise ValueError("HOLD: nonpositive typed quantity")
    return val


def _source_choice_supported(solved, printed):
    """Require exact agreement or strict interior of printed decimal rounding bin.

    SI tokens in the pinned operator mapping must preserve the precision of
    the primary option. Integers and explicit fractions claim no tolerance.
    A tie at half of the last place needs a separate explicit rounding policy.
    """
    encoded = _num(printed)
    if solved == encoded:
        return True
    token = str(printed)
    if "." not in token:
        return False
    return abs(solved - encoded) < s.Rational(1, 2 * 10 ** len(token.split(".")[1]))


def _dec(x):
    if x<0: return "-"+_dec(-x)
    q=int(x.q)
    for p in (2,5):
        while q%p==0: q//=p
    if q!=1: raise ValueError("HOLD: given cannot be written without rounding")
    with localcontext() as c:
        c.prec=48
        st=format(Decimal(int(x.p))/Decimal(int(x.q)),"f")
    return st.rstrip("0").rstrip(".") if "." in st else st


def _solve(f,p):
    if any(v<=0 for v in p): raise ValueError("HOLD: nonpositive parameter")
    if f=="coil":
        n,i,phi=p
        if not n.is_Integer: raise ValueError("HOLD: fractional turns")
        return n*phi/i
    if f=="cell":
        a,i,b,j=p
        if i<=j or b<=a: raise ValueError("HOLD: invalid load change")
        r=(j*b-i*a)/(i-j)
        if r<=0: raise ValueError("HOLD: nonphysical internal resistance")
        return i*(r+a)
    if f=="load":
        v,i,d,j=p
        if i<=j: raise ValueError("HOLD: invalid current change")
        z,y=v/i,v/j
        r=(y*y-z*z-d*d)/(2*d)
        if not 0<r<z: raise ValueError("HOLD: nonphysical series RL")
        return r
    raise ValueError("HOLD: unsupported family")


def _forward(f,p,ans):
    from lcapy import L,R,omega
    # In the RL measurement only X at the test frequency is observable;
    # evaluating an equivalent L at unit angular frequency does NOT infer L or f.
    if f=="coil":
        n,i,phi=p
        linkage=units.Quantity(n*phi,"weber")/units.Quantity(i,"ampere")
        equivalent=L(str(ans)).Z(omega).subs(omega,1).sympy/s.I
        return s.simplify(equivalent*i/n-phi)==0 and linkage.is_compatible_with("henry") and linkage.magnitude==ans
    if f=="cell":
        a,i,b,j=p
        internal=ans/i-a
        e=units.Quantity(ans,"volt")
        for r,observed in ((a,i),(b,j)):
            z=(R(str(internal))+R(str(r))).R.sympy
            current=e/units.Quantity(z,"ohm")
            if not current.is_compatible_with("ampere") or s.simplify(current.magnitude-observed)!=0: return False
        return True
    v,i,d,j=p
    x=s.sqrt((v/i)**2-ans**2)
    for add,observed in ((0,i),(d,j)):
        z=(R(str(ans+add))+L(str(x))).Z(omega).subs(omega,1).sympy
        amps=units.Quantity(v,"volt")/units.Quantity(s.Abs(z),"ohm")
        if not amps.is_compatible_with("ampere") or s.simplify(amps.magnitude-observed)!=0: return False
    return True


def _content(f,p,value):
    q=_dec
    if f=="coil":
        n,i,phi=p
        return (f"漏れ磁束を無視できる線形コイルに直流 {q(i)} A を流すと、各巻に {q(phi*1000)} mWb の磁束が鎖交した。巻数は {n}。自己インダクタンスを求めよ。",
            [("一巻分の磁束をそのまま鎖交数とした。",phi/i),("電流で割るところを掛けた。",n*phi*i),
             ("巻数を二重に掛けた。",n*n*phi/i),("mWb と Wb の換算を忘れた。",value*1000),
             ("磁気エネルギーに現れる 1/2 を鎖交数にも掛けた。",value/2)],
            [f"全巻に鎖交する磁束の総和は NΦ。{n} × {q(phi*1000)} mWb ＝ {q(n*phi*1000)} mWb。",
             f"線形コイルでは L＝NΦ/I。{q(n*phi*1000)} mWb ÷ {q(i)} A なので、結果の単位は mH。"])
    if f=="cell":
        a,i,b,j=p
        return (f"内部抵抗一定の電池を負荷抵抗につないだ。負荷が {q(a)} Ω のとき {q(i)} A、{q(b)} Ω のとき {q(j)} A が流れた。電池の起電力 E を求めよ。",
            [("負荷の端子電圧だけを起電力とした。",i*a),("二回目の負荷電圧をそのまま用いた。",j*b),
             ("二つの別の測定の端子電圧を合算した。",i*a+j*b),("電流と抵抗を異なる測定どうしで掛けた。",i*b),
             ("もう一方の測定と負荷を逆に対応させた。",j*a),("二つの負荷電圧の平均を採った。",(j*b+i*a)/2)],
            [f"負荷端子の電圧は RI。二つの測定では {q(i*a)} V と {q(j*b)} V。",
             f"内部抵抗 r による電圧降下 Ir を足せば、どちらも起電力になる。r＝(R₂I₂−R₁I₁)/(I₁−I₂)＝{q(value/i-a)} Ω。",
             f"E＝I₁(R₁＋r)＝{q(i)} × ({q(a)}＋{q(value/i-a)}) V。"])
    v,i,d,j=p
    return (f"抵抗 R と理想コイルの直列回路に {q(v)} V の正弦波電圧を加えると、電流は {q(i)} A であった。同じ周波数・電圧で {q(d)} Ω の抵抗を直列に加えると {q(j)} A になった。値は実効値とする。抵抗 R を求めよ。",
        [("最初のインピーダンスの大きさを抵抗値とした。",v/i),("追加後のインピーダンスの大きさを採った。",v/j),
         ("大きさの差を抵抗値とした。",v/j-v/i),("追加抵抗とインピーダンスを単純に引いた。",v/j-d),
         ("(R＋ΔR)² の交差項の係数 2 を落とした。",2*value),("追加した抵抗そのものと混同した。",d)],
        [f"電圧を各電流で割ると、変更前後のインピーダンスの大きさは E/I₁ と E/I₂。",
         "二乗すると R²＋X² と (R＋ΔR)²＋X² になる。周波数一定なので X² は引き算で消える。",
         f"R＝[(E/I₂)²−(E/I₁)²−ΔR²]/(2ΔR)。E＝{q(v)} V、ΔR＝{q(d)} Ω を代入する。"])


@lru_cache(maxsize=3)
def _svg(f):
    if f=="coil": return ""  # verbal scalar experiment has no connection assumptions
    from schemdraw import Drawing, elements as e
    d=Drawing(canvas="svg",show=False)
    d.config(unit=2.2,inches_per_unit=.43,fontsize=14,font="sans-serif",lw=1.6,color="#243746",bgcolor="white",margin=.25)
    def put(el,a,b,tag=None):
        c=el().at(a).to(b)
        d.add(c.label(tag) if tag else c)
    if f=="cell":
        put(e.SourceV,(0,0),(0,2),"E");put(e.ResistorIEC,(0,2),(3,2),"r")
        put(e.ResistorIEC,(3,2),(3,0),"R");put(e.Line,(3,0),(0,0))
    else:
        put(e.SourceSin,(0,0),(0,2),"E");put(e.ResistorIEC,(0,2),(2.4,2),"R")
        put(e.Inductor,(2.4,2),(5.2,2),"X");put(e.ResistorIEC,(5.2,2),(5.2,0),"ΔR")
        put(e.Line,(5.2,0),(0,0))
    n=ET.fromstring(d.get_imagedata("svg"))
    n.attrib.pop("{http://www.w3.org/XML/1998/namespace}lang",None)
    n.attrib.pop("style",None)  # white background is supplied by the CBT shell
    n.set("role","img"); n.set("aria-label","内部抵抗と負荷の直列回路" if f=="cell" else "追加後の直列RL回路")
    ET.register_namespace("","http://www.w3.org/2000/svg")
    return ET.tostring(n,encoding="unicode")


def _mutate(f,p,a,b):
    if f=="coil":
        n,i,phi=p
        return (s.Integer(n*2),i*a,phi*b)
    if f=="cell":
        r,i,t,j=p
        return (r*a,i*b,t*a,j*b)
    v,i,r,j=p
    return (v*a,i*b,r*a/b,j*b)


def _given_digits(value):
    """Significant non-placeholding coefficient digits, independent of SI prefix."""
    digits=_dec(value).replace(".","").lstrip("0").rstrip("0")
    return max(1,len(digits))


def _given_workload(source, proposed):
    # Avoid replacing clean source givens by long calculator input; do not
    # simplify all operands away either. Not an empirical difficulty claim.
    before=tuple(map(_given_digits,source))
    after=tuple(map(_given_digits,proposed))
    return (len(before)==len(after) and all(n<=m for m,n in zip(before,after))
            and sum(before)-sum(after)<=2)


def make_part(kind,source,seed,ref,corpus,peers):
    original=_solve(kind,source)
    rng=random.Random(int(_hash(_pack([kind,source_as_text(source),seed,ref]))[:16],16))
    # Search each admissible scale pair once. Halving permits exact simple
    # givens even when every input is a one-significant-digit integer.
    factors=tuple(map(s.Rational,("0.5","1","1.25","1.5","2","2.5","3","4")))
    pairs=[(x,y) for x in factors for y in factors if x!=y]
    rng.shuffle(pairs)
    for a,b in pairs:
        try:
            p=_mutate(kind,source,a,b)
            answer=_solve(kind,p)
            if sum(x!=y for x,y in zip(p,source,strict=True)) < 2 or answer==original or not _given_workload(source,p) or not _forward(kind,p,answer): continue
            stem,wrong,steps=_content(kind,p,answer)
            target=KINDS[kind][1]
            choices,idx,why,_removed=_format_learner_five(answer,wrong,rng,target)
            exact,hit=theory_annual_blind.solve(stem,[c["text"] for c in choices])
            if exact!=answer or hit!=idx: continue
            past=bank_corpus.max_similarity(stem,corpus)
            peer=bank_corpus.max_similarity(stem,tuple(peers)) if peers else 0.
            if past>=PAST_THRESHOLD or peer>=PEER_THRESHOLD: continue
            return dict(id=ref,kind=kind,domain=KINDS[kind][0],target=target,stem=stem,svg=_svg(kind),
                choices=choices,answer_id=choices[idx]["id"],answer_index=idx,steps=[*steps,"したがって "+format_choice(answer,target)+"。"],
                distractor_reasons=why,points=5,gates_passed=True,status="candidate",past_score=past,peer_score=peer,
                evidence=dict(independent="exact-forward-response",blind="display-only-unique",rounding="3sf-pairwise-2pct",
                              changed_parameters=sum(x!=y for x,y in zip(p,source,strict=True)),source_answer_changed=True))
        except (ValueError,ArithmeticError):
            continue
    raise ValueError("HOLD: bounded mutation gate exhausted")


def source_as_text(values):
    return list(map(str,values))


def build(mapping,corpus,frame,question_pdf,key_pdf,*,mapping_sha,seed):
    cfg=json.loads(_pin(mapping,mapping_sha))
    if cfg["schema"]!="v25-owner-annual-binding/1" or type(seed)!=int or not 0<=seed<2**64:
        raise ValueError("HOLD: invalid external mapping or seed")
    bank=bank_corpus.load_corpus(corpus,expected_sha256=cfg["corpus_sha256"])
    rows={r["id"]:r for r in (json.loads(t) for t in Path(corpus).read_text().splitlines())}
    fr=json.loads(_pin(frame,cfg["frame_sha256"]))
    _pin(question_pdf,fr["paper"]);_pin(key_pdf,fr["key"])
    if cfg["paper"]!=fr["paper"] or cfg["key"]!=fr["key"] or cfg["date"]!=fr["day"] or fr["subject"]!="theory":
        raise ValueError("HOLD: wrong official frame")
    numbers=[k["number"] for k in fr["questions"]]
    if numbers!=list(range(1,len(numbers)+1)) or len(numbers)<17:
        raise ValueError("HOLD: missing source positions")
    slots=cfg["slots"]
    if [k["number"] for k in slots]!=numbers: raise ValueError("HOLD: incomplete mapping")
    items=[]; holds=[]; peers=[]
    for row,slot in zip(fr["questions"],slots,strict=True):
        n=slot["number"]; ref=f"theory:{cfg['year']}:{cfg['term']}:{n}"
        if ref not in rows or _hash(_pack(rows[ref]))!=slot["projection_sha256"] or row["pages"]!=slot["pages"]:
            raise ValueError("HOLD: source record or page binding changed")
        f=slot["kind"]
        if f in WHY:
            holds.append(dict(number=n,code=f,reason=WHY[f]));continue
        if f not in KINDS or set(slot["params"])!=set(FIELDS[f]) or len(row["parts"])!=1 or row["parts"][0]["number"]!="" or row["parts"][0]["points"]!=5:
            raise ValueError("HOLD: unsupported audited binding or official part")
        src=tuple(_num(slot["params"][k]) for k in FIELDS[f])
        base=_solve(f,src)
        if not _forward(f,src,base):
            raise ValueError("HOLD: source model fails independent forward check")
        # Original official selections are only for validating mapping, never the new blind solver.
        opts=[_num(z) for z in slot["source_choices_si"]]
        if len(opts)!=5 or len(set(opts))!=5: raise ValueError("HOLD: invalid source alternatives")
        dist=[abs(o-base) for o in opts]; nearest=[k+1 for k,z in enumerate(dist) if z==min(dist)]
        if nearest!=[row["parts"][0]["correct"]] or not _source_choice_supported(base,slot["source_choices_si"][nearest[0]-1]):
            raise ValueError("HOLD: mapped source answer mismatch")
        try: part=make_part(f,src,seed,"annual-"+_hash(_pack([ref,seed]))[:16],bank,peers)
        except ValueError as exc:
            holds.append(dict(number=n,code="mutation-gate",reason=str(exc)));continue
        peers.append(part["stem"])
        items.append(dict(number=n,id=part["id"],domain=part["domain"],kind=f,section="A",shared_stem="",parts=[part]))
    return dict(schema="v25-theory-full-exam/1",mode="annual_partial",title="年度別改変模試・検証用部分回",
        year=cfg["year"],term=cfg["term"],session_date=cfg["date"],source_slots=len(slots),seed=seed,
        items=items,holds=holds,hold_counts=dict(Counter(h["code"] for h in holds)),total_points=len(items)*5,
        whole_exam_available=False,source_mapping_sha256=mapping_sha,corpus_sha256=cfg["corpus_sha256"],formal_registrations=0)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("mapping","corpus","frame","question-pdf","key-pdf","output"):
        p.add_argument("--"+k,type=Path,required=True)
    p.add_argument("--mapping-sha",required=True);p.add_argument("--seed",type=int,required=True)
    kw=vars(p.parse_args(argv)); path=kw.pop("output")
    result=build(**kw)
    if path.exists(): raise ValueError("refuse to replace existing output")
    with os.fdopen(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as fh:
        fh.write(_pack(result)+b"\n")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
