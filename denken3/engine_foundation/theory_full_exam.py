"""Owner-side, fail-closed assembly of a fixed 17-answer-major Theory rehearsal.

This is the requested fixed A14 + compulsory B3 path. It is not a reproduction
of the alternate eighteenth question offered in some official editions. No
registration, publication or network I/O. The local Worker is the authority on
learner choice order; never balance positions that do not survive its contract.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
import argparse
import itertools
import json
import os
from pathlib import Path
import random
import subprocess

from .bank_corpus import load_corpus, max_similarity
from .theory_bank import STAGES, PAST_THRESHOLD, PEER_THRESHOLD, _canonical, _fingerprint

DOMAINS = ("electrostatics", "magnetism", "dc", "ac", "three_phase", "electronics", "measurement")
BASE_BANK_DIGEST = "7e14a183cb8c6f43891e269734c81ea946a4e319534ca0c6702e9c31a746cd11"
CORPUS_DIGEST = "77f8a47e190e983c10f0c98cce54e82d723f0422518bcfb4ed2d0cc0466e5440"
LEGACY_KINDS = {"opamp_inv","opamp_noninv","npn_fixed","npn_divider","zener",
                "parallel_rlc","series_rl_parallel_c","series_rc_parallel_l","parallel_resonance"}


def _group(section, parts):
    common = "" if section == "A" else parts[0]["stem"].split("\n")[0]
    if section == "B" and (len(parts) != 2 or not common or parts[0]["params"] != parts[1]["params"]
                           or parts[0]["target"] == parts[1]["target"]
                           or not all(p["stem"].startswith(common+"\n") for p in parts)):
        raise ValueError("HOLD: B parts do not describe a shared physical instance")
    return dict(id=("major-"+_fingerprint([p["id"] for p in parts])[:20]), section=section,
                domain=parts[0]["domain"],kind=parts[0]["kind"],shared_stem=common,parts=parts)


# These pairs have a transparent physical dependency from a to b, checked
# independently with *unrounded* quantities, not the learner's selected key.
PAIRS = {
    "opamp_inv": ("gain","vout"),
    "opamp_noninv": ("gain","vout"),
    "npn_fixed": ("ib","vce"),
    "npn_divider": ("ib","vce"),
    "parallel_rlc": ("z_ohm","i_rms_a"),
    "series_rl_parallel_c": ("z_ohm","i_rms_a"),
    "series_rc_parallel_l": ("z_ohm","i_rms_a"),
}


def _unrounded_dependency(k, params, result_a):
    import sympy as sp
    p={key:sp.Rational(value) for key,value in params.items()}
    if k.startswith("opamp"):
        return result_a*p["vin"]
    if k.startswith("npn"):
        return p["vcc"]-result_a*(p["beta"]*p["rc"]+(p["beta"]+1)*p.get("re",0))
    return p["v_rms"]/abs(result_a)


def pair_candidates(seed, corpus, *, kinds=None):
    """Individually solve and certify both prompts before either is selectable."""
    import sympy as sp
    from . import bank_ac,bank_electronics
    from .bank_blind import solve_learner_blind
    from .bank_learner import render_learner
    from .bank_svg import render_learner_svg
    from .theory_bank import _format_learner_five,learner_blind_projection

    groups, holds = [], []
    selected = tuple(PAIRS) if kinds is None else tuple(kinds)
    if len(set(selected)) != len(selected) or any(k not in PAIRS for k in selected):
        raise ValueError("HOLD: invalid requested bundle families")
    for k in selected:
        ta,tb=PAIRS[k]
        rng=random.Random(int(_fingerprint(["full/B/1",k,seed])[:16],16))
        engine=bank_electronics if k in bank_electronics.SCHEMA else bank_ac
        domain="electronics" if engine is bank_electronics else "ac"
        try:
            base=engine.make_case(k,rng,0)
            parts=[]; exact=[]
            for i,t in enumerate((ta,tb)):
                case={**base,"target":t}
                a,mutations,steps=engine.author(case)
                if sp.simplify(engine.verify(case)-a)!=0:
                    raise ValueError("independent verifier mismatch")
                options,pos,reasons,removed=_format_learner_five(a,mutations,rng,t)
                p=dict(case,id=f"bundle-{seed}-{k}-{'ab'[i]}",domain=domain,
                       case_fingerprint=_fingerprint(case),stem=render_learner(case),choices=options,
                       answer_index=pos,answer_id=options[pos]["id"],distractor_reasons=reasons,
                       removed_distractors=removed,steps=steps,svg=render_learner_svg(case),
                       exact_answer=str(a),status="candidate",gates_passed=True)
                past=max_similarity(p["stem"],corpus)
                peer=max_similarity(p["stem"],(parts[0]["stem"],)) if i else 0.0
                if past>=PAST_THRESHOLD or peer>=PEER_THRESHOLD:
                    raise ValueError("intra-bundle/past similarity threshold")
                if solve_learner_blind(learner_blind_projection(p))!=p["answer_id"]:
                    raise ValueError("blind disagreement")
                p.update(past_score=past,peer_score=peer,gates=dict(zip(STAGES,
                      ("exact_match","five_separated_3sf","below_threshold","below_threshold",
                       "exactly_one_displayed_choice","schemdraw_generated"))))
                parts.append(p);exact.append(a)
            if sp.simplify(_unrounded_dependency(k,base["params"],exact[0])-exact[1])!=0:
                raise ValueError("exact a-to-b dependency inconsistent")
            g=_group("B",parts);g["dependency"]={"from":"a","to":"b","basis":"exact_unrounded","verified":True}
            groups.append(g)
        except (ArithmeticError,ValueError,TypeError,RuntimeError,KeyError) as e:
            holds.append({"kind":k,"stage":"bundle","reason":str(e)})
    return groups,holds


def _project_choices(groups):
    """Use the exact learner projection used by the existing D (new B) shell."""
    cwd=Path(__file__).resolve().parents[2]
    rows=[p for g in groups for p in g["parts"]]
    script=("import {inspectDisplayLabels as inspect} from './online/contracts.mjs';"
            "let b='';for await(const c of process.stdin)b+=c;"
            "console.log(JSON.stringify(JSON.parse(b).map(v=>{const {permutation,errors}="
            "inspect(v,'D');return {permutation,errors}})));")
    packed=subprocess.run(["node","--input-type=module","-e",script],cwd=cwd,input=json.dumps(
        [[c["text"] for c in p["choices"]] for p in rows]),text=True,capture_output=True,check=True,timeout=20)
    inspect=json.loads(packed.stdout)
    if len(inspect)!=len(rows):
        raise ValueError("HOLD: missing display validation")
    invalid={}
    for p,result in zip(rows,inspect):
        errors=set(result["errors"])-{"E_NUMERIC_ORDER"}
        perm=result["permutation"]
        if errors or sorted(perm)!=list(range(5)):
            invalid[p["id"]]=sorted(errors) or ["bad_permutation"]
            continue
        p["choices"]=[p["choices"][i] for i in perm]
        ids=[r["id"] for r in p["choices"]]
        if len(set(ids))!=5 or p["answer_id"] not in ids:
            raise ValueError("HOLD: unstable choice identities")
        p["answer_index"]=ids.index(p["answer_id"])
    return invalid


def _cp():
    from ortools.sat.python import cp_model as cp
    s=cp.CpSolver();s.parameters.num_search_workers=1;s.parameters.random_seed=0
    s.parameters.max_deterministic_time=5
    return cp,s


def _select(groups, conflicts):
    cp,s=_cp();m=cp.CpModel()
    z=[m.new_bool_var("select_"+str(i)) for i in range(len(groups))]
    for sec,count in (("A",14),("B",3)):
        m.add(sum(v for v,g in zip(z,groups) if g["section"]==sec)==count)
    for d in DOMAINS:
        # At least two problems per sector; no single sector dominates.
        q=sum(v for v,g in zip(z,groups) if g["domain"]==d)
        m.add(q>=2);m.add(q<=4)
    for k in sorted({g["kind"] for g in groups}):
        m.add(sum(v for v,g in zip(z,groups) if g["kind"]==k)<=1)
    for i,j in conflicts:
        m.add(z[i]+z[j]<=1)
    diffs=[]
    for pos in range(5):
        count=sum(v*sum(int(p["answer_index"]==pos) for p in g["parts"]) for v,g in zip(z,groups))
        m.add(count>=3);m.add(count<=5)
        diff=m.new_int_var(0,1,"deviation");m.add_abs_equality(diff,count-4);diffs.append(diff)
    from .workload_calibration import reference_a_knowledge_floor, workload_penalty_terms
    target_k = reference_a_knowledge_floor("theory")
    k_credit = m.new_int_var(0, target_k, "theory_A_mix_credit")
    m.add_min_equality(k_credit, [target_k, sum(v for v, g in zip(z, groups) if g["section"] == "A" and g.get("source_type") == "knowledge")])
    wl_pen = workload_penalty_terms(m, groups, z, "theory", 20)
    m.minimize(1_000_000*sum(diffs) + 200_000*(target_k - k_credit) + 10_000*wl_pen + sum((j+1)*v for j,v in enumerate(z)))
    for _ in range(12):
        status=s.solve(m)
        if status not in (cp.OPTIMAL,cp.FEASIBLE):
            break
        selected=[g for i,g in enumerate(groups) if s.value(z[i])]
        ordered=_order(selected)
        if ordered is not None:
            return ordered,s.status_name(status)
        m.add(sum(z[i] for i in range(len(groups)) if s.value(z[i]))<=16)
    raise ValueError("HOLD: no balanced 17-major frame satisfying display-position policy")


def _order(groups):
    """Constrain final flattened field sequence, including across A/B boundaries."""
    cp,s=_cp();m=cp.CpModel();x={}
    for i,g in enumerate(groups):
        slots=range(14) if g["section"]=="A" else range(14,17)
        for j in slots: x[i,j]=m.new_bool_var(f"major_{i}_{j}")
        m.add_exactly_one(x[i,j] for j in slots)
    for j in range(17):
        m.add_exactly_one(v for (i,k),v in x.items() if k==j)
    seq=[]
    for j in range(17):
        for n in range(1 if j<14 else 2):
            seq.append([sum(v for (i,k),v in x.items() if k==j and groups[i]["parts"][n]["answer_index"]==pos)
                        for pos in range(5)])
    for p in range(5):
        for j in range(18):
            m.add(sum(seq[t][p] for t in range(j,j+3))<=2)
    if s.solve(m) not in (cp.OPTIMAL,cp.FEASIBLE):
        return None
    return [next(groups[i] for (i,k),v in x.items() if k==j and s.value(v)) for j in range(17)]


def assemble_full(groups, corpus):
    """Post-projection gates cover all returned parts; source corpus is private."""
    if not isinstance(corpus,tuple) or len(corpus)!=579:
        raise ValueError("HOLD: need 579 isolated Theory occurrences")
    groups=deepcopy(groups)
    invalid=_project_choices(groups)
    ids=[g["id"] for g in groups]
    if len(set(ids))!=len(ids):
        raise ValueError("HOLD: duplicate major identity")
    skipped=[];eligible=[]
    for g in groups:
        parts=g["parts"]
        try:
            if g["domain"] not in DOMAINS or g["section"] not in ("A","B") or len(parts)!=(1 if g["section"]=="A" else 2):
                raise ValueError("invalid section/domain/part count")
            if g["section"]=="B":
                _group("B",parts)
                if g.get("dependency",{}).get("verified") is not True:
                    raise ValueError("B dependency not certified")
            for p in parts:
                if p["id"] in invalid or p.get("status")!="candidate" or p.get("gates_passed") is not True:
                    raise ValueError("candidate/display gate failed")
                if any(not p.get("gates",{}).get(k) or p["gates"][k]=="HOLD" for k in STAGES):
                    raise ValueError("missing computed gate")
                p["past_score"]=max_similarity(p["stem"],corpus)
                if p["past_score"]>=PAST_THRESHOLD:
                    raise ValueError("past corpus similarity threshold")
            eligible.append(g)
        except (KeyError,ValueError) as e:
            skipped.append(dict(id=g["id"],stage="eligibility",reason=str(e)))
    groups=sorted(eligible,key=lambda g:g["id"])
    conflicts=[]; score_conflicts=0
    for i,j in itertools.combinations(range(len(groups)),2):
        a,b=groups[i]["parts"],groups[j]["parts"]
        overlap=any(x["id"]==y["id"] or x["case_fingerprint"]==y["case_fingerprint"] for x in a for y in b)
        sim=max(max_similarity(x["stem"],tuple(y["stem"] for y in b)) for x in a)
        if sim>=PEER_THRESHOLD: score_conflicts+=1
        if overlap or sim>=PEER_THRESHOLD: conflicts.append((i,j))
    chosen,status=_select(groups,conflicts)
    flat=[p for g in chosen for p in g["parts"]]
    for i,g in enumerate(chosen):g["number"]=i+1
    for p in flat:
        p["peer_score"]=max_similarity(p["stem"],tuple(q["stem"] for q in flat if q is not p))
        if p["peer_score"]>=PEER_THRESHOLD:
            raise ValueError("HOLD: assembled displayed peer collision")
        from .bank_blind import solve_learner_blind
        from .full_family_blind import solve_visible
        blind=solve_learner_blind if p["kind"] in LEGACY_KINDS else solve_visible
        if blind({k:p[k] for k in ("stem","choices")})!=p["answer_id"]:
            raise ValueError("HOLD: installed-form blind disagreement")
        p["points"]=5
    return {"schema":"v25-theory-full-exam/1","mode":"original","title":"理論・本試験再現模試（オリジナル・固定17問）",
        "presentation":"learner","duration_minutes":90,"max_points":100,"items":chosen,"evidence":{
        "cp_sat_status":status,"corpus_count":len(corpus),"past_threshold":PAST_THRESHOLD,"peer_threshold":PEER_THRESHOLD,
        "candidate_majors":len(groups)+len(skipped),"eligible_majors":len(groups),
        "conflicting_pairs":len(conflicts),"peer_conflicting_pairs":score_conflicts,"eligibility_holds":skipped,
        "positions":[p["answer_index"]+1 for p in flat],"position_counts":dict(Counter(str(p["answer_index"]+1) for p in flat)),
        "domain_counts":dict(Counter(g["domain"] for g in chosen)),
        "peer_pair_count":190,"max_past_score":max(p["past_score"] for p in flat),"max_peer_score":max(p["peer_score"] for p in flat),
        "frame":"fixed_17_no_elective_substitution","scope":"isolated_only_not_calibrated_or_registered"}}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--corpus",type=Path,required=True);ap.add_argument("--bank",type=Path,required=True)
    ap.add_argument("--private-output",type=Path,required=True);ap.add_argument("--seed",type=int,default=20261218)
    a=ap.parse_args()
    corpus=load_corpus(a.corpus,expected_sha256=CORPUS_DIGEST)
    raw=a.bank.read_bytes()
    if sha256(raw).hexdigest()!=BASE_BANK_DIGEST:
        ap.error("expected unchanged, previously verified learner bank from 9b9b7da")
    bank=json.loads(raw)
    if bank.get("presentation")!="learner" or bank.get("corpus_sha256")!=CORPUS_DIGEST:
        ap.error("unpinned input or legacy presentation")
    from .full_families import generate_extensions,make_extension
    ext=generate_extensions(a.seed,corpus)
    # A failed attempt is not overwritten. A genuinely new input must pass all
    # gates; keep bounded additional draws for unavailable new fields only.
    ext_holds=[{"kind":p["kind"],"id":p["id"],**p["hold"]} for p in ext if p.get("hold")]
    new_pass=[p for p in ext if p.get("gates_passed") is True]
    for first in tuple(ext):
        if first.get("gates_passed") is True:continue
        for offset in range(1,9):
            retry=make_extension(first["kind"],a.seed+offset,corpus,tuple(x["stem"] for x in new_pass))
            ext.append(retry)
            if retry.get("gates_passed") is True:
                new_pass.append(retry);break
            ext_holds.append({"kind":retry["kind"],"id":retry["id"],**retry["hold"]})
    # Offer a bounded number of independently solved, same-family design
    # alternatives to CP-SAT. A normalized text conflict or shared template
    # makes alternatives mutually exclusive, never extra exam coverage.
    for first in tuple(new_pass):
        for offset in (101,202,303):
            retry=make_extension(first["kind"],a.seed+offset,corpus)
            ext.append(retry)
            if not retry.get("gates_passed"):
                ext_holds.append({"kind":retry["kind"],"id":retry["id"],**retry["hold"]})
    groups=[_group("A",[p]) for p in [*bank["items"],*ext] if p.get("status")=="candidate" and p.get("gates_passed") is True]
    bs,holds=pair_candidates(a.seed,corpus)
    data=assemble_full(groups+bs,corpus)
    data["evidence"].update(bundle_holds=holds,extension_count=len(ext),extension_holds=ext_holds,legacy_gate_holds=bank["hold_count"],corpus_sha256=CORPUS_DIGEST,
                            prior_bank_sha256=BASE_BANK_DIGEST,seed=a.seed)
    with os.fdopen(os.open(a.private_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",encoding="utf8") as f:
        f.write(_canonical(data)+"\n")
    print(json.dumps({k:v for k,v in data["evidence"].items() if k!="positions"},ensure_ascii=False))

if __name__=="__main__":main()
