"""Build an isolated Power B-pair review, not an approved or disjoint second exam.

Private artifacts are read only against pinned bytes. The optional UI carrier
retains first-form A items solely to exercise the real fixed-frame route.
"""
import argparse
import json
from hashlib import sha256
from copy import deepcopy
from itertools import combinations
from pathlib import Path

from denken3.engine_foundation.bank_corpus import _normalize, load_corpus, max_similarity
from denken3.engine_foundation.power_second_b import generate, solve_visible, isolated_profile
from denken3.engine_foundation.sector_assembly import CORPORA, _sparse
from denken3.engine_foundation.theory_bank import PEER_THRESHOLD
from denken3.engine_foundation.theory_full_exam import _project_choices
from tools.v25_multiform_pilot import aggregate_run, historical_targets, verified_stock
from denken3.engine_foundation.natural_multiform import Stock, shortfall, solve
from tools.v25_natural_original import require, pinned
from tools.v25_power_reuse_audit import _checked_frame, _save_new

EXAM="10dc2141f2d17146176e4151bebf9f2b0b87347adf6a373ccd23205c2ddcbf22"
DRILL="d326c7e220505a6ea9773c415863b371a900588ea0d5879a647d163d923ea95e"
SINGLES="7bf72bb0ab00403d16d2e5254d79996084fb13d6e54e238a4d3b9454bd27f223"


CASES_PIN="d2c1c7ef5a28c08b28277d7cc6299e037162a62a01e566f485a8166fb319cc6e"
BLIND_PIN="9e41a5641670ea4b2185428aef1ef37d85feb0f9352d6f893a0cc94520f0e94c"

def _audit_independent(groups, receipt):
    projected=[dict(text=g["shared_stem"],figure=g["parts"][0]["svg"],
               questions=[dict(text=p["stem"].split("\n")[-1],options=[c["text"] for c in p["choices"]]) for p in g["parts"]]) for g in groups]
    data=(json.dumps(projected,ensure_ascii=False,sort_keys=True)+"\n").encode()
    require(receipt.get("independent_run_no_answer_access") is True and
            receipt.get("learner_blob_sha")==sha256(data).hexdigest(),"reviewed learner artifact changed")
    solutions=receipt.get("solutions",[])
    require(len(solutions)==len(groups) and all(len(pair)==2 for pair in solutions),"missing blind coverage")
    for g,pair in zip(groups,solutions):
        for p,answer in zip(g["parts"],pair):
            require(type(answer.get("choice1")) is int and answer["choice1"]==p["answer_index"]+1,"independent answer differed")
    return sum(map(len,solutions))


def replay(official,original,drill,singles,reference,conditions,blind):
    n,h=CORPORA["power"]
    corpus=load_corpus(official,expected_sha256=h,expected_count=n)
    doc=pinned(original,EXAM)
    active=_checked_frame(doc,"original",h)
    practice=_checked_frame(pinned(drill,DRILL),"practice",h)
    singles=pinned(singles,SINGLES)["items"]
    require(len(singles)==12,"unexpected practice witness")
    known=active+practice+singles
    config=pinned(conditions,CASES_PIN)
    require(config.get("schema")=="power-b2-assignment/v1","unsupported case inputs")
    seed=config["seed"]; new=generate(seed,corpus,config["conditions"])
    require(not _project_choices(new),"CBT projection failure")
    independent=_audit_independent(new,pinned(blind,BLIND_PIN))
    require(not {g["kind"] for g in new} & {g["kind"] for g in known},"occupied family")
    covered={x for g in known for p in g['parts'] for x in (p['id'],p['case_fingerprint'],_normalize(p['stem']))}
    old_text=tuple(p['stem'] for g in known for p in g['parts'])
    new_text=[]
    vs_active=0
    for no,g in enumerate(new,15):
        g["number"]=no
        require(g["dependency"]["basis"]=="exact_unrounded","incorrect link")
        for row in g['parts']:
            before=row['stem']; keys={row['id'],row['case_fingerprint'],_normalize(before)}
            require(not keys&covered, "reused physical or textual case");covered.update(keys)
            near=max_similarity(before,old_text);vs_active=max(near,vs_active)
            require(near<PEER_THRESHOLD,"renamed duplicate of known exam/practice")
            require(solve_visible(before,row['svg'],row['choices'])==row['answer_id'],"post-projection blind disagreement")
            new_text.append(before)
    new_peer=max(max_similarity(s,(t,)) for s,t in combinations(new_text,2))
    require(new_peer<PEER_THRESHOLD,"collision among new fields")
    require(sum(_sparse(g) for g in new)==1,"missing independent sparse calculation")
    for g in new:
        for row in g["parts"]:
            row["gates"]={"independent":"inverse_conservation_and_units",
                "rounded_five":"canonical_3sf_pairwise_separation","past_similarity":"below_threshold",
                "peer_similarity":"below_threshold_frozen_stock","blind":"two_paths_on_displayed_table_and_five",
                "svg":"parsed_visible_condition_table"}
            row["verification"]["separately_sealed_blind_choice"]=True
    stock,conflicts=verified_stock("power",original)
    stock += [Stock(g["id"],g["kind"],"B","C",g["domain"],tuple(p["answer_index"]+1 for p in g["parts"]),_sparse(g)) for g in new]
    targets=historical_targets("power",reference)["matched_reference_pair"]
    # The archived A candidates have their own admission step. Caller combines
    # only its positively accepted rows; this explicit baseline admits none.
    summary={"scope":"three_isolated_dependent_B_families_not_a_second_exam",
             "separate_agent_blind_matches":independent,"new_families":len(new),"blind_unique_after_projection":len(new_text),
             "sparse_verified_new":sum(_sparse(g) for g in new),"official_count":n,
             "max_new_vs_past":max(p["past_score"] for g in new for p in g["parts"]),
             "max_new_vs_active":vs_active,"new_peer":new_peer,
             "existing_practice_checked":{"scheduled":5,"additional_witness":len(singles)},
             "archived_A_additions_in_this_run":0,
             "two_paper":aggregate_run(solve("power",stock,targets,conflicts=conflicts,require_power_sparse=True)),
             "shortfall":shortfall("power",stock,targets,conflicts=conflicts,require_power_sparse=True)}
    # Not an estimated score, production inventory, or second independently shaped sitting.
    ui=deepcopy(doc);ui["title"]="電力・連問３系列の隔離表示確認";ui["items"]=deepcopy(active[:14]+new)
    ui["evidence"]={"scope":"reused_A_for_browser_transport_only_not_form2","new_fields":6}
    summary["display_carrier_only_workload_not_form2"]=isolated_profile(ui)["fixed"]
    return new,summary,ui


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("official","original","drill","singles","reference","conditions","blind","output"):
        p.add_argument("--"+k,type=Path,required=True)
    opts=vars(p.parse_args());out=opts.pop("output")
    rows,summary,ui=replay(**opts)
    for name,data in (("power-b-fields.private.json",rows),("power-b-carrier.private.json",ui),("power-b-summary.json",summary)):
        _save_new(out/name,data)

if __name__=="__main__":
    main()
