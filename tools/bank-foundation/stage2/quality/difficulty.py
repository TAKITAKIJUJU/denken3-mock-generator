"""F08: conservative, append-only difficulty observation store and roll-up."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
from contracts.bank_ir import canonical, decode, digest, sha

VERSION="bank-load/v1"
AXES={"calculation":("steps","algebra","unit_changes"),
      "knowledge":("premises","reading","inference"),
      "law":("provisions","scope","exceptions")}
DDL="""
CREATE TABLE IF NOT EXISTS load_records_v1(
  item_hash TEXT NOT NULL, revision INTEGER NOT NULL CHECK(revision>=1),
  record_hash TEXT NOT NULL UNIQUE, record BLOB NOT NULL,
  PRIMARY KEY(item_hash,revision)
) STRICT;
CREATE TRIGGER IF NOT EXISTS no_update_load BEFORE UPDATE ON load_records_v1
  BEGIN SELECT RAISE(ABORT,'append only'); END;
CREATE TRIGGER IF NOT EXISTS no_delete_load BEFORE DELETE ON load_records_v1
  BEGIN SELECT RAISE(ABORT,'append only'); END;
"""


def require(value):
    if not value:
        raise ValueError("invalid difficulty observation")


def fields(value, names):
    require(type(value) is dict and set(value)==set(names.split()))


def level(x):
    require(type(x) is int and 1<=x<=5)


def validate(row):
    fields(row,"schema item_hash revision axes estimate measured personal")
    require(row["schema"]==VERSION)
    digest(row["item_hash"])
    require(type(row["revision"]) is int and 1<=row["revision"]<=2**31-1)
    require(type(row["axes"]) is dict and set(row["axes"])==set(AXES))
    for k,v in row["axes"].items():
        if v is not None:
            fields(v," ".join(AXES[k]))
            for x in v.values():
                if x is not None:
                    level(x)
    e=row["estimate"]
    fields(e,"status level lower upper anchor_version anchor_sha256 basis_sha256 reason")
    require(e["status"] in ("ESTIMATED","HOLD","NOT_RUN"))
    for k in ("level","lower","upper"):
        if e[k] is not None:
            level(e[k])
    require((e["lower"] is None)==(e["upper"] is None))
    if e["lower"] is not None:
        require(e["lower"]<=e["upper"])
        if e["level"] is not None:
            require(e["lower"]<=e["level"]<=e["upper"])
    require((e["anchor_version"] is None)==(e["anchor_sha256"] is None))
    for name in ("anchor_sha256","basis_sha256"):
        if e[name] is not None:
            digest(e[name])
    if e["anchor_version"] is not None:
        require(isinstance(e["anchor_version"],str) and re.fullmatch("[a-zA-Z0-9._:-]{1,80}",e["anchor_version"]))
    if e["status"]=="ESTIMATED":
        require(all(e[k] is not None for k in ("level","lower","upper","anchor_version","basis_sha256")))
        require(e["reason"] is None)
    else:
        require(e["level"] is None and e["reason"] in ("INSUFFICIENT","CONFLICT","NO_ANCHOR","NOT_RUN"))
        require((e["status"]=="NOT_RUN")==(e["reason"]=="NOT_RUN"))
        if e["status"]=="NOT_RUN":
            require(e["lower"] is None)
    m=row["measured"]
    if m is not None:
        fields(m,"correct total cohort_sha256")
        digest(m["cohort_sha256"])
        require(type(m["correct"]) is type(m["total"]) is int and 0<=m["correct"]<=m["total"]<=10**9 and m["total"]>0)
    p=row["personal"]
    if p is not None:
        fields(p,"rating observation_sha256")
        level(p["rating"])
        digest(p["observation_sha256"])
    return row


def ingest(path, rows):
    path=Path(path)
    if not path.exists():
        os.close(os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600))
    if path.is_symlink() or not path.is_file() or path.stat().st_mode&0o077:
        raise PermissionError("private database required")
    with closing(sqlite3.connect(path)) as db:
        db.executescript(DDL)
        with db:
            db.execute("BEGIN IMMEDIATE")
            for row in rows:
                raw=canonical(validate(row))
                previous=db.execute("SELECT record_hash FROM load_records_v1 WHERE item_hash=? AND revision=?",
                                    (row["item_hash"],row["revision"])).fetchone()
                if previous:
                    require(previous[0]==sha(raw))
                else:
                    db.execute("INSERT INTO load_records_v1 VALUES(?,?,?,?)",
                               (row["item_hash"],row["revision"],sha(raw),raw))
        return summary(db)


def summary(db):
    counts=Counter(); estimates=Counter(); experiences=Counter()
    per_axis={k:Counter() for k in AXES}
    observed=[]; anchors=Counter()
    for item,rev,commit,raw in db.execute("""SELECT t.* FROM load_records_v1 t JOIN
       (SELECT item_hash,max(revision) AS revision FROM load_records_v1 GROUP BY item_hash)
       USING(item_hash,revision)"""):
        require(sha(raw)==commit)
        row=validate(decode(raw))
        require((item,rev)==(row["item_hash"],row["revision"]))
        e,m,p=row["estimate"],row["measured"],row["personal"]
        counts[e["status"]]+=1
        if e["status"]=="ESTIMATED":
            estimates[str(e["level"])]+=1
            anchors[(e["anchor_version"],e["anchor_sha256"])]+=1
        if m is not None:
            observed.append({"correct":m["correct"],"total":m["total"],"rate":m["correct"]/m["total"]})
        if p is not None:
            experiences[str(p["rating"])]+=1
        for key,values in row["axes"].items():
            for axis in AXES[key]:
                if values is not None and values[axis] is not None:
                    per_axis[key][axis]+=1
    n=sum(counts.values())
    return {"schema":VERSION,"items":n,"status":dict(counts),"estimates":dict(estimates),
            "anchors":[{"version":v,"sha256":h,"count":n} for (v,h),n in sorted(anchors.items())],
            "measured":observed,"missing_measured":n-len(observed),
            "personal":dict(experiences),"missing_personal":n-sum(experiences.values()),
            "available_load_axes":{k:{a:per_axis[k][a] for a in AXES[k]} for k in AXES}}


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("private_db",type=Path)
    ap.add_argument("--append",type=Path,help="UTF-8 JSON Lines; skips no malformed records")
    args=ap.parse_args()
    if args.append:
        with args.append.open("rb") as f:
            result=ingest(args.private_db,(decode(x) for x in f))
    else:
        with closing(sqlite3.connect(args.private_db.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            result=summary(db)
    print(json.dumps(result,sort_keys=True,indent=2))
