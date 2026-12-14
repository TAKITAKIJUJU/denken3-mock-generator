"""Stage 3 P1: append-only generic capability registry sharing the private quality SQLite DB.

Records mechanical/offline capability state by (subject, topic, route, feature, revision)
with explicit evidence digests and code/lock versions. Never inflates OSS presence or
synthetic fixtures into real-material verification, and never grants admission.
"""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Callable

from contracts.bank_ir import canonical, decode, digest, sha

VERSION = "bank-capability/v1"
SUBJECTS = ("theory", "power", "law", "common")
ROUTES = ("source", "recipe", "blueprint", "direct_ai", "knowledge_graph", "offline_bundle")
UNSUPPORTED_GEN_ROUTES = frozenset({"blueprint", "direct_ai", "knowledge_graph"})
FEATURES = (
    "generation",
    "verification",
    "diagram",
    "similarity",
    "difficulty",
    "audit",
    "delivery",
)
STATES = ("unsupported", "prototype", "verified", "manual_only", "not_applicable", "HOLD")
APPLICABILITY = ("none", "synthetic_only", "offline_candidate_review")
EVIDENCE_KINDS = ("none", "oss_install", "synthetic_fixture", "offline_reviewed_evidence")
TOPIC_RE = re.compile(r"\A(\*|[A-Za-z0-9._:-]{1,80})\Z")
REASON_RE = re.compile(r"\A[A-Za-z0-9._:/ -]{1,160}\Z")

DDL = """
CREATE TABLE IF NOT EXISTS capability_records_v1(
  scope_key TEXT NOT NULL,
  revision INTEGER NOT NULL CHECK(revision>=1),
  record_hash TEXT NOT NULL UNIQUE,
  record BLOB NOT NULL,
  PRIMARY KEY(scope_key, revision)
) STRICT;
CREATE TRIGGER IF NOT EXISTS no_update_capability BEFORE UPDATE ON capability_records_v1
  BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS no_delete_capability BEFORE DELETE ON capability_records_v1
  BEGIN SELECT RAISE(ABORT,'append only'); END;
"""


def _require(ok: bool, msg: str = "invalid capability record") -> None:
    if not ok:
        raise ValueError(msg)


def scope_key(row: dict) -> str:
    return f"{row['subject']}/{row['topic']}/{row['route']}/{row['feature']}"


@dataclass(frozen=True)
class GenerationRegistration:
    """Trusted offline operator input, NEVER from the row, CLI or candidate CAS."""
    scope: str
    evidence_kind: str
    code_sha256: str
    dependency_lock_sha256: str
    checker_sha256: str
    review_sha256: str
    producer: str
    reviewer: str
    valid_from: int
    expires_at: int
    read: Callable[[str], bytes]


def _restricted(row):
    return row["feature"] == "generation" and row["route"] in UNSUPPORTED_GEN_ROUTES


def _promoted(row):
    return _restricted(row) and row["state"] in ("prototype", "verified")


def _confirmed(row, registrations):
    """Exact current scope + independently pinned review, rechecked on every read."""
    if not registrations:
        return False
    r = registrations.get(scope_key(row))
    if type(r) is not GenerationRegistration:
        return False
    try:
        review, *proofs = row["evidence_sha256"]
        if not (r.scope == scope_key(row) and r.evidence_kind == row["evidence_kind"]
                and r.code_sha256 == row["code_sha256"]
                and r.dependency_lock_sha256 == row["dependency_lock_sha256"]
                and digest(r.checker_sha256) != r.code_sha256
                and review == r.review_sha256
                and all(type(v) is str and v != "*" and TOPIC_RE.fullmatch(v)
                        for v in (r.producer, r.reviewer))
                and r.producer != r.reviewer
                and type(r.valid_from) is type(r.expires_at) is int
                and 0 <= r.valid_from <= time.time() < r.expires_at):
            return False
        # The first digest pins the receipt; omit only itself from its preimage.
        expected = canonical(dict(schema="generation-review/1",
            record={**row, "evidence_sha256": proofs},
            checker_sha256=r.checker_sha256, producer=r.producer, reviewer=r.reviewer,
            valid_from=r.valid_from, expires_at=r.expires_at))
        if sha(expected) != review or r.read(review) != expected:
            return False
        for key in proofs:
            blob = r.read(key)
            if type(blob) is not bytes or not blob or sha(blob) != key:
                return False
        return time.time() < r.expires_at
    except Exception:
        # Unavailable/invalid private evidence cannot promote; no payload in logs.
        return False


def validate(row: dict, *, registrations=None) -> dict:
    _shape(row)
    if _promoted(row):
        _require(_confirmed(row, registrations), "generation registration unconfirmed")
    return row


def _shape(row: dict) -> dict:
    expected = {
        "schema",
        "admission",
        "subject",
        "topic",
        "route",
        "feature",
        "revision",
        "state",
        "applicability",
        "evidence_kind",
        "evidence_sha256",
        "code_sha256",
        "dependency_lock_sha256",
        "reason",
    }
    _require(type(row) is dict and set(row) == expected, "invalid capability envelope")
    _require(row["schema"] == VERSION, "unsupported capability schema")
    _require(row["admission"] == "HOLD", "capability record cannot authorize admission")
    _require(row["subject"] in SUBJECTS, "invalid subject")
    _require(type(row["topic"]) is str and TOPIC_RE.fullmatch(row["topic"]) is not None, "invalid topic")
    _require(row["route"] in ROUTES, "invalid route")
    _require(row["feature"] in FEATURES, "invalid feature")
    _require(type(row["revision"]) is int and 1 <= row["revision"] <= 2**31 - 1, "invalid revision")
    _require(row["state"] in STATES, "invalid state")
    _require(row["applicability"] in APPLICABILITY, "invalid applicability")
    _require(row["evidence_kind"] in EVIDENCE_KINDS, "invalid evidence_kind")
    digest(row["code_sha256"])
    digest(row["dependency_lock_sha256"])

    ev = row["evidence_sha256"]
    _require(type(ev) is list and len(ev) <= 32 and len(ev) == len(set(ev)), "invalid evidence list")
    for h in ev:
        digest(h)

    reason = row["reason"]
    if reason is not None:
        _require(type(reason) is str and REASON_RE.fullmatch(reason) is not None, "invalid reason")

    state = row["state"]
    app = row["applicability"]
    ek = row["evidence_kind"]

    if (ek == "none") != (len(ev) == 0):
        raise ValueError("evidence_kind and evidence_sha256 presence mismatch")

    if _promoted(row):
        _require(row["subject"] != "common" and row["topic"] != "*" and len(ev) >= 2,
                 "a concrete scope, review and proof are required")
        _require((state, app, ek) in (
            ("prototype", "synthetic_only", "synthetic_fixture"),
            ("verified", "offline_candidate_review", "offline_reviewed_evidence"),
        ), "generation evidence outside applicability")
    elif _restricted(row):
        _require(state in ("unsupported", "HOLD") and app == "none",
                 "unsupported generation route cannot be promoted")

    if state in ("unsupported", "not_applicable"):
        _require(app == "none", "unsupported/not_applicable must have applicability='none'")
    if state in ("HOLD", "unsupported"):
        _require(reason is not None, "HOLD/unsupported requires explicit reason")

    # Anti-inflation rules: insufficient evidence, OSS install alone, or synthetic fixtures
    # alone must NEVER be recorded as verified for real/candidate materials.
    if state in ("prototype", "verified"):
        _require(len(ev) > 0 and ek != "none", "missing evidence for prototype/verified")
        _require(app != "none", "prototype/verified requires explicit applicability")
    if ek == "oss_install":
        _require(state != "verified" and app != "offline_candidate_review",
                 "OSS installation alone cannot verify capability")
    if ek == "synthetic_fixture":
        _require(not (state == "verified" and app == "offline_candidate_review"),
                 "synthetic fixture alone cannot verify candidate-material capability")
    if state == "verified" and app == "offline_candidate_review":
        _require(ek == "offline_reviewed_evidence" and len(ev) > 0,
                 "candidate-review verification requires reviewed offline evidence")
    return row


def _open_private_db(path: Path) -> Path:
    path = Path(path)
    if not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    if path.is_symlink() or not path.is_file() or path.stat().st_mode & 0o077:
        raise PermissionError("private database required")
    return path


def ingest(path: Path, rows, *, registrations=None, verify_evidence: Callable[[str], bool] | None = None) -> dict:
    db_path = _open_private_db(path)
    with closing(sqlite3.connect(db_path)) as db:
        db.executescript(DDL)
        with db:
            db.execute("BEGIN IMMEDIATE")
            for row in rows:
                checked = validate(row, registrations=registrations)
                raw = canonical(checked)
                key = scope_key(checked)
                commit = sha(raw)
                prev = db.execute(
                    "SELECT record_hash FROM capability_records_v1 WHERE scope_key=? AND revision=?",
                    (key, checked["revision"]),
                ).fetchone()
                if prev:
                    _require(prev[0] == commit, "conflicting capability revision")
                else:
                    db.execute(
                        "INSERT INTO capability_records_v1 VALUES(?,?,?,?)",
                        (key, checked["revision"], commit, raw),
                    )
        return readback(db, registrations=registrations, verify_evidence=verify_evidence)


def readback(db: sqlite3.Connection, *, registrations=None,
             verify_evidence: Callable[[str], bool] | None = None) -> dict:
    declared_counts: Counter[str] = Counter()
    effective_counts: Counter[str] = Counter()
    by_feature: dict[str, Counter[str]] = {f: Counter() for f in FEATURES}
    entries = []
    query = """
    SELECT t.scope_key, t.revision, t.record_hash, t.record
    FROM capability_records_v1 t
    JOIN (
      SELECT scope_key, max(revision) AS revision
      FROM capability_records_v1
      GROUP BY scope_key
    ) latest USING(scope_key, revision)
    ORDER BY t.scope_key
    """
    rows = db.execute(query).fetchall()
    for key, rev, commit, raw in rows:
        _require(sha(raw) == commit, "corrupt capability record hash")
        row = _shape(decode(raw))
        _require((key, rev) == (scope_key(row), row["revision"]), "capability key mismatch")
        declared = row["state"]
        effective = declared
        effective_reason = row["reason"]
        evidence_ok = not _promoted(row) or _confirmed(row, registrations)
        if verify_evidence is not None and row["evidence_sha256"]:
            evidence_ok = evidence_ok and all(verify_evidence(h) is True for h in row["evidence_sha256"])
        if not evidence_ok and effective not in ("unsupported", "not_applicable", "HOLD"):
            effective = "HOLD"
            effective_reason = "missing_or_unverified_evidence"
        declared_counts[declared] += 1
        effective_counts[effective] += 1
        by_feature[row["feature"]][effective] += 1
        entries.append({
            "scope_key": key,
            "revision": rev,
            "record_hash": commit,
            "subject": row["subject"],
            "topic": row["topic"],
            "route": row["route"],
            "feature": row["feature"],
            "declared_state": declared,
            "effective_state": effective,
            "applicability": row["applicability"] if effective == declared else "none",
            "evidence_kind": row["evidence_kind"],
            "evidence_verified": evidence_ok if verify_evidence is not None or _promoted(row) else None,
            "code_sha256": row["code_sha256"],
            "dependency_lock_sha256": row["dependency_lock_sha256"],
            "reason": effective_reason,
            "admission": "HOLD",
        })
    return {
        "schema": VERSION,
        "admission": "HOLD",
        "scopes": len(entries),
        "declared_states": dict(declared_counts),
        "effective_states": dict(effective_counts),
        "by_feature": {f: dict(by_feature[f]) for f in FEATURES if by_feature[f]},
        "entries": entries,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private_db", type=Path)
    ap.add_argument("--append", type=Path, help="UTF-8 JSON Lines of bank-capability/v1 records")
    args = ap.parse_args()
    if args.append:
        with args.append.open("rb") as stream:
            out = ingest(args.private_db, (decode(line) for line in stream if line.strip()))
    else:
        uri = args.private_db.resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as con:
            out = readback(con)
    print(json.dumps(out, sort_keys=True, indent=2))
