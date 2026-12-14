"""Synthetic strict-preflight regression. Nothing here signs or admits a candidate."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from contracts.bank_ir import ContractError, canonical as dump, decode, sha
from contracts.fault_suite import fixture
from ledger.batch_ledger import Ledger, Stale, run_batch
from .pipeline import ROLES, cached, process, receive, seal_claim
from .private_store import PrivateStore
from .test_production import ENV, Stub, fixture_draft


class StrictEvidenceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 500
        self.ledger = self.open()
        self.store = PrivateStore(self.root / "objects")
        self.checks = {role: Stub(role) for role in ROLES}
        self.prepare("law")

    def open(self, name="local.db"):
        return Ledger(self.root / name, clock=lambda: self.now)

    def prepare(self, subject):
        self.draft = fixture_draft()
        self.desc, obj, self.rules = fixture(subject)
        self.packet = dump(obj)
        day = self.desc["legalAsOf"]
        self.base = dict(subject=subject, target_sha256=sha(self.packet),
                         reference_day=day, rules_sha256=sha(dump(self.rules)))
        self.draft["facts"] = [dict(
            proposition="fixture", conditions=[], exceptions=[],
            evidence=[dict(source_sha256=self.seal(), start=0, end=4)])]
        self.policy = dict(
            schema="production-strict-policy/1", admission="HOLD", subject=subject,
            draft_sha256=sha(dump(self.draft)), packet_sha256=sha(self.packet),
            descriptor_sha256=sha(dump(self.desc)), rules_sha256=sha(dump(self.rules)),
            rules_version="fixture-1", reference_day=day, environment_sha256=ENV,
            checker_sha256=sha(dump([self.checks[r].engine for r in ROLES])),
            valid_from=400, expires_at=550)

    def seal(self, **overrides):
        values = dict(self.base, content=b"fixture material", purpose="fact_source")
        return seal_claim(self.store, **dict(values, **overrides))

    def ref(self):
        return self.draft["facts"][0]["evidence"][0]

    def queue(self, **changes):
        return receive(self.ledger, self.store, dump(self.draft), dump(self.desc),
                       self.packet, dump(self.rules), self.checks, ENV,
                       strict=dict(self.policy, **changes))

    def execute(self):
        self.job = self.queue()
        self.lease = self.ledger.claim()
        self.receipt = process(self.ledger, self.store, self.lease, self.checks, ENV,
                               strict=self.policy)
        self.record = decode(self.store.get(self.receipt.evidence_sha256))
        self.assertFalse(self.receipt.may_approve)
        self.assertEqual(self.record["admission"], "HOLD")
        self.assertEqual(self.receipt.state, "pending_review")

    def reuse(self, db=None, **changes):
        params = dict(strict=self.policy, checks=self.checks, environment=ENV,
                      receipt_sha256=self.receipt.evidence_sha256)
        return cached(db or self.open(), self.store, self.lease.spec, **dict(params, **changes))

    def test_strict_roundtrip_requires_receipt_and_no_legacy_callback(self):
        self.execute()
        self.store = PrivateStore(self.root / "objects")
        self.assertTrue(self.reuse())
        for verify in (lambda h: True, lambda p, h: True, lambda p, h, s: True, lambda *a: True):
            self.assertIsNone(self.ledger.cached(self.job, verify))
        for name in ("receipt_sha256", "checks", "environment", "strict"):
            self.assertIsNone(self.reuse(**{name: None}))
        self.assertIsNone(cached(self.open(), self.store, self.lease.spec, require_claims=True))
        self.assertTrue(self.reuse())

    def test_source_bound_roles_and_missing_rule_rejected_even_with_new_draft_pin(self):
        source = dict(original_sha256=self.seal(purpose="source_original", content=b"raw"),
                      rights_sha256=self.seal(purpose="source_rights", content=b"rights"),
                      key_basis_sha256=self.seal(purpose="source_key_basis", content=b"basis"),
                      reference_day=self.desc["legalAsOf"])
        self.draft["lineage"]["source"] = source
        original = self.ref()["source_sha256"]
        for bad in (self.store.put(b"untyped"), self.seal(rules_sha256=None),
                    self.seal(reference_day=None), self.seal(reference_day="2025-04-01"),
                    self.seal(target_sha256=sha(b"other")), self.seal(rules_sha256=sha(b"other")),
                    self.seal(content=self.store.get(original)), source["original_sha256"]):
            self.ref()["source_sha256"] = bad
            with self.assertRaises(ContractError):
                self.queue(draft_sha256=sha(dump(self.draft)))
        self.ref()["source_sha256"] = original
        self.policy["draft_sha256"] = sha(dump(self.draft))
        self.execute()
        self.assertTrue(self.reuse())

    def test_explicit_null_nonlegal_and_missing_policy_keys(self):
        self.prepare("power")
        for key in self.policy:
            bad = dict(self.policy)
            del bad[key]
            with self.assertRaises(ContractError):
                receive(self.ledger, self.store, dump(self.draft), dump(self.desc),
                        self.packet, dump(self.rules), self.checks, ENV, strict=bad)
        for edits in (dict(expires_at=self.now), dict(valid_from=self.now + 1),
                      dict(valid_from=True), dict(rules_version=""), dict(reference_day="2025-04-01"),
                      dict(environment_sha256=sha(b"other")), dict(rules_sha256=sha(b"other"))):
            with self.assertRaises(ContractError):
                self.queue(**edits)
        self.execute()
        self.assertTrue(self.reuse())

    def test_distinct_job_versions_code_and_expiry(self):
        self.execute()
        self.assertNotEqual(self.job, self.queue(rules_version="fixture-2"))
        self.assertIsNone(self.reuse(strict=dict(self.policy, rules_version="fixture-2")))
        self.assertTrue(self.reuse())
        self.now = self.policy["expires_at"]
        self.assertIsNone(self.reuse())
        self.assertEqual(self.ledger.report()["states"]["hold"], 1)

    def test_current_checker_code_pin_not_historical_declarations(self):
        self.execute()
        self.checks["solver"].engine["code_sha256"] = sha(b"new code")
        self.assertIsNone(self.reuse())

    def test_contract_change_invalidates_cache(self):
        self.execute()
        original = Path.read_bytes
        with patch.object(Path, "read_bytes", lambda f: (
                b"new wrapper" if f.name == "isolated_runner.py" else original(f))):
            self.assertIsNone(self.reuse())

    def test_cannot_upgrade_legacy_or_drop_strict_on_resume(self):
        legacy = receive(self.ledger, self.store, dump(self.draft), dump(self.desc),
                         self.packet, dump(self.rules), self.checks, ENV)
        lease = self.ledger.claim()
        with self.assertRaises(ContractError):
            process(self.ledger, self.store, lease, self.checks, ENV, strict=self.policy)
        receipt = process(self.ledger, self.store, lease, self.checks, ENV)
        self.assertIsNone(cached(self.ledger, self.store, lease.spec, strict=self.policy,
                                 checks=self.checks, environment=ENV,
                                 receipt_sha256=receipt.evidence_sha256))
        self.assertTrue(cached(self.ledger, self.store, lease.spec))
        self.assertNotEqual(self.queue(), legacy)
        lease = self.ledger.claim(lease_seconds=2)
        with self.assertRaises(ContractError):
            process(self.ledger, self.store, lease, self.checks, ENV)
        self.now += 2
        with self.assertRaises(Stale):
            process(self.ledger, self.store, lease, self.checks, ENV, strict=self.policy)
        self.execute()

    def test_process_rejects_changed_policy_and_expired_evidence_without_call(self):
        for i, edit in enumerate(("version", "expiry", "corruption")):
            self.ledger = self.open(f"invalid-{i}")
            self.now = 500
            self.queue()
            lease = self.ledger.claim()
            policy = dict(self.policy)
            if edit == "version":
                policy["rules_version"] = "other"
            elif edit == "expiry":
                self.now = policy["expires_at"]
            else:
                (self.store.path / lease.spec["strict_policy_sha256"]).write_bytes(b"changed")
            receipt = process(self.ledger, self.store, lease, self.checks, ENV, strict=policy)
            self.assertEqual(receipt.state, "hold")
            self.assertTrue(all(not check.seen for check in self.checks.values()))

    def test_rehashed_claim_output_and_role_drift_not_reused(self):
        self.execute()
        for i, field in enumerate(("role", "rules_sha256", "job", "payload_sha256")):
            record = deepcopy(self.record)
            target = record["outcomes"][0]
            att = decode(self.store.get(target["output_sha256"]))
            att[field] = "audit" if field == "role" else self.store.put(b"replacement")
            target["output_sha256"] = self.store.put(dump(att))
            tampered = self.store.put(dump(record))
            other = self.open(f"other-{i}")
            other.enqueue(self.lease.spec)
            other.settle(other.claim(), dict(artifact_sha256=sha(self.packet),
                                             evidence_sha256=tampered), strict_policy=self.policy)
            # For context drift, even pinning the incorrect output cannot fix the mismatch.
            self.assertIsNone(self.reuse(other, receipt_sha256=(
                tampered if field != "payload_sha256" else self.receipt.evidence_sha256)))
        self.assertTrue(self.reuse())

    def test_missing_nested_input_and_output_on_cache(self):
        self.execute()
        ref = decode(self.store.get(self.ref()["source_sha256"]))["content_sha256"]
        att = decode(self.store.get(self.record["outcomes"][1]["output_sha256"]))
        for i, key in enumerate((ref, att["payload_sha256"], self.lease.spec["input_sha256"])):
            db = self.open(f"missing-{i}")
            db.enqueue(self.lease.spec)
            db.settle(db.claim(), dict(artifact_sha256=sha(self.packet),
                                       evidence_sha256=self.receipt.evidence_sha256), strict_policy=self.policy)
            raw = self.store.get(key)
            (self.store.path / key).unlink()
            self.assertIsNone(self.reuse(db))
            self.store.put(raw)

    def test_expiry_inside_settlement_and_missing_policy_refused(self):
        self.queue()
        lease = self.ledger.claim()
        result = dict(artifact_sha256=sha(self.packet), evidence_sha256=sha(b"receipt"))
        with self.assertRaises(ValueError):
            self.ledger.settle(lease, result)
        self.now = self.policy["expires_at"]
        self.assertEqual(self.ledger.settle(lease, result, strict_policy=self.policy), "hold")
        self.assertEqual(self.ledger.report()["states"], {"hold": 1})

    def test_recheck_after_adapter_and_legacy_batch_refusal(self):
        self.queue()
        invoked = []
        run_batch(self.ledger, lambda spec: invoked.append(spec), workers=1, max_claims=1)
        self.assertEqual(invoked, [])
        self.assertEqual(self.ledger.report()["states"], {"hold": 1})
        other = self.open("active")
        self.ledger = other
        self.queue()
        last = self.checks[ROLES[-1]]
        def corrupt(_):
            (self.store.path / self.ref()["source_sha256"]).unlink()
            return last.reply
        last.check = corrupt
        receipt = process(other, self.store, other.claim(), self.checks, ENV, strict=self.policy)
        self.assertEqual(receipt.state, "hold")


if __name__ == "__main__":
    unittest.main()
