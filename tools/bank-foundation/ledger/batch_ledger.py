"""Private, offline, digest-only production ledger; never a release authority."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass, field
from hashlib import sha256
import inspect
import json
import os
from pathlib import Path
import re
from secrets import token_hex
import sqlite3
import threading
import time

INPUT = {"subject", "input_sha256", "recipe_sha256", "checker_sha256",
         "contract_sha256", "environment_sha256"}
OUTPUT = {"artifact_sha256", "evidence_sha256"}
MAX_TRIES = 3
VALID = re.compile(r"[0-9a-f]{64}")
SCHEMA = """
CREATE TABLE IF NOT EXISTS policy(
  k INTEGER PRIMARY KEY CHECK(k=1), day_limit INTEGER NOT NULL CHECK(day_limit BETWEEN 1 AND 2048)
) STRICT;
CREATE TABLE IF NOT EXISTS jobs(
  id TEXT PRIMARY KEY, spec TEXT NOT NULL, state TEXT NOT NULL
    CHECK(state IN ('queued','running','pending_review','hold','failed','rejected')),
  tries INTEGER NOT NULL DEFAULT 0 CHECK(tries BETWEEN 0 AND 3),
  token_hash TEXT, expires INTEGER, result TEXT, result_hash TEXT,
  CHECK((state='running' AND token_hash IS NOT NULL AND expires IS NOT NULL)
     OR (state!='running' AND token_hash IS NULL AND expires IS NULL)),
  CHECK((result IS NULL)=(result_hash IS NULL)),
  CHECK(state!='pending_review' OR result_hash IS NOT NULL)
) STRICT;
CREATE INDEX IF NOT EXISTS ready ON jobs(state,expires);
CREATE TABLE IF NOT EXISTS events(
  seq INTEGER PRIMARY KEY, job TEXT NOT NULL REFERENCES jobs(id),
  at INTEGER NOT NULL, reason TEXT NOT NULL, ref TEXT
) STRICT;
CREATE INDEX IF NOT EXISTS budget ON events(reason,at);
CREATE TRIGGER IF NOT EXISTS immutable_log BEFORE UPDATE ON events
  BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS durable_log BEFORE DELETE ON events
  BEGIN SELECT RAISE(ABORT,'append only'); END;
"""


def digest(body: bytes) -> str:
    return sha256(body).hexdigest()


def check_hash(h):
    if not isinstance(h, str) or not VALID.fullmatch(h) or h == "0"*64:
        raise ValueError("invalid SHA-256")
    return h


def encode(data, expected):
    # Keep the old envelope and IDs byte-for-byte compatible. Strict jobs carry
    # one additional commitment in the hashed spec, never a caller-controlled
    # downgrade flag in the cache.
    if expected == INPUT and type(data) is dict and "strict_policy_sha256" in data:
        expected = INPUT | {"strict_policy_sha256"}
    if type(data) is not dict or set(data) != expected:
        raise ValueError("invalid envelope")
    for key, value in data.items():
        if key == "subject":
            if value not in ("law", "power", "theory"):
                raise ValueError("invalid subject")
        else:
            check_hash(value)
    if expected == OUTPUT and data["artifact_sha256"] == data["evidence_sha256"]:
        raise ValueError("artifact and evidence digests must differ")
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)


def job_digest(spec):
    return digest(b"denken3.batch.v1\x00" + encode(spec, INPUT).encode())


def checked(blob, h, keys):
    x = json.loads(blob)
    if blob != encode(x, keys) or (job_digest(x) if keys == INPUT else digest(blob.encode())) != h:
        raise ValueError("ledger digest mismatch")
    return x


def bound(n, hi):
    if type(n) is not int or not 1 <= n <= hi:
        raise ValueError("invalid batch bound")
    return n


@dataclass(frozen=True)
class Lease:
    job: str
    token: str = field(repr=False)
    spec: dict
    expires: int


class Stale(Exception):
    """A lease is no longer live; its output must not be attached."""


class Ledger:
    def __init__(self, db, *, day_limit=64, clock=time.time):
        self.db = Path(db)
        self.clock = clock
        bound(day_limit, 2048)
        # A trusted, non-shared parent directory is required; see README.
        if not self.db.exists():
            try:
                os.close(os.open(self.db, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            except FileExistsError:
                pass
        if self.db.is_symlink() or not self.db.is_file() or self.db.stat().st_mode & 0o077:
            raise PermissionError("use a private database")
        con = self._connect()
        try:
            if con.execute("PRAGMA user_version").fetchone()[0] not in (0, 1):
                raise ValueError("unsupported schema")
            if con.execute("PRAGMA journal_mode=WAL").fetchone()[0] != "wal":
                raise RuntimeError("WAL required")
            con.executescript("BEGIN IMMEDIATE;\n" + SCHEMA)
            con.execute("INSERT OR IGNORE INTO policy VALUES(1,?)", (day_limit,))
            if con.execute("SELECT day_limit FROM policy WHERE k=1").fetchone()[0] != day_limit:
                raise ValueError("policy changed")
            con.execute("PRAGMA user_version=1")
            con.commit()
        finally:
            con.close()

    def _connect(self):
        con = sqlite3.connect(self.db, timeout=5, isolation_level=None)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA synchronous=FULL")
        return con

    @contextmanager
    def _tx(self):
        con = self._connect()
        try:
            con.execute("BEGIN IMMEDIATE")
            yield con, int(self.clock())
            con.commit()
        except BaseException:
            con.rollback()
            raise
        finally:
            con.close()

    @staticmethod
    def _event(con, now, job, reason, ref=None):
        con.execute("INSERT INTO events(job,at,reason,ref) VALUES(?,?,?,?)",
                    (job, now, reason, ref))

    def enqueue(self, spec):
        text = encode(spec, INPUT)
        job = job_digest(json.loads(text))
        with self._tx() as (con, now):
            if con.execute("INSERT OR IGNORE INTO jobs(id,spec,state) VALUES(?,?,'queued')",
                           (job, text)).rowcount:
                self._event(con, now, job, "enqueue")
            elif con.execute("SELECT spec FROM jobs WHERE id=?", (job,)).fetchone()[0] != text:
                raise ValueError("inconsistent ledger")
        return job

    def claim(self, *, lease_seconds=600):
        bound(lease_seconds, 3600)
        with self._tx() as (con, now):
            for row in con.execute("SELECT id,tries FROM jobs WHERE state='running' AND expires<=?",
                                   (now,)).fetchall():
                state = "failed" if row["tries"] >= MAX_TRIES else "queued"
                con.execute("UPDATE jobs SET state=?,token_hash=NULL,expires=NULL WHERE id=?",
                            (state, row["id"]))
                self._event(con, now, row["id"], "expired_" + state)
            limit = con.execute("SELECT day_limit FROM policy WHERE k=1").fetchone()[0]
            used = con.execute("SELECT count(*) FROM events WHERE reason='claim' AND at>=?",
                               (now - now % 86400,)).fetchone()[0]
            if used >= limit:
                return None
            row = con.execute("SELECT id,spec FROM jobs WHERE state='queued' AND tries<? "
                              "ORDER BY tries,rowid LIMIT 1", (MAX_TRIES,)).fetchone()
            if not row:
                return None
            spec = checked(row["spec"], row["id"], INPUT)
            token = token_hex(32)
            con.execute("UPDATE jobs SET state='running',tries=tries+1,token_hash=?,expires=? WHERE id=?",
                        (digest(token.encode()), now+lease_seconds, row["id"]))
            self._event(con, now, row["id"], "claim")
            return Lease(row["id"], token, spec, now+lease_seconds)

    def is_live(self, lease):
        if not isinstance(lease, Lease) or job_digest(lease.spec) != lease.job:
            return False
        with self._tx() as (con, now):
            row = con.execute("SELECT 1 FROM jobs WHERE id=? AND state='running' "
                              "AND token_hash=? AND expires>?",
                              (lease.job, digest(lease.token.encode()), now)).fetchone()
            return row is not None

    def assert_live(self, lease):
        if not self.is_live(lease):
            raise Stale()

    def settle(self, lease, result=None, *, failure=None, strict_policy=None):
        if (result is None) == (failure is None) or failure not in (None, "transient", "invalid", "hold"):
            raise ValueError("supply exactly one result or failure code")
        text = encode(result, OUTPUT) if result is not None else None
        ref = digest(text.encode()) if text else None
        with self._tx() as (con, now):
            row = con.execute("SELECT tries FROM jobs WHERE id=? AND state='running' "
                              "AND token_hash=? AND expires>?",
                              (lease.job, digest(lease.token.encode()), now)).fetchone()
            if not row or job_digest(lease.spec) != lease.job:
                raise Stale()
            if result is not None and "strict_policy_sha256" in lease.spec:
                # The transaction may have waited for a writer across a validity boundary.
                if type(strict_policy) is not dict:
                    raise ValueError("strict settlement requires a policy")
                raw_policy = json.dumps(strict_policy, ensure_ascii=False, sort_keys=True,
                                        separators=(",", ":"), allow_nan=False).encode()
                if (digest(raw_policy) != lease.spec["strict_policy_sha256"]
                        or not strict_policy["valid_from"] <= now < strict_policy["expires_at"]):
                    text = ref = None
                    failure = "hold"
            state = {"hold": "hold", "invalid": "rejected", None: "pending_review",
                     "transient": "queued" if row["tries"] < MAX_TRIES else "failed"}[failure]
            con.execute("UPDATE jobs SET state=?,result=?,result_hash=?,token_hash=NULL,expires=NULL "
                        "WHERE id=?", (state, text, ref, lease.job))
            self._event(con, now, lease.job, state, ref)
            return state

    def cached(self, job, verify):
        """verify(purpose, h, spec) or verify(purpose, h) or legacy verify(h) must return True."""
        return self._cached(job, verify, None)

    def _cached_bound(self, job, policy_hash, verify):
        """Only for the pipeline's trusted three-argument verifier. Not a signature."""
        return self._cached(job, verify, check_hash(policy_hash))

    def _cached(self, job, verify, policy_hash):
        params = list(inspect.signature(verify).parameters.values())
        has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in params)
        positional = [p for p in params
                      if p.kind in (inspect.Parameter.POSITIONAL_ONLY,
                                    inspect.Parameter.POSITIONAL_OR_KEYWORD)]
        arity = 3 if has_varargs or len(positional) >= 3 else len(positional)
        if arity < 1:
            raise ValueError("verify callback must accept at least one argument")
        with self._tx() as (con, now):
            row = con.execute("SELECT * FROM jobs WHERE id=? AND state='pending_review'",
                              (check_hash(job),)).fetchone()
            if not row:
                return None
            spec = checked(row["spec"], job, INPUT)
            if spec.get("strict_policy_sha256") != policy_hash:
                return None  # old callbacks cannot read or demote strict jobs, or vice versa
            if policy_hash is not None and (len(positional) != 3 or has_varargs):
                return None
            result = checked(row["result"], row["result_hash"], OUTPUT)
            ok = True
            for purpose, h in sorted(result.items()):
                if arity >= 3:
                    matched = verify(purpose, h, dict(spec)) is True
                elif arity == 2:
                    matched = verify(purpose, h) is True
                else:
                    matched = verify(h) is True
                if not matched:
                    ok = False
                    break
            if not ok:
                con.execute("UPDATE jobs SET state='hold' WHERE id=?", (job,))
                self._event(con, now, job, "cache_unverified", row["result_hash"])
                return None
            return result

    def report(self):
        with self._tx() as (con, now):
            return {"states": dict(con.execute("SELECT state,count(*) FROM jobs GROUP BY state")),
                    "claims_today": con.execute("SELECT count(*) FROM events WHERE reason='claim' "
                                                "AND at>=?", (now-now%86400,)).fetchone()[0],
                    "limit": con.execute("SELECT day_limit FROM policy WHERE k=1").fetchone()[0]}


def run_batch(ledger, process, *, max_claims=16, workers=2, stop=None, lease_seconds=600):
    """process(spec) is a trusted local function. No external runners or API calls."""
    bound(workers, 8)
    budget = iter(range(bound(max_claims, 2048)))
    lock = threading.Lock()
    stop = stop if stop is not None else threading.Event()

    def consume():
        count = 0
        while True:
            with lock:
                if stop.is_set() or next(budget, None) is None:
                    break
                lease = ledger.claim(lease_seconds=lease_seconds)
            if not lease:
                break
            count += 1
            try:
                if "strict_policy_sha256" in lease.spec:
                    raise ValueError("strict jobs require pipeline.process")
                result = process(dict(lease.spec))
                encode(result, OUTPUT)
            except (TimeoutError, InterruptedError):
                opts = {"failure": "transient"}
            except Exception:
                # Do not log input, exception bodies, tokens or solver output.
                opts = {"failure": "hold"}
            else:
                opts = {"result": result}
            try:
                ledger.settle(lease, **opts)
            except Stale:
                continue
        return count

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(consume) for _ in range(workers)]
        return sum(f.result() for f in futures)
