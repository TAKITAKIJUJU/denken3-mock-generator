"""Sidecar SQLite store. Mutations and lineage changes commit together."""

from contextlib import closing, contextmanager
from datetime import date
import json
from pathlib import Path
import sqlite3

from ..models import canonical, digest
from .models import Artifact, Atom, Candidate, Evidence, LegalVersion, Recipe, Ref

APPLICATION_ID = 0x44334B4E
SCHEMA_VERSION = 2
SCHEMA = """
CREATE TABLE records (
    id TEXT NOT NULL,
    revision INTEGER NOT NULL CHECK(revision > 0),
    kind TEXT NOT NULL,
    body TEXT NOT NULL CHECK(json_valid(body)),
    sha256 TEXT NOT NULL CHECK(length(sha256) = 64),
    status TEXT NOT NULL,
    PRIMARY KEY(id, revision)
) STRICT;
CREATE TABLE heads (
    id TEXT PRIMARY KEY,
    revision INTEGER NOT NULL,
    FOREIGN KEY(id, revision) REFERENCES records
) STRICT;
CREATE TABLE dependencies (
    id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    input_id TEXT NOT NULL,
    input_rev INTEGER NOT NULL,
    CHECK(id <> input_id),
    PRIMARY KEY(id, revision, input_id),
    FOREIGN KEY(id, revision) REFERENCES records,
    FOREIGN KEY(input_id, input_rev) REFERENCES records
) STRICT;
CREATE INDEX dependencies_reverse ON dependencies(input_id, input_rev);
CREATE TABLE events (
    sequence INTEGER PRIMARY KEY,
    id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    occurred_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    from_status TEXT,
    to_status TEXT NOT NULL,
    reason TEXT NOT NULL,
    payload TEXT NOT NULL CHECK(json_valid(payload)),
    FOREIGN KEY(id, revision) REFERENCES records
) STRICT;
CREATE INDEX events_subject ON events(id, revision, sequence);
"""
MIGRATION_2 = """
CREATE TABLE certifications (
    id TEXT NOT NULL,
    revision INTEGER NOT NULL,
    body TEXT NOT NULL CHECK(json_valid(body)),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0, 1)),
    PRIMARY KEY(id, revision),
    FOREIGN KEY(id, revision) REFERENCES records
) STRICT;
"""

ANCESTORS = """
WITH RECURSIVE ancestors(id, revision) AS (
    SELECT ?, ?
    UNION
    SELECT d.input_id, d.input_rev FROM dependencies d JOIN ancestors a USING(id, revision)
)
"""
DESCENDANTS = """
WITH RECURSIVE descendants(id, revision) AS (
    SELECT ?, ?
    UNION
    SELECT d.id, d.revision FROM dependencies d JOIN descendants a
      ON (d.input_id, d.input_rev) = (a.id, a.revision)
)
"""
PAYLOADS = {"evidence": Evidence, "legal": LegalVersion, "atom": Atom,
            "template": Artifact, "verifier": Artifact, "recipe": Recipe, "problem": Candidate}


class KnowledgeStore:
    def __init__(self, path, *, catalog=None):
        self.path = Path(path).resolve()
        self.catalog = Path(catalog).resolve() if catalog else None
        if self.catalog and (self.path == self.catalog or
                             (self.path.exists() and self.catalog.exists() and self.path.samefile(self.catalog))):
            raise ValueError("the catalog and knowledge database must be separate files")
        with self.transaction() as db:
            app_id = db.execute("PRAGMA application_id").fetchone()[0]
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if app_id == 0 and version == 0 and not db.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone():
                self._ddl(db, SCHEMA)
                db.execute(f"PRAGMA application_id={APPLICATION_ID}")
                db.execute("PRAGMA user_version=1")
                version = 1
            elif app_id != APPLICATION_ID or version not in (1, SCHEMA_VERSION):
                raise ValueError("unrecognized knowledge database or schema version")
            if version == 1:
                self._ddl(db, MIGRATION_2)
                db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    @staticmethod
    def _ddl(db, script):
        # Execute statements individually because executescript commits outstanding writes.
        for statement in script.strip().rstrip(";").split(";"):
            db.execute(statement)

    @contextmanager
    def transaction(self, *, write=True):
        uri = self.path.as_uri() + ("?mode=rwc" if write else "?mode=ro")
        with closing(sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            with db:
                yield db

    @staticmethod
    def _row(db, ref):
        row = db.execute("SELECT * FROM records WHERE (id, revision)=(?, ?)", ref.key()).fetchone()
        if row is None:
            raise ValueError(f"missing reference: {ref.id}@{ref.revision}")
        return row

    @staticmethod
    def _payload(row):
        data = json.loads(row["body"])
        if digest(data) != row["sha256"] or data.get("kind") != row["kind"]:
            raise ValueError("record payload differs from its revision fingerprint")
        return PAYLOADS[row["kind"]].model_validate_json(row["body"])

    @staticmethod
    def _event(db, ref, old, new, reason, payload=None):
        db.execute("""INSERT INTO events(id, revision, from_status, to_status, reason, payload)
                      VALUES (?, ?, ?, ?, ?, ?)""",
                   (*ref.key(), old, new, reason, canonical(payload).decode()))

    def _transition(self, db, ref, row, new, reason, payload=None):
        db.execute("UPDATE records SET status=? WHERE (id, revision)=(?, ?)", (new, *ref.key()))
        self._event(db, ref, row["status"], new, reason, payload)

    def _active(self, db, ref, *, kind=None):
        row = self._row(db, ref)
        head = db.execute("SELECT revision FROM heads WHERE id=?", (ref.id,)).fetchone()
        if head is None or head["revision"] != ref.revision or row["status"] in {"stale", "rejected"}:
            raise ValueError(f"inactive reference: {ref.id}@{ref.revision}")
        if kind and row["kind"] != kind:
            raise ValueError(f"expected {kind}: {ref.id}@{ref.revision}")
        return row

    def _invalidate(self, db, ref, reason, *, replacement=None, include_root=True):
        rows = db.execute(DESCENDANTS + """
            SELECT r.* FROM records r JOIN descendants USING(id, revision)
            WHERE r.status NOT IN ('stale', 'rejected') ORDER BY id, revision
        """, ref.key()).fetchall()
        cause = {"root": ref.model_dump(), "replacement": replacement.model_dump() if replacement else None}
        for row in rows:
            affected = Ref(id=row["id"], revision=row["revision"])
            if affected == ref and not include_root:
                continue
            self._transition(db, affected, row, "stale", reason, cause)
            db.execute("UPDATE certifications SET active=0 WHERE (id, revision)=(?, ?)", affected.key())
        return [Ref(id=row["id"], revision=row["revision"]) for row in rows]

    def _register(self, db, ref, payload, links, *, status):
        # Immutable snapshots, with references encoded in the validated payload itself.
        body = payload.model_dump(mode="json")
        fingerprint = digest(body)
        head = db.execute("""SELECT r.* FROM heads h JOIN records r USING(id, revision)
                             WHERE h.id=?""", (ref.id,)).fetchone()
        last = head["revision"] if head else 0
        if ref.revision == last and head["sha256"] == fingerprint and head["kind"] == payload.kind:
            if head["status"] in {"stale", "rejected"}:
                raise ValueError("inactive revision cannot be registered again")
            return fingerprint
        if ref.revision != last + 1 or (head and head["kind"] != payload.kind):
            raise ValueError("registration requires the next revision of the same kind")

        inputs = {}
        for dependency, kind in links:
            self._active(db, dependency, kind=kind)
            if dependency.id in inputs and dependency != inputs[dependency.id]:
                raise ValueError("mixed versions of a dependency")
            inputs[dependency.id] = dependency
            if db.execute(ANCESTORS + "SELECT 1 FROM ancestors WHERE id=?", (*dependency.key(), ref.id)).fetchone():
                raise ValueError("cyclic dependency between stable IDs")

        db.execute("INSERT INTO records VALUES (?, ?, ?, ?, ?, ?)",
                   (*ref.key(), payload.kind, canonical(body).decode(), fingerprint, status))
        db.executemany("INSERT INTO dependencies VALUES (?, ?, ?, ?)",
                       [(*ref.key(), *dependency.key()) for dependency in inputs.values()])
        if head:
            self._invalidate(db, Ref(id=ref.id, revision=last), "revision replaced", replacement=ref)
        db.execute("""INSERT INTO heads VALUES (?, ?) ON CONFLICT(id)
                      DO UPDATE SET revision=excluded.revision""", ref.key())
        self._event(db, ref, None, status, "revision registered")
        return fingerprint

    def get(self, ref):
        with self.transaction(write=False) as db:
            row = dict(self._row(db, ref))
            row["body"] = json.loads(row["body"])
            return row

    def history(self, ref):
        with self.transaction(write=False) as db:
            self._row(db, ref)
            return [{**row, "payload": json.loads(row["payload"])} for row in db.execute(
                "SELECT * FROM events WHERE (id, revision)=(?, ?) ORDER BY sequence", ref.key()
            )]

    def impact(self, ref):
        with self.transaction(write=False) as db:
            self._row(db, ref)
            return [Ref(id=row["id"], revision=row["revision"]) for row in db.execute(
                DESCENDANTS + "SELECT * FROM descendants ORDER BY id, revision", ref.key()
            )]

    def revoke(self, ref, reason):
        if not reason.strip():
            raise ValueError("revocation reason required")
        with self.transaction() as db:
            self._row(db, ref)
            return self._invalidate(db, ref, reason)

    def _check_catalog(self, reference):
        if self.catalog is None:
            raise ValueError("a catalog snapshot is required for this evidence")
        if any(Path(str(self.catalog) + suffix).exists() for suffix in ("-wal", "-journal")):
            raise ValueError("catalog reference requires a quiescent snapshot")
        with closing(sqlite3.connect(self.catalog.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            row = db.execute("""SELECT d.latest_version, i.input_sha256
                                FROM documents d JOIN imports i ON d.id=i.document
                                WHERE d.id=? AND i.revision=?""",
                             (reference.document, reference.revision)).fetchone()
            if row != (reference.revision, reference.input_sha256):
                raise ValueError("catalog document revision or fingerprint mismatch")
            if reference.item is not None:
                row = db.execute("""SELECT document, revision, content_hash FROM current_items
                                    WHERE id=?""", (reference.item,)).fetchone()
                if row != (reference.document, reference.item_revision, reference.item_content_sha256):
                    raise ValueError("catalog item revision or fingerprint mismatch")

    def _validate_chain(self, db, ref, day, legal_context, *, check_periods=True):
        """Recheck temporal coverage, code and snapshot bindings at the point of use."""
        from .workflow import check_artifact, check_recipe

        self._active(db, ref)
        rows = db.execute(ANCESTORS + """
            SELECT r.* FROM records r JOIN ancestors USING(id, revision)
        """, ref.key()).fetchall()
        for row in rows:
            key = Ref(id=row["id"], revision=row["revision"])
            payload = self._payload(self._active(db, key))
            self._check_links(db, key, payload)
            if isinstance(payload, Evidence) and payload.catalog is not None:
                self._check_catalog(payload.catalog)
            elif isinstance(payload, Atom) and check_periods:
                if not payload.effective.includes(day):
                    raise ValueError("knowledge is outside its effective period")
            elif isinstance(payload, LegalVersion) and check_periods:
                if legal_context is None or payload.effective is None or not payload.effective.includes(
                        legal_context.legal_basis_date):
                    raise ValueError("legal basis date is outside confirmed coverage")
            elif isinstance(payload, Artifact):
                check_artifact(payload)
            elif isinstance(payload, Recipe):
                check_recipe(payload)
        return rows

    @staticmethod
    def _check_links(db, ref, payload):
        from .models import NormRule

        match payload:
            case Atom(citations=citations, prerequisites=prerequisites, rule=rule):
                links = [*prerequisites, *(citation.evidence for citation in citations)]
                if isinstance(rule, NormRule):
                    links.append(rule.legal)
            case LegalVersion(citation=citation, transitions=transitions):
                links = [citation.evidence, *(entry.citation.evidence for entry in transitions)]
            case Recipe(knowledge=knowledge, template=template, verifiers=verifiers):
                links = [*knowledge, template, *verifiers]
            case Candidate(recipe=recipe):
                links = [recipe]
            case _:
                links = []
        actual = {tuple(row) for row in db.execute(
            "SELECT input_id, input_rev FROM dependencies WHERE (id, revision)=(?, ?)", ref.key()
        )}
        if actual != {link.key() for link in links}:
            raise ValueError("dependency index differs from the pinned references")

    def revoke_certification(self, ref, reason):
        if not reason.strip():
            raise ValueError("revocation reason required")
        with self.transaction() as db:
            row = self._row(db, ref)
            update = db.execute("UPDATE certifications SET active=0 WHERE (id, revision)=(?, ?) AND active",
                                ref.key())
            if update.rowcount:
                self._event(db, ref, row["status"], row["status"], "certification revoked", {"reason": reason})
            return bool(update.rowcount)

    def certification(self, ref, *, day=None):
        day = day or date.today()
        with self.transaction(write=False) as db:
            self._row(db, ref)
            record = db.execute("SELECT body, active FROM certifications WHERE (id, revision)=(?, ?)",
                                ref.key()).fetchone()
            if record is None:
                return None
            from .models import Certification

            value = Certification.model_validate_json(record["body"])
            state = ("stale" if not record["active"] else "certified" if value.effective.includes(day) else "inactive")
            return {"state": state, **value.model_dump(mode="json")}
