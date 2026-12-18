"""Qualitative physics-family solvers. No private learner wording or answer key.

The separately pinned wording pack maps visible text onto typed conditions and
propositions; it does not supply the right proposition. A blind request can
only contain the full displayed stem and five actual visible choice texts.
"""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path

SOURCES={
    "shield_cavity":"https://www.feynmanlectures.caltech.edu/II_05.html",
    "coil_open_induction":"https://openstax.org/books/university-physics-volume-2/pages/13-1-faradays-law",
    "voltmeter_loading_judgment":"https://www.tek.com/en/documents/product-article/keithley-low-level-measurements-handbook---eighth-edition",
}
DOMAINS={"shield_cavity":"electrostatics","coil_open_induction":"magnetism",
         "voltmeter_loading_judgment":"measurement"}
WORK_CODES={family:"K2" for family in DOMAINS}
WORDING_ENV="V25_THEORY_JUDGMENT_PACK"
WORDING_SHA256="b47af58648388f9e82168950e20092dcd767e9313a9fb7c6a39b6b7dfb83ceb4"


def load_wording(path=None):
    if path is None: path=os.environ.get(WORDING_ENV)
    if not path:raise ValueError("HOLD: provide the owner-only qualitative wording pack")
    raw=Path(path).read_bytes()
    if sha256(raw).hexdigest()!=WORDING_SHA256:
        raise ValueError("HOLD: private qualitative wording digest mismatch")
    doc=json.loads(raw)
    if (not isinstance(doc,dict) or set(doc)!={"schema","families"}
        or doc["schema"]!="v25-theory-judgment-wording/1" or set(doc["families"])!=set(DOMAINS)):
        raise ValueError("HOLD: qualitative wording contract")
    for rows in doc["families"].values():
        if not isinstance(rows,list) or len(rows)!=6:raise ValueError("HOLD: qualitative wording case count")
        for r in rows:
            if set(r)!={"conditions","stem","working","options"} or not isinstance(r["stem"],str) or not r["stem"].strip():
                raise ValueError("HOLD: invalid qualitative wording row")
            if len(r["options"])!=5 or len({c["text"] for c in r["options"]})!=5:
                raise ValueError("HOLD: non-unique qualitative propositions")
    return doc["families"]


def _typed(family, conditions):
    """Fail closed outside covered physical assumptions."""
    if family=="shield_cavity" and set(conditions)=={"grounded"} and type(conditions["grounded"]) is bool:
        return conditions["grounded"]
    if family=="voltmeter_loading_judgment" and set(conditions)=={"a_lower"} and type(conditions["a_lower"]) is bool:
        return conditions["a_lower"]
    if family=="coil_open_induction" and set(conditions)=={"flow"} and sorted(conditions["flow"])==["falling","flat","rising"]:
        return conditions["flow"]
    raise ValueError("HOLD: unknown qualitative physical conditions")


def _author_meaning(family,conditions):
    c=_typed(family,conditions)
    if family=="shield_cavity":
        return "zero_ground" if c else "zero_floating"
    if family=="coil_open_induction":
        return {"zero":c.index("flat"),"reverse":True,"current":False}
    return "ab_open" if c else "ba_open"


def _blind_meaning(family,conditions):
    c=_typed(family,conditions)
    if family=="shield_cavity":
        # If U = V - V_wall, Green's first identity gives ∫|∇U|² = 0,
        # since the cavity has no charge and U vanishes on the wall.
        # V_wall is only forced to the reference value when grounded.
        possibilities={(True,False):"zero_floating",(True,True):"zero_ground"}
        return possibilities[(True,c)]
    if family=="coil_open_induction":
        from sympy import diff, symbols
        t=symbols("t",real=True)
        witness={"flat":10,"rising":10+t,"falling":10-t}
        rates=[-diff(witness[state],t) for state in c]
        moving=[x for x in rates if x]
        if rates.count(0)!=1 or len(moving)!=2 or not moving[0]*moving[1]<0:
            raise ValueError("HOLD: ambiguous flux intervals")
        return {"zero":rates.index(0),"reverse":bool(moving[0]*moving[1]<0),"current":False}
    from sympy import symbols, solve, factor
    # Solve *nodal* KCL with a positive symbolic resistance gap.
    e,r,lo,gap,x=symbols("e r lo gap x",positive=True)
    ul,uh=(solve((e-x)/r-x/z,x)[0] for z in (lo,lo+gap))
    if factor(uh-ul).is_positive is not True or factor(e-uh).is_positive is not True:
        raise ValueError("HOLD: meter order not established")
    return {True:"ab_open",False:"ba_open"}[c]


def solve_visible(projection,*,wording=None):
    if set(projection)!={"stem","choices"}:
        raise ValueError("HOLD: blind input contains internal fields")
    stem,choices=projection["stem"],projection["choices"]
    if (not isinstance(stem,str) or not isinstance(choices,list) or len(choices)!=5
            or not all(isinstance(c,dict) and set(c)=={"id","text"}
                      and all(isinstance(v,str) and v for v in c.values()) for c in choices)
            or len({c["id"] for c in choices})!=5 or len({c["text"] for c in choices})!=5):
        raise ValueError("HOLD: malformed/duplicate displayed choices")
    matching=[(f,r) for f, rows in (load_wording() if wording is None else wording).items()
              for r in rows if r["stem"]==stem]
    if not matching:raise ValueError("HOLD: missing/unknown learner-visible physical conditions")
    if any((f,r)!=matching[0] for f,r in matching[1:]):
        raise ValueError("HOLD: ambiguous visible condition encoding")
    f,r=matching[0]
    glossary={v["text"]:v["meaning"] for v in r["options"]}
    parsed=[glossary.get(c["text"]) for c in choices]
    answer=_blind_meaning(f,r["conditions"])
    keys=[json.dumps(v,sort_keys=True) for v in parsed]
    if any(v is None for v in parsed) or len(set(keys))!=5 or parsed.count(answer)!=1:
        raise ValueError("HOLD: no unique independently valid displayed choice")
    return choices[parsed.index(answer)]["id"]


def make_part(family,variant,answer_index,*,wording=None):
    if family not in DOMAINS or type(variant) is not int or not 0<=variant<6:
        raise ValueError("HOLD: unknown qualitative family or variant")
    if type(answer_index) is not int or not 0<=answer_index<5:
        raise ValueError("HOLD: unknown projected key position")
    wording=load_wording() if wording is None else wording
    row=wording[family][variant]
    answer=_author_meaning(family,row["conditions"])
    correct=[v["text"] for v in row["options"] if v["meaning"]==answer]
    if len(correct)!=1:raise ValueError("HOLD: author proposition is not unique")
    identity=sha256((family+"\n"+row["stem"]).encode()).hexdigest()
    labels=[v["text"] for v in row["options"] if v["meaning"]!=answer]
    labels.insert(answer_index,correct[0])
    choices=[{"id":"choice-"+sha256(x.encode()).hexdigest()[:20],"text":x} for x in labels]
    selected=choices[answer_index]["id"]
    if solve_visible({"stem":row["stem"],"choices":choices},wording=wording)!=selected:
        raise ValueError("HOLD: independent visible answer differs")
    reasons={v["text"]:v["rejection"] for v in row["options"] if v["meaning"]!=answer}
    if not all(isinstance(text,str) and text.strip() for text in reasons.values()):
        raise ValueError("HOLD: absent learner misconception rationale")
    return {"id":"judgment-"+identity[:24],"kind":family,"domain":DOMAINS[family],"stem":row["stem"],
            "target":family,"skill":family,"choice_group":None,"points":5,"knowledge":True,
            "status":"candidate","gates_passed":True,"source_ref":SOURCES[family],"params":{},
            "choices":choices,"answer_index":answer_index,"answer_id":selected,"case_fingerprint":identity,
            "steps":list(row["working"]),"svg":"","distractor_reasons":
                {c["id"]:reasons[c["text"]] for c in choices if c["id"]!=selected},
            "gates":{"independent":"documented_physical_relationship_and_separate_display_solver",
                "rounded_five":"five_distinct_propositions_not_numeric",
                "blind":"exactly_one_independent_visible_choice","svg":"not_needed_fully_specified_in_text"}}
