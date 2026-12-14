"""Offline read-only replay from real private packet directories; never an admission."""
import argparse
import json
import platform
import sqlite3
import tempfile
import time
from pathlib import Path
if __package__:
    from .batch_ledger import Ledger, run_batch, check_hash, digest
else:
    from batch_ledger import Ledger, run_batch, check_hash, digest


def require(good):
    if not good:
        raise ValueError("invalid private bank input")


def replay(root, db):
    started = time.perf_counter()
    ledger = Ledger(db, day_limit=2048)
    jobs, paths, counts = {}, {}, {}
    files = Path(__file__).parent
    checker = digest((files / "batch_ledger.py").read_bytes())
    recipe = digest(Path(__file__).read_bytes())
    env = digest((platform.python_version()+"|"+sqlite3.sqlite_version).encode())

    def registered(dir_, key):
        src = dir_ / "objects" / check_hash(key)
        require(src.is_file() and not src.is_symlink() and src.stat().st_size<=2097152)
        buf = src.read_bytes()
        require(digest(buf) == key)
        paths[key] = src
        return json.loads(buf)

    def verify(h):
        return digest(paths[h].read_bytes()) == h

    for subject in ("theory","power","law"):
        p = root / subject
        pins = json.loads((p / "pins.json").read_bytes())
        require(pins["qaOnly"] is False and pins["until"]>time.time())
        manifest = registered(p,pins["manifest"])
        admission = registered(p,pins["admission"])
        require(manifest["subject"] == admission["subject"] == subject)
        require(admission["scope"] == "owner-only" and admission["independent"] is True)
        require(admission["manifest"] == pins["manifest"] and admission["until"] == pins["until"])
        require(manifest["catalog"] == admission["catalog"] and manifest["rules"] == admission["rules"])
        proofs = {proof["digest"]:proof for proof in admission["proofs"]}
        counts[subject] = len(manifest["candidates"])
        require(counts[subject] == len(proofs) == len(admission["proofs"]) > 0)
        for item in manifest["candidates"]:
            h = item["digest"]
            proof = proofs.pop(h)
            require(proof["subject"] == item["subject"] == subject)
            require(proof["producer"] == item["producer"] and proof["producer"] != proof["reviewer"])
            require(not proof.get("holds") and proof["guestRights"] is False)
            for check in ("primaryVerified","keyVerified","displayVerified","ownerRights",
                          "explanationVerified","similarityVerified"):
                require(proof[check] is True)
            registered(p,h)
            # Include the release identity in the semantic cache key.
            key = digest((h+pins["manifest"]+pins["admission"]).encode())
            job = ledger.enqueue({"subject":subject,"input_sha256":key,"recipe_sha256":recipe,
                                  "checker_sha256":checker,"contract_sha256":manifest["rules"],
                                  "environment_sha256":env})
            jobs[key] = (job,h,pins["admission"])
    require(sum(counts.values())==len(jobs))
    def process(spec):
        _,item,evidence = jobs[spec["input_sha256"]]
        require(verify(item) and verify(evidence))
        return {"artifact_sha256":item,"evidence_sha256":evidence}

    early = run_batch(ledger,process,max_claims=min(7,len(jobs)))
    ledger = Ledger(db,day_limit=2048)
    rest = run_batch(ledger,process,max_claims=2048,workers=4)
    hits = sum(ledger.cached(job,verify) is not None for job,_,_ in jobs.values())
    require(hits==len(jobs) and early+rest==len(jobs))
    require(run_batch(ledger,process)==0)
    return {"scope":"read-only replay of input pointers, not a new release or approval",
            "items":counts,"first_claims":early,"after_reopen":rest,"verified_cache_hits":hits,
            "duplicate_claims":0,"status":ledger.report(),"seconds":round(time.perf_counter()-started,3),
            "python":platform.python_version(),"sqlite":sqlite3.sqlite_version}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_release_root",type=Path)
    with tempfile.TemporaryDirectory() as scratch:
        print(json.dumps(replay(parser.parse_args().private_release_root,Path(scratch)/"ledger.db"),indent=2))
