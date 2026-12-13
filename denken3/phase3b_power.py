"""Second-pass Power: two synthetic full frames, unapproved and offline only."""
from collections import Counter
from itertools import groupby
from pathlib import Path
from typing import Literal

from . import phase3_power as previous
from . import phase3b_power_numeric as calc
from . import phase3b_power_knowledge as facts
from .exam import ENV, VerifiedItem, public_item
from .display_choices import numeric_draft, projection_checks
from .job import file_digest
from .models import Model, ID, Item, canonical, digest, hashes
from .phase3_source import R7_POWER
from .power import TOPICS
from .theory.similarity import compare

# Header p.4 (A), p.18 (B); all twenty mandatory cells checked against
# the electricity column of the combined answer table p.1. No actual keys.
REFERENCE={
    "paper":"567aac1df6dc0c0950d04e90a1ad03231427c518eede92559effe01e2b97a2c9",
    "points":"76fd3715ed487d19a56b387fb402de20ee09474e9fa55b0413f9037b96af06c9",
    "rules":"febc0c8bb3041f8fc6362044768466617c7e5f045ba94c5aeb79961671e7b4b3",
}
SLOTS={
    "C":("hydro-net-head","steam-fuel-input","steam-path","pwr-heat-path",
         "pv-constant-voltage","p3-substation-interlock","tap-ratio-choice",
         "transmission-phase-loss","line-hardware","cable-layers","cable-charge-current",
         "p3-feeder-permit","feeder-load-allocation","material-temperature-calibration",
         "hydro-pumped-cycle","substation-transformer-resistance","radial-split"),
    "D":("p3-hydro-duty","turbine-controls","steam-extraction","steam-cleaning",
         "bwr-water","wind-limit","p3-transformer-hysteresis","p3-line-uprate",
         "line-parallel","cable-insulation","p3-feeder-path","hydro-sharing","wire-materials",
         "rod-stretch","steam-net","cable-reactor","loss-budget"),
}


class Block(Model):
    number: int
    key: ID
    item: Item
    svg: str
    route: Literal["single","linked","independent"]
    basis: dict
    evidence: dict
    hashes: dict[str,str]


class Frame(Model):
    seed: int
    mode: Literal["C","D"]
    rules: dict
    reference: dict
    blocks: list[Block]
    state: Literal["HOLD"]="HOLD"


def _deps():
    return digest([previous._dependencies(),*[file_digest(Path(m.__file__)) for m in (facts,calc)],
                   file_digest(Path(__file__)),file_digest(Path(__file__).with_name("phase3_source.py"))])


def _make(key,seed,original=False):
    if key in previous._NUMERIC:
        return previous._numeric_item(key,seed,(5,),original)
    if key in previous._KNOWLEDGE:
        return previous._equipment_item(key,seed,(5,),original)
    if key in facts.MODELS:
        return facts.make(key,seed,original)
    return calc.make(key,seed,original)


def _audit(key,item,svg):
    if key in previous._NUMERIC or key in previous._KNOWLEDGE:
        return previous._solve(key,item,svg)
    if key in facts.MODELS:
        return facts.check(key,item,svg)
    return calc.check(key,item,svg)


def _block(mode,n,key,seed,dep):
    item,svg=_make(key,seed)
    if mode == "D":
        item = numeric_draft(item)
    proof=_audit(key,item,svg)
    route=proof.get("dependency","single")
    basis={"mode":mode,"kind":"synthetic-only","slot":n,"code":dep,"source":"unapproved"}
    if mode=="C":
        old,fig=_make(key,0,True)
        prior=_audit(key,old,fig)
        rel=compare(old,item)
        changed=old.stem!=item.stem
        choices_changed={c.text for c in old.parts[0].choices}!={c.text for c in item.parts[0].choices}
        if (not(changed or choices_changed) or rel["class"]!="variant" or not rel["thinking_path"]
                or not rel["same_targets"] or old.topic!=item.topic or old.section!=item.section):
            raise ValueError("not a changed synthetic source")
        basis.update(origin=digest([old.model_dump(mode="json"),fig,prior]),relation=rel,
                     change="conditions" if changed else "equipment-claim")
    else:
        basis.update(novelty="needs_independent_comparison")
    item.source_refs=[f"offline-power-{mode.lower()}:{n}:{digest(basis)}"]
    contract={"basis":basis,"reference":REFERENCE,"rules":R7_POWER.rules(),"proof":proof}
    return Block(number=n,key=key,item=item,svg=svg,route=route,basis=basis,evidence=proof,
                 hashes=hashes(item,[svg,""],contract))


def power_frame(mode,seed=0):
    if mode not in SLOTS or type(seed)!=int or not 0<=seed<2**32:
        raise ValueError("unsupported mode or seed")
    dep=_deps()
    return Frame(mode=mode,seed=seed,rules=R7_POWER.rules(),reference=REFERENCE.copy(),
                 blocks=[_block(mode,n,k,seed,dep) for n,k in enumerate(SLOTS[mode],1)])


def verify_power_frame(frame):
    frame=Frame.model_validate(frame.model_dump())
    if (digest(frame.rules)!=REFERENCE["rules"] or frame.reference!=REFERENCE
            or frame.rules!=R7_POWER.rules() or frame.rules["profile"]["minutes"]!=90
            or len(frame.blocks)!=17 or not 0<=frame.seed<2**32):
        raise ValueError("wrong frame, rules, award or time")
    keyset=SLOTS[frame.mode]
    dep=_deps()
    positions=[]; coverage={}; routes=Counter(); skills=set(); steps=0
    for n,(b,key,slot) in enumerate(zip(frame.blocks,keyset,frame.rules["slots"],strict=True),1):
        item=b.item
        if (b.number!=n or b.key!=key or item.family!=key or item.subject!="power"
                or slot["number"]!=str(n) or slot["group"] is not None or item.section!=slot["section"]
                or [p.points for p in item.parts]!=slot["points"]
                or item.topic not in TOPICS or item.objective in skills):
            raise ValueError("slot order, family, score or route")
        skills.add(item.objective)
        _audit(key,item,b.svg)
        if canonical(b.model_dump(mode="json"))!=canonical(_block(frame.mode,n,key,frame.seed,dep).model_dump(mode="json")):
            raise ValueError("source, explanation, evidence, components or recipe differs")
        routes[b.route]+=1
        label=TOPICS[item.topic]
        coverage.setdefault(label,[]).append(f"{item.section}:{item.kind}:{b.route}")
        for part in item.parts:
            positions.append(next(i for i,c in enumerate(part.choices) if c.id==part.answer))
            steps+=len(part.explanation)
    if (len(positions)!=20 or sum(p.points for b in frame.blocks for p in b.item.parts)!=100
            or routes!={"single":14,"linked":2,"independent":1} or set(coverage)!=set(TOPICS.values())):
        raise ValueError("incomplete synthetic frame")
    warnings=[]
    if any(len(list(group))>=3 for _,group in groupby(positions)):
        warnings.append("W_ANSWER_POSITION_RUN")
    if any(count>=4 and count*5>len(positions)*2 for count in Counter(positions).values()):
        warnings.append("W_ANSWER_POSITION_CONCENTRATION")
    return {"mode":frame.mode,"state":"HOLD","synthetic_complete":True,"blocks":17,"targets":20,
            "minutes":90,"maximum":100,"required_B":3,"optional_B":0,"coverage":coverage,
            "skills":len(skills),"routes":dict(routes),"position_warnings":warnings,"topics":len(coverage),
            "diagrams":sum(bool(b.svg) for b in frame.blocks),"choices_checked":5*len(positions),
            "expert_approvals":0,"released":0,"official_full_matches":0,
            "difficulty":"proxy_only","frame_hash":digest(frame.model_dump(mode="json"))}


def score(frame,indices):
    """Pure local answer-order audit. Each mandatory subpart scores independently."""
    verify_power_frame(frame)
    if not isinstance(indices,(tuple,list)) or len(indices)!=20 or any(
            i is not None and (type(i)!=int or not 1<=i<=5) for i in indices):
        raise ValueError("expected all mandatory cells, including blanks")
    return sum(p.points for p,i in zip((p for b in frame.blocks for p in b.item.parts),indices,strict=True)
               if i is not None and p.choices[i-1].id==p.answer)


def _pack(frame):
    report=verify_power_frame(frame)
    rows=[]
    report["display_checks"] = []
    for b in frame.blocks:
        view=public_item(VerifiedItem(b.item,{"figure":b.svg}))
        report["display_checks"].extend(projection_checks(b.item, view, frame.mode))
        rows.append({"number":f"Q{b.number}", "hash":digest(b.hashes),
                     **{k:view[k] for k in ("stem","figure","parts")}})
    html=ENV.get_template("blind.html.j2").render(questions=rows)
    html=html.replace("</h1>","</h1><p>電力・隔離用合成回。90分・全問必答。A各5点、Bは(a)(b)各5点。</p>",1)
    return html,{"frame":frame.model_dump(mode="json"),"report":report,"blind_hash":digest(html)}


def power_packs(seed=0):
    pairs={m:_pack(power_frame(m,seed)) for m in SLOTS}
    return ({m:v[0] for m,v in pairs.items()},{m:v[1] for m,v in pairs.items()})


def power_summary(seed=0):
    return _power_summary(seed, {m:verify_power_frame(power_frame(m,seed)) for m in SLOTS})


def _power_summary(seed, reports):
    """Projection only. Display details stay in the private pack itself."""
    return {"status":"HOLD","subject":"power","seed":seed,
            "reports":{m:{k:v for k,v in reports[m].items() if k != "display_checks"} for m in SLOTS},
            "synthetic_complete":2,"real_complete":0,"approved":0,"released":0}
