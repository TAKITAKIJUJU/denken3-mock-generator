"""Local-only rubric/shape review of an immutable original exam plus one mixed elective.

Requires pinned private official corpus, original, both drill banks, and the
two-reader annotation supplement. Does not select official target years or
mount a Worker. Never writes a catalog, public text, scores or permissions.
"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path

from denken3.engine_foundation.bank_corpus import load_corpus, max_similarity
from denken3.engine_foundation.theory_bank import PAST_THRESHOLD, PEER_THRESHOLD
from denken3.engine_foundation.theory_elective import route_metrics
from denken3.engine_foundation.theory_full_exam import _project_choices
from denken3.engine_foundation.theory_mixed_elective import FAMILY, make_candidate, solve_visible
from denken3.engine_foundation.workload_calibration import compare
from tools.v25_natural_original import class_of, counts, profile_gate


PINS = {
    "official": "77f8a47e190e983c10f0c98cce54e82d723f0422518bcfb4ed2d0cc0466e5440",
    "original": "526708d1bc362194262e61a0889776ed75419419ff19890472264bfe201b9688",
    "practice": "ffc453ea1b3e33172a600cd6be2788a03143d4905a2a9d390abc2e1db2187342",
    "expanded": "b4b620c7e9aec5f73f64a1ec4f01259efcea275b2422b5a9032a1a969076994d",
    "review": "271b431811afa67bf0ee653013e341fde8d73ff997b0681ea81705f06dcb4ad1",
}


def require(ok, why):
    if not ok:
        raise ValueError("HOLD: "+why)


def replay(official, original, practice, expanded, review):
    corpus = load_corpus(official, expected_count=579, expected_sha256=PINS["official"])
    def read(path, name):
        raw = Path(path).read_bytes()
        require(sha256(raw).hexdigest() == PINS[name], name+" digest mismatch")
        return json.loads(raw)
    predecessor = read(original,"original")
    drills = read(practice,"practice")["items"] + read(expanded,"expanded")["items"]
    references = read(review,"review")["independent_two_reviewers"]
    require(len(drills)==35 and len(references)==2,"inventory coverage")
    # Fixed before evaluating any placement or reference; never search seeds for acceptance.
    content = make_candidate(20261218, corpus)
    stem = content["common"]
    qid = "local-shunt-regulator-design-margin-20261218"
    parts = []
    for i,(k,target) in enumerate((("a","additional_load_limit"),("b","regulation_after_load"))):
        part_stem = stem+"\n"+content[k]["stem"]
        parts.append(dict(id=qid+"-"+k,domain="electronics",kind=FAMILY,target=target,
                          case_fingerprint=sha256(part_stem.encode()).hexdigest(),
                          status="candidate",gates_passed=True,stem=part_stem,points=5,
                          choices=deepcopy(content[k]["choices"]),answer_id=content["answer_ids"][i],
                          steps=content["explanation"][i],svg=content["svg"],
                          distractor_reasons=content["distractor_reasons"][i]))
    g = dict(id=qid, number=18,kind=FAMILY,domain="electronics",section="B",choice_group="B",
             shared_stem=stem,source_type="mixed",parts=parts,dependency={"from":"a","to":"b","basis":"shared_design_margin"})
    require(not _project_choices([g]),"CBT projection")
    require(solve_visible(stem,*({"stem":content[k]["stem"],"choices":p["choices"]}
                                  for k,p in zip(("a","b"),parts)))==content["answer_ids"],
            "post-projection blind disagreement")
    doc={k:deepcopy(v) for k,v in predecessor.items() if k!="evidence"}
    doc["items"][-1]=g
    gs=doc["items"];flat=[p for q in gs for p in q["parts"]]
    require(gs[:-1]==predecessor["items"][:-1] and g["domain"]==predecessor["items"][-1]["domain"],
            "unexpected slot or domain change")
    require(all(len({p[k] for p in flat})==22 for k in ("id","case_fingerprint")),"reused subpart identity")
    require(len({q["kind"] for q in gs})==len(gs)==18,"repeated offered family")
    routes={str(i):route_metrics(gs,[i]) for i in (17,18)}
    work={s:r["structural_gate"] for s,r in compare("theory",doc).items()}
    require(set(work.values())=={"REVIEW"},"workload outside reference")
    past=max(max_similarity(p["stem"],corpus) for p in flat)
    peer=max(max_similarity(p["stem"],tuple(q["stem"] for q in flat if q is not p)) for p in flat)
    drill=max(max_similarity(p["stem"],tuple(q["stem"] for q in drills)) for p in parts)
    # Check the underlying family + task, not just the novel display-family name.
    underlying={("zener",p["target"]) for p in parts}
    require(not underlying & {(q["kind"],q["target"]) for q in drills},"same physical model and requested skill")
    require(past<PAST_THRESHOLD and max(peer,drill)<PEER_THRESHOLD,"content overlap")
    a,b=([class_of(q) for q in arr] for arr in (gs[:14],gs[14:]))
    matches={k: profile_gate("theory",a,b,{"A":r["A"],"B":counts(r["B_order"]),
                                            "positions":tuple(r["B_order"])}) for k,r in references.items()}
    require(all(r["state"]=="MATCH" for r in matches.values()),"official type profile")
    receipt=dict(scope="PRIVATE_SANDBOX_REVIEW_NOT_REGISTRATION", changed_offer=18,
                 previous_slots_unchanged=17, official_count=579, practice_count=35,
                 max_past=round(past,4),max_peer=round(peer,4),new_vs_drills=round(drill,4),
                 new_candidate_max_full_and_local=content["official_max"], work=work, routes=routes,
                 selected_source_application=False, empirically_equal_difficulty=False,
                 written_compositional_subgate=matches,reference_frequency_cbt="UNKNOWN",
                 pins=PINS)
    doc["evidence"]=receipt
    return doc,receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in (*PINS,"private-output"): p.add_argument("--"+k,type=Path,required=True)
    args=vars(p.parse_args());out=args.pop("private_output")
    doc,receipt=replay(**args)
    data=(json.dumps(doc,ensure_ascii=False,sort_keys=True,separators=(",",":"))+"\n").encode()
    with os.fdopen(os.open(out,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as dst: dst.write(data)
    print(json.dumps({**receipt,"private_frame_sha256":sha256(data).hexdigest()},sort_keys=True))


if __name__=="__main__":
    main()
