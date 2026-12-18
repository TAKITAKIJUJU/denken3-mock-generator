"""Owner-side qualitative breadth and no-repeat drill selection, local only."""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha256
from itertools import combinations
import json
import os
from pathlib import Path

from . import theory_judgment
from .bank_assembly import assemble
from .bank_blind import solve_learner_blind
from .bank_corpus import _normalize, load_corpus, max_similarity
from .full_families import make_extension
from .full_family_blind import solve_visible
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD, _canonical
from .theory_elective import route_metrics
from .theory_full_exam import CORPUS_DIGEST, LEGACY_KINDS, _group, _project_choices
from .workload_calibration import compare

EXAM_PIN="152e71c0761208220c2fad0e22f828b20faae9b10ae8634e31c7ffa90092f48a"
BANK_PIN="99b2181fcdd01682b3d6e26939ee3bab633b32396929173886ed805950e929f5"
# One within-domain change per target area. Required and elective B stay pinned
# via immutable input hash and equality after rebuilding all evidence.
REPLACEMENTS={
    "cap_series_voltage":"shield_cavity",
    "motional_emf":"coil_open_induction",
    "voltmeter_multiplier":"voltmeter_loading_judgment",
}


def _blind(p, wording):
    view={"stem":p["stem"],"choices":p["choices"]}
    if p["kind"] in theory_judgment.DOMAINS:return theory_judgment.solve_visible(view,wording=wording)
    return (solve_learner_blind if p["kind"] in LEGACY_KINDS else solve_visible)(view)


def _check_visible(p, wording):
    if (p.get("status")!="candidate" or p.get("gates_passed") is not True
            or _blind(p, wording)!=p["answer_id"] or p["choices"][p["answer_index"]]["id"]!=p["answer_id"]):
        raise ValueError("HOLD: final visible-only answer disagreement")


def _parts(frame):
    return [p for g in frame["items"] for p in g["parts"]]


def _identity(p):
    return {"id":p["id"],"fingerprint":p["case_fingerprint"],"exact_normalized_stem":_normalize(p["stem"])}


def shared_guard(left,right):
    """Check all displayed fields; exact identity + maximum normalized prose similarity."""
    left,right=tuple(left),tuple(right)
    ls,rs=tuple(map(_identity,left)),tuple(map(_identity,right))
    exact={k:len({x[k] for x in ls}&{y[k] for y in rs}) for k in ("id","fingerprint","exact_normalized_stem")}
    highest=max((max_similarity(p["stem"],tuple(x["stem"] for x in right)) for p in left),default=0.0)
    return {"identity_overlap":exact,"pairs":len(left)*len(right),"max_similarity":highest,
            "status":"PASS" if not any(exact.values()) and highest<PEER_THRESHOLD else "HOLD"}


def _install(doc,cards):
    result=deepcopy(doc)
    for g in result["items"]:
        if g["kind"] not in cards:continue
        p=deepcopy(cards.pop(g["kind"]))
        if (g["section"]!="A" or len(g["parts"])!=1 or g["domain"]!=p["domain"]
                or g["parts"][0]["answer_index"]!=p["answer_index"]):
            raise ValueError("HOLD: projected A frame changed")
        g.update(id="major-"+p["id"],kind=p["kind"],parts=[p],source_type="knowledge")
    if cards:raise ValueError("HOLD: unmatched replacement family")
    return result


def _standard_magnetic_substitute(group, peers, corpus, wording):
    """Replace one offered A slot, never relabel an existing task or reorder choices."""
    if (len(corpus) != 579 or group.get("section") != "A" or group.get("kind") != "flux_ramp_emf"
            or group.get("domain") != "magnetism" or len(group["parts"]) != 1
            or group["parts"][0].get("points") != 5):
        raise ValueError("HOLD: incompatible magnetic A slot or corpus")
    # The new skill has two actual physical operations: obtain mutual inductance
    # from coupling, then combine self and mutual terms with the stated polarity.
    # Its author, magnetic-energy reference and visible-only solver are separate.
    candidates = []
    for seed in range(20261218, 20261230):
        part = make_extension("series_aiding_inductance", seed, corpus)
        if part.get("status") == "candidate" and part.get("gates_passed") is True:
            candidates.append(_group("A", [part]))
    invalid = _project_choices(candidates) if candidates else {}
    for candidate in candidates:
        part = candidate["parts"][0]
        if (part["id"] in invalid or part["answer_index"] != group["parts"][0]["answer_index"]
                or shared_guard([part], peers)["status"] != "PASS"):
            continue
        _check_visible(part, wording)
        part["points"] = 5
        return {**group, **candidate, "source_type": "calculation"}
    raise ValueError("HOLD: no independently checked magnetic substitute at original choice position")


def _balance_actual_routes(exam, corpus, wording):
    """The pinned predecessor bypasses the upstream CP search. Audit the actual served frame."""
    before = compare("theory", exam)
    if all(v["structural_gate"] == "REVIEW" for v in before.values()):
        return exam
    # Only the diagnosed excess-basic case is in scope; fail closed on another gap.
    if (set(before) != {"17", "18"} or before["17"]["reasons"] != ["basic_outside_reference"]
            or before["18"]["structural_gate"] != "REVIEW"):
        raise ValueError("HOLD: unsupported formal theory workload gap")
    revised = deepcopy(exam)
    indexes = [i for i, g in enumerate(revised["items"]) if g["kind"] == "flux_ramp_emf"]
    if len(indexes) != 1:
        raise ValueError("HOLD: missing or repeated magnetic A slot")
    i, = indexes
    peers = [p for n,g in enumerate(revised["items"]) if n != i for p in g["parts"]]
    revised["items"][i] = _standard_magnetic_substitute(revised["items"][i], peers, corpus, wording)
    after = compare("theory", revised)
    if any(v["structural_gate"] != "REVIEW" for v in after.values()):
        raise ValueError("HOLD: actual theory workload outside reference after replacement")
    revised["evidence"]["workload_adjustment"] = {
        "slot": i + 1, "old_kind": "flux_ramp_emf", "new_kind": revised["items"][i]["kind"],
        "routes_before": {r: v["structural_gate"] for r,v in before.items()},
        "routes_after": {r: v["structural_gate"] for r,v in after.items()},
        "scope": "structural_only_not_empirical",
    }
    return revised


def broaden(exam, bank, corpus, wording):
    if (exam.get("schema")!="v25-theory-elective-exam/1" or bank.get("presentation")!="learner"
            or bank.get("corpus_sha256")!=CORPUS_DIGEST or len(corpus)!=579):
        raise ValueError("HOLD: unknown mock, bank or corpus")
    old=deepcopy(exam)
    present={g["kind"]:g for g in old["items"] if g["section"]=="A"}
    if len(present)!=14 or not set(REPLACEMENTS)<=present.keys():
        raise ValueError("HOLD: incompatible predecessor A families")
    cards={k:theory_judgment.make_part(v,1,present[k]["parts"][0]["answer_index"],wording=wording) for k,v in REPLACEMENTS.items()}
    if _project_choices([{"parts":list(cards.values())}]):
        raise ValueError("HOLD: judgment choice rejected by CBT projection")
    exam=_balance_actual_routes(_install(old,cards), corpus, wording)
    if [g for g in exam["items"] if g["section"]=="B"]!=[g for g in old["items"] if g["section"]=="B"]:
        raise ValueError("HOLD: changed B questions or slots")
    parts=_parts(exam)
    unmutated_b=[deepcopy(g) for g in exam["items"] if g["section"]=="B"]
    per_exam=[]
    for p in parts:
        _check_visible(p,wording)
        recent=max_similarity(p["stem"],corpus)
        peer=max_similarity(p["stem"],tuple(q["stem"] for q in parts if q is not p))
        if recent>=PAST_THRESHOLD or peer>=PEER_THRESHOLD:
            raise ValueError("HOLD: mock past or internal wording collision")
        per_exam.append((recent,peer))
        if p["kind"] in theory_judgment.DOMAINS:
            p["past_score"],p["peer_score"]=recent,peer
            p["gates"].update(past_similarity="579_pinned_occurrences_below_threshold",
                              peer_similarity="complete_offered_frame_below_threshold")
    if unmutated_b!=[g for g in exam["items"] if g["section"]=="B"]:
        raise ValueError("HOLD: changed B proof content")
    doc_ids=tuple(_identity(p) for p in parts)
    if any(len({i[k] for i in doc_ids})!=len(parts) for k in doc_ids[0]):
        raise ValueError("HOLD: duplicate mock identity/normalized wording")
    for field in (17,18):
        if route_metrics(exam["items"],[field])!=route_metrics(old["items"],[field]):
            raise ValueError("HOLD: assessment route metrics changed")
    remaining=[];removed={}
    for original in bank["items"]:
        if original.get("gates_passed") is not True or original.get("status")!="candidate":continue
        if shared_guard([original],parts)["status"]!="PASS":
            removed[original["id"]]="cross_mode_case_or_wording"
        else: remaining.append(deepcopy(original))
    rejected=_project_choices([{"parts":remaining}])
    for p in remaining:
        if p["id"] in rejected:
            removed[p["id"]]="projected_display"
            continue
        _check_visible(p,wording)
        if max_similarity(p["stem"],corpus)>=PAST_THRESHOLD:
            raise ValueError("HOLD: drilled item no longer passes pinned-corpus gate")
    retained=[p for p in remaining if p["id"] not in removed]
    compilation=assemble(retained)
    if compilation.get("status")!="PASS":
        raise ValueError("HOLD: no complete non-overlapping 5+5 drill assignment: "+str(compilation.get("reason")))
    selected={i for ids in compilation["sets"].values() for i in ids}
    items=[p for p in retained if p["id"] in selected]
    if len(items)!=10 or not all(shared_guard([p],[q])["status"]=="PASS" for p,q in combinations(items,2)):
        raise ValueError("HOLD: repeated drill identity or wording")
    vs_mock=shared_guard(items,parts)
    ac_ee=shared_guard([p for p in items if p["domain"]=="ac"],[p for p in items if p["domain"]=="electronics"])
    if {vs_mock["status"],ac_ee["status"]}!={"PASS"}:raise ValueError("HOLD: final cross-mode repeat")
    exam["evidence"].update(breadth={"knowledge_major_count_added":3,"cross_mode":vs_mock,
        "independent_source_ref_count":len(theory_judgment.SOURCES),"official_knowledge_workload_not_empirical":True,
        "review_bundles_unchanged":True},max_past_score=max(x[0] for x in per_exam),
        max_peer_score=max(x[1] for x in per_exam))
    drill={"schema_version":bank["schema_version"],"presentation":"learner","subject":"theory",
           "mode":"practice","items":items,"compilation":compilation,"corpus_count":len(corpus),"corpus_sha256":CORPUS_DIGEST,
           "separation":{"mock":vs_mock,"practice_ac_vs_electronics":ac_ee,
                         "excluded_before_cp_sat":len(removed),"scope":"isolated_not_registered_or_approved"}}
    return exam,drill


def _read(path,pin):
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=pin: raise ValueError("HOLD: verified local input digest mismatch")
    return json.loads(raw)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for flag in ("--mock","--drill-bank","--corpus","--new-private-dir"):
        ap.add_argument(flag,type=Path,required=True)
    ap.add_argument("--wording",type=Path)
    args=ap.parse_args()
    exam,drill=broaden(_read(args.mock,EXAM_PIN),_read(args.drill_bank,BANK_PIN),
                      load_corpus(args.corpus,expected_sha256=CORPUS_DIGEST),theory_judgment.load_wording(args.wording))
    args.new_private_dir.mkdir(mode=0o700)
    for name,data in (("theory-exam.private.json",exam),("theory-practice.private.json",drill)):
        with os.fdopen(os.open(args.new_private_dir/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",encoding="utf8") as f:
            f.write(_canonical(data)+"\n")
    print(json.dumps({"exam":exam["evidence"]["breadth"],"drill":drill["separation"]},ensure_ascii=False))


if __name__=="__main__":main()
