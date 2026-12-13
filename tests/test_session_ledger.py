import json
import sqlite3
from pathlib import Path

from datetime import date

from denken3.catalog.store import DDL
from denken3.exam_session import POWER, THEORY
from denken3.law_fixed import PROFILE as LAW
from denken3.session_ledger import Sitting


def test_fixture_matches_profile():
    rules = Sitting(year=2025, term="first", profile=THEORY).rules()
    assert rules == json.loads(Path("online/theory-shape.json").read_text())
    assert len(rules["slots"]) == 18
    assert sum(len(s["points"]) for s in rules["slots"]) == 22
    assert THEORY.graded_targets == 20
    power_rules = Sitting(year=2025, term="first", profile=POWER).rules()
    assert len(power_rules["slots"]) == 17
    assert sum(len(s["points"]) for s in power_rules["slots"]) == 20
    law_rules = Sitting(year=2025, term="first", profile=LAW.model_copy(
        update={"legal_reference_day": date(2025, 4, 1)})).rules()
    assert len(law_rules["slots"]) == 13
    assert [s["points"] for s in law_rules["slots"]] == [*([6],) * 10, [6, 7], [6, 7], [7, 7]]
    assert sum(len(s["points"]) for s in law_rules["slots"]) == 16
    assert LAW.graded_targets == 16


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


def test_competing_candidates_unmatched_and_missing_law_years_are_not_inferred():
    db = sqlite3.connect(":memory:")
    db.executescript(DDL)
    db.executescript("""
        INSERT INTO documents VALUES('doc','law','statutes','test','{}','input',1);
        INSERT INTO items VALUES('q1','doc','1',1,1),('q2','doc','2',1,1),('q3','doc','3',1,1);
        INSERT INTO versions VALUES('q1',1,'h1','{}',0,0),('q2',1,'h2','{}',0,0),('q3',1,'h3','{}',0,0);
        INSERT INTO targets VALUES('q1',1,'a','{}'),('q2',1,'a','{}'),('q3',1,'a','{}'),('q3',1,'b','{}');
        INSERT INTO reviews VALUES
            ('q1',1,'official','h1','test','synthetic'),
            ('q2',1,'official','h2','test','synthetic'),
            ('q3',1,'official','h3','test','synthetic');
        INSERT INTO occurrences VALUES
            ('q1',1,1,'R7上-A1',2025,'first',1,'{"category":"A"}'),
            ('q2',1,1,'R7上-A1-dup',2025,'first',1,'{"category":"A"}'),
            ('q3',1,1,'R7上-B14-extra',2025,'first',14,'{"category":"B"}');
    """)
    law_sitting = Sitting(year=2025, term="first",
                          profile=LAW.model_copy(update={"legal_reference_day": date(2025, 4, 1)}))
    ledger = law_sitting.ledger(db)
    assert ledger["coverage"][0]["status"] == "unverified"
    assert len(ledger["coverage"][0]["candidates"]) == 2
    assert len(ledger["unmatched"]) == 1 and ledger["unmatched"][0]["code"] == "R7上-B14-extra"
    missing_year = law_sitting.model_copy(update={"year": 2012}).ledger(db)
    assert all(slot["status"] == "missing" for slot in missing_year["coverage"])



def test_wrong_sitting_or_partial_occurrence_cannot_match():
    db = sqlite3.connect(":memory:")
    db.executescript(DDL)
    db.executescript("""
        INSERT INTO documents VALUES('doc','theory','topic','test','{}','input',1);
        INSERT INTO items VALUES('q','doc','1',1,1);
        INSERT INTO versions VALUES('q',1,'hash','{}',0,0);
        INSERT INTO reviews VALUES('q',1,'official','hash','test','synthetic');
        INSERT INTO occurrences VALUES('q',1,1,'test',2025,'first',15,'{"category":"B","part":"a"}');
        INSERT INTO targets VALUES('q',1,'a','{}'),('q',1,'b','{}');
    """)
    assert Sitting(year=2025, term="first", profile=THEORY).ledger(db)["coverage"][14]["status"] == "unverified"
    db.execute("""UPDATE occurrences SET session='second',data='{"category":"B"}'""")
    assert Sitting(year=2025, term="second", profile=THEORY).ledger(db)["coverage"][14]["status"] == "unverified"
