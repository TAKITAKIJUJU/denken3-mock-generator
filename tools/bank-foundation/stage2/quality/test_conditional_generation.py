"""Offline mechanical registration only. No real exam content or live registrations."""
from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from contracts.bank_ir import canonical, sha
from stage2.production.pipeline import ENABLED
from . import capabilities as cap
from .test_capabilities_and_harness import _capability_row


def fixture(route="blueprint", **changes):
    data = b"synthetic-proof-only"
    row = _capability_row(route=route, feature="generation",
                          code_sha256=sha(b"fixture-implementation"),
                          evidence_sha256=[sha(data)])
    row.update(changes)
    pins = dict(checker_sha256=sha(b"independent-test-module"),
                producer="fixture-producer", reviewer="fixture-reviewer",
                valid_from=1000, expires_at=2000)
    review = canonical(dict(schema="generation-review/1", record=row, **pins))
    store = {sha(data): data, sha(review): review}
    row["evidence_sha256"].insert(0, sha(review))
    entry = cap.GenerationRegistration(
        scope=cap.scope_key(row), evidence_kind="synthetic_fixture",
        dependency_lock_sha256=row["dependency_lock_sha256"],
        code_sha256=row["code_sha256"], review_sha256=sha(review),
        read=store.__getitem__, **pins)
    return row, entry, store


@patch.object(cap.time, "time", return_value=1500)
class ConditionalTests(unittest.TestCase):
    def test_default_deny_and_exact_registration(self, clock):
        for route in sorted(cap.UNSUPPORTED_GEN_ROUTES):
            row, reg, _ = fixture(route)
            self.assertNotIn(route, ENABLED)
            with self.assertRaises(ValueError):
                cap.validate(row)
            with tempfile.TemporaryDirectory() as tmp:
                db = Path(tmp)/"quality.sqlite"
                with self.assertRaises(ValueError):
                    cap.ingest(db, [row], verify_evidence=lambda _: True)
                out = cap.ingest(db, [row], registrations={reg.scope: reg})
                self.assertEqual(out["effective_states"], {"prototype": 1})
                entry, = out["entries"]
                self.assertEqual(entry["applicability"], "synthetic_only")
                self.assertEqual(entry["admission"], "HOLD")

    def test_scope_version_verifier_and_independence(self, clock):
        row, reg, _ = fixture()
        for key, val in dict(subject="law", topic="another", revision=2,
                             route="knowledge_graph", code_sha256=sha(b"changed"),
                             dependency_lock_sha256=sha(b"another lock")).items():
            changed = {**row, key: val}
            with self.subTest(key=key), self.assertRaises(ValueError):
                cap.validate(changed, registrations={cap.scope_key(changed): reg})
        for key, val in dict(scope="power/*/blueprint/generation",
                             checker_sha256=sha(b"other checker"),
                             evidence_kind="offline_reviewed_evidence",
                             code_sha256=sha(b"other generator"),
                             dependency_lock_sha256=sha(b"other lock"),
                             reviewer=reg.producer, review_sha256=sha(b"other")).items():
            with self.subTest(pin=key), self.assertRaises(ValueError):
                cap.validate(row, registrations={reg.scope: replace(reg, **{key:val})})

    def test_synthetic_oss_and_broad_claims_rejected(self, clock):
        for delta in [dict(subject="common"), dict(topic="*"), dict(state="verified"),
                      dict(evidence_kind="oss_install"),
                      dict(state="verified", applicability="offline_candidate_review"),
                      dict(state="verified", applicability="offline_candidate_review",
                           evidence_kind="offline_reviewed_evidence")]:
            row, reg, _ = fixture(**delta)
            with self.subTest(delta=delta), self.assertRaises(ValueError):
                cap.validate(row, registrations={reg.scope: reg})

    def test_untrusted_reseal_cannot_replace_independent_pin(self, clock):
        row, reg, _ = fixture()
        other, _, store = fixture(revision=2)
        self.assertNotEqual(row["evidence_sha256"], other["evidence_sha256"])
        with self.assertRaises(ValueError):
            cap.validate(other, registrations={reg.scope: replace(reg,read=store.__getitem__)})

    def test_no_revive_from_stale_registration_or_missing_evidence(self, clock):
        row, reg, store = fixture()
        pins = {reg.scope: reg}
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp)/"quality.sqlite"
            cap.ingest(db, [row], registrations=pins)
            with closing(sqlite3.connect(db)) as con:
                def held(**kw):
                    result, = cap.readback(con, **kw)["entries"]
                    self.assertEqual(result["effective_state"], "HOLD")
                    self.assertEqual(result["applicability"], "none")
                held(verify_evidence=lambda _: True)
                held(registrations=pins, verify_evidence=lambda _: False)
                for now in (999,2000,2001):
                    clock.return_value = now
                    held(registrations=pins)
                    with self.assertRaises(ValueError):
                        cap.validate(row,registrations=pins)
                clock.return_value = 1500
                for key in row["evidence_sha256"]:
                    old = store.pop(key)
                    held(registrations=pins)
                    store[key] = b"corrupt"
                    held(registrations=pins)
                    store[key] = old
                cap.ingest(db,[{**row,"revision":2,"state":"HOLD",
                                "applicability":"none","reason":"revoked",
                                "evidence_kind":"none","evidence_sha256":[]}])
                held(registrations=pins)
