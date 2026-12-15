"""Plan/run one printed sitting offline using externally pinned, curated inputs only."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sqlite3

from . import c_mutation as mut, c_mutation_mapping as mapping, c_source, c_workflow

_REF = ("item", "revision", "ordinal", "hash")


def _load(path, pin):
    return mut._json(mut._pin(path, pin))


def plan(db, subject, year, term, *, ledger=None, jobs=(), numbers=(),
         modes=("numeric",), seeds=(0,)):
    """Proposals inform a private plan; only independently pinned jobs can be ready."""
    idx = c_source.candidates(db, subject, year, term)
    name = idx["sitting"]
    selected = set(numbers)
    mut._require(len(selected) == len(numbers) and all(type(n) is int and n > 0 for n in selected)
                 and 1 <= len(modes) <= 3 and len(set(modes)) == len(modes)
                 and set(modes) <= {"numeric", "condition", "inverse"}
                 and 1 <= len(seeds) <= 64 and len(set(seeds)) == len(seeds)
                 and all(type(s) is int and 0 <= s < 2**63 for s in seeds))
    verified = {}
    if ledger is not None:
        mut._require(ledger["sitting"] == name and ledger["db_sha256"] == c_source.DATABASE)
        for job in jobs:
            if job["sitting"] != name:
                continue
            n = job["number"]
            mut._require(type(n) is int and 1 <= n <= len(ledger["slots"]) and n not in verified)
            # Existing runner verifies source/ledger/packet byte pins and exact spec.
            try:
                hold, _, _, _, linked, _ = mut._source(job, db)
                mut._require(mut.digest(linked) == mut.digest(ledger))
            except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, RecursionError):
                hold = "source-missing-or-inconsistent"
            verified[n] = (hold, job)
    by_number = defaultdict(list)
    for ref in idx["candidates"]:
        by_number[ref["number"]].append(ref)
    slots = ledger["slots"] if ledger is not None else [
        {"number": n, "section": None, "points": None, "group": None,
         "status": "official-frame-unavailable", "candidates": by_number[n]}
        for n in sorted(selected or by_number.keys())]
    mut._require(selected <= {s["number"] for s in slots})
    records, ready = [], []
    for s in slots:
        n = s["number"]
        if selected and n not in selected:
            continue
        proposals = [mapping.suggest(db, {k: ref[k] for k in _REF})
                     for ref in s["candidates"]]
        states = dict(Counter(p["state"] for p in proposals))
        reason = None
        if n in verified:
            hold, job = verified[n]
            route = mut.family(job["family"])
            permitted = [m for m in modes if route and m in route.modes and m in job["modes"]]
            if not hold and permitted:
                ready.append(dict(job, modes=permitted, seeds=list(seeds)))
                state = "ready"
            else:
                state = "source-hold" if hold == "source-missing-or-inconsistent" else "unsupported"
                reason = hold or "requested-mode-not-supported"
        elif ledger is None:
            state, reason = "source-hold", "official-frame-unavailable"
        elif s["section"] != "A" or len(s["points"]) != 1:
            state, reason = "unsupported", "dependent-or-optional-B"
        elif subject == "law":
            state, reason = "unsupported", "knowledge-or-law-not-supported"
        elif states.get("proposed") or states.get("ambiguous") or states.get("missing"):
            state, reason = "proposal-review", "operator-confirmation-required"
        elif not proposals:
            state, reason = "source-hold", "source-binding-missing"
        else:
            state, reason = "unsupported", "no-supported-family-proposal"
        records.append(dict(number=n, section=s["section"], points=s["points"], group=s["group"],
                            source=s["status"], state=state, reason=reason, proposalStates=states))
    mut._require(sum(len(j["modes"])*len(seeds) for j in ready) <= mut._MAX_RUNS)
    return dict(sitting=name, framePin=ledger["packet_hash"] if ledger is not None else None,
                rules=ledger["rules"] if ledger is not None else None,
                counts=dict(Counter(r["state"] for r in records)), slots=records,
                unknownOccurrenceCount=idx["counts"].get("unlocated_subject_or_term", 0),
                wholeSet="HOLD", admissions=0), ready


def enqueue(job, row, generated, queue, transcript, transcript_pin):
    """One variant per private review workspace; never batch different variants of a slot."""
    if row.get("duplicateOf") or "opened.json" not in row.get("files", {}):
        return None
    root = queue / row["job"]
    root.mkdir(mode=0o700, exist_ok=True)
    mut._private_dir(root)
    stem = job["sitting"].replace(":", "-")
    req = dict(kind="real", sitting=job["sitting"], revision=1, set_id="year-candidate",
               targetDay=None, proofs=[], opened=row["files"]["opened.json"],
               reviewPairedNumeric=job["family"] == "hydro", transcript=transcript_pin)
    for k in ("packet", "ledger"):
        req[k] = job[k+"_sha256"]
        mut._save(root / (stem+"."+k+".json"), mut._pin(Path(job[k]), req[k]))
    mut._save(root / (stem+".transcript.json"), mut._pin(transcript, transcript_pin))
    mut._save(root / "opened.json", mut._pin(generated / row["job"] / "opened.json", req["opened"]))
    result = c_workflow.prepare(root, mut.canonical(req))
    return {"job":row["job"], "request":result["request"],
            "state":result["slots"][job["number"]-1]["state"], "admissions":0}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("db",type=Path)
    ap.add_argument("destination",type=Path)
    ap.add_argument("subject",choices=("theory","power","law"))
    ap.add_argument("year",type=int)
    ap.add_argument("term",choices=("first","second","annual"))
    ap.add_argument("--frame",nargs=4,metavar=("PACKET","SHA256","PAPER","ANSWERS"))
    ap.add_argument("--curated",nargs=2,metavar=("MANIFEST","SHA256"))
    ap.add_argument("--transcript",nargs=2,metavar=("TRANSCRIPT","SHA256"))
    ap.add_argument("--slot",type=int,action="append")
    ap.add_argument("--seed",type=int,action="append")
    ap.add_argument("--mode",choices=("numeric","condition","inverse"),action="append")
    ap.add_argument("--seconds",type=int,default=30)
    a=ap.parse_args(argv)
    try:
        a.destination.mkdir(mode=0o700,exist_ok=True)
        mut._private_dir(a.destination)
        ledger=None
        with c_source.readonly(a.db) as db:
            if a.frame:
                p, pin, paper, answer=a.frame
                packet=_load(Path(p),pin)
                ledger=c_source.reconcile(db,packet,mut.digest(packet),Path(paper),Path(answer))
            jobs=_load(Path(a.curated[0]),a.curated[1]) if a.curated else []
            mut._require(isinstance(jobs,list) and len(jobs)<=64 and (not jobs or ledger is not None))
            result,ready=plan(db,a.subject,a.year,a.term,ledger=ledger,jobs=jobs,
                              numbers=a.slot or (),seeds=a.seed or (0,),modes=a.mode or ("numeric",))
        ready_bytes=mut.canonical(ready)
        mut._save(a.destination/"plan.json",mut.canonical(result))
        mut._save(a.destination/"manifest.json",ready_bytes)
        batch={}
        states=[]
        if ready:
            d=a.destination/"generated"
            d.mkdir(mode=0o700,exist_ok=True)
            batch=mut.run(ready_bytes,a.db,d,seconds=a.seconds)
            if a.transcript:
                q=a.destination/"queue"
                q.mkdir(mode=0o700,exist_ok=True)
                mut._private_dir(q)
                batch_jobs=(j for j in ready for _ in j["modes"] for _ in j["seeds"])
                for job,row in zip(batch_jobs,batch["runs"],strict=True):
                    state=enqueue(job,row,d,q,Path(a.transcript[0]),a.transcript[1])
                    if state is not None:
                        states.append(state)
        if ready:
            n_by_run = [j["number"] for j in ready for _ in j["modes"] for _ in j["seeds"]]
            for number, row in zip(n_by_run, batch["runs"], strict=True):
                row["slot"] = number
        print(json.dumps({"counts":result["counts"],"batch":batch,"queue":states,
                          "wholeSet":"HOLD","admissions":0},ensure_ascii=False))
    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,IndexError,RuntimeError):
        ap.exit(1,"HOLD: invalid or missing source, curated pin, cache, or review evidence\n")


if __name__ == "__main__":
    main()
