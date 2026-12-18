"""Owner-side portfolio availability check; never writes a mock or catalog."""
from __future__ import annotations

import argparse
from collections import Counter
from itertools import combinations
import json
from pathlib import Path

from denken3.engine_foundation.bank_corpus import _normalize, max_similarity
from denken3.engine_foundation.theory_bank import PEER_THRESHOLD
from denken3.engine_foundation.sector_assembly import _sparse
from denken3.engine_foundation.natural_multiform import Stock, Target, solve, shortfall
from denken3.engine_foundation.theory_elective import route_metrics
from denken3.engine_foundation.workload_calibration import compare
from tools.v25_natural_original import DATA, REFERENCE, THEORY_DETAIL, class_of, counts, pinned, profiles, require
from tools.v25_power_reuse_audit import _checked_frame

# These are exact isolated fixture receipts, not proof of approval or real difficulty.
THEORY_MIXED = "c22d8e8da1cab7c347f7f3d6deff6be8fe1feb841e2e85611145463b6a998d4c"
SUPPLEMENT = "271b431811afa67bf0ee653013e341fde8d73ff997b0681ea81705f06dcb4ad1"


def verified_stock(subject, existing, mixed=None):
    docs = [pinned(existing, DATA[subject][2])]
    if mixed is not None:
        require(subject == "theory", "unexpected optional mixed fixture")
        docs.append(pinned(mixed, THEORY_MIXED))
        require(docs[1]["items"][:17] == docs[0]["items"][:17], "unintended base section change")
    dedup, evidence = {}, {}
    for doc in docs:
        require(doc["mode"] == "original", "not an original fixture")
        if subject == "theory":
            require(doc["schema"] == "v25-theory-elective-exam/1", "wrong Theory fixture")
            for n in (17, 18):
                route_metrics(doc["items"], [n])
        else:
            _checked_frame(doc, "original", DATA[subject][1])
        require(all(x["structural_gate"] == "REVIEW" for x in compare(subject, doc).values()),
                "unreviewable workload")
        for g in doc["items"]:
            parts = g["parts"]
            require(all(p["status"] == "candidate" and p["gates_passed"] is True for p in parts),
                    "unverified stock")
            # Kind is a conservative family bucket, independent of the generated ID
            # and any numeric variants. Families must be re-reviewed before extending this list.
            item = Stock(g["id"], g["kind"], g["section"], class_of(g), g["domain"],
                         tuple(p["answer_index"] + 1 for p in parts),
                         sparse_verified=subject == "power" and _sparse(g))
            require(item.key not in dedup or dedup[item.key] == item, "conflicting stock identity")
            private = (tuple(p["stem"] for p in parts),
                       frozenset((k,p[k]) for p in parts for k in ("id","case_fingerprint")))
            require(item.key not in evidence or evidence[item.key] == private, "conflicting proof bytes")
            evidence[item.key] = private
            dedup[item.key] = item
    conflicts = []
    for a,b in combinations(dedup,2):
        l, lk = evidence[a]; r, rk = evidence[b]
        if (lk & rk or set(map(_normalize,l)) & set(map(_normalize,r))
                or any(max_similarity(text,r)>=PEER_THRESHOLD for text in l)):
            conflicts.append((a,b))
    return list(dedup.values()), conflicts


def historical_targets(subject, ref, detail=None, supplement=None):
    rows = profiles(subject, pinned(ref, REFERENCE),
                    pinned(detail, THEORY_DETAIL) if subject == "theory" else None)
    if subject == "theory":
        require(supplement is not None, "missing independently reviewed supplement")
        reviewed = pinned(supplement, SUPPLEMENT)["independent_two_reviewers"]
        for sitting, x in reviewed.items():
            rows[sitting] = {"A": x["A"], "B": counts(x["B_order"]), "positions": tuple(x["B_order"])}
    def one(sitting):
        x = rows[sitting]
        require(not x["A"]["U"] and not x["B"]["U"], "unresolved reference")
        return Target(sitting, {k:x["A"][k] for k in "CMK"}, {k:x["B"][k] for k in "CMK"}, x["positions"])
    # Predeclare source comparison, do not choose/replace a sitting based on inventory.
    if subject == "theory":
        base = [one("2024-first"), one("2024-second")]
        return {"matched_reference_pair": base,
                "positional_stress_pair": [base[1], one("2026-first")],
                "qualitative_elective_stress_pair": [base[1], one("2025-second")]}
    base = [one("2025-second"), one("2026-first")]
    return {"matched_reference_pair": base, "different_mix_stress_pair": [base[1], one("2024-first")]}


def aggregate(subject, stock):
    c = Counter((x.section, x.kind) for x in stock)
    return {"subject":subject, "distinct_majors":len(stock),
            "distinct_families":len({x.family for x in stock}),
            "verified_sparse_lu_majors":sum(x.sparse_verified for x in stock),
            "eligible_by_section_type":{sec:{k:c[sec,k] for k in "CMK"} for sec in ("A","B")}}


def aggregate_run(result):
    # No IDs or answer-position arrays in chat or handoff; output only aggregate witnesses.
    return {**result, "forms":[{k:v for k,v in section.items() if k!="keys"}
                               for section in result.get("forms",())]} if "forms" in result else result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subject", choices=DATA)
    for name in ("reference", "original", "detail", "supplement", "mixed"):
        parser.add_argument("--"+name, type=Path, required=name in {"reference","original"})
    args = parser.parse_args()
    if args.subject == "theory" and not (args.detail and args.supplement and args.mixed):
        parser.error("Theory pilot requires detail, supplement and mixed fixture")
    result = {"scope":"isolated_assembly_diagnostic_not_approval", "real_difficulty":"UNMEASURED"}
    try:
        stock,conflicts = verified_stock(args.subject, args.original, args.mixed)
        result["stock"] = {**aggregate(args.subject, stock), "cross_stock_conflicts":len(conflicts)}
        flags = {"conflicts":conflicts, "require_power_sparse":args.subject=="power"}
        for name, goals in historical_targets(args.subject,args.reference,args.detail,args.supplement).items():
            result[name] = {
                "sittings":[x.sitting for x in goals],
                "single_form":[aggregate_run(solve(args.subject,stock,[target],**flags)) for target in goals],
                "strict_two_forms":aggregate_run(solve(args.subject,stock,goals,**flags)),
                "shortfall":shortfall(args.subject,stock,goals,**flags),
            }
    except (ValueError, KeyError, OSError, TypeError) as exc:
        print(json.dumps({"status":"HOLD","reason":str(exc)},ensure_ascii=False)); return 2
    print(json.dumps(result,ensure_ascii=False,indent=2)); return 0


if __name__ == "__main__":
    raise SystemExit(main())
