"""Offline private packet readback: counts only. Run from the package parent."""
import argparse
import json
from pathlib import Path
from time import perf_counter_ns
from .bank_ir import SUBJECTS, catalog_rules, decode, digest, need, preflight, read


def run(root, rules, rounds=1):
    need(type(rounds) is int and 1 <= rounds <= 40, "rounds")
    summary = {}
    for subject in SUBJECTS:
        d = root/subject
        rows = decode(read(d/"candidates.json", 4194304), 4194304)
        need(0 < len(rows) <= 2000, "count")
        need(len({c["id"] for c in rows}) == len({c["digest"] for c in rows}) == len(rows),
             "duplicates")
        parts, metrics = 0, []
        for c in rows:
            raw = read(d/"objects"/digest(c["digest"]))
            for _ in range(rounds):
                start = perf_counter_ns()
                ir = preflight(c, raw, rules[subject])
                metrics.append(perf_counter_ns()-start)
                need(ir["status"] == "HOLD", "invalid_state")
            parts += len(ir["slot"]["points"])
        metrics.sort()
        summary[subject] = dict(candidates=len(rows), units=parts, approvals=0, calls=len(metrics),
            p50_us=metrics[(len(metrics)-1)//2]//1000,
            p95_us=metrics[(95*len(metrics)+99)//100-1]//1000)
    return dict(scope="private preflight only; IO excluded; no engine, D1, R2 or production", results=summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("draft_root", type=Path)
    cli.add_argument("catalog_root", type=Path)
    cli.add_argument("trusted_catalog_sha256")
    cli.add_argument("--rounds", type=int, default=1)
    args = cli.parse_args()
    print(json.dumps(run(args.draft_root, catalog_rules(args.catalog_root,
          args.trusted_catalog_sha256), args.rounds), indent=2))
