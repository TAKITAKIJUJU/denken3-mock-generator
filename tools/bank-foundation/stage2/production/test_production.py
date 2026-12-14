"""Synthetic interfaces only. No test data can be approved, served or published."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from contracts.bank_ir import canonical as dump, ContractError, decode, sha
from contracts.fault_suite import fixture
from ledger.batch_ledger import Ledger, Stale
from .ir import schema
from .private_store import PrivateStore
from .pipeline import cached, process, receive, Result, ROLES

ENV = sha(b"synthetic environment")


class Memory(dict):
    def put(self, data):
        self[sha(data)] = data
        return sha(data)


class Stub:
    def __init__(self, role):
        self.engine = dict(name="test-"+role, role=role, version="v1", code_sha256=sha(role.encode()))
        self.seen = []
        self.reply = Result("PASS", ("fixture:"+role).encode(), (1,))

    def check(self, raw):
        self.seen.append(raw)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def fixture_draft():
    return dict(schema="production-ir/2", admission="HOLD", observed="U", observation_sha256=None,
                lineage=dict(route="recipe", engine="fixture-producer", recipe_sha256=sha(b"producer"),
                             source=None),
                unknowns=["fixture-unknown"], method=None, quantities=[], constraints=[], circuit=None,
                depends_on=[[]], facts=[], similarities=[])


class Production(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.now = 100
        self.open = lambda: Ledger(Path(directory.name)/"local.db", clock=lambda: self.now, day_limit=16)
        self.ledger, self.store = self.open(), Memory()
        self.engines = {role: Stub(role) for role in ROLES}
        self.draft = fixture_draft()
        self.descriptor, self.obj, self.rules = fixture()
        self.env = ENV

    def queue(self):
        raw = dump(self.obj)
        descriptor = dict(self.descriptor, digest=sha(raw))
        return receive(self.ledger, self.store, dump(self.draft), dump(descriptor), raw,
                       dump(self.rules), self.engines, self.env)

    def finish(self):
        job = self.queue()
        lease = self.ledger.claim()
        self.assertEqual(job, lease.job)
        receipt = process(self.ledger, self.store, lease, self.engines, self.env)
        self.spec = lease.spec
        self.record = decode(self.store.get(receipt.evidence_sha256))
        self.assertEqual(self.record["admission"], "HOLD")
        self.assertEqual(self.record["job"], job)
        return receipt

    def source(self):
        self.draft["lineage"].update(route="source", source={
            "original_sha256": self.store.put(b"fixture-original"),
            "rights_sha256": self.store.put(b"fixture-owner-only"),
            "key_basis_sha256": self.store.put(b"fixture-key-evidence"),
            "reference_day": "2026-04-01"})
        self.descriptor.update(category="R0", origin="source", originRef="X", originSitting="fixture",
                               originDay="2000-01-01")
        self.obj["meta"]["origin"].update(kind="source", item="X", sitting="fixture")

    def test_supported_intake_and_blind_boundary(self):
        for route in ("recipe", "source"):
            if route == "source":
                self.source()
            self.assertEqual(self.finish().state, "pending_review")
            self.assertEqual(self.record["status"], "PASS")
            self.assertEqual(self.record["environment_sha256"], ENV)
            self.assertEqual(self.record["job"], self.queue())
            self.assertTrue(cached(self.open(), self.store, self.spec))
        self.assertEqual(self.ledger.report()["claims_today"], 2)
        self.assertIsNone(self.open().claim())
        self.obj["row"]["parts"][0]["correct"] = 3
        rejected = self.finish()
        self.assertEqual((rejected.state, rejected.status), ("rejected", "FAIL"))
        for checker in self.engines.values():
            self.assertEqual(len(checker.seen), 3)
            self.assertEqual(len(set(checker.seen)), 1)
            for forbidden in (b'"correct"', b'"lines"', b"hidden-fixture", b"withheld", b'"id"',
                              b"unknown", b"rights", b"fixture-producer"):
                self.assertNotIn(forbidden, checker.seen[0])

    def test_unsupported_routes_never_execute(self):
        for route in ("direct_ai", "blueprint", "knowledge_graph"):
            self.draft["lineage"]["route"] = route
            if route == "knowledge_graph":
                with self.assertRaises(ContractError):
                    self.queue()
                span = dict(source_sha256=self.store.put(b"source"), start=0, end=7)
                self.draft["facts"] = [dict(proposition="test", conditions=[], exceptions=[],
                                            evidence=[span])]
                with self.assertRaises(ContractError):
                    self.queue()
                span["end"] = 6
            receipt = self.finish()
            self.assertEqual((receipt.state, receipt.status), ("hold", "UNSUPPORTED"))
            self.assertTrue(all(not adapter.seen for adapter in self.engines.values()))

    def test_required_evidence_and_independence(self):
        self.descriptor, self.obj, self.rules = fixture("law")
        self.source()
        lineage = self.draft["lineage"]
        src = lineage.pop("source")
        for changed in (None, dict(src, rights_sha256=sha(b"absent")),
                        dict(src, reference_day="2025-04-01"), dict(src, key_basis_sha256=None)):
            lineage["source"] = changed
            with self.assertRaises(ContractError):
                self.queue()
        lineage["source"] = src
        self.assertEqual(self.finish().state, "pending_review")
        self.engines["solver"].engine["code_sha256"] = lineage["recipe_sha256"]
        with self.assertRaises(ContractError):
            self.queue()

    def test_timeout_exceptions_missing_adapter_and_untrusted_claims(self):
        checker = self.engines["audit"]
        for i, (reply, status) in enumerate([
                (TimeoutError(), "TIMEOUT"), (ValueError("private"), "ERROR"),
                (Result("PASS"), "ERROR"), (Result("APPROVED"), "ERROR"),
                (Result("HOLD"), "HOLD")]):
            checker.engine["version"] = str(i)
            checker.reply = reply
            receipt = self.finish()
            self.assertEqual((receipt.state, receipt.status), ("hold", status))
            self.assertNotIn(b"private", dump(self.record))
        del self.engines["audit"]
        self.assertEqual(self.finish().status, "UNSUPPORTED")

    def test_durable_source_and_evidence_readback(self):
        location = self.ledger.db.parent / "objects"
        self.store = PrivateStore(location)
        self.source()
        job = self.queue()
        self.store = PrivateStore(location)
        self.ledger = self.open()
        self.assertEqual(self.finish().state, "pending_review")
        self.assertEqual(self.record["job"], job)
        self.assertIsNotNone(cached(self.open(), PrivateStore(location), self.spec))
        rights = self.draft["lineage"]["source"]["rights_sha256"]
        (location / rights).write_bytes(b"changed")
        self.assertIsNone(cached(self.open(), PrivateStore(location), self.spec))
        with self.assertRaises(ContractError):
            self.store.put(b"fixture-owner-only")

    def test_recovery_versions_and_cas(self):
        job = self.queue()
        expired = self.ledger.claim(lease_seconds=1)
        self.ledger = self.open()
        self.assertIsNone(self.ledger.claim())
        self.now += 1
        self.assertEqual(self.finish().state, "pending_review")
        with self.assertRaises(Stale):
            self.ledger.settle(expired, failure="hold")
        self.assertEqual(job, self.queue())
        self.assertTrue(cached(self.ledger, self.store, self.spec))
        self.store[self.record["outcomes"][1]["output_sha256"]] = b"drift"
        self.assertIsNone(cached(self.ledger, self.store, self.spec))
        self.assertEqual(self.ledger.report()["states"], {"hold": 1})
        self.env = sha(b"fresh")
        self.assertNotEqual(job, self.queue())
        lease = self.ledger.claim()
        self.engines["logic"].engine["version"] = "changed"
        self.assertEqual(process(self.ledger, self.store, lease, self.engines, self.env).status, "ERROR")
        self.assertNotEqual(lease.job, self.queue())
        self.assertEqual(self.finish().state, "pending_review")

    def test_structure_only_expression_bounds(self):
        self.draft["quantities"] = [dict(symbol="q", unit="fixture", value=None)]
        ref = {"ref": "q"}
        check = dict(lhs=dict(op="add", left=ref, right={"decimal": "0.03"}), relation="ge", rhs=ref)
        self.draft["constraints"] = [check]
        self.assertEqual(self.finish().state, "pending_review")
        deep = ref
        for _ in range(10):
            deep = dict(op="mul", left=deep, right=ref)
        for bad in ("raw_expression()", {"ref": "unbound"}, {"decimal": "1e100"},
                    dict(check["lhs"], op="execute"), deep, True, {"ref":"q", "extra":1}):
            check["rhs"] = bad
            with self.assertRaises(ContractError):
                self.queue()
        self.assertIn("Binary", schema()["$defs"])

    def test_b_dependency_and_admission(self):
        self.descriptor, self.obj, self.rules = fixture("power")
        for item in (self.descriptor, self.rules["slots"][0]):
            item.update(points=[5,5], section="B")
        parts = self.obj["row"]["parts"]
        parts.append(deepcopy(parts[0]))
        parts[0]["number"], parts[1]["number"] = "a", "b"
        self.draft["depends_on"] = [[], [0]]
        self.engines["solver"].reply = Result("PASS", b"stub", (1, 1))
        self.assertEqual(self.finish().state, "pending_review")
        for refs in ([[1], [0]], [[], [0,0]], [[], [True]], [[]]):
            self.draft["depends_on"] = refs
            with self.assertRaises(ContractError):
                self.queue()
        self.draft.update(depends_on=[[], [0]], admission="APPROVED")
        with self.assertRaises(ContractError):
            self.queue()

    def test_relation_nodes_and_similarity_roundtrip(self):
        def component(kind, ident, nets):
            return dict(kind=kind, id=ident, quantity=None,
                        terminals=[dict(id=ident+str(i), net=n, role=str(i)) for i,n in enumerate(nets)])
        def relation(kind, a, b):
            return dict(kind=kind, id=kind, coefficient=None,
                        ports=[dict(terminal=a, role="from"), dict(terminal=b, role="to")])
        circuit = dict(nets=["x","y","z"], elements=[component("L","a","xy"), component("L","b","xy"),
                       component("controlled","c","xyzz")],
                       relations=[relation("mutual","a0","b0"), relation("control","c2","a1"),
                                  relation("measurement","c1","c3"), relation("phase","a0","c0")])
        self.draft["circuit"] = circuit
        self.draft["similarities"] = [dict(peer_sha256=sha(k.encode()), kind=k, method="review",
             evidence_sha256=self.store.put(("fictional:"+k).encode()))
             for k in ("duplicate","numeric_substitution","shared_structure_other_skill","independent")]
        self.assertEqual(self.finish().state, "pending_review")
        manifest = decode(self.store[self.spec["input_sha256"]])
        self.assertEqual(decode(self.store[manifest["draft"]]), self.draft)
        self.draft["similarities"][0]["method"] = "retrieval"
        with self.assertRaises(ContractError):
            self.queue()
        self.draft["similarities"][0]["kind"] = "unknown"
        circuit["relations"][0]["ports"][0]["terminal"] = "absent"
        with self.assertRaises(ContractError):
            self.queue()


if __name__ == "__main__":
    unittest.main()
