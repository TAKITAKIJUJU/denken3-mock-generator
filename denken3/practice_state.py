"""Private seal loading and persistent attempt state."""

from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import re
import sqlite3

from .models import canonical
from .personal_intake import read_json


def read_seal(path: Path):
    seal = read_json(path)
    if set(seal) != {"inventory", "allowlist"} or not all(
            isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) for value in seal.values()):
        raise ValueError("malformed practice seal")
    return seal["inventory"], seal["allowlist"]


class PracticeJournal:
    """One owner; serialized writes survive service restarts without storing item bodies."""

    def __init__(self, path):
        self.path = Path(path)
        if self.path.is_symlink():
            raise ValueError("journal cannot be a symlink")
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, mode=0o600)
        except FileExistsError:
            if not self.path.is_file() or self.path.stat().st_mode & 0o077:
                raise ValueError("journal must have private file permissions") from None
        else:
            os.close(descriptor)
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS attempts (
                id TEXT PRIMARY KEY, request TEXT UNIQUE, revision TEXT NOT NULL,
                started REAL NOT NULL, label TEXT NOT NULL, state TEXT NOT NULL
            ) STRICT""")
            db.execute("""CREATE TABLE IF NOT EXISTS exposure (
                item TEXT NOT NULL, family TEXT NOT NULL, PRIMARY KEY (item, family)
            ) STRICT""")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=4, isolation_level=None)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("BEGIN IMMEDIATE")
            with db:
                yield db

    @staticmethod
    def load(db, *, id=None, request=None):
        if id is not None:
            row = db.execute("SELECT id,state FROM attempts WHERE id=?", (id,)).fetchone()
        elif request is not None:
            row = db.execute("SELECT id,state FROM attempts WHERE request=?", (request,)).fetchone()
        else:
            raise ValueError("missing attempt lookup")
        return (row["id"], json.loads(row["state"])) if row is not None else (None, None)

    @staticmethod
    def insert(db, id, request, state, exposures):
        db.execute("INSERT INTO attempts VALUES (?,?,?,?,?,?)",
                   (id, request, state["plan"]["revision"], state["started"], state["label"],
                    canonical(state).decode()))
        db.executemany("INSERT INTO exposure (item,family) VALUES (?,?) ON CONFLICT DO NOTHING", exposures)

    @staticmethod
    def save(db, id, state):
        if db.execute("UPDATE attempts SET state=? WHERE id=?", (canonical(state).decode(), id)).rowcount != 1:
            raise ValueError("unknown attempt")

    @staticmethod
    def exposures(db):
        known = db.execute("SELECT item,family FROM exposure").fetchall()
        return {"ids": sorted({r["item"] for r in known}), "families": sorted({r["family"] for r in known})}

    @staticmethod
    def history(db, revision):
        return [{"id": row["id"], "label": row["label"], "started": row["started"],
                 "result": json.loads(row["state"])["result"], "available": row["revision"] == revision}
                for row in db.execute("SELECT * FROM attempts ORDER BY started DESC,rowid DESC LIMIT 100")]
