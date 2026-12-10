"""Revisioned SQLite catalog and read-only source search for authors."""

from collections import Counter
from contextlib import closing, contextmanager
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from urllib.parse import urlsplit

from ..models import digest
from ..sources import CODE
from .adapt import load_document, strict_loads
from .checks import findings
from .schema import CatalogDocument, Sha, Nonempty, Number
from ..models import Model

IMPORTER_VERSION = "1.0.0"
POWER_V3_IMPORTER_VERSION = "1.1.0"
POWER_V3_PUBLISHED_ANSWER_IMPORTER_VERSION = "1.1.1"
LAW_V3_SOURCE_PAGES_IMPORTER_VERSION = "1.0.1"
V2_IMPORTER_VERSION = "1.0.2"
# Keep existing item fingerprints when an adapter update leaves the item and findings intact.
V2_ITEM_HASH_VERSION = "1.0.1"
DDL = """
CREATE TABLE IF NOT EXISTS documents(
    id TEXT PRIMARY KEY, subject TEXT NOT NULL, topic TEXT NOT NULL, filename TEXT NOT NULL,
    source TEXT NOT NULL, latest_input TEXT NOT NULL, latest_version INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS imports(
    document TEXT NOT NULL REFERENCES documents, revision INTEGER NOT NULL,
    input_sha256 TEXT NOT NULL, archive TEXT NOT NULL,
    PRIMARY KEY(document,revision), UNIQUE(document,input_sha256));
CREATE TABLE IF NOT EXISTS items(
    id TEXT PRIMARY KEY, document TEXT NOT NULL REFERENCES documents, local_id TEXT NOT NULL,
    active INTEGER NOT NULL CHECK(active IN (0,1)), current_rev INTEGER NOT NULL,
    UNIQUE(document,local_id),
    FOREIGN KEY(id,current_rev) REFERENCES versions(item,revision) DEFERRABLE INITIALLY DEFERRED);
CREATE TABLE IF NOT EXISTS versions(
    item TEXT NOT NULL REFERENCES items, revision INTEGER NOT NULL,
    content_hash TEXT NOT NULL, body TEXT NOT NULL,
    blockers INTEGER NOT NULL, unconfirmed INTEGER NOT NULL,
    PRIMARY KEY(item,revision));
CREATE TABLE IF NOT EXISTS targets(
    item TEXT NOT NULL, revision INTEGER NOT NULL, target TEXT NOT NULL, data TEXT NOT NULL,
    PRIMARY KEY(item,revision,target), FOREIGN KEY(item,revision) REFERENCES versions);
CREATE TABLE IF NOT EXISTS choices(
    item TEXT NOT NULL, revision INTEGER NOT NULL, target TEXT NOT NULL, number INTEGER NOT NULL,
    data TEXT NOT NULL, PRIMARY KEY(item,revision,target,number),
    FOREIGN KEY(item,revision,target) REFERENCES targets);
CREATE TABLE IF NOT EXISTS occurrences(
    item TEXT NOT NULL, revision INTEGER NOT NULL, ordinal INTEGER NOT NULL, code TEXT NOT NULL,
    year INTEGER, session TEXT NOT NULL, original_number INTEGER, data TEXT NOT NULL,
    PRIMARY KEY(item,revision,ordinal), FOREIGN KEY(item,revision) REFERENCES versions);
CREATE INDEX IF NOT EXISTS occurrence_code ON occurrences(code);
CREATE TABLE IF NOT EXISTS circuits(
    item TEXT NOT NULL, revision INTEGER NOT NULL, name TEXT NOT NULL, role TEXT NOT NULL,
    data TEXT NOT NULL, PRIMARY KEY(item,revision,name), FOREIGN KEY(item,revision) REFERENCES versions);
CREATE TABLE IF NOT EXISTS circuit_nodes(
    item TEXT NOT NULL, revision INTEGER NOT NULL, circuit TEXT NOT NULL, node TEXT NOT NULL,
    PRIMARY KEY(item,revision,circuit,node), FOREIGN KEY(item,revision,circuit) REFERENCES circuits);
CREATE TABLE IF NOT EXISTS node_references(
    item TEXT NOT NULL, revision INTEGER NOT NULL, circuit TEXT NOT NULL,
    path TEXT NOT NULL, reported_node TEXT NOT NULL, resolved_node TEXT,
    CHECK(resolved_node IS NULL OR resolved_node=reported_node),
    FOREIGN KEY(item,revision,circuit) REFERENCES circuits,
    FOREIGN KEY(item,revision,circuit,resolved_node) REFERENCES circuit_nodes);
CREATE TABLE IF NOT EXISTS findings(
    item TEXT NOT NULL, revision INTEGER NOT NULL, code TEXT NOT NULL, path TEXT NOT NULL,
    blocking INTEGER NOT NULL, FOREIGN KEY(item,revision) REFERENCES versions);
CREATE TABLE IF NOT EXISTS search_text(
    item TEXT PRIMARY KEY REFERENCES items, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews(
    item TEXT NOT NULL, revision INTEGER NOT NULL, gate TEXT NOT NULL
        CHECK(gate IN ('specialist','official','production')),
    content_hash TEXT NOT NULL, reviewer TEXT NOT NULL, evidence TEXT NOT NULL,
    PRIMARY KEY(item,revision,gate), FOREIGN KEY(item,revision) REFERENCES versions);
CREATE VIEW IF NOT EXISTS current_items AS
    SELECT i.id, i.document, i.local_id, v.revision, v.content_hash, v.body, v.blockers, v.unconfirmed,
           1 AS ingested,
           NOT EXISTS(SELECT 1 FROM findings f WHERE f.item=i.id AND f.revision=v.revision AND f.code IN
             ('circuit_node_unresolved','circuit_reference_omitted','calculation_target_unmatched',
              'missing_stem','choice_count_not_five','occurrence_code_unparsed','missing_occurrence'))
             AS structure_verified,
           EXISTS(SELECT 1 FROM reviews r WHERE r.item=i.id AND r.revision=v.revision
                  AND r.content_hash=v.content_hash AND r.gate='specialist') AS specialist_verified,
           EXISTS(SELECT 1 FROM reviews r WHERE r.item=i.id AND r.revision=v.revision
                  AND r.content_hash=v.content_hash AND r.gate='official') AS official_verified,
           EXISTS(SELECT 1 FROM reviews r WHERE r.item=i.id AND r.revision=v.revision
                  AND r.content_hash=v.content_hash AND r.gate='production') AS production_review
      FROM items i JOIN versions v ON i.id=v.item AND i.current_rev=v.revision WHERE i.active=1;
CREATE VIEW IF NOT EXISTS eligible_items AS
    SELECT * FROM current_items WHERE specialist_verified AND official_verified AND production_review
      AND blockers=0 AND unconfirmed=0
      AND EXISTS(SELECT 1 FROM documents d WHERE d.id=current_items.document
                 AND json_extract(d.source,'$.pdf_hash_verified')=1);
"""


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))


def text_fields(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for child in value:
            yield from text_fields(child)
    elif isinstance(value, dict):
        for child in value.values():
            yield from text_fields(child)


class OfficialRecord(Model):
    code: Nonempty
    question_document_sha256: Sha
    answer_document_sha256: Sha
    question_url: Nonempty
    answer_url: Nonempty
    answers: dict[Nonempty, list[Number]]


class Catalog:
    def __init__(self, path):
        self.path = Path(path)
        with self.connect() as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version not in (0, 1):
                raise ValueError(f"unsupported SQLite catalog version: {version}")
            if version == 0 and db.execute(
                "SELECT 1 FROM sqlite_schema WHERE type='table' LIMIT 1"
            ).fetchone():
                raise ValueError("database exists without a compatible catalog schema")
            db.executescript(DDL)
            try:
                db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(item UNINDEXED,text,tokenize='trigram')")
                self.trigram = True
            except sqlite3.OperationalError as exc:
                if "no such" not in str(exc) and "tokenizer" not in str(exc):
                    raise
                self.trigram = False
            db.execute("PRAGMA user_version=1")

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=30)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db

    def import_bytes(self, data, *, pdf=None):
        raw = strict_loads(data)
        doc = load_document(raw)
        if pdf is not None:
            import pymupdf

            pdf_hash = sha256(Path(pdf).read_bytes()).hexdigest()
            if doc.source.pdf_sha256 and pdf_hash != doc.source.pdf_sha256:
                raise ValueError("actual PDF hash differs from declaration")
            with pymupdf.open(pdf) as source:
                if len(source) != doc.source.reported_pages:
                    raise ValueError("PDF page count differs from declaration")
            doc.source.pdf_sha256 = pdf_hash
            doc.source.pdf_hash_verified = True
        return self._import(doc, raw)

    def _import(self, doc: CatalogDocument, raw):
        source = doc.source.model_dump(mode="json")
        is_v2 = doc.source.input_version == "2"
        importer_version = V2_IMPORTER_VERSION if is_v2 else IMPORTER_VERSION
        if doc.subject == "power" and doc.source.input_version == "3" and "source_pdf" in raw:
            importer_version = POWER_V3_IMPORTER_VERSION
            if any("published_answer" in p.source_verbatim for p in doc.problems):
                importer_version = POWER_V3_PUBLISHED_ANSWER_IMPORTER_VERSION
        if doc.subject == "law" and "source_pdf" in raw and any(
            f.code == "law_source_page_missing" for p in doc.problems for f in p.findings
        ):
            importer_version = LAW_V3_SOURCE_PAGES_IMPORTER_VERSION
        item_hash_version = V2_ITEM_HASH_VERSION if is_v2 else IMPORTER_VERSION
        input_hash = digest([raw, source, importer_version])
        document = digest([doc.subject, doc.topic, doc.source.filename])
        changes = Counter()
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute("SELECT latest_input,latest_version FROM documents WHERE id=?", (document,)).fetchone()
            if old and old["latest_input"] == input_hash:
                return {"document": document, "topic": doc.topic, "unchanged": len(doc.problems)}
            if old and db.execute("SELECT 1 FROM imports WHERE document=? AND input_sha256=?",
                                  (document, input_hash)).fetchone():
                raise ValueError("this input was superseded; use the current extraction")
            document_rev = 1 if not old else old["latest_version"] + 1
            db.execute("""INSERT INTO documents VALUES(?,?,?,?,?,?,?)
                ON CONFLICT(id) DO UPDATE SET source=excluded.source, latest_input=excluded.latest_input,
                                              latest_version=excluded.latest_version""",
                       (document, doc.subject, doc.topic, doc.source.filename, dump(source), input_hash, document_rev))
            db.execute("INSERT INTO imports VALUES(?,?,?,?)", (document, document_rev, input_hash, dump(raw)))
            active = {row["id"] for row in db.execute("SELECT id FROM items WHERE document=? AND active=1", (document,))}
            for item in doc.problems:
                ident = digest([document, item.local_id])
                active.discard(ident)
                body = item.model_dump(mode="json")
                checks = findings(item)
                fingerprint = digest([body, source, [f.model_dump() for f in checks], item_hash_version])
                current = db.execute("""SELECT i.current_rev, i.active, v.content_hash FROM items i JOIN versions v
                    ON v.item=i.id AND v.revision=i.current_rev WHERE i.id=?""", (ident,)).fetchone()
                if current and current["content_hash"] == fingerprint:
                    if not current["active"]:
                        db.execute("UPDATE items SET active=1 WHERE id=?", (ident,))
                        self._index(db, ident, item)
                    changes["unchanged"] += 1
                    continue
                revision = 1 if not current else current["current_rev"] + 1
                db.execute("""INSERT INTO items VALUES(?,?,?,?,?)
                          ON CONFLICT(id) DO UPDATE SET active=1,current_rev=excluded.current_rev""",
                           (ident, document, item.local_id, 1, revision))
                db.execute("INSERT INTO versions VALUES(?,?,?,?,?,?)", (ident, revision, fingerprint, dump(body),
                           sum(f.blocking for f in checks), len(item.unconfirmed_items)))
                self._children(db, ident, revision, item, checks)
                self._index(db, ident, item)
                changes["inserted" if current is None else "updated"] += 1
            for ident in active:
                db.execute("UPDATE items SET active=0 WHERE id=?", (ident,))
                db.execute("DELETE FROM search_text WHERE item=?", (ident,))
                if self.trigram:
                    db.execute("DELETE FROM terms WHERE item=?", (ident,))
                changes["retired"] += 1
        return {"document": document, "topic": doc.topic, **changes}

    def _children(self, db, ident, rev, item, checks):
        prefix = (ident, rev)
        for target in item.targets:
            db.execute("INSERT INTO targets VALUES(?,?,?,?)", (*prefix, target.id, target.model_dump_json()))
            db.executemany("INSERT INTO choices VALUES(?,?,?,?,?)",
                           [(*prefix, target.id, c.number, c.model_dump_json()) for c in target.choices])
        db.executemany("INSERT INTO occurrences VALUES(?,?,?,?,?,?,?,?)",
                       [(*prefix, n, h.code, h.year, h.session, h.original_number, h.model_dump_json())
                        for n, h in enumerate(item.occurrences, 1)])
        for c in item.circuits:
            db.execute("INSERT INTO circuits VALUES(?,?,?,?,?)", (*prefix, c.name, c.role, c.model_dump_json()))
            db.executemany("INSERT INTO circuit_nodes VALUES(?,?,?,?)", [(*prefix, c.name, n) for n in c.nodes])
            nodes = set(c.nodes)
            db.executemany("INSERT INTO node_references VALUES(?,?,?,?,?,?)",
                           [(*prefix, c.name, r.path, r.reported_node,
                             r.reported_node if r.reported_node in nodes else None) for r in c.references])
        db.executemany("INSERT INTO findings VALUES(?,?,?,?,?)",
                       [(*prefix, f.code, f.path, f.blocking) for f in checks])

    def _index(self, db, ident, item):
        knowledge_material = [
            value for target in item.targets if target.knowledge is not None for choice in target.choices
            for value in text_fields([choice.rationale, choice.knowledge_evidence.model_dump(mode="json")
                                      if choice.knowledge_evidence else None])
        ]
        text = "\n".join([item.stem, *text_fields(item.ai_analysis.model_dump(mode="json")),
                          *(value for t in item.targets for value in text_fields(t.solution)), *knowledge_material])
        if item.subject_fields.kind == "law":
            text += "\n" + "\n".join(text_fields(item.subject_fields.model_dump(mode="json")))
        db.execute("INSERT OR REPLACE INTO search_text VALUES(?,?)", (ident, text))
        if self.trigram:
            db.execute("DELETE FROM terms WHERE item=?", (ident,))
            db.execute("INSERT INTO terms VALUES(?,?)", (ident, text))

    def search(self, term, *, subject=None, production=False, limit=50):
        term = term.strip()
        if not term or "\0" in term:
            return []
        view = "eligible_items" if production else "current_items"
        with self.connect() as db:
            lookup = f"""SELECT DISTINCT c.id,c.local_id,c.revision,d.subject,d.topic
                         FROM {view} c JOIN documents d ON c.document=d.id """
            if CODE.fullmatch(term):
                lookup += "JOIN occurrences s ON s.item=c.id AND s.revision=c.revision WHERE s.code=?"
                param = term
            elif self.trigram and len(term) >= 3:
                lookup += "JOIN terms ON terms.item=c.id WHERE terms MATCH ?"
                param = '"' + term.replace('"', '""') + '"'
            else:
                lookup += "JOIN search_text s ON s.item=c.id WHERE s.text LIKE ? ESCAPE '\\'"
                param = "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            lookup += " AND (? IS NULL OR d.subject=?) ORDER BY d.subject,d.topic,c.local_id LIMIT ?"
            return [dict(row) for row in db.execute(lookup, (param, subject, subject, min(500, max(1, limit))))]

    def get(self, item, *, production=False):
        """Return a current editorial record by stable ID."""
        view = "eligible_items" if production else "current_items"
        with self.connect() as db:
            row = db.execute(f"SELECT * FROM {view} WHERE id=?", (item,)).fetchone()
            if row is None:
                return None
            result = dict(row)
            result["body"] = json.loads(result["body"])
            result["findings"] = [dict(f) for f in db.execute(
                "SELECT code,path,blocking FROM findings WHERE item=? AND revision=? ORDER BY rowid",
                (item, row["revision"]))]
            return result

    def review(self, item, content_hash, *, gate, reviewer, evidence, official=()):
        """Local editorial operation. No import path can populate reviews."""
        if gate not in ("specialist", "official", "production") or not reviewer.strip() or not evidence.strip():
            raise ValueError("review gate, reviewer and evidence required")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM current_items WHERE id=?", (item,)).fetchone()
            if row is None or row["content_hash"] != content_hash:
                raise ValueError("inactive item or stale review hash")
            rev = row["revision"]
            records = []
            if gate == "official":
                records = [OfficialRecord.model_validate(record) for record in official]
                codes = {r[0] for r in db.execute("SELECT code FROM occurrences WHERE item=? AND revision=?", (item,rev))}
                if not codes or codes != {r.code for r in records} or len(codes) != len(records):
                    raise ValueError("official evidence is required for each occurrence")
                urls = [urlsplit(url) for r in records for url in (r.question_url, r.answer_url)]
                if any(u.scheme != "https" or u.hostname not in ("shiken.or.jp", "www.shiken.or.jp")
                       for u in urls):
                    raise ValueError("reviewed official exam-center HTTPS sources required")
                ids = {r[0] for r in db.execute("SELECT target FROM targets WHERE item=? AND revision=?", (item,rev))}
                if any(set(r.answers) != ids or any(not a or len(a) != len(set(a)) for a in r.answers.values())
                       for r in records):
                    raise ValueError("official answer evidence required for every target")
            if gate == "production":
                source, = db.execute("SELECT source FROM documents WHERE id=?", (row["document"],)).fetchone()
                typed = all(t["kind"] != "unknown" for t in json.loads(row["body"])["targets"])
                if (not typed or row["blockers"] or row["unconfirmed"] or not json.loads(source)["pdf_hash_verified"]
                        or not row["structure_verified"] or not row["official_verified"]
                        or not row["specialist_verified"]):
                    raise ValueError("unresolved items cannot become production eligible")
            db.execute("INSERT INTO reviews VALUES(?,?,?,?,?,?)", (item, rev, gate, content_hash, reviewer,
                       dump({"note": evidence, "sources": [r.model_dump() for r in records]})))

    def overview(self):
        with self.connect() as db:
            result = []
            for doc in db.execute("SELECT * FROM documents ORDER BY subject,topic"):
                source = json.loads(doc["source"])
                fields = dict(subject=doc["subject"], topic=doc["topic"], filename=doc["filename"],
                              pages_reported=source["reported_pages"], pdf_hash_verified=source["pdf_hash_verified"])
                rows = db.execute("SELECT * FROM current_items WHERE document=?", (doc["id"],)).fetchall()
                fields.update(items=len(rows), ingested=len(rows), structure_verified=sum(r["structure_verified"] for r in rows),
                              held=sum(r["blockers"] > 0 or r["unconfirmed"] > 0 or not r["official_verified"]
                                       or not r["specialist_verified"] for r in rows),
                              with_blocking_findings=sum(r["blockers"] > 0 for r in rows),
                              specialist_verified=sum(r["specialist_verified"] for r in rows),
                              official_verified=sum(r["official_verified"] for r in rows))
                fields["production_eligible"] = db.execute(
                    "SELECT count(*) FROM eligible_items WHERE document=?", (doc["id"],)).fetchone()[0]
                for table in ("targets", "choices", "occurrences"):
                    fields[table] = db.execute(f"""SELECT count(*) FROM {table} t JOIN current_items c
                        ON t.item=c.id AND t.revision=c.revision WHERE c.document=?""", (doc["id"],)).fetchone()[0]
                fields["findings"] = {r[0]: r[1] for r in db.execute("""SELECT f.code,count(*) FROM findings f
                    JOIN current_items c ON f.item=c.id AND f.revision=c.revision
                    WHERE c.document=? GROUP BY f.code""", (doc["id"],))}
                result.append(fields)
        return result
