"""Read-only reconstruction of the four pinned v4 source checkpoints.

Offline only. Run on quiescent private copies, not an untrusted upload. No code
in any evidence directory is loaded. A successful exit denotes matching inputs,
NOT independent review, content equality with a PDF, or permission to publish.
"""
import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path

from .catalog.checkpoint import sha256_file, verify_tree
from .completion_source import inspect_overlay, inventory
from .models import digest
from .phase3_source import DIGEST, R6_THEORY, SITTINGS, inspect_sitting, open_readonly
from .phase3b_source import _state

# Release-specific pins, not inferred from the supplied files. New revisions
# require separate review; no switch for ignoring mismatches.
ARCHIVE = "b6eb5ea84880654eb4f778de639f3d5de9c231444582250f70148236d73408e0"
DATABASE = "5829ab8528209fbf73cf7f50ceca3c22ef1027ce29d11e726b7c3293a682e59c"
REVIEWS = "78930e746d5ec9b1c399f7559eae86e1867a188993bb22b60877e6a4cc4ed72c"
BASE = "079e302177aeb6cb09377c8b9d64f7a816076c71645907eed7736090ca6b260f"
CORRECTED = "353304211028deefba05eb8d78499e3412ab4dabccc177fb2a30386e0bb2374f"


def _need(ok):
    if not ok:
        raise ValueError("private evidence mismatch")


def _file(root, name):
    p = root
    _need(not root.is_symlink() and root.is_dir() and "\\" not in name and ":" not in name)
    for part in name.split("/"):
        _need(part and not part.startswith("."))
        p = p / part
        _need(not p.is_symlink())
    _need(p.is_file())
    return p


def _manifest(root, expected):
    manifest = _file(root, "SHA256SUMS")
    _need(manifest.stat().st_size < 65536)
    raw = manifest.read_bytes()
    _need(sha256(raw).hexdigest() == expected)
    files = {}
    for line in raw.decode("ascii").splitlines():
        pin, name = line.split("  ", 1)
        _need(DIGEST.fullmatch(pin) and name not in files)
        _need(sha256_file(_file(root, name)) == pin)
        files[name] = pin

    def read(name):
        _need(name in files and name.endswith(".json"))
        data = _file(root, name).read_bytes()
        _need(sha256(data).hexdigest() == files[name])
        return json.loads(data)

    return read


def _project(previous):
    # Remove only the historical human annotations before comparing with a
    # freshly rebuilt inventory. Everything else must match, including order.
    for group in previous["queue"]:
        if group["rules"]:
            group.pop("prior")
            group.pop("source_private_revision")
            for row in group["rows"]:
                row.pop("prior_comparison", None)
    return previous


def _coverage(row):
    return dict(items=row["items"], units=row["units"], choices=row["choices"],
                histories=row["occurrences"], undated=row.get("unlocated_events", 0),
                competing_rows=row.get("competing_sources", 0),
                non_single_printed=row["units"] - row["single_printed_keys"],
                official=row["official_items"], expert=row["expert_items"],
                eligible=row["eligible_items"])


def _paper(db, origin, evidence, read, n, sitting):
    review = read(f"{n}/review.json")
    pins = read(f"{n}/pins.json")
    _need(digest(review) == pins["review"] and review["rule"] == digest(sitting.rules()))
    policy = "R06denkenpolicy.pdf" if sitting == R6_THEORY else "R07denkenpolicy_az.pdf"
    hashes = {k: sha256_file(_file(origin, "official/" + url.split("/")[-1]))
              for k, url in (("paper", sitting.profile.paper_url), ("key", sitting.profile.answers_url))}
    for k, v in dict(hashes, db=DATABASE, archive=ARCHIVE, policy=sha256_file(_file(evidence, policy))).items():
        _need(pins[k] == review[k] == v)
    # Re-run association against stored observations. Do not infer official
    # correctness from the position of an option or a matching content hash.
    points = sitting != R6_THEORY
    keys = {(row["number"], role): (answer, score if points else None)
            for row in review["rows"]
            for role, answer, score in zip(("main",) if len(row["points"]) == 1 else ("a", "b"),
                                           row["paper_key"], row["points"], strict=True)}
    _, current = inspect_sitting(db, sitting, official_key=keys, source_hashes=hashes, with_points=points)
    states = Counter()
    images = 0
    for row, slot, index, payload in zip(review["rows"], current["rules"]["slots"],
                                          current["slots"], pins["payloads"], strict=True):
        _need(row["rendered"] == [sha256_file(_file(evidence, f"{n}/p{page}.png")) for page in row["pages"]])
        images += len(row["pages"])
        _need(row["payload"] == payload and _state(row, slot, index) == row["state"])
        states[row["state"]] += 1
    _need(states == read("counts.json")[n]["states"])
    return dict(subject=sitting.profile.subject, slots=sum(states.values()), page_checks=images,
                states=dict(states)), review


def _overlay(base, corrected, review):
    record = corrected("comparison.json")
    _need(record["prior"] == BASE and record["old_audit_valid_for_revision"] is False)
    pins = corrected("pins-r2.json")
    original = base("original.json")
    _need(pins["old_manifest"] == REVIEWS and pins["db"] == DATABASE)
    _need(original["rights"] is original["signed_approval"] is False and original["delivery"] == "HOLD")
    frozen = iter(corrected("freeze.json")["rows"])
    questions = base("blind.json")["questions"]
    expert = corrected("expert-r2.json")["reports"]

    def replay(n, question):
        # Replay previously frozen selections; not a new blind calculation.
        _need(digest({"slot": n, **question}) == digest(questions[n-1]))
        votes = []
        for lane, (part, proof) in enumerate(zip(question["subquestions"], expert[str(n)], strict=True), 1):
            row = next(frozen, None)
            _need(row and row["q"] == n and row["lane"] == lane and row["unit"] == part["unit"] == proof["unit"])
            _need(type(row["selected"]) is int and 1 <= row["selected"] <= 5)
            ballot = [row["selected"] == i for i in range(1, 6)]
            _need(digest(ballot) == digest(proof["option_votes"]))
            votes.append(ballot)
        return votes

    result = inspect_overlay(R6_THEORY, comparison=review, original=original,
                             cards=corrected("cards-r2.json"), pins=pins, solve=replay)
    _need(not list(frozen) and len(questions) == len(expert) == result["slots"])
    _need(all(result[k] == record["results"][k] for k in ("slots", "units", "delivery", "expert_approvals", "rights")))
    return {"held_items": result["slots"], "prior_votes_replayed": result["units"],
            "routes": len(result["routes"]), "new_blind_review": False}


def preflight(origin, evidence, first, revised):
    reviews = _manifest(evidence, REVIEWS)
    base = _manifest(first, BASE)
    corrected = _manifest(revised, CORRECTED)
    _need(sha256_file(_file(origin, "source.tar.gz")) == ARCHIVE)
    root = origin / "catalog"
    files = reviews("input.json")
    _need(files["archive"] == ARCHIVE and files["files"]["catalog.sqlite3"] == DATABASE)
    for name, stamp in files["files"].items():
        _need(sha256_file(_file(root, name)) == stamp)
    _need({p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()} == set(files["files"]))
    _need(not any(p.is_symlink() for p in root.rglob("*")))
    snapshot = verify_tree(root, initial=True)
    path = root / "catalog.sqlite3"
    totals, queue = inventory(path, DATABASE)
    _need(digest(queue) == digest(_project(base("queue.json"))))
    papers = []
    with closing(open_readonly(path)) as db:
        for n, sitting in enumerate(SITTINGS):
            summary, review = _paper(db, origin, evidence, reviews, n, sitting)
            papers.append(summary)
            if sitting == R6_THEORY:
                overlay = _overlay(base, corrected, review)
    _need(sha256_file(path) == DATABASE)
    return {"state": "HOLD", "delivery": "HOLD", "catalog_files": len(files["files"]),
            "documents": snapshot["normalized_hashes_verified"],
            "subjects": {s: _coverage(row) for s, row in totals.items()},
            "prior_paper_observations": papers, "corrected_c": overlay,
            "blocked_by": ["source_review", "rights", "independent_approval", "signed_registration"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("origin", "evidence", "first", "revised"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args(argv)
    try:
        out = preflight(**vars(args))
    except Exception:
        # No paths, private values, or exception details in a CI/chat log.
        print(json.dumps({"state": "HOLD", "error": "private_inputs_not_verified"}))
        return 2
    print(json.dumps(out, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
