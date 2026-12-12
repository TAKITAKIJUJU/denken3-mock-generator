import json
import sqlite3
from pathlib import Path

from denken3.catalog.store import DDL
from denken3.exam_session import POWER, THEORY
from denken3.session_ledger import Sitting


def test_fixture_matches_profile():
    rules = Sitting(year=2025, term="first", profile=THEORY).rules()
    assert rules == json.loads(Path("online/theory-shape.json").read_text())
    assert len(rules["slots"]) == 18
    assert sum(len(s["points"]) for s in rules["slots"]) == 22
    assert THEORY.graded_targets == 20
    assert len(Sitting(year=2025, term="first", profile=POWER).rules()["slots"]) == 17


def test_catalog_coverage_by_occurrence_and_revision():
    db = sqlite3.connect(":memory:")
    db.executescript(DDL)
    db.executescript("""
        INSERT INTO documents VALUES('doc','theory','topic','test','{}','input',1);
        INSERT INTO items VALUES('q','doc','1',1,1);
        INSERT INTO versions VALUES('q',1,'hash','{}',0,0);
        INSERT INTO occurrences VALUES('q',1,1,'test',2025,'first',15,'{"category":"B"}');
        INSERT INTO targets VALUES('q',1,'a','{}');
    """)
    sitting = Sitting(year=2025, term="first", profile=THEORY)
    assert sitting.ledger(db)["coverage"][0]["status"] == "missing"
    db.execute("INSERT INTO reviews VALUES('q',1,'official','hash','test','synthetic')")
    assert sitting.ledger(db)["coverage"][14]["status"] == "unverified"
    db.execute("INSERT INTO targets VALUES('q',1,'b','{}')")
    row = sitting.ledger(db)["coverage"][14]
    assert row["status"] == "matched" and not row["candidates"][0]["eligible"]
    assert sitting.model_copy(update={"term": "second"}).ledger(db)["coverage"][14]["status"] == "missing"
    db.execute("UPDATE versions SET content_hash='changed'")
    assert sitting.ledger(db)["coverage"][14]["status"] == "unverified"
