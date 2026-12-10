"""Read-only theory source analysis, separating official slot checks from source identity."""

from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3

from ..knowledge.models import CatalogRef
from .similarity import lexical_similarity

TOPICS = {
    "electrostatics": "静電気", "electromagnetism": "電磁気", "dc": "直流回路", "ac": "単相交流",
    "three-phase": "三相交流", "transient": "過渡現象", "measurement": "電気計測",
    "semiconductor": "電子理論", "electronics": "電子回路",
}
PAPER = "https://www.shiken.or.jp/chief/upload/20250831_ch_third_q01.pdf"
ANSWER = "https://www.shiken.or.jp/chief/upload/20250831_ch_third_a01.pdf"
# Topic and scoring checks only, using the official printed question and answer table.
# An occurrence absent from this list may still be a valid catalog research lead.
R7_TOPIC_CHECK = {
    "R7上-A1": "electrostatics", "R7上-A2": "electrostatics",
    "R7上-A3": "electromagnetism", "R7上-A4": "electromagnetism",
    "R7上-A6": "dc", "R7上-A7": "dc", "R7上-A8": "ac", "R7上-A9": "ac",
    "R7上-A10": "transient", "R7上-A11": "semiconductor", "R7上-A12": "semiconductor",
    "R7上-A13": "electronics", "R7上-B15": "three-phase", "R7上-B16": "measurement",
    "R7上-B17": "electrostatics", "R7上-B18": "electronics",
}


@dataclass(frozen=True)
class Lead:
    pointer: CatalogRef
    code: str
    score: str
    blockers: int
    private_stem: str

    def metadata(self, candidate):
        return {"candidate": candidate.id, "topic": candidate.topic, "code": self.code,
                "catalog_pin": self.pointer.model_dump(), "official_scope": self.score,
                "catalog_blockers": self.blockers,
                "masked_text_similarity": round(lexical_similarity(candidate.stem, self.private_stem, mask=True), 4),
                "use": "coverage-and-similarity"}


class Analyzer:
    def __init__(self, path):
        self.path = Path(path).resolve()
        if not self.path.is_file() or any(Path(str(self.path)+suffix).exists() for suffix in ("-wal", "-journal")):
            raise ValueError("source analysis requires a quiescent catalog snapshot")

    def select(self, item, *, preferred=None, limit=2):
        topic = TOPICS[item.topic]
        with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            rows = db.execute("""
                SELECT d.id,d.latest_version,d.latest_input,c.id,c.revision,c.content_hash,
                       o.code, c.blockers, c.body
                FROM documents d JOIN current_items c ON c.document=d.id
                JOIN occurrences o ON (c.id,c.revision)=(o.item,o.revision)
                WHERE d.subject='theory' AND d.topic=?
                ORDER BY (o.code=?) DESC, (o.year=2025 AND o.session='first') DESC,
                         (o.code LIKE ?) DESC, c.blockers, o.year DESC, o.code, c.id
                LIMIT ?
            """, (topic, preferred or "", f"%-{item.section}%", limit)).fetchall()
        for doc, rev, fingerprint, ident, item_rev, content_hash, code, blockers, body in rows:
            scope = "official-topic-and-scoring" if R7_TOPIC_CHECK.get(code) == item.topic else "unresolved"
            yield Lead(CatalogRef(document=doc, revision=rev, input_sha256=fingerprint,
                                  item=ident, item_revision=item_rev, item_content_sha256=content_hash),
                       code, scope, blockers, json.loads(body).get("stem", ""))
