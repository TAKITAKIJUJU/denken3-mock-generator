"""Build an unregistered, local-only Theory C browser fixture from pinned private inputs.

Run as python -m tools.v25_expanded_c_input; the private payload is never printed
or written into this checkout. Use its separately recorded digest in the Node adapter.
"""
import argparse
import hashlib
import json
import os
from itertools import combinations
from pathlib import Path

from denken3.engine_foundation import theory_practice_expansion as expansion
from denken3.engine_foundation.bank_corpus import load_corpus, max_similarity
from denken3.engine_foundation.full_family_blind import solve_visible
from denken3.engine_foundation.sector_assembly import CORPORA
from denken3.engine_foundation.theory_bank import PAST_THRESHOLD
from denken3.engine_foundation.theory_breadth import shared_guard
from denken3.engine_foundation.theory_full_exam import CORPUS_DIGEST


def require(condition, message):
    if not condition:
        raise ValueError(f"HOLD: {message}")


def pinned(path, digest):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, "comparator byte pin mismatch")
    return json.loads(raw)


def build(theory_path, power_path, exam_path, exam_pin, existing_path, existing_pin):
    theory = load_corpus(theory_path, expected_count=579, expected_sha256=CORPUS_DIGEST)
    n, power_digest = CORPORA["power"]
    power = load_corpus(power_path, expected_count=n, expected_sha256=power_digest)
    exam, existing = pinned(exam_path, exam_pin), pinned(existing_path, existing_pin)
    mock, drills = expansion._active_inventories(exam, existing)
    audit = expansion.audit_against_active(theory, exam, existing)
    require(audit["status"] == "PASS" and audit["eligible"] == 25, "incomplete active-inventory audit")
    selected, sets = [], {}
    fields = ("id", "kind", "domain", "target", "case_fingerprint", "presentation", "status",
              "gates_passed", "stem", "svg", "choices", "answer_index", "answer_id", "steps", "distractor_reasons")
    for i, domain in enumerate(expansion.EXPANDED_DOMAINS):
        base = 20261240 + 10 * i
        group = expansion.assemble_theory_domain_drill(domain, theory, seeds=tuple(range(base, base + 5)),
                                                      exclude_parts=mock, peer_parts=drills + tuple(selected))
        items = group["items"]
        evidence = audit["domains"][domain]
        require(len(items) == evidence["count"] == 5 and evidence["status"] == "PASS", "incomplete drill")
        for k, corpus in (("against_mock", mock), ("against_existing_practice", drills)):
            require(shared_guard(items, corpus) == evidence[k] and evidence[k]["status"] == "PASS",
                    "active inventory comparison changed")
        for item in items:
            require(item["gates_passed"] is True and item["status"] == "candidate"
                    and solve_visible({"stem": item["stem"], "choices": item["choices"]}) == item["answer_id"],
                    "display key mismatch")
            require(max(max_similarity(item["stem"], c) for c in (theory, power)) < PAST_THRESHOLD,
                    "past-corpus collision")
        selected.extend(items)
        sets[domain] = [q["id"] for q in items]
    require(len({p["kind"] for p in selected}) == 25
            and all(shared_guard([x], [y])["status"] == "PASS" for x, y in combinations(selected, 2)),
            "duplicate expanded candidates")
    return {"schema_version": "local-theory-expanded-c/1", "productionEligible": False,
            "presentation": "learner", "subject": "theory", "mode": "practice",
            "comparators": {"exam": exam_pin, "practice": existing_pin, "theory": CORPUS_DIGEST, "power": power_digest},
            "audit": audit, "compilation": {"sets": sets, "status": "PASS"},
            "items": [{k: item[k] for k in fields} for item in selected]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("theory", "power", "exam", "practice", "output"):
        p.add_argument("--" + key, required=True, type=Path)
    for key in ("exam-sha256", "practice-sha256"):
        p.add_argument("--" + key, required=True)
    args = p.parse_args()
    path = args.output.resolve()
    require(not path.is_relative_to(Path(__file__).resolve().parents[1]), "output must be outside checkout")
    payload = build(args.theory, args.power, args.exam, args.exam_sha256, args.practice, args.practice_sha256)
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
        out.write(raw)
    print(hashlib.sha256(raw).hexdigest())


if __name__ == "__main__":
    main()
