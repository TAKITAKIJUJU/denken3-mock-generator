"""Extend the isolated original Theory mock with a second, genuinely distinct elective.

This is an owner-side assembler only. It cannot register, release, grade or
publish. Its output is a private intermediate, NOT ready for direct learner
use: next apply practical_projection.project_document and use that projected
document as the isolated CBT adapter input (before pinning serving hashes).
The existing CBT's grade/selection contract remains authoritative.
"""
from __future__ import annotations

import argparse
from collections import Counter
from copy import deepcopy
from hashlib import sha256
from itertools import groupby
import json
import os
from pathlib import Path

from .bank_corpus import load_corpus, max_similarity
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD, STAGES, _canonical
from .theory_full_exam import CORPUS_DIGEST, DOMAINS, PAIRS, _project_choices, pair_candidates

BASE_SHA256 = "53e79c8266b795f023070f066b2bc57ebc8d67446e3332609aeb01b60ed7ce8f"
# Public format only: no exam text, diagrams, answers or keys.
FORMAT_SOURCES = {
    "cbt_format": "https://www.shiken.or.jp/shiken/cbt/",
    "r8_upper_election": "https://www.shiken.or.jp/chief/upload/20260830_ch_third_q01.pdf#page=3",
    "r8_upper_points": "https://www.shiken.or.jp/chief/upload/20260830_ch_third_a01.pdf",
}


def scored_majors(items, selection):
    """Project one full-credit path, never return both electives or substitute silently."""
    if (not isinstance(selection,(tuple,list)) or len(selection)!=1 or
        type(selection[0]) is not int or selection[0] not in (17,18)):
        raise ValueError("HOLD: select exactly one of Q17 and Q18")
    if [item.get("number") for item in items] != list(range(1,19)):
        raise ValueError("HOLD: missing or displaced offered slot")
    for i,g in enumerate(items,1):
        group = "B" if i>=17 else None
        if ("choice_group" not in g or g["choice_group"] != group or g.get("section")!=("A" if i<=14 else "B")
            or len(g.get("parts",[])) != (1 if i<=14 else 2) or any(type(p.get("points")) is not int or p["points"]!=5 for p in g["parts"])):
            raise ValueError("HOLD: section, points or elective-group drift")
    return [g for g in items if g["number"]<=16 or g["number"]==selection[0]]


def route_metrics(items, selection):
    groups=scored_majors(items,selection)
    fields=[p for g in groups for p in g["parts"]]
    positions=[p["answer_index"]+1 for p in fields]
    counts=[positions.count(i) for i in range(1,6)]
    run=max(len(list(group)) for _,group in groupby(positions))
    domains=Counter(g["domain"] for g in groups)
    if (len(fields)!=20 or len(set(g["kind"] for g in groups))!=17 or set(domains)!=set(DOMAINS)
            or min(domains.values())<2 or max(domains.values())>4):
        raise ValueError("HOLD: field count or domain balance on scored path")
    if min(counts)<3 or max(counts)>5 or run>2:
        raise ValueError("HOLD: displayed positions imbalanced on scored path")
    return {"scored_majors":len(groups),"scored_fields":len(fields),"points":sum(p["points"] for p in fields),
            "domain_counts":dict(domains),"position_counts":counts,"longest_position_run":run}


def _check_new_group(g, items, corpus):
    from .bank_blind import solve_learner_blind
    from .bank_engineering import too_close
    all_parts=[p for x in items for p in x["parts"]]
    if (g.get("section")!="B" or g.get("kind") in {x["kind"] for x in items} or
        g.get("dependency")!={"from":"a","to":"b","basis":"exact_unrounded","verified":True} or
        len(g.get("parts",[]))!=2 or g["id"] in {x["id"] for x in items}):
        raise ValueError("HOLD: duplicate/unverified B family or dependency")
    parts=g["parts"]
    if (g["kind"] not in PAIRS or tuple(p["target"] for p in parts)!=PAIRS[g["kind"]]
            or parts[0]["params"]!=parts[1]["params"] or not g.get("shared_stem")
            or not all(p["stem"].startswith(g["shared_stem"]+"\n") for p in parts)):
        raise ValueError("HOLD: unshared or inconsistent subparts")
    all_parts+=parts
    for attr in ("id","case_fingerprint"):
        if len({p[attr] for p in all_parts})!=len(all_parts):
            raise ValueError("HOLD: repeated subpart identity")
    for p in parts:
        if (p["kind"]!=g["kind"] or p["domain"]!=g["domain"] or p.get("status")!="candidate"
            or p.get("gates_passed") is not True or any(not p.get("gates",{}).get(k) or p["gates"][k]=="HOLD" for k in STAGES)):
            raise ValueError("HOLD: incomplete candidate gates")
        if len(p["choices"])!=5 or p["choices"][p["answer_index"]]["id"]!=p["answer_id"]:
            raise ValueError("HOLD: incorrect projected key")
        for i,c in enumerate(p["choices"]):
            for other in p["choices"][i+1:]:
                if too_close(c["text"],other["text"],p["target"]):
                    raise ValueError("HOLD: displayed choices collide")
        if solve_learner_blind({"stem":p["stem"],"choices":p["choices"]})!=p["answer_id"]:
            raise ValueError("HOLD: final visible-only solver disagreement")
        p["past_score"]=max_similarity(p["stem"],corpus)
        p["peer_score"]=max_similarity(p["stem"],tuple(q["stem"] for q in all_parts if q is not p))
        if p["past_score"]>=PAST_THRESHOLD or p["peer_score"]>=PEER_THRESHOLD:
            raise ValueError("HOLD: elective past/peer guard")
        p["points"]=5


def _elective_order(source, extra):
    """Offer distinct curriculum domains; never relabel the immutable older attempt."""
    # This is a new isolated version. Try the old Q17 first, then move at
    # most one existing B pair (intact) to Q17. Keep A slots untouched.
    for i in (16,15,14):
        if source[i]["domain"]==extra["domain"]:
            continue
        items=[deepcopy(g) for g in source]
        items[i], items[16] = items[16], items[i]
        items.append(deepcopy(extra))
        for n,g in enumerate(items,1):
            g["number"]=n
            g["choice_group"]="B" if n>=17 else None
        try:
            metrics={str(n):route_metrics(items,[n]) for n in (17,18)}
        except ValueError:
            continue
        return items,metrics,i+1
    raise ValueError("HOLD: no distinct-domain balanced elective pair")


def extend_verified_frame(base, corpus, seed):
    """Re-use all preverified items. Generate only a missing paired family."""
    if (len(corpus)!=579 or base.get("schema")!="v25-theory-full-exam/1" or base.get("mode")!="original"
            or base.get("max_points")!=100 or base.get("duration_minutes")!=90 or
            [g["number"] for g in base["items"]]!=list(range(1,18))):
        raise ValueError("HOLD: invalid predecessor frame/corpus")
    source=deepcopy(base["items"])
    for g in source: g["choice_group"]="B" if g["number"]==17 else None
    suitable=sorted(set(PAIRS)-{g["kind"] for g in source})
    rejected=[]
    for offset in range(8):
        candidates,held=pair_candidates(seed+offset,corpus,kinds=suitable)
        rejected.extend(held)
        invalid=_project_choices(candidates) if candidates else {}
        for extra in candidates:
            try:
                if any(p["id"] in invalid for p in extra["parts"]):
                    raise ValueError("HOLD: rejected by real CBT display projection")
                _check_new_group(extra,source,corpus)
                items,routes,old_number=_elective_order(source,extra)
            except ValueError as err:
                rejected.append({"kind":extra["kind"],"stage":"elective","reason":str(err)})
                continue
            # Do not retain the predecessor's unqualified 17-major statistics.
            flat=[p for g in items for p in g["parts"]]
            for p in flat:
                p["peer_score"]=max_similarity(p["stem"],tuple(q["stem"] for q in flat if q is not p))
                if p["peer_score"]>=PEER_THRESHOLD: raise ValueError("HOLD: final peer guard")
            return {**{k:v for k,v in base.items() if k not in ("evidence","items","title")},
                    "schema":"v25-theory-elective-exam/1","title":"理論・本試験再現模試（オリジナル）",
                    "selection":{"group":"B","offered":[17,18],"select":1},"items":items,
                    "evidence":{"scope":"isolated_only_not_calibrated_or_registered","official_format":FORMAT_SOURCES,
                        "frame":"offered_18_scored_17","offered_majors":18,"offered_fields":len(flat),
                        "eligible_routes":routes,"previous_number_of_new_q17":old_number,"frame_base_sha256":BASE_SHA256,"corpus_sha256":CORPUS_DIGEST,
                        "corpus_count":len(corpus),"peer_pair_count":len(flat)*(len(flat)-1)//2,
                        "max_past_score":max(p["past_score"] for p in flat),
                        "max_peer_score":max(p["peer_score"] for p in flat),
                        "seed":seed,"accepted_seed":seed+offset,"held":rejected}}
    raise ValueError("HOLD: no independent, gated, balanced Q18 alternative")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for flag in ("--base","--corpus","--private-output"): ap.add_argument(flag,type=Path,required=True)
    ap.add_argument("--seed",type=int,default=20261218)
    args=ap.parse_args()
    raw=args.base.read_bytes()
    if sha256(raw).hexdigest()!=BASE_SHA256: ap.error("unrecognized isolated predecessor bytes")
    corpus=load_corpus(args.corpus,expected_sha256=CORPUS_DIGEST)
    doc=extend_verified_frame(json.loads(raw),corpus,args.seed)
    with os.fdopen(os.open(args.private_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",encoding="utf-8") as f:
        f.write(_canonical(doc)+"\n")
    print(json.dumps(doc["evidence"],ensure_ascii=False))


if __name__=="__main__":
    main()
