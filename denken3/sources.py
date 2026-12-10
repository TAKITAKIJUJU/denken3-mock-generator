"""Local PDF cache and provenance-aware Japanese search."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
from typing import Literal

import pymupdf
from pydantic import Field

from .models import ID, Model, Subject, Text

CODE = re.compile(r"(?:[HSR][1-9][0-9]?(?:上|下)?)-[AB][1-9][0-9]?(?:-[ab])?")


class Occurrence(Model):
    code: Text
    subject: Subject
    source_id: ID
    official_answer: str | None = None
    review: Literal["unverified", "needs_human_review"] = "unverified"


class CanonicalPastQuestion(Model):
    id: ID
    text: Text
    occurrences: list[Occurrence] = Field(min_length=1)
    identical_confirmed: bool = False


def require_distinct_paths(*paths):
    existing = [path for path in paths if path is not None]
    for i, path in enumerate(existing):
        for other in existing[:i]:
            if path.resolve() == other.resolve() or (path.exists() and other.exists() and path.samefile(other)):
                raise ValueError("Source, image and cache paths must be distinct.")


def extract(path: Path, *, page: int, kind: str, origin: str, image_path: Path | None = None):
    """Cache one page for human review. No inferred official answer or OCR confidence."""
    require_distinct_paths(path, image_path)
    cache = {"kind": kind, "origin": origin, "page": page, "status": "needs_human_review"}
    try:
        data = path.read_bytes()
        cache["sha256"] = sha256(data).hexdigest()
        with pymupdf.open(stream=data, filetype="pdf") as document:
            if not 1 <= page <= len(document):
                raise ValueError("page outside document")
            pdf_page = document[page-1]
            text = pdf_page.get_text()
            cache.update(text=text, method="pymupdf_text", confidence=None,
                         regions=[list(block[:4]) for block in pdf_page.get_text("blocks")],
                         page_rect=list(pdf_page.rect))
            if image_path:
                image_path.parent.mkdir(parents=True, exist_ok=True)
                pdf_page.get_pixmap().save(image_path)
                cache["image"] = str(image_path)
            cache["reason"] = ("verify text, figures and official answer"
                               if text.strip() and "\ufffd" not in text
                               else "missing or unreliable embedded text; inspect original")
    except (OSError, ValueError, RuntimeError) as exc:
        cache["reason"] = str(exc)
    return cache


class SourceIndex:
    def __init__(self, path, topics):
        self.path = path
        self.topics = topics
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("CREATE TABLE IF NOT EXISTS items(id TEXT PRIMARY KEY, content TEXT, record TEXT)")
            db.execute("""CREATE TABLE IF NOT EXISTS occurrences(
                subject TEXT, code TEXT, id TEXT REFERENCES items(id), PRIMARY KEY(subject, code))""")
            try:
                db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(id UNINDEXED, content, tokenize='trigram')")
                self.trigram = True
            except sqlite3.OperationalError as exc:
                if "no such" not in str(exc) and "tokenizer" not in str(exc):
                    raise
                self.trigram = False

    def put(self, record: CanonicalPastQuestion):
        record = CanonicalPastQuestion.model_validate(record.model_dump())
        if record.identical_confirmed or any(o.official_answer is not None for o in record.occurrences):
            raise ValueError("Official answers and identity claims require reviewed primary sources.")
        keys = [(o.subject, o.code) for o in record.occurrences]
        if any(not CODE.fullmatch(code) for _, code in keys):
            raise ValueError("invalid occurrence code")
        if len(keys) != len(set(keys)):
            raise ValueError("duplicate occurrence in record")
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute("PRAGMA foreign_keys = ON")
                db.execute("INSERT INTO items VALUES (?,?,?) ON CONFLICT(id) DO NOTHING",
                           (record.id, record.text, record.model_dump_json()))
                stored, = db.execute("SELECT record FROM items WHERE id = ?", (record.id,)).fetchone()
                if CanonicalPastQuestion.model_validate_json(stored) != record:
                    raise ValueError("Canonical source ID already has different content.")
                db.executemany("INSERT INTO occurrences VALUES (?,?,?) ON CONFLICT(subject, code) DO NOTHING",
                               [(subject, code, record.id) for subject, code in keys])
                for subject, code in keys:
                    owner, = db.execute("SELECT id FROM occurrences WHERE subject = ? AND code = ?",
                                        (subject, code)).fetchone()
                    if owner != record.id:
                        raise ValueError("Occurrence belongs to a different canonical source record.")
                if self.trigram:
                    db.execute("DELETE FROM terms WHERE id = ?", (record.id,))
                    db.execute("INSERT INTO terms VALUES (?,?)", (record.id, record.text))
        except sqlite3.IntegrityError as exc:
            raise ValueError("Source registration conflicts with the index.") from exc

    def search(self, term, subject=None):
        term = term.strip()
        if not term:
            return []
        with closing(sqlite3.connect(self.path)) as db:
            if CODE.fullmatch(term):
                return [dict(id=id_, relevance="occurrence") for (id_,) in db.execute(
                    "SELECT DISTINCT id FROM occurrences WHERE code = ? AND (? IS NULL OR subject = ?) ORDER BY id",
                    (term, subject, subject))]
            expanded = [(term, "literal")]
            for relation in ("synonyms", "related"):
                for terms in self.topics[relation]:
                    if term in terms:
                        expanded.extend((t, relation) for t in terms if t != term)
            results = {}
            for query, relation in expanded:
                for id_ in self._match(db, query):
                    if subject is None or db.execute(
                        "SELECT 1 FROM occurrences WHERE id=? AND subject=?", (id_, subject)
                    ).fetchone():
                        results.setdefault(id_, dict(id=id_, relevance=relation))
            return list(results.values())

    def _match(self, db, term):
        if self.trigram and len(term) >= 3 and "\0" not in term:
            quoted = '"' + term.replace('"', '""') + '"'
            try:
                return [row[0] for row in db.execute("SELECT id FROM terms WHERE terms MATCH ? ORDER BY id", (quoted,))]
            except sqlite3.OperationalError:
                pass
        escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return [row[0] for row in db.execute(
            "SELECT id FROM items WHERE content LIKE ? ESCAPE '\\' ORDER BY id", (f"%{escaped}%",))]
