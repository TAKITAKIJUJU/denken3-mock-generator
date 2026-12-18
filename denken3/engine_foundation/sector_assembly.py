"""Local-only OR-Tools selection of gated Power/Law drill and original frames.

No catalog, registration, answers from past papers, or outbound requests. The CLI
accepts privately reconstructed *question-only* corpus inputs and calls trusted
in-process generators. There is no input switch to mark a raw bank as approved.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from itertools import combinations, groupby
import json
import math
import os
import unicodedata
from pathlib import Path

from .bank_corpus import load_corpus, max_similarity
from .theory_bank import PAST_THRESHOLD, PEER_THRESHOLD
from .theory_full_exam import _cp, _project_choices

FRAME = {
    "power": ((5,) * 14, ((5, 5), (5, 5), (5, 5)), 90,
              ("hydro", "thermal", "substation", "transmission", "distribution", "protection")),
    "law": ((6,) * 10, ((6, 7), (6, 7), (7, 7)), 65,
            ("statutes", "technical_standards", "facility_management")),
}
SUBJECT = {"power": "電力", "law": "法規"}
TITLES = {"distribution": "配電", "hydro": "水力", "thermal": "火力", "substation": "変電",
          "transmission": "送電", "protection": "保護・調相", "facility_management": "電気施設管理",
          "statutes": "電気関係法規", "technical_standards": "技術基準・解釈"}
CORPORA = {
    "power": (539, "0fd2a7a68256c1b609bb8ab86123f71852851ab324c395601bbb45d087ada353"),
    "law": (310, "98398d507f9dc006fccb0a5dd753c5163d05ea1f8837b2b2d760caa50fbd493e"),
}
OFFICIAL_SCORE = "https://www.shiken.or.jp/chief/upload/20260830_ch_third_a01.pdf"
STAGES = ("independent", "rounded_five", "past_similarity", "peer_similarity", "blind", "svg")


def _require(test, reason):
    if not test:
        raise ValueError("HOLD: " + reason)


def _stems(g):
    return tuple(p["stem"] for p in g["parts"])


def _tokens(g):
    return {p[k] for p in g["parts"] for k in ("id", "case_fingerprint")}


def _sparse(group):
    def certified(p):
        ev=p.get("verification",{}).get("pandapower_NR_SuperLU") or {}
        return (ev.get("sparse_lu_solves",0)>0 and ev.get("newton_iterations",0)>0
                and ev.get("final_jacobian_residual_check") is True)
    return any(certified(p) for p in group["parts"])


def _choose(groups, conflicts, subject, mode, domain=None, *, reserve_knowledge=False):
    """Exact original key-position histogram in the *rendered* order, no swaps."""
    a, b, _, domains = FRAME[subject]
    full = mode == "original"
    _require(full or (mode == "practice" and domain in domains), "unknown mode or drill field")
    ca, cb = (len(a), len(b)) if full else (5, 0)
    nf = ca + cb * 2
    cp, solver = _cp()
    model = cp.CpModel()
    z = [model.new_bool_var(f"row_{i}") for i in range(len(groups))]
    for sec, count in (("A", ca), ("B", cb)):
        model.add(sum(v for g, v in zip(groups, z) if g["section"] == sec) == count)
    by_kind = defaultdict(list)
    by_domain = defaultdict(list)
    for g, v in zip(groups, z):
        by_kind[g["kind"]].append(v)
        by_domain[g["domain"]].append(v)
    for col in by_kind.values():
        model.add_at_most_one(col)
    for i, j in conflicts:
        model.add_at_most_one(z[i], z[j])
    preferred = []
    mix_score = 0
    workload_penalty = 0
    if full:
        for d in domains:
            q = sum(by_domain[d])
            model.add(q >= 1)
            if subject == "power":
                model.add(q <= 4)
                v = model.new_bool_var("second_" + d)
                model.add(q >= 2).only_enforce_if(v)
                preferred.append(v)
        knowledge = sum(v for g,v in zip(groups,z) if g.get("source_type") == "knowledge")
        model.add(knowledge >= (2 if subject == "power" else 4))
        # Both pinned written reference sessions contain more qualitative A items
        # than our small audited bank. Prefer distinct existing families; do not
        # add variants or weaken any admission, domain or key-position constraint.
        from .workload_calibration import reference_a_knowledge_floor, workload_penalty_terms
        target = reference_a_knowledge_floor(subject)
        mix_score = model.new_int_var(0, target, "written_A_mix_credit")
        model.add_min_equality(mix_score, [target, sum(v for g,v in zip(groups,z)
            if g["section"] == "A" and g.get("source_type") == "knowledge")])
        workload_penalty = workload_penalty_terms(model, groups, z, subject, nf)
        if subject == "power":
            model.add(sum(v for g,v in zip(groups,z) if _sparse(g)) >= 1)
    else:
        model.add(sum(by_domain[domain]) == 5)
    # Both modes seek the most even legitimate distribution. A 5-question
    # topical subset may have at most two in one place, at least three places
    # represented; reject failure, don't invent an artificial distractor.
    for pos in range(5):
        count = sum(v * sum(p["answer_index"] == pos for p in g["parts"]) for g,v in zip(groups,z))
        model.add(count <= (math.ceil(nf / 5) if full else 2))
        model.add(count >= (nf // 5 if full else 0))
        if not full:
            present = model.new_bool_var("pos_" + str(pos))
            model.add(count > 0).only_enforce_if(present)
            model.add(count == 0).only_enforce_if(present.Not())
            preferred.append(present)
    if not full:
        model.add(sum(preferred) >= 3)
    # Tie-break by stable input ranks without weakening mandatory constraints.
    drill_calc_credit = sum(v for g,v in zip(groups,z) if g.get("source_type")=="calculation") if reserve_knowledge and not full else 0
    model.maximize((len(z) + 1) ** 2 * ((len(preferred) + 1) * (((2*nf+1)*mix_score - workload_penalty)+drill_calc_credit) + sum(preferred)) - sum((i + 1) * v for i,v in enumerate(z)))
    for _ in range(8):
        status = solver.solve(model)
        if status not in (cp.OPTIMAL, cp.FEASIBLE):
            break
        selected = [g for g,v in zip(groups,z) if solver.value(v)]
        ordered = _order(selected, ca, cb)
        if ordered is not None:
            return ordered, solver.status_name(status)
        model.add(sum(v for v in z if solver.value(v)) < len(selected))
    raise ValueError(f"HOLD: infeasible {subject}/{mode}/{domain or 'all'} frame, coverage or position distribution")


def _order(groups, a, b):
    cp, solver = _cp()
    model = cp.CpModel()
    slots = list(range(a + b))
    place = {(j,i): model.new_bool_var(f"slot_{j}_{i}") for i,g in enumerate(groups) for j in slots
             if (g["section"] == "A") == (j < a)}
    for j in slots: model.add_exactly_one(v for (s,i),v in place.items() if s == j)
    for i in range(len(groups)): model.add_exactly_one(v for (s,k),v in place.items() if k == i)
    seq = []
    for j in slots:
        for part in range(1 if j < a else 2):
            seq.append([sum(v for (s,i),v in place.items() if s == j and
                            groups[i]["parts"][part]["answer_index"] == p) for p in range(5)])
    for triple in zip(seq, seq[1:], seq[2:]):
        for p in range(5): model.add(sum(x[p] for x in triple) <= 2)
    if solver.solve(model) not in (cp.OPTIMAL, cp.FEASIBLE): return None
    return [next(groups[i] for (s,i),v in place.items() if s == j and solver.value(v)) for j in slots]


def prepare(groups, corpus, subject, blind):
    """Quality gates run on projected learner choices, not generator placement."""
    _require(isinstance(corpus, tuple) and len(corpus) == CORPORA[subject][0], "wrong corpus count")
    data = deepcopy(groups)
    templates={}
    for g in data:
        signature=_content_identity(g)
        _require(g["id"] not in templates or templates[g["id"]]==signature,
                 "duplicate stable group ID changed premise or correct answer")
        templates[g["id"]]=signature
    for g in data:
        g["domain"] = {"law_statutes":"statutes", "law_technical":"technical_standards"}.get(g["domain"],g["domain"])
        for row in g["parts"]:row["domain"]=g["domain"]
    skip = []
    projected = _project_choices(data)
    kept = []
    for g in sorted(data, key=lambda x:x["id"]):
        try:
            parts = g["parts"]; section = g["section"]
            _require(section in ("A","B") and g["domain"] in FRAME[subject][3]
                     and len(parts) == (1 if section=="A" else 2), "malformed section, domain, or count")
            if section == "B":
                dep = g.get("dependency", {})
                _require(dep.get("verified") is True and dep.get("basis") == "exact_unrounded"
                         and g.get("shared_stem") and all(g["shared_stem"] in p["stem"] for p in parts)
                         and parts[0]["target"] != parts[1]["target"]
                         and len({p["stem"].strip() for p in parts}) == 2
                         and len({p["id"] for p in parts}) == 2, "unverified/shared B dependency")
                _require(max_similarity(parts[0]["stem"], (parts[1]["stem"],)) < PEER_THRESHOLD,
                         "intra-B similarity collision")
            for p in parts:
                _require(p["id"] not in projected and p["status"]=="candidate" and p["gates_passed"] is True,
                         "failed candidate or displayed-option gate")
                _require(isinstance(p.get("case_fingerprint"), str) and p["case_fingerprint"] and
                         all(isinstance(c.get("id"),str) and isinstance(c.get("text"),str) and c["text"] for c in p["choices"]),
                         "missing stable identity or visible option")
                _require(set(p.get("distractor_reasons",{})) == {c["id"] for c in p["choices"]}-{p["answer_id"]},
                         "missing keyed distractor explanations")
                _require(list(p.get("steps") or []) and p.get("gates") and
                         all(p["gates"].get(gate) not in ("HOLD", False, None, "") for gate in STAGES),
                         "incomplete author evidence")
                p["past_score"] = max_similarity(p["stem"], corpus)
                _require(p["past_score"] < PAST_THRESHOLD, "past similarity")
                _require(blind(g["source_type"], {k:p[k] for k in ("stem","choices")}) == p["answer_id"],
                         "independent displayed five disagreement")
            kept.append(g)
        except (ValueError, KeyError, ArithmeticError, TypeError) as e:
            skip.append({"id":g["id"],"reason":str(e)})
    conflicts=[]
    for (i,g),(j,h) in combinations(enumerate(kept),2):
        if g["kind"] == h["kind"]: continue  # already prohibited by structural constraint
        if _tokens(g) & _tokens(h) or any(max_similarity(stem,_stems(h)) >= PEER_THRESHOLD for stem in _stems(g)):
            conflicts.append((i,j))
    return kept, conflicts, skip


def assemble(prepared, subject, mode, domain=None, *, reserve_knowledge=False):
    groups, conflicts, skipped = prepared
    major, status = _choose(groups, conflicts, subject, mode, domain, reserve_knowledge=reserve_knowledge)
    a,b,minutes,_ = FRAME[subject]
    weights = [[p] for p in a] + [list(pair) for pair in b] if mode=="original" else [[a[0]] for _ in range(5)]
    flat = [p for g in major for p in g["parts"]]
    positions = [p["answer_index"] for p in flat]
    hist = Counter(positions)
    _require(len(set(g["kind"] for g in major)) == len(major), "kind repeated")
    _require(all(len({p[k] for p in flat})==len(flat) for k in ("id","case_fingerprint")), "repeated ID or physical case")
    _require(max(len(list(cols)) for _, cols in groupby(positions))<=2, "three identical keys in succession")
    counts = [hist[k] for k in range(5)]
    _require((max(counts)-min(counts)<=1) if mode=="original" else (max(counts)<=2 and len(hist)>=3),
             "displayed position distribution")
    selected=deepcopy(major)
    for n,(g,ps) in enumerate(zip(selected, weights),1):
        g["number"] = n; g["family"] = g["kind"]
        _require(len(ps)==len(g["parts"]),"incompatible subpart weights")
        for p,points in zip(g["parts"],ps):
            p["points"]=points
            p["peer_score"]=max_similarity(p["stem"], tuple(q["stem"] for q in flat if q["id"]!=p["id"]))
            _require(p["peer_score"]<PEER_THRESHOLD, "selected peer collision")
            if "gates" in p:p["gates"]["peer_similarity"]="below_threshold_selected_field_pairs"
    fs=[p for g in selected for p in g["parts"]]
    title=SUBJECT[subject]+"・"+("本試験再現模試（オリジナル）" if mode=="original" else f"分野別演習（{TITLES[domain]}）")
    return {"schema":"v25-sector-set/1","presentation":"learner","mode":mode,"subject":subject,"title":title,
            "field":domain,"duration_minutes":minutes if mode=="original" else None,"max_points":sum(sum(w) for w in weights),
            "law_date":"2026-04-01" if subject=="law" else None,"approval":"isolated_only","items":selected,
            "evidence":{"cp_sat_status":status,"position_counts":{str(i+1):hist[i] for i in range(5)},
                "eligible_groups":len({g["id"] for g in groups}),"eligible_group_ids":sorted(set(g["id"] for g in groups)),
                "eligible_projections":len(groups),
                "eligible_parts":sum(len(g["parts"]) for g in groups),"eligibility_holds":skipped,"incompatible_group_pairs":len(conflicts),
                "major_count":len(selected),"part_count":len(fs),"domain_counts":dict(Counter(g["domain"] for g in selected)),
                "distinct_families":len({g["kind"] for g in selected}),"source_types":dict(Counter(g["source_type"] for g in selected)),
                "verified_sparse_majors":sum(_sparse(g) for g in selected),"blind_unique":len(fs),"past_threshold":PAST_THRESHOLD,"peer_threshold":PEER_THRESHOLD,
                "peer_pair_count":len(fs)*(len(fs)-1)//2,"max_past_score":max(p["past_score"] for p in fs),
                "max_peer_score":max(p["peer_score"] for p in fs),"score_basis":OFFICIAL_SCORE,
                "corpus_count":CORPORA[subject][0],"corpus_sha256":CORPORA[subject][1],
                "scope":"isolated_only_not_registered_or_difficulty_calibrated"}}


def _summarise_holds(rows):
    """No candidate, choice, or source bytes copied from a producer's diagnostics."""
    counts=Counter()
    for row in rows:
        if isinstance(row,dict):
            cause=row.get("reason") or row.get("stage") or row.get("hold") or "upstream_hold"
            if isinstance(cause,dict): cause=cause.get("reason",cause.get("stage","upstream_hold"))
            if not isinstance(cause,str):cause="upstream_hold"
        else:cause="upstream_hold"
        counts[cause[:160]]+=1
    return dict(sorted(counts.items()))


def _content_identity(g):
    return (g["section"],g["kind"],g["domain"],tuple((p["id"],p["case_fingerprint"],p["stem"],
        next(c["text"] for c in p["choices"] if p["answer_id"]==c["id"])) for p in g["parts"]))


def _distinct_drill_pool(prepared, exam):
    """Do not reuse an examined physical instance or literally equivalent stem in a drill.

    Retain separate skill variants only below the same numeric-neutral
    threshold used within a route. IDs/cases/exact normalized stems always
    block admission, even if a future threshold changes.
    """
    groups, conflicts, skipped = prepared
    def text(p):
        return "".join(unicodedata.normalize("NFKC",p["stem"]).split())
    taken=[p for g in exam["items"] for p in g["parts"]]
    ids={p["id"] for p in taken}
    keys={p["case_fingerprint"] for p in taken}
    exam_stems=tuple(p["stem"] for p in taken)
    bodies={text(p) for p in taken}
    remaining=[i for i,g in enumerate(groups)
               if all(p["id"] not in ids and p["case_fingerprint"] not in keys and text(p) not in bodies
                      and max_similarity(p["stem"],exam_stems)<PEER_THRESHOLD for p in g["parts"])]
    remap={i:j for j,i in enumerate(remaining)}
    return ([groups[i] for i in remaining],
            [(remap[i],remap[j]) for i,j in conflicts if i in remap and j in remap], skipped)


def build(subject, corpus_path, assets, seed, draws, meti_pdf=None):
    from . import pl_knowledge, power_judgment, law_judgment
    if subject=="power":
        from . import power_calc as calc
    else:
        from . import law_facility as calc
    _require(1<=draws<=8, "bounded draw count required")
    count,digest=CORPORA[subject]
    corpus=load_corpus(corpus_path,expected_count=count,expected_sha256=digest)
    allrows=[]; holds=[]; seen={}; projections=set(); duplicates=0
    for offset in range(draws):
        s=seed+offset
        if subject=="power":
            h=[]
            calcrows=calc.generate_power_groups(s,corpus,holds=h)
        else:
            calcrows,h=calc.candidates(s,corpus,meti_pdf=meti_pdf)
        knowledge,k=pl_knowledge.groups(subject,corpus,s,assets)
        supplemental, rejected = (power_judgment if subject=="power" else law_judgment).groups(corpus,s,assets)
        knowledge.extend(supplemental)
        holds.extend(h); holds.extend(k); holds.extend(rejected)
        for typ,batch in (("calculation",calcrows),("knowledge",knowledge)):
            for g in batch:
                val={**g,"source_type":typ}
                if g["id"] in seen:
                    _require(_content_identity(val)==_content_identity(seen[g["id"]]), "same ID changed premise or correct quantity")
                    duplicates+=1
                variant=(g["id"],tuple(tuple(c["text"] for c in p["choices"]) for p in g["parts"]))
                if variant in projections:continue
                projections.add(variant)
                allrows.append(val);seen[g["id"]]=val
    def blind(typ, visible):
        if typ!="knowledge":
            return calc.solve_blind(visible)
        if subject=="power" and power_judgment.handles(visible["stem"]):
            return power_judgment.solve_blind(visible,assets)
        if subject=="law" and law_judgment.applies(visible["stem"]):
            return law_judgment.solve_blind(visible,assets)
        return pl_knowledge.solve_blind(visible,assets)
    prepared=prepare(allrows,corpus,subject,blind)
    drill="distribution" if subject=="power" else "facility_management"
    frames,errors={},{}
    pools={}
    order="exam_then_practice"
    for key,mode,domain in (("exam","original",None),("practice","practice",drill)):
        try:
            pool=_distinct_drill_pool(prepared,frames["exam"]) if key=="practice" and "exam" in frames else prepared
            frames[key]=assemble(pool,subject,mode,domain)
            pools[key]=pool
        except ValueError as e:
            errors[key]=str(e)
    if "exam" in frames and "practice" in errors:
        # A strong stand-alone exam may exhaust the topical drill's eligible
        # *families* even when variants remain. One reversed selection attempt
        # preserves every gate rather than supplying near-duplicates.
        try:
            reserved=assemble(prepared,subject,"practice",drill,reserve_knowledge=True)
            exam_pool=_distinct_drill_pool(prepared,reserved)
            replacement=assemble(exam_pool,subject,"original",None)
            frames={"exam":replacement,"practice":reserved}
            pools={"exam":exam_pool,"practice":_distinct_drill_pool(prepared,replacement)}
            del errors["practice"]
            order="practice_reserved_then_exam"
        except ValueError:
            pass  # leave the exam intact and surface the original HOLD for the drill
    for key,frame in frames.items():
        if key=="practice":
            exam=frames.get("exam")
            exam_stems=tuple(p["stem"] for g in exam["items"] for p in g["parts"]) if exam else ()
            peer=max(max_similarity(p["stem"],exam_stems) for g in frame["items"] for p in g["parts"]) if exam else None
            _require(peer is None or peer<PEER_THRESHOLD,"cross-mode near match")
            frame["evidence"]["cross_mode"]={"exam_available":bool(exam),
                "excluded_projections":len(prepared[0])-len(pools[key][0]),
                "shared_exact_cases":0 if exam else None,
                "shared_displayed_stems":0 if exam else None,
                "same_id_or_near_matches":0 if exam else None,
                "similarity_threshold":PEER_THRESHOLD,
                "similarity_max":peer,
                "related_skills_allowed":True,
                "selection_order":order}
        frame["evidence"].update(seed=seed,draws=draws,proposed_groups=len(seen),candidate_projections=len(allrows),
            unchanged_case_duplicates=duplicates,upstream_hold_count=len(holds),upstream_holds=_summarise_holds(holds))
    return frames,errors


def _private_file(path, value):
    # Refuse to overwrite or follow an existing file or symlink.
    with os.fdopen(os.open(path, os.O_WRONLY|os.O_EXCL|os.O_CREAT, 0o600), "w", encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,sort_keys=True,separators=(",",":"))
        f.write("\n")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--subject", required=True,choices=FRAME)
    p.add_argument("--corpus",type=Path,required=True)
    p.add_argument("--knowledge-assets",type=Path,required=True)
    p.add_argument("--private-dir",type=Path,required=True)
    p.add_argument("--seed",type=int,default=20261218)
    p.add_argument("--draws",type=int,help="bounded candidate draws (power: 8, law: 3)")
    p.add_argument("--meti-pdf",type=Path,help="optional owner copy of digest-pinned primary source for regulated law calculations")
    a=p.parse_args()
    frames,errors=build(a.subject,a.corpus,a.knowledge_assets,a.seed,
                        a.draws if a.draws is not None else (8 if a.subject=="power" else 3),a.meti_pdf)
    for key,doc in frames.items():
        _private_file(a.private_dir/f"{a.subject}-{key}.private.json",doc)
        print(key,doc["evidence"]["major_count"],doc["max_points"],doc["evidence"]["position_counts"])
    for key,reason in errors.items(): print(key,reason)
    return bool(errors)


if __name__=="__main__":
    raise SystemExit(main())
