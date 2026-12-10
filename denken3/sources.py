"""Local PDF cache and provenance-aware Japanese search."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
import re
import sqlite3

import pymupdf
from pydantic import Field

from .models import ID, Model, Text

CODE = re.compile(r"(?:[HSR][0-9]{1,2}(?:上|下)?)-[AB][0-9]{1,2}(?:-[ab])?")


class Occurrence(Model):
    code: Text
    subject: ID
    source_id: ID
    official_answer: str | None = None
    review: str = "unverified"


class CanonicalPastQuestion(Model):
    id: ID
    text: Text
    occurrences: list[Occurrence] = Field(min_length=1)
    identical_confirmed: bool = False


def extract(path: Path, *, page: int, kind: str, origin: str, image_path: Path | None = None):
    """Cache one page for human review. No inferred official answer or OCR confidence."""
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
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.execute("INSERT INTO items VALUES (?,?,?) ON CONFLICT(id) DO UPDATE "
                       "SET content=excluded.content, record=excluded.record",
                       (record.id, record.text, record.model_dump_json()))
            db.execute("DELETE FROM occurrences WHERE id = ?", (record.id,))
            for occurrence in record.occurrences:
                if not CODE.fullmatch(occurrence.code):
                    raise ValueError("invalid occurrence code")
                db.execute("INSERT INTO occurrences VALUES (?,?,?)", (occurrence.subject, occurrence.code, record.id))
            if self.trigram:
                db.execute("DELETE FROM terms WHERE id = ?", (record.id,))
                db.execute("INSERT INTO terms VALUES (?,?)", (record.id, record.text))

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
