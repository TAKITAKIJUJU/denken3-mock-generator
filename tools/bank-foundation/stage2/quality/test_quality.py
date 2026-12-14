from copy import deepcopy
from pathlib import Path
import sqlite3
import tempfile
import unittest
from contracts.bank_ir import canonical, decode, sha
from .difficulty import ingest, validate
from .mutations import Case, CATEGORIES, Registry, run, verdict


def examples():
    return [decode(raw) for raw in Path(__file__).with_name("synthetic.jsonl").read_bytes().splitlines()]


class Tests(unittest.TestCase):
    def test_report(self):
        doc=run()
        self.assertEqual(set(doc["categories"]),set(CATEGORIES))
        self.assertEqual(doc["release"],"FORBIDDEN")
        self.assertEqual(doc["specialist"],"HOLD")
        self.assertEqual(doc["totals"]["stale"]["integrity"],{"DETECTED":18})
        self.assertEqual(doc["totals"]["rehash"]["structure"]["DETECTED"],1)
        self.assertEqual(doc["totals"]["rehash"]["semantics"],
                         {"DETECTED":6,"EQUIVALENT":1,"MISSED":3,"N/A":1,"UNIMPLEMENTED":7})
        self.assertEqual(doc["totals"]["rehash"]["invalidation"]["UNIMPLEMENTED"],1)

    def test_nonresults(self):
        def timeout(_):
            raise TimeoutError("unlogged")
        def failed(_):
            raise ValueError("unlogged")
        for check,expected in [(timeout,"TIMEOUT"),(failed,"ERROR"),(None,"UNIMPLEMENTED"),
                               (lambda x:True,"FALSE_POSITIVE"),(lambda x:False,"MISSED"),
                               (lambda x:"N/A","N/A"),(lambda x:"PASS","ERROR")]:
            self.assertEqual(verdict(check,{},{}),expected)

    def test_equivalent_requires_proof(self):
        r=Registry()
        c=Case("bad","numeric",("meta","qa","quantity","coefficient"),"3.0",True)
        r.register(c)
        with self.assertRaises(ValueError):
            r.register(c)
        with self.assertRaises(ValueError):
            run(r)

    def test_storage(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Path(tmp)/"observations.db"
            data=examples()
            result=ingest(db,data)
            self.assertEqual(result["items"],3)
            self.assertEqual(result["estimates"],{"4":1})
            self.assertEqual(result["personal"],{"2":1})
            self.assertEqual(result["measured"],[{"correct":3,"total":8,"rate":0.375}])
            self.assertEqual(result["missing_measured"],2)
            self.assertEqual(result["missing_personal"],2)
            self.assertEqual(result,ingest(db,data))
            with sqlite3.connect(db) as con:
                self.assertEqual(con.execute("SELECT count(*) FROM load_records_v1").fetchone()[0],3)
                with self.assertRaises(sqlite3.IntegrityError):
                    con.execute("DELETE FROM load_records_v1")
            changed=deepcopy(data[0]);changed["revision"]=2;changed["estimate"]["level"]=3
            self.assertEqual(ingest(db,[changed])["estimates"],{"3":1})
            changed["estimate"]["level"]=4
            with self.assertRaises(ValueError):
                ingest(db,[changed])

    def test_missing_does_not_impute(self):
        for bad in [{"level":6},{"upper":3},{"lower":None},{"level":True},
                    {"anchor_version":None},{"basis_sha256":None}]:
            record=deepcopy(examples()[0])
            record["estimate"].update(bad)
            with self.assertRaises(ValueError):
                validate(record)
        r=examples()[1]
        r["estimate"]["level"]=3
        with self.assertRaises(ValueError):
            validate(r)
        r=examples()[0];r["measured"]["total"]=0
        with self.assertRaises(ValueError):
            validate(r)
