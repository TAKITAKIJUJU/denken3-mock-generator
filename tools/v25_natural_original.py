"""Isolated original-mode admission against a jointly drawn real written sitting.

Never mounts a catalog, edits a candidate, rerolls on shortages or infers CBT
frequencies. This is a compositional subgate, not approval or empirical calibration.
Only frozen, independently identified existing original payloads can be returned.
"""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

from denken3.engine_foundation.bank_corpus import load_corpus, max_similarity
from denken3.engine_foundation.theory_bank import PAST_THRESHOLD, PEER_THRESHOLD
from denken3.engine_foundation.theory_elective import route_metrics
from denken3.engine_foundation.workload_calibration import _code, compare
from tools.v25_power_reuse_audit import _checked_frame

TYPES = "CMKU"
RECENT = tuple(f"{y}-{t}" for y in range(2022, 2027) for t in ("first", "second")
               if (y, t) != (2026, "second"))
REFERENCE = "0bacc82d0a5c6334de717e723b0cb4fb95cbb451116ceaab3a719700b477fd4d"
THEORY_DETAIL = "524affe13277586ca7495ea057eba9168378c55f9d2441d62e5ed5f2bdee0f83"
# Frozen analyst-reviewed original artifacts; a caller cannot bless a different
# payload by supplying a self-declared source tag or its own expected digest.
DATA = {
    "theory": (579, "77f8a47e190e983c10f0c98cce54e82d723f0422518bcfb4ed2d0cc0466e5440",
               "526708d1bc362194262e61a0889776ed75419419ff19890472264bfe201b9688"),
    "power": (539, "0fd2a7a68256c1b609bb8ab86123f71852851ab324c395601bbb45d087ada353",
              "10dc2141f2d17146176e4151bebf9f2b0b87347adf6a373ccd23205c2ddcbf22"),
}


def require(condition, message):
    if not condition:
        raise ValueError("HOLD: " + message)


def pinned(path, digest):
    raw = Path(path).read_bytes()
    require(sha256(raw).hexdigest() == digest, "artifact digest mismatch")
    return json.loads(raw)


def counts(values):
    c = Counter(values)
    require(not (c.keys() - set(TYPES)), "unknown type")
    return {k: c[k] for k in TYPES}


def profiles(subject, reference, detail=None):
    require(subject in DATA and reference["schema"] == "written-exam-trend-baseline.v1"
            and reference["independent_origin_targets"] is None, "reference or mode")
    r = reference["subjects"][subject]
    require(r["scope"] == dict(fiscal_year_start=1996, end="2026-first", sittings=35,
                               active_positions=DATA[subject][0]), "corpus scope")
    rows = r["two_sittings_era"]["per_sitting"]
    require(set(rows) == set(RECENT), "incomplete like-format cohort")
    positions = {}
    if subject == "theory":
        require(detail is not None, "missing elective positions")
        for source in (detail["registered_type_per_position"],
                       detail["recent6_holdout_check"]["missing7_reviewed_separately"]):
            for pos, v in source.items():
                require(pos not in positions or positions[pos] == v, "conflicting position")
                positions[pos] = v
    output = {}
    for s in RECENT:
        row = rows[s]
        for sec, n in (("A",14),("B",4 if subject == "theory" else 3)):
            c = row[sec]
            require(set(c) == set(TYPES) and all(type(v) is int and v >= 0 for v in c.values())
                    and sum(c.values()) == n, "incomplete section including unknowns")
        bpos = None
        if subject == "theory":
            prefix = "theory:" + s.replace("-", ":") + ":"
            bpos = tuple(positions.get(prefix+str(i)) for i in range(15,19))
            require(counts(bpos) == row["B"], "elective section/position disagreement")
        output[s] = dict(A=row["A"], B=row["B"], positions=bpos)
    return output


def draw(seed, subject):
    require(type(seed) is int and 0 <= seed < 2**64 and subject in DATA, "invalid draw")
    # A deterministic seeded random index, not a draw per class or per section.
    from random import Random
    key = f"natural-written/v1:{subject}:{seed}".encode("ascii")
    return RECENT[Random(sha256(key).digest()).randrange(len(RECENT))]


def class_of(major):
    bands = _code(major).split("/")
    kinds = {band[0] for band in bands}
    require(kinds and kinds <= {"C", "K"}, "unreviewed workload code")
    return next(iter(kinds)) if len(kinds) == 1 else "M"


def check_section(obs, target):
    require(not obs["U"] and sum(obs.values()) == sum(target.values()), "candidate/official majors")
    if any(obs[k] < target[k] for k in "CMK"):
        return "MISMATCH"
    return "UNRESOLVED" if target["U"] else "MATCH"


def profile_gate(subject, a, b, target):
    """Compare whole frame and, for Theory, BOTH actual scored paths using the same sitting."""
    atype = check_section(counts(a), target["A"])
    state = {"A": atype, "offered_B": check_section(counts(b), target["B"])}
    if subject == "theory":
        ref = target["positions"]
        require(len(b) == len(ref) == 4 and counts(ref) == target["B"], "offered frame")
        for choice in (17, 18):
            idx = (0, 1, choice-15)
            tests = [("UNRESOLVED" if ref[i] == "U" else
                      "MATCH" if b[i] == ref[i] else "MISMATCH") for i in idx]
            state[str(choice)] = worst([atype, *tests])
    else:
        require(subject == "power" and len(b) == 3, "fixed frame")
        state["fixed"] = worst(state.values())
    return {"state": worst(state.values()), "checks": state}


def worst(states):
    states = tuple(states)
    return next(s for s in ("MISMATCH", "UNRESOLVED", "MATCH") if s in states)


def select_isolated(subject, *, reference_path, corpus_path, original_path, seed, detail_path=None):
    """Return the unchanged candidate or None, plus entirely non-spoiler diagnostics."""
    s = draw(seed, subject)  # No candidate information can influence which reference gets drawn.
    rs = profiles(subject, pinned(reference_path, REFERENCE),
                  pinned(detail_path, THEORY_DETAIL) if subject == "theory" else None)
    n, corpus_sha, frame_sha = DATA[subject]
    corpus = load_corpus(corpus_path, expected_count=n, expected_sha256=corpus_sha)
    doc = pinned(original_path, frame_sha)
    require(doc["evidence"]["corpus_sha256"] == corpus_sha and doc["evidence"]["corpus_count"] == n,
            "receipt not from reference corpus")
    work = compare(subject, doc)
    gs = doc["items"]
    if subject == "theory":
        for choice in (17, 18):
            route_metrics(gs, [choice])
    else:
        _checked_frame(doc, "original", corpus_sha)
    parts = [p for g in gs for p in g["parts"]]
    require(len({p["id"] for p in parts}) == len(parts) and
            all(p["gates_passed"] is True and p["status"] == "candidate" for p in parts),
            "unverified parts")
    past = max(max_similarity(p["stem"], corpus) for p in parts)
    peer = max(max_similarity(p["stem"], tuple(q["stem"] for q in parts if q is not p)) for p in parts)
    require(past < PAST_THRESHOLD and peer < PEER_THRESHOLD, "similarity")
    a = [class_of(g) for g in gs[:14]]
    b = [class_of(g) for g in gs[14:]]
    matches = {s0: profile_gate(subject, a, b, ref) for s0, ref in rs.items()}
    eligibility = matches[s]["state"] == "MATCH" and all(
        v["structural_gate"] == "REVIEW" for v in work.values())
    return (doc if eligibility else None), {
        "subject": subject, "selected_written_sitting": s, "seed": seed,
        "all_sittings": matches, "observed": {"A": counts(a), "B": counts(b), "B_order": b},
        "original_fields_checked": len(parts), "past_positions_checked": n,
        "max_past_similarity": round(past, 3), "max_peer_similarity": round(peer, 3),
        "legacy_workload": {k:v["structural_gate"] for k,v in work.items()},
        "result": "MATCH_FOR_ISOLATED_REVIEW" if eligibility else "HOLD",
        "absolute_difficulty": "NOT_MEASURED", "CBT_frequencies": "NOT_MEASURED",
        "official_topic_joint_distribution": "NOT_MEASURED",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("subject", choices=DATA)
    for k in ("reference-path", "corpus-path", "original-path"):
        p.add_argument("--"+k, required=True, type=Path)
    p.add_argument("--detail-path", type=Path)
    p.add_argument("--seed", type=int, required=True)
    opts = vars(p.parse_args())
    if opts["subject"] == "theory" and not opts["detail_path"]:
        p.error("Theory requires --detail-path")
    try:
        candidate, report = select_isolated(**opts)
    except (ValueError, KeyError, OSError, TypeError) as e:
        print(json.dumps({"result":"HOLD","reason":str(e)}, ensure_ascii=False)); return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if candidate is not None else 2


if __name__ == "__main__":
    raise SystemExit(main())
