"""Read-only audit of extra Power practice stock; never admits, registers or deploys.

From the repository: python -m tools.v25_power_reuse_audit --help.
Requires the owner-side question-only corpus, verified knowledge sources and both
active artifacts. Prints aggregate evidence. Optional witnesses stay private,
outside the checkout, and are NEVER a five-item course or formal approval.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

from denken3.engine_foundation import pl_knowledge, power_calc, power_judgment, sector_assembly as sa
from denken3.engine_foundation.bank_corpus import _normalize, load_corpus, max_similarity
from denken3.engine_foundation.theory_bank import PAST_THRESHOLD, PEER_THRESHOLD

BASE = Path(__file__).resolve().parents[1]
# Content-specific map, not a broad alias. "Protection" is NOT a canonical
# Power topic; generic thermal and combined-cycle examples are not automatically steam.
TOPIC = {
    **dict.fromkeys(("pw_water_net", "pw_hydro_cf", "pw_hydro_pump"), "power:水力発電"),
    "pw_steam_input": "power:汽力発電",
    **dict.fromkeys(("pw_sub_copper", "pw_sub_parallel", "pw_sub_tap"), "power:変電設備"),
    "pw_line_loss": "power:送電",
}


def _check(condition, message):
    if not condition:
        raise ValueError("HOLD: " + message)


def _pinned(path, expected):
    raw = Path(path).read_bytes()
    _check(sha256(raw).hexdigest() == expected, "active artifact byte pin mismatch")
    return json.loads(raw)


def _save_new(path, data, root=BASE):
    """No directory creation, overwrite, checkout output, or final symlink."""
    p = Path(path)
    parent = p.parent.resolve(strict=True)
    _check(not (parent == root or root in parent.parents), "private output inside checkout")
    _check(not any((d / ".git").is_file() or (d / ".git" / "HEAD").exists()
                   for d in (parent, *parent.parents)),
           "private output inside another Git checkout")
    _check(not parent.stat().st_mode & 0o077 and parent.stat().st_uid == os.geteuid(),
           "output directory must be owned by the user and owner-only")
    data = (json.dumps(data, ensure_ascii=False, sort_keys=True) + "\n").encode()
    fd = os.open(parent / p.name, os.O_EXCL | os.O_CREAT | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def _checked_frame(doc, mode, corpus_pin):
    """Accept an independently pinned *actual Power* frame, not a near-shaped blob."""
    full = mode == "original"
    ma, pa = (17, 20) if full else (5, 5)
    ev = doc.get("evidence") or {}
    _check((doc.get("schema"), doc.get("presentation"),doc.get("subject"),doc.get("mode"),
            doc.get("approval"), doc.get("field"), doc.get("law_date")) ==
           ("v25-sector-set/1", "learner", "power", mode, "isolated_only",
            None if full else "distribution", None), "unrecognized active frame")
    _check((doc.get("max_points"), doc.get("duration_minutes")) ==
           (100 if full else 25, 90 if full else None), "wrong active scoring frame")
    _check((ev.get("corpus_count"), ev.get("corpus_sha256"), ev.get("major_count"),
            ev.get("part_count"), ev.get("blind_unique"),ev.get("past_threshold"),
            ev.get("peer_threshold")) == (539,corpus_pin,ma,pa,pa,PAST_THRESHOLD,PEER_THRESHOLD),
           "active receipt or corpus mismatch")
    rows = doc.get("items", [])
    _check(len(rows) == ma and len({g["kind"] for g in rows}) == ma, "active family collision")
    for i, g in enumerate(rows, 1):
        b = full and i > 14
        _check(g["number"] == i and g["section"] == ("B" if b else "A") and
               len(g["parts"]) == (2 if b else 1) and g["family"] == g["kind"] and
               g["domain"] in sa.FRAME["power"][3] and (full or g["domain"] == "distribution"),
               "wrong active field or section")
        for p in g["parts"]:
            _check(p["points"] == 5 and p["gates_passed"] is True and p["status"] == "candidate"
                   and len(p["choices"]) == 5 and p["choices"][p["answer_index"]]["id"] == p["answer_id"],
                   "ungated active row")
    return rows


def _declared():
    domains = sa.FRAME["power"][3]
    declared = {("pw_" + k, f.domain) for k, f in power_calc.F.items() if len(f.prompts) == 1}
    declared.update((k, d) for k, (_, d) in pl_knowledge.FILES.items() if d in domains)
    declared.update((k, d) for k, (d, _) in power_judgment.KINDS.items())
    return declared


def audit(corpus_path, assets, exam_path, practice_path, *, exam_sha256, practice_sha256, seed=20261218, draws=8):
    _check(type(seed) is int and 0 <= seed < 2**64 and type(draws) is int and
           1 <= draws <= 8 and seed + draws <= 2**64, "invalid bounded seed range")
    count, digest = sa.CORPORA["power"]
    corpus = load_corpus(corpus_path, expected_count=count, expected_sha256=digest)
    active_exam = _checked_frame(_pinned(exam_path, exam_sha256), "original", digest)
    active_c = _checked_frame(_pinned(practice_path, practice_sha256), "practice", digest)
    active = active_exam + active_c
    occupied = {g["kind"] for g in active}
    active_stems = tuple(p["stem"] for g in active for p in g["parts"])
    _check((len(active_exam), len(active_c), len(active_stems)) ==
           (17, 5, 25), "wrong active frame")
    for key in ("id", "case_fingerprint", "stem"):
        transform = _normalize if key == "stem" else str
        _check(len({transform(p[key]) for g in active for p in g["parts"]}) == len(active_stems),
               "active rows overlap")
    rows, holds, seen, versions = [], [], {}, set()
    for draw in range(seed, seed + draws):
        calc = power_calc.generate_power_groups(draw, corpus, holds=holds)
        base, rejected = pl_knowledge.groups("power", corpus, draw, assets)
        extra, extra_rejected = power_judgment.groups(corpus, draw, assets)
        holds.extend(rejected + extra_rejected)
        for typ, batch in (("calculation", calc), ("knowledge", base + extra)):
            for g in batch:
                if g["section"] != "A":
                    continue
                row = {**g, "source_type": typ}
                content = sa._content_identity(row)
                _check(g["id"] not in seen or seen[g["id"]] == content, "stable ID drift")
                seen[g["id"]] = content
                variant = g["id"], tuple(tuple(c["text"] for c in p["choices"]) for p in g["parts"])
                if variant not in versions:
                    versions.add(variant)
                    rows.append(row)

    def blind(typ, v):
        if typ == "calculation":
            return power_calc.solve_blind(v)
        if power_judgment.handles(v["stem"]):
            return power_judgment.solve_blind(v, assets)
        return pl_knowledge.solve_blind(v, assets)

    prepared = sa.prepare(rows, corpus, "power", blind)
    candidate_pool = sa._distinct_drill_pool(prepared, {"items": active})
    keep = [i for i, g in enumerate(candidate_pool[0]) if g["kind"] not in occupied]
    indices = {old: new for new, old in enumerate(keep)}
    avail = ([candidate_pool[0][i] for i in keep],
             [(indices[a], indices[b]) for a, b in candidate_pool[1] if a in indices and b in indices],
             candidate_pool[2])
    declaration = _declared()
    _check(all((g["kind"], g["domain"]) in declaration for g in prepared[0]), "undeclared family")
    witness = []
    by_domain = {}
    for d in sa.FRAME["power"][3]:
        inventory = {k for k, domain in declaration if domain == d}
        part = [g for g in avail[0] if g["domain"] == d]
        kinds = sorted({g["kind"] for g in part})
        _check(set(kinds) <= inventory - occupied, "occupied or undeclared family")
        witness.extend(next(g for g in part if g["kind"] == k) for k in kinds)
        try:
            sa.assemble(avail, "power", "practice", d)
            frame_status = "PASS"
        except ValueError as exc:
            if not str(exc).startswith("HOLD: infeasible "):
                raise
            frame_status = "HOLD"
        by_domain[d] = dict(physical_cases=len({g["id"] for g in part}), families=kinds,
                            static_free_family_ceiling=len(inventory-occupied),
                            distinct_families_short_of_five=max(0, 5-len(kinds)),
                            eligible_projections=len(part), homogeneous_five_gate=frame_status)

    parts = [p for g in witness for p in g["parts"]]
    for key in ("id", "case_fingerprint", "stem"):
        transform = _normalize if key == "stem" else str
        _check(len({transform(p[key]) for p in parts}) == len(parts), "witness identity collision")
    peer = max((max_similarity(p["stem"], tuple(q["stem"] for q in parts if q["id"] != p["id"]))
                for p in parts), default=None)
    cross = max((max_similarity(p["stem"], active_stems) for p in parts), default=None)
    past = max((p["past_score"] for p in parts), default=None)
    _check(peer is None or peer < PEER_THRESHOLD, "witness-to-witness near match")
    _check(cross is None or cross < PEER_THRESHOLD, "witness-to-active near match")
    _check(past is None or past < PAST_THRESHOLD, "witness-to-corpus near match")
    _check(all(blind(g["source_type"], {"stem": p["stem"], "choices": p["choices"]}) == p["answer_id"]
               for g in witness for p in g["parts"]), "blind replay disagreement")
    summary = dict(schema="power-reuse-audit/1", scope="isolated_candidates_only", corpus_count=count,
        corpus_pin=digest, active_pins={"exam":exam_sha256, "practice":practice_sha256}, active_fields=len(active_stems), first_seed=seed, draws=draws,
        declared_A_families=len(declaration), distinct_cases_drawn=len(seen), projections_drawn=len(rows),
        eligible_projections=len(prepared[0]), free_projections=len(avail[0]),
        free_distinct_cases=len({g["id"] for g in avail[0]}), blind_unique_representatives=len(parts),
        learner_projection_hold_count=len(prepared[2]), upstream_hold_count=len(holds),
        max_vs_corpus=past, max_vs_active=cross, max_vs_representatives=peer,
        thresholds=dict(corpus=PAST_THRESHOLD, peer=PEER_THRESHOLD), by_engine_bucket=by_domain,
        content_mapped_topic_counts=dict(Counter(TOPIC[g["kind"]] for g in witness if g["kind"] in TOPIC)),
        topic_mapping_hold=sorted(g["kind"] for g in witness if g["kind"] not in TOPIC))
    return summary, witness


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("corpus", "knowledge-assets", "active-exam", "active-practice"):
        p.add_argument("--" + arg, type=Path, required=True)
    p.add_argument("--active-exam-sha256", required=True, help="from a previously verified original-set receipt")
    p.add_argument("--active-practice-sha256", required=True, help="from a previously verified practice receipt")
    p.add_argument("--seed", type=int, default=20261218)
    p.add_argument("--draws", type=int, default=8)
    p.add_argument("--private-witness", type=Path, help="new file inside an owner-only directory outside checkout")
    a = p.parse_args()
    summary, witness = audit(a.corpus, a.knowledge_assets, a.active_exam, a.active_practice,
                             exam_sha256=a.active_exam_sha256, practice_sha256=a.active_practice_sha256,
                             seed=a.seed, draws=a.draws)
    if a.private_witness is not None:
        _save_new(a.private_witness, {"schema": "local-power-witness/1", "summary": summary, "items": witness})
    print(json.dumps(summary, ensure_ascii=False, sort_keys=True))

if __name__ == "__main__":
    main()
