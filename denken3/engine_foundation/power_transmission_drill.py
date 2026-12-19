"""Offline gates for five independent overhead-transmission competencies.

Owner-side data supplies the exact learner wording, figures, distractors,
worked solutions and private corpus; none of those are in this module.
"""
from __future__ import annotations
from itertools import combinations
import hashlib
import json
import math
import re
from xml.etree import ElementTree as ET

import sympy as s
from . import sector_assembly as sa
from .bank_corpus import max_similarity
from .bank_engineering import format_choice, too_close
from tools.v25_theory_cbt_svg import project

WAVE, HEAT, CHARGE, SWING, ANGLE = (
    "pdr_wave_first_arrival", "pdr_conductor_thermal_limit", "pdr_overhead_charging_current",
    "pdr_suspension_crosswind", "pdr_transfer_stability_margin")
# Pin binds the reviewed Japanese grammar and semantic order of categorical
# labels, never a specific candidate's values, key or solution.
GRAMMAR_SHA = "5772b8c1fa26c38423a6a30cbdaa1cfa8d8e6d5dabc4b3831b1fafb1a3f195e6"
ARITY = {WAVE:2, HEAT:4, CHARGE:4, SWING:3, ANGLE:4}
QUANTITY = {HEAT:"i_rms_a", CHARGE:"i_rms_a", SWING:"length_m"}
TARGET = {**QUANTITY, WAVE:"wave_relation", ANGLE:"transfer_margin"}
NUMBER = r"([0-9]{1,4}(?:\.[0-9]{1,5})?)"
NS = "{http://www.w3.org/2000/svg}"


def need(ok, why):
    if not ok:
        raise ValueError("HOLD: " + why)


class Visible:
    """Sealed, question-only grammars. The checker never receives the key."""
    def __init__(self, descriptors):
        need(isinstance(descriptors,dict) and descriptors.keys()==ARITY.keys(),"incomplete visible descriptors")
        self.parsers={}; self.categories={}
        for k,arity in ARITY.items():
            fields=descriptors[k]
            need(isinstance(fields,dict) and set(fields)=={"split","labels"},"unexpected descriptor")
            seq=fields["split"]; labels=fields["labels"]
            need(isinstance(seq,list) and len(seq)==arity+1 and all(isinstance(x,str) and x for x in seq),"missing visible premises")
            need(isinstance(labels,list) and len(labels)==len(set(labels))==(5 if k not in QUANTITY else 0)
                 and all(isinstance(x,str) and x for x in labels),"invalid categorical options")
            self.parsers[k]=re.compile(NUMBER.join(map(re.escape,seq)))
            self.categories[k]=tuple(labels)
    @classmethod
    def checked(cls,raw: bytes):
        need(hashlib.sha256(raw).hexdigest()==GRAMMAR_SHA, "unrecognised private grammar")
        return cls(json.loads(raw))
    def parse(self,stem):
        matches=[(k,m.groups()) for k,pat in self.parsers.items() if (m:=pat.fullmatch(stem))]
        need(len(matches)==1,"unrecognised or ambiguous visible physical premise")
        k,strings=matches[0]; v=tuple(map(s.Rational,strings))
        need(all(x>0 for x in v), "nonpositive physical input")
        if k==HEAT:need(v[0]+v[1]>v[2],"no positive heat budget")
        if k==ANGLE:need(v[1]!=v[2],"identical operating states")
        return k,v,strings

    def choose(self,_,view):
        k,v,_=self.parse(view["stem"]); z=physical(k,v)
        choices=view["choices"]; labels=[q["text"] for q in choices]
        need(len(choices)==len(set(labels))==len({q["id"] for q in choices})==5,"non-unique five")
        if k in QUANTITY:
            for x,y in combinations(labels,2):
                need(not too_close(x,y,QUANTITY[k]),"near-equal displayed choices")
            expected=format_choice(z,QUANTITY[k])
        else:
            need(set(labels)==set(self.categories[k]),"unknown or missing judgment")
            expected=self.categories[k][z]
        found=[q["id"] for q in choices if q["text"]==expected]
        need(len(found)==1,"displayed result not unique")
        return found[0]


def physical(k, vals):
    """Solve from boundary, equilibrium, instantaneous charge or phase equations.

    This verifier is independent of the private template generator and accepts
    only exact practical-unit values recovered from the visible premise.
    """
    if k==WAVE:
        a,b=vals
        reflected,passed=s.symbols("reflected passed",real=True)
        sol=s.solve((1+reflected-passed, (1-reflected)/a-passed/b),(reflected,passed))
        g,t=sol[reflected],sol[passed]
        need((g<0 and 0<t<1) or (g>0 and t>1) or (g==0 and t==1),"inconsistent boundary conditions")
        return 0 if g<0 else 1 if g>0 else 2
    if k==HEAT:
        conv,rad,sun,res=vals; i=s.Symbol("I",positive=True)
        roots=s.solve(s.Eq(1000*(conv+rad),res*i*i+1000*sun),i)
        need(len(roots)==1,"no unique thermal equilibrium")
        return roots[0]
    if k==CHARGE:
        f,u,l,c=vals; t=s.Symbol("t",real=True)
        q=c*l/10**6*(s.sqrt(2)*1000*u/s.sqrt(3))*s.sin(2*s.pi*f*t)
        return s.diff(q,t).subs(t,0)/s.sqrt(2)
    if k==SWING:
        length,weight,wind=vals; x,y=s.symbols("displacement vertical",positive=True)
        roots=s.solve((x*x+y*y-length**2,weight*x-wind*y),(x,y))
        need(len(roots)==1,"no unique admissible static equilibrium")
        return roots[0][0]
    if k==ANGLE:
        u,xa,xb,goal=vals; v=u*1000/s.sqrt(3)
        def at_quadrature(x):
            current=(s.I*v-v)/(s.I*x)
            return 3*s.re(v*s.conjugate(current))/10**6
        a,b=at_quadrature(xa),at_quadrature(xb)
        if a==goal or b==goal:return 4
        return 0 if a>goal and b>goal else 1 if a>goal else 2 if b>goal else 3
    raise ValueError("HOLD: unsupported transmission competency")


def figure(k,v,raw,svg):
    """Read back the same sanitised SVG the CBT receives, not author metadata."""
    if k in (HEAT,CHARGE):
        need(svg=="","unexpected figure for text-only item");return
    root=ET.fromstring(project(svg))
    need(root.get("viewBox")=="0 0 288 165" and root.get("role")=="img" and root.find(NS+"title") is not None and bool(root.get("aria-label")),"invalid accessible frame")
    ls=root.findall(NS+"line"); ps=root.findall(NS+"path"); curves=root.findall(NS+"polyline")
    labels=[n.text for n in root.findall(NS+"text")]
    need(all(t and 12<=float(n.get("font-size","0"))<=20 for t,n in zip(labels,root.findall(NS+"text"))),"missing or tiny figure text")
    if k==WAVE:
        need(len(ps)==1 and ps[0].get("d")=="M18 74 H270 M144 60 V84 M36 50 H96 M88 45 L96 50 L88 55"
             and labels==["入射方向","A: "+raw[0]+" Ω","B: "+raw[1]+" Ω"] and len(root)==5,
             "wave direction, labels or junction mismatch")
    elif k==SWING:
        need(len(ls)==2 and len(ps)==1 and len(root)==7 and labels==["無風位置","横風時","連長 "+raw[0]+" m"],
             "suspension labels or shape mismatch")
        attrs=lambda el:tuple(float(el.get(x)) for x in ("x1","y1","x2","y2"))
        ref,wind=map(attrs,ls); x,y,endx,endy=wind; dx,dy=endx-x,endy-y
        need(ref==(120,20,120,102) and (x,y)==(120,20) and min(dx,dy)>0 and
             abs(math.hypot(dx,dy)-82)<.015 and abs(dx*float(v[1])-dy*float(v[2]))<=.006*float(v[1]+v[2]),
             "suspension not in equilibrium or wrong length")
    elif k==ANGLE:
        need(len(curves)==2 and len(ps)==1 and len(ls)==1 and len(root)==11 and "有効電力 [MW]" in labels and "実線 A　破線 B" in labels and
             curves[1].get("stroke-dasharray")=="6 3" and not curves[0].get("stroke-dasharray"),"wrong state curves/axes")
        u,xa,xb,goal=map(float,v); maxima=[u*u/xa,u*u/xb]; scale=max(*maxima,goal)
        for peak,c in zip(maxima,curves):
            pts=[tuple(map(float,p.split(","))) for p in c.get("points").split()]
            need(len(pts)==19 and all(x==37+2*i and abs(y-(120-81*peak/scale*math.sin(math.radians(i))))<=.051 for i,(x,y) in zip(range(0,91,5),pts)),
                 "curve samples disagree with visible physical model")
        l=ls[0];Y=120-81*goal/scale
        need(float(l.get("x1"))==37 and float(l.get("x2"))==220 and abs(float(l.get("y1"))-Y)<.006 and l.get("y1")==l.get("y2")
             and "目標" in labels,"reference line inconsistent with transfer goal")
    else:raise ValueError("HOLD: unexpected figure")


def _occupied(lanes):
    need(isinstance(lanes,dict) and {"first_original","second_original","existing_drills"}<=lanes.keys(),"missing occupied route")
    need(all(isinstance(gs,list) and gs for gs in lanes.values()),"empty occupied route")
    for key in ("first_original","second_original"):
        groups=lanes[key]
        need(len(groups)==17 and len({g["kind"] for g in groups})==17 and
             [g.get("section") for g in groups]==["A"]*14+["B"]*3 and
             all(len(g["parts"])==(1 if i<14 else 2) for i,g in enumerate(groups)),
             "incomplete original exam comparator")
    need(not ({g["kind"] for g in lanes["first_original"]}&{g["kind"] for g in lanes["second_original"]}),"original exams share families")
    occupied=sum(lanes.values(),[])
    need(all(g.get("kind") and g.get("parts") and all(all(p.get(k) for k in ("id","case_fingerprint","stem")) for p in g["parts"]) for g in occupied),"invalid comparator")
    need(not ({g["kind"] for g in occupied}&ARITY.keys()),"occupied transmission family")
    return occupied


def build(corpus, rows, grammar_bytes, occupied):
    # A caller cannot bypass independent confirmation by passing a prechecked flag.
    view=Visible.checked(grammar_bytes)
    need(type(corpus) is tuple and len(corpus)==539,"wrong Power corpus")
    active=_occupied(occupied)
    need(len(rows)==5 and {g["kind"] for g in rows}==ARITY.keys(),"not a complete five-family set")
    for g in rows:
        need(g.get("section")=="A" and g["domain"]=="transmission" and len(g["parts"])==1,"not standalone transmission")
        p,=g["parts"]; k,v,raw=view.parse(p["stem"])
        need(k==g["kind"]==p.get("kind") and p["target"]==TARGET[k] and view.choose(None,p)==p["answer_id"],
             "presentation/competency mismatch")
        need(g["source_type"]==("knowledge" if k==WAVE else "calculation") and g["learning_type"]==("knowledge" if k==WAVE else "mixed" if k==ANGLE else "calculation"),
             "incorrect skill classification")
        figure(k,v,raw,p["svg"])
    prepared=sa.prepare(rows,corpus,"power",view.choose)
    need(not prepared[2] and len(prepared[0])==5,"failed official corpus or displayed projection gate")
    pool=sa._distinct_drill_pool(prepared,{"items":active})
    need(len(pool[0])==5,"occupied identity or near text")
    out=sa.assemble(pool,"power","practice","transmission")
    others=tuple(p["stem"] for g in active for p in g["parts"])
    flat=[p for g in out["items"] for p in g["parts"]]
    for p in flat:
        p["gates"].update(past_similarity="pinned_539_power",peer_similarity="both_originals_and_exercise_lanes")
    out["evidence"].update(canonical_topic="power:送電",compared_slots=len(others),
        reserved_collisions=0,max_reserved_score=max(max_similarity(p["stem"],others) for p in flat),
        new_series=len(ARITY),verified_figures=sum(bool(p["svg"]) for p in flat))
    return out
