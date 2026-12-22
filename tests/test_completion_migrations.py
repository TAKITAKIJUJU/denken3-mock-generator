from pathlib import Path
import sqlite3

import pytest

MIGRATIONS = Path(__file__).parents[1] / "online" / "migrations"


def apply(db, path):
    db.executescript("BEGIN;\n" + path.read_text() + "\nCOMMIT;")


def test_backward_compatible_schema_and_backup_restore(tmp_path):
    paths = sorted(MIGRATIONS.glob("*.sql"))
    assert [p.name[:4] for p in paths] == ["0001","0002","0003","0004","0005","0006","0007","0008","0009","0010"]
    with sqlite3.connect(tmp_path / "empty") as empty, sqlite3.connect(tmp_path / "old") as db:
        empty.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA foreign_keys=ON")
        for path in paths:
            apply(empty,path)
        for path in paths[:3]:
            apply(db,path)
        db.execute("""INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,result)
             VALUES ('old','owned','nonce','{}','{}','old',1,2,'{"score":7}')""")
        db.commit()
        backup=sqlite3.connect(tmp_path / "backup")
        db.backup(backup)
        expected=db.execute("SELECT * FROM attempts").fetchall()
        # Simulate a migration interrupted by a defect in a later statement.
        with pytest.raises(sqlite3.OperationalError):
            db.executescript("BEGIN;\n"+paths[3].read_text()+"\nSELECT missing FROM nowhere; COMMIT;")
        db.rollback()
        assert db.execute("SELECT 1 FROM sqlite_master WHERE name='generation_work'").fetchone() is None
        assert db.execute("SELECT * FROM attempts").fetchall()==expected
        for path in paths[3:]:
            apply(db,path)
        assert db.execute("SELECT * FROM attempts").fetchall()==expected
        assert db.execute("PRAGMA quick_check").fetchall()==[("ok",)]
        assert db.execute("PRAGMA foreign_key_check").fetchall()==[]
        assert db.execute("SELECT count(*) FROM admission_head").fetchone()==(0,)
        assert db.execute("SELECT count(*) FROM material_life").fetchone()==(0,)
        assert db.execute("SELECT count(*) FROM instant_members").fetchone()==(0,)
        assert db.execute("SELECT count(*) FROM private_study_head").fetchone()==(0,)
        for table in ("past_discard_receipts", "past_discard_exposures", "past_discard_intervals"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()==(0,)
        assert db.execute("SELECT count(*) FROM sqlite_master WHERE type='trigger' AND name='past_discard_no_restart'").fetchone()==(1,)
        schema="SELECT type,name,sql FROM sqlite_master ORDER BY type,name"
        assert db.execute(schema).fetchall()==empty.execute(schema).fetchall()
        with sqlite3.connect(tmp_path / "restored") as restored:
            backup.backup(restored)
            assert restored.execute("SELECT * FROM attempts").fetchall()==expected
            assert restored.execute("PRAGMA quick_check").fetchall()==[("ok",)]
            assert restored.execute("SELECT 1 FROM sqlite_master WHERE name='generation_work'").fetchone() is None
            assert restored.execute("SELECT 1 FROM sqlite_master WHERE name='private_study_head'").fetchone() is None
        backup.close()
