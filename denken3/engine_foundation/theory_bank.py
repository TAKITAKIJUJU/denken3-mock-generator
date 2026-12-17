"""Isolated, deterministic theory-bank candidate pipeline; no release authority."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random

import sympy as sp

from .bank_display import choice_text, render_stem, TARGETS

ELECTRONICS = ("opamp_inv", "opamp_noninv", "npn_fixed", "npn_divider", "zener")
AC = ("parallel_rlc", "series_rl_parallel_c", "series_rc_parallel_l", "parallel_resonance")
PAST_THRESHOLD = 85.0
PEER_THRESHOLD = 92.0
STAGES = ("independent", "rounded_five", "past_similarity", "peer_similarity", "blind", "svg")


def _canonical(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _fingerprint(x):
    return hashlib.sha256(_canonical(x).encode("utf-8")).hexdigest()


def _format_five(answer, wrong, rng):
    correct = choice_text(answer)
    occupied = {correct}
    kept, removed = [], []
    for why, value in wrong:
        try:
            label=choice_text(value)
        except (ArithmeticError, TypeError, ValueError):
            removed.append({"reason":str(why),"hold":"indeterminate_display"})
            continue
        if label in occupied:
            removed.append({"reason":str(why),"hold":"collision_after_display_rounding"})
            continue
        occupied.add(label)
        kept.append((label, str(why)))
    if len(kept)<4:
        raise ValueError("fewer than four distinct rounded distractors")
    picked = [(correct, None)]+kept[:4]
    rng.shuffle(picked)
    rows = [{"id":str(i+1),"text":label} for i,(label,_why) in enumerate(picked)]
    answer_index=next(i for i,(label,_why) in enumerate(picked) if label==correct)
    reasons={str(i+1):why for i,(_label,why) in enumerate(picked) if why is not None}
    if len({o["text"] for o in rows})!=5 or len(reasons)!=4:
        raise ValueError("display choice collision")
    return rows,answer_index,reasons,removed



def _format_learner_five(answer, wrong, rng, target):
    """Deduplicate after actual 3-significant-digit unit-bearing projection."""
    from .bank_engineering import format_choice, parse_choice, too_close
    correct=format_choice(answer,target)
    parse_choice(correct,target)
    kept, removed, seen = [], [], [correct]
    for why, value in wrong:
        try:
            label=format_choice(value,target)
            parse_choice(label,target)
            if any(too_close(label,other,target) for other in seen):
                removed.append({"reason":str(why),"hold":"near_or_equal_after_3sf"})
                continue
        except (ArithmeticError, TypeError, ValueError):
            removed.append({"reason":str(why),"hold":"indeterminate_display"})
            continue
        seen.append(label)
        kept.append((label,str(why)))
    if len(kept)<4:
        raise ValueError("fewer than four sufficiently separated displayed distractors")
    picked=[(correct,None)]+kept[:4]
    rng.shuffle(picked)
    options=[{"id":str(i+1),"text":v} for i,(v,_why) in enumerate(picked)]
    ix=next(i for i,(_label,why) in enumerate(picked) if why is None)
    reasons={str(i+1):why for i,(_label,why) in enumerate(picked) if why is not None}
    return options,ix,reasons,removed


def learner_blind_projection(record):
    """No hidden circuit parameters, key, audit text, explanation or schema."""
    return {k:record[k] for k in ("stem","choices")}


def blind_projection(record):
    """No generator expected answer, explanation, result or verifier objects."""
    return {k:record[k] for k in ("kind","params","target","stem","choices")}


def generate_bank(seed, corpus, count=27, *, presentation="legacy"):
    """Return private evidence. Passing candidates are not student-ready."""
    from . import bank_ac, bank_electronics
    from .bank_blind import solve_blind
    from .bank_corpus import max_similarity
    from .bank_svg import render_svg
    from .bank_assembly import assemble

    if presentation not in ("legacy","learner"):
        raise ValueError("unsupported presentation")
    is_learner=presentation=="learner"
    if is_learner:
        from .bank_learner import render_learner
        from .bank_blind import solve_learner_blind
        from .bank_svg import render_learner_svg
    if type(seed) is not int or not 0 <= seed < 2**64 or type(count) is not int or not 20 <= count <= 30:
        raise ValueError("invalid bank seed/count")
    if type(corpus) is not tuple or len(corpus) != 579:
        raise ValueError("579-entry isolated past corpus required; no empty fallback")
    variants = ELECTRONICS + AC
    counts = Counter()
    scanned = []
    accepted, holds = [], []
    seen_stems = []
    for i in range(count):
        kind=variants[i%len(variants)]
        domain="electronics" if kind in ELECTRONICS else "ac"
        engine=bank_electronics if domain=="electronics" else bank_ac
        rng=random.Random(int(_fingerprint([seed,i,"theory-bank/1"])[:16],16))
        item={"id":f"theory-{seed:016x}-{i+1:02d}","kind":kind,"domain":domain,"status":"HOLD","gates":{}}
        active="independent"
        try:
            case=engine.make_case(kind,rng,i//len(variants))
            if case["kind"] != kind:
                raise ValueError("unexpected topology")
            item.update(case,case_fingerprint=_fingerprint(case))
            item["stem"]=render_learner(case) if is_learner else render_stem(case)
            if is_learner:
                item["audit_stem"]=render_stem(case)
            counts[active+"_attempted"]+=1
            answer,distractors,steps=engine.author(case)
            expected=engine.verify(case)
            if sp.simplify(answer-expected)!=0:
                raise ValueError("independent result differs")
            counts[active]+=1
            item["gates"][active]="exact_match"

            active="rounded_five"
            counts[active+"_attempted"]+=1
            choices,ix,why,removed=(_format_learner_five(answer,distractors,rng,case["target"])
                                    if is_learner else _format_five(answer,distractors,rng))
            item.update(choices=choices,answer_index=ix,answer_id=choices[ix]["id"],exact_answer=str(answer),
                        distractor_reasons=why,rejected_distractors=removed,steps=steps)
            counts[active]+=1
            item["gates"][active]="five_distinct_display_labels"

            active="past_similarity"
            counts[active+"_attempted"]+=1
            # Compare learner-facing prose separately from mechanically
            # displayed conditions, so parameter substitutions alone cannot hide repeats.
            stem=item["stem"].split("\n回路型:",1)[0]
            past=max_similarity(stem,corpus)
            item["past_score"]=past
            if past>=PAST_THRESHOLD:
                raise ValueError("past text threshold")
            counts[active]+=1
            item["gates"][active]="below_threshold"

            active="peer_similarity"
            counts[active+"_attempted"]+=1
            peer=max_similarity(stem,tuple(seen_stems)) if seen_stems else 0.0
            item["peer_score"]=peer
            if peer>=PEER_THRESHOLD:
                raise ValueError("generated peer text threshold")
            counts[active]+=1
            item["gates"][active]="below_threshold"

            active="blind"
            counts[active+"_attempted"]+=1
            blind=(solve_learner_blind(learner_blind_projection(item)) if is_learner
                   else solve_blind(blind_projection(item)))
            if blind!=item["answer_id"]:
                raise ValueError("blind choice differs")
            counts[active]+=1
            item["gates"][active]="exactly_one_displayed_choice"

            active="svg"
            counts[active+"_attempted"]+=1
            item["svg"]=render_learner_svg(case) if is_learner else render_svg(case)
            if "<svg" not in item["svg"]:
                raise ValueError("missing vector schematic")
            counts[active]+=1
            item["gates"][active]="schemdraw_generated"
            item["status"]="candidate"
            item["gates_passed"]=True
            accepted.append(item)
            seen_stems.append(stem)
        except (ArithmeticError, KeyError, TypeError, ValueError, RuntimeError) as exc:
            item["hold"]={"stage":active,"reason":str(exc)}
            item["gates"][active]="HOLD"
            holds.append(item)
        scanned.append(item)
    compilation=assemble(accepted)
    all_stems=[x["stem"].split("\n回路型:",1)[0] for x in scanned if "stem" in x]
    all_pairs_max=max((max_similarity(x,tuple(all_stems[:j])) for j,x in enumerate(all_stems) if j),default=0.0)
    return dict(schema_version="denken3-theory-bank-review/1", seed=seed, presentation=presentation, generated=count,
                accepted=len(accepted), hold_count=len(holds),
                gate_counts={s:{"attempted":counts[s+"_attempted"],"passed":counts[s]} for s in STAGES},
                hold_breakdown=dict(Counter(i["hold"]["stage"] for i in holds)),
                max_past_score=max((x.get("past_score",0.0) for x in scanned),default=0.0),
                max_peer_score=max((x.get("peer_score",0.0) for x in scanned),default=0.0),
                all_pairs_max=all_pairs_max, all_pair_count=len(all_stems)*(len(all_stems)-1)//2,
                thresholds={"past":PAST_THRESHOLD,"peer":PEER_THRESHOLD},
                corpus_count=len(corpus), compilation=compilation, items=scanned)


def main():
    from .bank_corpus import load_corpus
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--seed",type=int,default=20261218)
    p.add_argument("--count",type=int,default=27)
    p.add_argument("--legacy-audit",action="store_true",help="old debug-line audit projection, never for learners")
    p.add_argument("--corpus",type=Path,required=True)
    p.add_argument("--corpus-sha256",help="expected SHA-256 of the private corpus")
    p.add_argument("--private-output",type=Path,required=True)
    a=p.parse_args()
    digest=hashlib.sha256(a.corpus.read_bytes()).hexdigest()
    if a.corpus_sha256 is not None and a.corpus_sha256 != digest:
        p.error("private corpus SHA-256 mismatch")
    data=generate_bank(a.seed,load_corpus(a.corpus,expected_sha256=digest),a.count,presentation="legacy" if a.legacy_audit else "learner")
    data["corpus_sha256"]=digest
    # Owner-only aid even when the invoking shell has a broad default umask.
    import os
    with os.fdopen(os.open(a.private_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",encoding="utf-8") as f:
        f.write(_canonical(data)+"\n")
    print(_canonical({k:v for k,v in data.items() if k!="items"}))


if __name__=="__main__":
    main()
