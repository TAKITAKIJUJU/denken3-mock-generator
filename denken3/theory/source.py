"""Read-only theory source analysis, separating official slot checks from source identity."""

from contextlib import closing
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3

from ..knowledge.models import CatalogRef
from .similarity import lexical_similarity
from .skills import catalog_summary, observe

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
    skills: frozenset[str] = frozenset()

    def metadata(self, candidate):
        return {"candidate": candidate.id, "topic": candidate.topic, "code": self.code,
                "catalog_pin": self.pointer.model_dump(), "official_scope": self.score,
                "catalog_blockers": self.blockers,
                "observed_skills": sorted(self.skills),
                "masked_text_similarity": round(lexical_similarity(candidate.stem, self.private_stem, mask=True), 4),
                "use": "coverage-and-similarity"}


class Analyzer:
    def __init__(self, path):
        self.path = Path(path).resolve()
        if not self.path.is_file() or any(Path(str(self.path)+suffix).exists() for suffix in ("-wal", "-journal")):
            raise ValueError("source analysis requires a quiescent catalog snapshot")

    def closest_wording(self, candidates):
        with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            stems = [json.loads(body).get("stem", "") for (body,) in db.execute("""
                SELECT c.body FROM current_items c JOIN documents d ON c.document=d.id
                WHERE d.subject='theory'
            """)]
        return {item.id: max((lexical_similarity(item.stem, stem, mask=True) for stem in stems), default=0.0)
                for item in candidates}

    def coverage(self):
        with closing(sqlite3.connect(self.path.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
            rows = db.execute("""SELECT d.topic,c.body FROM documents d JOIN current_items c ON c.document=d.id
                                 WHERE d.subject='theory' AND EXISTS (
                                    SELECT 1 FROM occurrences o WHERE (o.item,o.revision)=(c.id,c.revision)
                                    AND o.year BETWEEN 2023 AND 2025)""")
            summary = catalog_summary((topic, json.loads(body)) for topic, body in rows)
            summary["catalog_total"] = db.execute("""
                SELECT count(*) FROM documents d JOIN current_items c ON c.document=d.id
                WHERE d.subject='theory'
            """).fetchone()[0]
            summary["recent_occurrence_window"] = [
                {"year": year, "candidate_A": a, "candidate_B": b} for year, a, b in db.execute("""
                    SELECT o.year, count(DISTINCT CASE WHEN o.code LIKE '%-A%' THEN o.code END),
                           count(DISTINCT CASE WHEN o.code LIKE '%-B%' THEN o.code END)
                    FROM occurrences o JOIN current_items c ON (o.item,o.revision)=(c.id,c.revision)
                    JOIN documents d ON c.document=d.id
                    WHERE d.subject='theory' AND o.year BETWEEN 2023 AND 2025
                    GROUP BY o.year ORDER BY o.year
                """)
            ]
        return summary

    def select(self, item, *, preferred=None, limit=2, needs=()):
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
            """, (topic, preferred or "", f"%-{item.section}%", 40 if needs else limit)).fetchall()
        if needs:
            target = set(needs)
            rows.sort(key=lambda row: (
                row[6] == preferred, len(observe(json.loads(row[8])) & target),
                R7_TOPIC_CHECK.get(row[6]) == item.topic,
            ), reverse=True)
        for doc, rev, fingerprint, ident, item_rev, content_hash, code, blockers, body in rows[:limit]:
            scope = "official-topic-and-scoring" if R7_TOPIC_CHECK.get(code) == item.topic else "unresolved"
            yield Lead(CatalogRef(document=doc, revision=rev, input_sha256=fingerprint,
                                  item=ident, item_revision=item_rev, item_content_sha256=content_hash),
                       code, scope, blockers, json.loads(body).get("stem", ""), observe(json.loads(body)))
