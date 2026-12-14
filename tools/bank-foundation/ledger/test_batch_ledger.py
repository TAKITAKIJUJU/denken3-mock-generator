import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from dataclasses import replace

if __package__:
    from .batch_ledger import Ledger, Stale, digest, run_batch
else:
    from batch_ledger import Ledger, Stale, digest, run_batch


def fixture(i=1, subject="theory"):
    return {"subject":subject, **{k+"_sha256":digest((k+str(i)).encode())
            for k in ("input","recipe","contract","checker","environment")}}


def output(spec):
    return {"artifact_sha256":digest(("artifact"+spec["input_sha256"]).encode()),
            "evidence_sha256":digest(("evidence"+spec["input_sha256"]).encode())}


class Offline(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "private.db"
        self.now = 101
        self.open = lambda: Ledger(self.path, day_limit=12, clock=lambda:self.now)
        self.l = self.open()

    def test_no_requeue_and_version_isolation(self):
        original = fixture()
        key = self.l.enqueue(original)
        self.assertEqual(key,self.l.enqueue(dict(reversed(list(original.items())))))
        self.assertEqual(run_batch(self.l,output),1)
        self.assertEqual(self.open().enqueue(original),key)
        self.assertEqual(run_batch(self.l,output),0)
        for field in original:
            val = "law" if field=="subject" else digest(b"new")
            self.assertNotEqual(self.l.enqueue({**original,field:val}),key)
        out = output(original)
        self.assertEqual(self.l.cached(key,lambda h:h in out.values()),out)
        self.assertIsNone(self.l.cached(key,lambda h:False))
        self.assertIsNone(self.l.cached(key,lambda h:True))
        self.assertEqual(self.l.report()["states"],{"queued":6,"hold":1})

    def test_retry_interruption_and_stale_cas(self):
        key = self.l.enqueue(fixture())
        old = self.l.claim(lease_seconds=4)
        self.assertNotIn(old.token,repr(old))
        with self.assertRaises(Stale):
            self.l.settle(replace(old,token="other"),output(old.spec))
        self.now+=4
        with self.assertRaises(Stale):
            self.l.settle(old,output(old.spec))
        new = self.open().claim()
        self.assertEqual(new.job,key)
        with self.assertRaises(Stale):
            self.l.settle(old,output(old.spec))
        self.l.settle(new,output(new.spec))
        with self.assertRaises(Stale):
            self.l.settle(new,output(new.spec))
        self.assertEqual(self.l.report()["states"],{"pending_review":1})

    def test_parallel_budget_and_day_stop(self):
        for i in range(20):
            self.l.enqueue(fixture(i))
        with ThreadPoolExecutor(max_workers=3) as pool:
            n = sum(pool.map(lambda _:run_batch(self.l,output,workers=3,max_claims=7),range(3)))
        self.assertEqual(n,12)
        self.assertEqual(self.open().report(),{"states":{"queued":8,"pending_review":12},
                                              "claims_today":12,"limit":12})
        self.assertEqual(run_batch(self.l,output),0)
        self.now+=86400
        self.assertEqual(run_batch(self.l,output,max_claims=3),3)
        self.assertEqual(self.l.report()["claims_today"],3)
        with self.assertRaises(ValueError):
            Ledger(self.path,day_limit=99)

    def test_transient_and_permanent(self):
        def timeout(_):
            raise TimeoutError("no logging")
        self.l.enqueue(fixture())
        self.assertEqual(run_batch(self.l,timeout,workers=1),3)
        self.l.enqueue(fixture(2))
        self.assertEqual(run_batch(self.l,lambda spec:{"approved": True}),1)
        self.l.enqueue(fixture(3))
        self.l.settle(self.l.claim(),failure="invalid")
        self.assertEqual(self.l.report()["states"],{"failed":1,"hold":1,"rejected":1})

    def test_input_rejection_stop_resume_and_no_override(self):
        for garbage in ({"secret":"forbidden"},{"contract_sha256":"0"*64},{"subject":"x"}):
            with self.assertRaises(ValueError):
                self.l.enqueue({**fixture(),**garbage})
        stop=threading.Event()
        for i in range(2):
            self.l.enqueue(fixture(i))
        def first(spec):
            stop.set()
            return output(spec)
        self.assertEqual(run_batch(self.l,first,workers=1,stop=stop),1)
        self.assertEqual(run_batch(self.open(),output),1)
        with sqlite3.connect(self.path) as c:
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("UPDATE jobs SET state='approved'")
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("DELETE FROM events")
            with self.assertRaises(sqlite3.IntegrityError):
                c.execute("UPDATE events SET reason='other'")
            self.assertEqual(c.execute("PRAGMA integrity_check").fetchone()[0],"ok")

    def test_rollback_on_log_failure(self):
        self.l.enqueue(fixture())
        with sqlite3.connect(self.path) as c:
            c.execute("CREATE TRIGGER fail BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'fault');END;")
        with self.assertRaises(sqlite3.IntegrityError):
            self.l.claim()
        self.assertEqual(self.l.report()["states"],{"queued":1})
        self.assertEqual(self.l.report()["claims_today"],0)

    def test_corrupt_cache_ref_and_bad_lease(self):
        job = self.l.enqueue(fixture())
        lease = self.l.claim()
        with self.assertRaises(ValueError):
            self.l.settle(lease,{**output(fixture()),"approved":True})
        self.l.settle(lease,output(fixture()))
        with sqlite3.connect(self.path) as c:
            c.execute("UPDATE jobs SET result=? WHERE id=?",(json.dumps(output(fixture(9))),job))
        with self.assertRaises(ValueError):
            self.l.cached(job,lambda _:True)

    def test_exhaust_expired_leases_and_bounds(self):
        self.l.enqueue(fixture())
        for _ in range(3):
            self.assertIsNotNone(self.l.claim(lease_seconds=1))
            self.now+=1
        self.assertIsNone(self.l.claim())
        self.assertEqual(self.l.report()["states"],{"failed":1})
        for kwargs in ({"workers":9},{"max_claims":0},{"workers":True}):
            with self.assertRaises(ValueError):
                run_batch(self.l,output,**kwargs)

    def test_purpose_bound_cache_callback_and_distinct_outputs(self):
        spec = fixture()
        job = self.l.enqueue(spec)
        lease = self.l.claim()
        same = digest(b"aliased")
        with self.assertRaises(ValueError):
            self.l.settle(lease, {"artifact_sha256": same, "evidence_sha256": same})
        expected = output(spec)
        self.l.settle(lease, expected)
        seen = []
        hit = self.l.cached(job, lambda purpose, h, s: (seen.append((purpose, s["subject"])) or expected[purpose] == h))
        self.assertEqual(hit, expected)
        self.assertEqual(seen, [("artifact_sha256", "theory"), ("evidence_sha256", "theory")])
        # Swapped expectation fails purpose check and moves job to hold
        swapped = {"artifact_sha256": expected["evidence_sha256"], "evidence_sha256": expected["artifact_sha256"]}
        self.assertIsNone(self.l.cached(job, lambda purpose, h: swapped[purpose] == h))
        self.assertEqual(self.l.report()["states"], {"hold": 1})


if __name__ == "__main__":
    unittest.main()
