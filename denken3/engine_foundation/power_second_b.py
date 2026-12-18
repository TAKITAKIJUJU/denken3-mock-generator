"""Local-only original Power B pairs. The learner must read the displayed condition table.

Finished variants, active banks, corpus, keys, logs and browser images never belong in Git.
The independent solver receives only a prompt, visible vector table and printed options.
"""
from __future__ import annotations
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from html import escape
from itertools import combinations
import json
import math
import random
import re
from xml.etree import ElementTree as ET

import sympy as sp

from .bank_engineering import format_choice, parse_choice, too_close
from .theory_bank import _format_learner_five
from .bank_corpus import max_similarity
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD
from .power_calc import _ureg


@dataclass(frozen=True)
class Design:
    domain: str
    common: str
    headings: tuple
    asks: tuple
    targets: tuple
    skills: tuple


SPECS = {
    "pw_b2_two_load_radial": Design(
        "distribution",
        "表の設備を S―M―T の順に接続した。平衡三相で、M、T の負荷は星形の一定抵抗とし、"
        "各相の線路抵抗だけを考える。電圧はすべて線間実効値である。",
        ("電源 S [kV]", "線路 S―M [Ω/相]", "線路 M―T [Ω/相]", "負荷 M [Ω/相]", "負荷 T [Ω/相]"),
        ("末端側の負荷を接続したまま、中間点 M における線間電圧を求めよ。",
         "(a) の運転状態で、M から先へ流れる電流を考え、末端 T の負荷だけが消費する三相電力を求めよ。"),
        ("vout", "p_w"), ("loaded_midpoint_voltage", "remote_shunt_active_power")),
    "pw_b2_daily_reservoir": Design(
        "hydro",
        "調整池の一日24時間を表の夜間と残りの昼間に分ける。夜間は発電せず、昼間は一定流量で発電する。流入は各時間帯で一定、池の水面積は一定とし、"
        "放流・越流・蒸発はない（発電に使う水を除く）。表の有効落差を一定と近似する。"
        "水の密度は 1000 kg/m³、重力加速度は 9.8 m/s² とする。",
        ("夜間 [h]", "夜間の流入 [m³/s]", "昼間の流入 [m³/s]", "池の水面積 [m²]", "有効落差 [m]", "総合効率 [%]"),
        ("運転を停止している夜間の流入だけで、池の水位はこの時間帯に何 m 上昇するか。",
         "昼間の終了時に池を夜間開始時の水位に戻す。(a) の貯留分と昼間の流入を使うとき、昼間の一定の発電出力はいくらか。"),
        ("length_m","p_w"),("overnight_storage_rise","cyclic_drawdown_generation")),
    "pw_b2_extraction_balance": Design(
        "thermal",
        "抽気式熱電併給設備で、高圧段を出た蒸気の一部を熱供給に使い、残部だけを低圧段に通す。"
        "表の kJ/kg は各点の比エンタルピーである。抽気蒸気はドレン状態まで冷却し、放熱はすべて需要家に届く。漏れと機械損失を無視する。",
        ("主蒸気流量 [kg/s]", "主蒸気 [kJ/kg]", "抽気点 [kJ/kg]", "低圧排気 [kJ/kg]", "ドレン [kJ/kg]",
         "熱需要 [MW]", "発電機効率 [%]"),
        ("熱需要をちょうど賄う抽気量は、主蒸気流量の何倍か。百分率でなく比で答えよ。",
         "(a) の抽気率で高圧・低圧の両段を運転する。二つの軸仕事を合わせて同一の発電機へ渡したとき、発電端の出力はいくらか。"),
        ("gain","p_w"),("extraction_heat_fraction","two_stage_split_generation")),
}


def _hash(x):
    return sha256(json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()).hexdigest()


def figure(labels, values):
    """The table contains the actual data; there are no hidden metadata values."""
    h=34+len(labels)*29
    lines=[f'<svg xmlns="http://www.w3.org/2000/svg" width="300" height="{h}" viewBox="0 0 300 {h}" role="img" aria-label="運転条件表">']
    lines.append('<text x="6" y="19" font-size="15" fill="#182a3a">運転条件</text>')
    for j,(name,value) in enumerate(zip(labels,values)):
        y=47+29*j
        lines += [f'<line x1="5" y1="{y-20}" x2="294" y2="{y-20}" stroke="#708090" stroke-width="1"/>',
                  f'<text x="8" y="{y}" font-size="15" fill="#182a3a">{escape(name)}</text>',
                  f'<text x="287" y="{y}" text-anchor="end" font-size="16" fill="#182a3a">{escape(str(value))}</text>']
    return "".join(lines)+"</svg>"


def _read_table(svg, headings):
    if not isinstance(svg,str) or len(svg)>18000 or "<!" in svg: raise ValueError("HOLD: invalid visible table")
    root=ET.fromstring(svg);ns="{http://www.w3.org/2000/svg}"
    texts=root.findall(ns+"text")
    if root.tag!=ns+"svg" or len(texts)!=1+2*len(headings) or texts[0].text!="運転条件":
        raise ValueError("HOLD: incomplete displayed table")
    values=[]
    for i,name in enumerate(headings):
        label,value=texts[1+2*i:3+2*i]
        if (label.text!=name or value.get("y")!=label.get("y") or not isinstance(value.text,str) or
                not re.fullmatch(r"[1-9]\d{0,5}(?:\.\d{1,3})?",value.text)):
            raise ValueError("HOLD: mislabeled displayed row")
        values.append(value.text)
    # The only supported projection is exactly this table. No overlay, swapped
    # geometry, hidden labels or unparsed decorations can reverse its meaning.
    want=ET.fromstring(figure(headings,values))
    def tree(n):
        return n.tag,dict(n.attrib),(n.text or "").strip(),[tree(c) for c in n]
    if tree(root)!=tree(want): raise ValueError("HOLD: unverified figure geometry")
    return tuple(map(sp.Rational,values))


def _guard(k,p):
    if any(q<=0 for q in p): raise ValueError("HOLD: invalid physical input")
    if k.endswith("reservoir") and not (p[0]<24 and p[-1]<=100):
        raise ValueError("HOLD: invalid daily water cycle")
    if k.endswith("balance") and not (p[1]>p[2]>p[3]>p[4] and p[-1]<=100 and p[0]*(p[2]-p[4])>p[-2]*1000):
        raise ValueError("HOLD: no positive split in both branches")


def _author(k,p):
    U=_ureg()
    if k.endswith("radial"):
        e,r,s,u,v=p
        zm=u*(s+v)/(u+s+v)
        a=e*1000*zm/(r+zm); b=a**2*v/(s+v)**2
        dims=((float(e)*U.kV*float(zm/(r+zm))).to("V").magnitude,
              ((float(a)*U.V)**2*(float(v)*U.ohm)/((float(s+v)*U.ohm)**2)).to("W").magnitude)
        wa=[(e*1000,"送電端と中間点を同一視"),(a*v/(s+v),"末端電圧を選ぶ"),(a/sp.sqrt(3),"相電圧を選ぶ"),
            (a*sp.sqrt(3),"線間換算を重複"),(e*1000-a,"電圧降下を答える")]
        wb=[(b/3,"負荷一相だけを数える"),(3*b,"線間値に三相係数を重複"),
            (a**2/u,"中間点負荷を選ぶ"),(a**2/(s+v),"線路損まで負荷扱い"),
            (a**2/v,"下流線路の電圧降下を無視"),(b+a*a/u,"二負荷の合計を答える")]
        st=(f"下流の合成抵抗は {u} ∥ ({s}＋{v}) Ω。この抵抗と上流 {r} Ω の分圧で M の線間値を求める。",
            f"M の線間電圧を V とすると、末端枝の相電流は V／[√3×({s}＋{v})]。負荷 T の三相電力は 3×相電流²×{v} Ω。")
    elif k.endswith("reservoir"):
        night,qn,qd,area,head,eta=p; day=24-night
        a=qn*night*3600/area; q=qd+area*a/(3600*day); b=9800*q*head*eta/100
        dims=((float(qn)*U.m**3/U.s*float(night)*U.hour/(float(area)*U.m**2)).to("m").magnitude,
              (1000*U.kg/U.m**3*9.8*U.m/U.s**2*float(q)*U.m**3/U.s*float(head)*U.m*float(eta)*U.percent).to("W").magnitude)
        wa=[(a*day/night,"昼間の時間を使う"),(a*24/night,"終日貯留とみなす"),(a*qd/qn,"昼間の流入を使う"),
            (a/3600,"秒への換算を落とす"),(a*(qn+qd)/qn,"二つの流量を足す")]
        wb=[(b*qd/q,"夜の貯留を除く"),(b*(q-qd)/q,"昼の流入を除く"),(b*100/eta,"効率を無視する"),
            (b*day/24,"昼間値でなく日平均にする"),(b*(qd+qn)/q,"異なる継続時間を無視する"),
            (b*(100-eta)/eta,"電気出力でなく変換損失を答える"),(b*(100/eta)**2,"効率で割って軸入力側に戻す")]
        st=(f"夜の貯水量は {qn} m³/s × {night} h × 3600 s/h。水面積 {area} m² で割ると水位差になる。",
            f"昼は {day} h。使用流量は {qd} ＋ 貯水量／({day}×3600) m³/s。これに有効落差 {head} m と効率 {eta}% を使い、水動力を発電出力へ換算する。")
    elif k.endswith("balance"):
        m,h0,h1,h2,hd,heat,eta=p
        a=heat*1000/((h1-hd)*m); high=m*(h0-h1); low=(1-a)*m*(h1-h2)
        b=(high+low)*eta*10
        dims=( (float(heat)*U.MW/(float(h1-hd)*U.kJ/U.kg)/(float(m)*U.kg/U.s)).to("").magnitude,
               ((float(high+low)*U.kW)*(float(eta)*U.percent)).to("W").magnitude )
        wa=[(1-a,"残留率を答える"),(a*(h1-hd)/(h1-h2),"抽気から排気までの落差で割る"),
            (a*(h1-hd)/h1,"ドレンの熱を差し引かない"),(a*(h1-hd)/(h0-hd),"入口の蒸気を全量抽気とする"),
            (a*100,"百分率を答える")]
        wb=[(b*100/eta,"発電機損失を落とす"),(high*eta*10,"高圧段だけを数える"),(low*eta*10,"低圧段だけを数える"),
            (m*(h0-h2)*eta*10,"抽気蒸気も低圧段へ通す"),((1-a)*m*(h0-h2)*eta*10,"高圧段から抽気分を引く")]
        st=(f"抽気 1 kg の供給熱は {h1}−{hd} kJ。熱需要 {heat} MW をこれで割った抽気流量を、主蒸気 {m} kg/s と比較する。",
            f"高圧段は全流量で {h0}−{h1} kJ/kg、低圧段は残留流量で {h1}−{h2} kJ/kg の仕事をする。合計軸出力に {eta}% を掛ける。")
    else: raise ValueError("HOLD: unsupported family")
    for v,d in zip((a,b),dims):
        if not math.isclose(float(v), d,rel_tol=1e-10):raise ValueError("HOLD: unit mismatch")
    return (a,b), [ [(reason,val) for val,reason in w] for w in (wa,wb)],st


def _independent(k,p):
    """Solve unrounded simultaneous conservation equations; no author intermediates."""
    a,b=sp.symbols("a b", real=True)
    if k.endswith("radial"):
        e,r,s,u,v=p
        # Phase nodal analysis, not impedance reduction.
        vm,vt=sp.symbols("vm vt"); volt=e*1000/sp.sqrt(3)
        sol=sp.linsolve([(vm-volt)/r + vm/u + (vm-vt)/s,(vt-vm)/s+vt/v],(vm,vt))
        vm,vt=next(iter(sol));return sp.simplify(sp.sqrt(3)*vm),sp.simplify(3*vt**2/v)
    if k.endswith("reservoir"):
        t,qn,qd,area,head,eta=p; q=sp.Symbol("q")
        eq=[area*a-qn*t*3600,area*a+3600*(24-t)*(qd-q),100*b-9800*head*q*eta]
        a,_,b=next(iter(sp.linsolve(eq,(a,q,b))));return a,b
    if k.endswith("balance"):
        m,h0,h1,h2,hd,heat,eta=p; tail=sp.Symbol("tail")
        eq=[(m-tail)*(h1-hd)-heat*1000,m*(1-a)-tail,
            # Total inlet enthalpy minus the two outlet streams.
            b-10*eta*(m*h0-(m-tail)*h1-tail*h2)]
        a,_,b=next(iter(sp.linsolve(eq,(a,tail,b))));return a,b
    raise ValueError("HOLD: unsupported visible case")


def solve_visible(stem, svg, options):
    for k,spec in SPECS.items():
        for i,question in enumerate(spec.asks):
            if stem!=spec.common+"\n"+question: continue
            p=_read_table(svg,spec.headings);_guard(k,p)
            z=_independent(k,p)[i];target=spec.targets[i]
            if (len(options)!=5 or any(set(c)!={"id","text"} for c in options)
                    or {x['id'] for x in options}!=set("12345")):
                raise ValueError("HOLD: invalid displayed choices")
            labels=[c['text'] for c in options]
            if any(format_choice(parse_choice(t,target),target)!=t for t in labels) or any(
                    too_close(x,y,target) for x,y in combinations(labels,2)):raise ValueError("HOLD: ambiguous options")
            winners=[c["id"] for c in options if c["text"]==format_choice(z,target)]
            if len(winners)!=1:raise ValueError("HOLD: nonunique printed answer")
            return winners[0]
    raise ValueError("HOLD: incomplete displayed conditions")


@lru_cache(maxsize=6)
def grid_certificate(raw):
    """Independent three-bus constant-impedance AC load flow plus sparse residual.

    Resistive shunts consume power proportional to voltage squared. Zero series
    reactance and the in-phase balanced model are explicit learner assumptions.
    """
    import numpy as np
    import pandapower as pp
    from scipy.sparse import issparse
    from scipy.sparse.linalg import splu
    e,r,s,u,v=map(float,raw)
    net=pp.create_empty_network(sn_mva=10)
    buses=[pp.create_bus(net,vn_kv=e) for _ in range(3)]
    pp.create_ext_grid(net,buses[0],vm_pu=1)
    for b1,b2,ohm in ((0,1,r),(1,2,s)):
        pp.create_line_from_parameters(net,buses[b1],buses[b2],length_km=1,
            r_ohm_per_km=ohm,x_ohm_per_km=0,c_nf_per_km=0,max_i_ka=5)
    for index,ohm in ((1,u),(2,v)):
        pp.create_shunt(net,buses[index],q_mvar=0,p_mw=e*e/ohm,vn_kv=e)
    pp.runpp(net,algorithm="nr",numba=False,lightsim2grid=False,init="flat",
             tolerance_mva=1e-11,use_umfpack=False,permc_spec="COLAMD")
    J=net._ppc["internal"]["J"];n=int(net._ppc["iterations"])
    if not net.converged or n<1 or not issparse(J) or net._options["use_umfpack"] is not False:
        raise ValueError("HOLD: no independently solved sparse network")
    rhs=np.eye(J.shape[0]); err=float(np.linalg.norm(J@splu(J.tocsc()).solve(rhs)-rhs,np.inf))
    if not math.isfinite(err) or err>1e-9:raise ValueError("HOLD: sparse residual")
    return (float(net.res_bus.vm_pu.iloc[1]*1000*e),float(net.res_shunt.p_mw.iloc[1]*1e6)), {
        "newton_iterations":n,"sparse_lu_solves":n+1,"final_jacobian_residual_check":True,
        "jacobian_shape":list(J.shape),"residual_inf":err}


def generate(seed,corpus,measurements):
    """Private candidate rows, no course registration. Supply a separately hash-verified corpus."""
    if type(seed)!=int or not 0<=seed<2**64 or not isinstance(corpus,tuple) or len(corpus)!=539:
        raise ValueError("HOLD: unsupported seed/corpus")
    if not isinstance(measurements,dict) or set(measurements)!=set(SPECS):
        raise ValueError("HOLD: missing local measured scenarios")
    groups=[]
    for k,spec in SPECS.items():
        rng=random.Random(int(_hash([k,seed,"b-pilot-v1"])[:16],16))
        cases=measurements[k]
        if not isinstance(cases,list) or not 1<=len(cases)<=8 or any(
            not isinstance(row,list) or len(row)!=len(spec.headings) or
            any(not isinstance(v,(str,int)) or not re.fullmatch(r"[1-9]\d{0,5}(?:\.\d{1,3})?",str(v)) for v in row) for row in cases):
            raise ValueError("HOLD: invalid private scenario")
        raw=tuple(rng.choice(cases));p=tuple(sp.Rational(str(x)) for x in raw);_guard(k,p)
        svg=figure(spec.headings,raw);ans,wrong,working=_author(k,p)
        if any(sp.simplify(x-y)!=0 for x,y in zip(ans,_independent(k,_read_table(svg,spec.headings)))):
            raise ValueError("HOLD: visible equations disagree")
        cert={}
        if k.endswith("radial"):
            check,ev=grid_certificate(raw)
            if not all(math.isclose(float(x),y,rel_tol=2e-9,abs_tol=1e-7) for x,y in zip(ans,check)):
                raise ValueError("HOLD: network solve disagrees")
            cert={"pandapower_NR_SuperLU":ev}
        rows=[]
        for i,ask in enumerate(spec.asks):
            t=spec.targets[i]; z=ans[i];stem=spec.common+"\n"+ask
            opts,ix,reasons,removed=_format_learner_five(z,wrong[i],rng,t)
            if solve_visible(stem,svg,opts)!=opts[ix]["id"]:raise ValueError("HOLD: blind disagrees")
            past=max(max_similarity(text,corpus) for text in (spec.common,ask,stem))
            if past>=PAST_THRESHOLD:raise ValueError("HOLD: past similarity")
            sig=_hash([k,i,raw])
            rows.append(dict(id="b2p-"+sig[:24],kind=k,target=spec.skills[i],skill=spec.skills[i],
                domain=spec.domain,case_fingerprint=sig,points=5,stem=stem,
                choices=opts,answer_id=opts[ix]["id"],answer_index=ix,exact_answer=str(z),
                steps=["表から使う値と単位を確認する。",working[i],f"有効数字3桁では {format_choice(z,t)}。"],
                svg=svg,past_score=past,distractor_reasons=reasons,removed_distractors=removed,
                status="candidate",gates_passed=True,verification={"symbolic_conservation":True,"pint":True,**cert}))
        if max_similarity(rows[0]["stem"],(rows[1]["stem"],))>=PEER_THRESHOLD:raise ValueError("HOLD: within-pair similarity")
        groups.append(dict(id="b2pow-"+_hash([k,raw])[:24],kind=k,family=k,domain=spec.domain,
            section="B",shared_stem=spec.common,source_type="calculation",parts=rows,
            dependency={"from":"a","to":"b","basis":"exact_unrounded","verified":True}))
    return groups


def isolated_work_code(group):
    """Local operation bands; never grant eligibility in the formal supplier."""
    from .workload_calibration import _code
    k=group["kind"]
    if k not in SPECS:
        return _code(group)
    if (group["section"]!="B" or tuple(p.get("target") for p in group["parts"])!=SPECS[k].skills
            or any(p.get("kind")!=k for p in group["parts"])):
        raise ValueError("unreviewed Power dependent task/order")
    return {"pw_b2_two_load_radial":"C3/C2","pw_b2_daily_reservoir":"C2/C3",
            "pw_b2_extraction_balance":"C2/C3"}[k]


def isolated_profile(document):
    from .workload_calibration import _compare_with_code
    return _compare_with_code("power",document,isolated_work_code)
