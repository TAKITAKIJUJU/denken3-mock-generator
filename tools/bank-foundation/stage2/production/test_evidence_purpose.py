"""Synthetic tests for Stage 3 P0-B purpose-bound and version-bound evidence verification."""
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from contracts.bank_ir import ContractError, canonical as dump, decode, sha
from contracts.fault_suite import fixture
from ledger.batch_ledger import Ledger, Stale
from .ir import RoleAttestation, typed
from .pipeline import ROLES, cached, process, receive, seal_claim
from .private_store import PrivateStore
from .test_production import ENV, Memory, Stub, fixture_draft


class EvidencePurposeTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.now = 500
        self.open_ledger = lambda: Ledger(
            self.root / "local.db", clock=lambda: self.now, day_limit=32)
        self.ledger = self.open_ledger()
        self.store = Memory()
        self.engines = {role: Stub(role) for role in ROLES}
        # Give all 6 roles identical raw output bytes to prove purpose/role binding
        # distinguishes references even when underlying payload hashes are identical!
        for role in ROLES:
            self.engines[role].reply = self.engines[role].reply.__class__(
                "PASS", b"identical-verifier-bytes", (1,) if role == "solver" else ()
            )
        self.draft = fixture_draft()
        self.descriptor, self.obj, self.rules = fixture("law")

    def _packet_and_desc(self, obj=None, desc=None):
        raw = dump(self.obj if obj is None else obj)
        d = dict(self.descriptor if desc is None else desc, digest=sha(raw))
        return raw, d

    def _attach_sealed_source_and_claims(self, packet_sha: str, rules_sha: str):
        ref_day = self.rules["profile"]["legal_reference_day"]
        self.descriptor.update(
            category="R0", origin="source", originRef="X",
            originSitting="fixture", originDay="2020-01-01",
        )
        self.obj["meta"]["origin"].update(kind="source", item="X", sitting="fixture")
        raw = dump(self.obj)
        packet_sha = sha(raw)
        self.descriptor["digest"] = packet_sha

        orig = seal_claim(
            self.store, purpose="source_original", content=b"synthetic primary text span",
            subject="law", target_sha256=packet_sha,
            reference_day=ref_day, rules_sha256=rules_sha,
        )
        rights = seal_claim(
            self.store, purpose="source_rights", content=b"synthetic owner rights",
            subject="law", target_sha256=packet_sha,
            reference_day=ref_day, rules_sha256=rules_sha,
        )
        basis = seal_claim(
            self.store, purpose="source_key_basis", content=b"synthetic key basis",
            subject="law", target_sha256=packet_sha,
            reference_day=ref_day, rules_sha256=rules_sha,
        )
        obs = seal_claim(
            self.store, purpose="observation", content=b"synthetic R0 observation",
            subject="law", target_sha256=packet_sha, rules_sha256=rules_sha,
        )
        peer_hash = sha(b"peer-candidate-1")
        sim = seal_claim(
            self.store, purpose="similarity_review", content=b"synthetic peer comparison",
            subject="law", target_sha256=packet_sha, peer_sha256=peer_hash,
            rules_sha256=rules_sha,
        )
        self.draft.update(
            observed="R0",
            observation_sha256=obs,
            facts=[{
                "proposition": "synthetic fact",
                "conditions": [],
                "exceptions": [],
                "evidence": [{"source_sha256": orig, "start": 0, "end": 9}],
            }],
            similarities=[{
                "peer_sha256": peer_hash,
                "kind": "independent",
                "method": "review",
                "evidence_sha256": sim,
            }],
        )
        self.draft["lineage"].update(route="source", source={
            "original_sha256": orig,
            "rights_sha256": rights,
            "key_basis_sha256": basis,
            "reference_day": ref_day,
        })
        return raw, dict(self.descriptor)

    def test_valid_sealed_claims_and_role_attestations_roundtrip(self):
        rules_sha = sha(dump(self.rules))
        raw, desc = self._attach_sealed_source_and_claims(sha(dump(self.obj)), rules_sha)
        job = receive(self.ledger, self.store, dump(self.draft), dump(desc), raw,
                      dump(self.rules), self.engines, ENV)
        lease = self.ledger.claim()
        receipt = process(self.ledger, self.store, lease, self.engines, ENV)
        self.assertEqual((receipt.state, receipt.status), ("pending_review", "PASS"))
        record = decode(self.store[receipt.evidence_sha256])
        for out in record["outcomes"]:
            att = decode(self.store[out["output_sha256"]])
            typed(att, RoleAttestation)
            self.assertEqual(att["role"], out["role"])
            self.assertEqual(att["packet_sha256"], sha(raw))
        self.assertIsNotNone(cached(self.open_ledger(), self.store, lease.spec, require_claims=True))

    def test_reject_purpose_swaps_same_hash_reuse_and_target_version_drift(self):
        rules_sha = sha(dump(self.rules))
        raw, desc = self._attach_sealed_source_and_claims(sha(dump(self.obj)), rules_sha)
        src = dict(self.draft["lineage"]["source"])

        # 1. Swap rights_sha256 and key_basis_sha256 (both valid CAS claims, wrong purpose!)
        swapped = deepcopy(self.draft)
        swapped["lineage"]["source"]["rights_sha256"] = src["key_basis_sha256"]
        swapped["lineage"]["source"]["key_basis_sha256"] = src["rights_sha256"]
        with self.assertRaises(ContractError):
            receive(self.ledger, self.store, dump(swapped), dump(desc), raw,
                    dump(self.rules), self.engines, ENV)

        # 2. Put rights claim into observation_sha256
        bad_obs = deepcopy(self.draft)
        bad_obs["observation_sha256"] = src["rights_sha256"]
        with self.assertRaises(ContractError):
            receive(self.ledger, self.store, dump(bad_obs), dump(desc), raw,
                    dump(self.rules), self.engines, ENV)

        # 3. Re-wrap identical underlying content hash under two distinct exclusive purposes
        same_bytes = b"reused-raw-content"
        re_orig = seal_claim(
            self.store, purpose="source_original", content=same_bytes,
            subject="law", target_sha256=sha(raw),
            reference_day=src["reference_day"], rules_sha256=rules_sha,
        )
        re_rights = seal_claim(
            self.store, purpose="source_rights", content=same_bytes,
            subject="law", target_sha256=sha(raw),
            reference_day=src["reference_day"], rules_sha256=rules_sha,
        )
        dup_content = deepcopy(self.draft)
        dup_content["lineage"]["source"]["original_sha256"] = re_orig
        dup_content["lineage"]["source"]["rights_sha256"] = re_rights
        with self.assertRaises(ContractError):
            receive(self.ledger, self.store, dump(dup_content), dump(desc), raw,
                    dump(self.rules), self.engines, ENV)

        # 4. Target content version changes (new stem), reusing claims sealed for v1 packet!
        v2_obj = deepcopy(self.obj)
        v2_obj["row"]["stem"] = self.obj["row"]["stem"] + " (v2)"
        v2_raw = dump(v2_obj)
        v2_desc = dict(desc, digest=sha(v2_raw))
        with self.assertRaises(ContractError):
            receive(self.ledger, self.store, dump(self.draft), dump(v2_desc), v2_raw,
                    dump(self.rules), self.engines, ENV)

        # 5. Similarity claim bound to peer A reused for peer B
        wrong_peer = deepcopy(self.draft)
        wrong_peer["similarities"][0]["peer_sha256"] = sha(b"peer-candidate-2")
        with self.assertRaises(ContractError):
            receive(self.ledger, self.store, dump(wrong_peer), dump(desc), raw,
                    dump(self.rules), self.engines, ENV)

        # 6. Untyped raw digest reused across original_sha256 and rights_sha256
        untyped = fixture_draft()
        raw_blob = self.store.put(b"single-untyped-blob")
        untyped["lineage"].update(route="source", source={
            "original_sha256": raw_blob,
            "rights_sha256": raw_blob,
            "key_basis_sha256": self.store.put(b"distinct-basis"),
            "reference_day": src["reference_day"],
        })
        with self.assertRaises(ContractError):
            receive(self.ledger, self.store, dump(untyped), dump(desc), raw,
                    dump(self.rules), self.engines, ENV)

    def test_rehashed_record_swaps_and_artifact_evidence_swap_rejected_on_cache(self):
        raw, desc = self._packet_and_desc()
        # Run valid job 1 (env = ENV) and valid job 2 (env = other_env) to get real attestations
        other_env = sha(b"other-environment")
        job1 = receive(self.ledger, self.store, dump(self.draft), dump(desc), raw,
                       dump(self.rules), self.engines, ENV)
        lease1 = self.ledger.claim()
        rec1 = process(self.ledger, self.store, lease1, self.engines, ENV)
        base_record = decode(self.store[rec1.evidence_sha256])

        job2 = receive(self.ledger, self.store, dump(self.draft), dump(desc), raw,
                       dump(self.rules), self.engines, other_env)
        lease2 = self.ledger.claim()
        rec2 = process(self.ledger, self.store, lease2, self.engines, other_env)
        other_record = decode(self.store[rec2.evidence_sha256])
        self.assertNotEqual(job1, job2)

        # Case A: Swap artifact_sha256 and evidence_sha256 when settling a fresh ledger job!
        fresh_ledger = Ledger(self.root / "swap_out.db", clock=lambda: self.now, day_limit=16)
        fresh_ledger.enqueue(lease1.spec)
        swapped_lease = fresh_ledger.claim()
        fresh_ledger.settle(swapped_lease, {
            "artifact_sha256": rec1.evidence_sha256,
            "evidence_sha256": sha(raw),
        })
        self.assertIsNone(cached(fresh_ledger, self.store, lease1.spec))
        self.assertEqual(fresh_ledger.report()["states"], {"hold": 1})

        # Case B: Swap solver and audit RoleAttestations inside Record, rehash & save Record!
        tampered_role = deepcopy(base_record)
        s_out = tampered_role["outcomes"][0]["output_sha256"]
        a_out = tampered_role["outcomes"][-1]["output_sha256"]
        tampered_role["outcomes"][0]["output_sha256"] = a_out
        tampered_role["outcomes"][-1]["output_sha256"] = s_out
        tampered_role_sha = self.store.put(dump(tampered_role))
        role_ledger = Ledger(self.root / "swap_role.db", clock=lambda: self.now, day_limit=16)
        role_ledger.enqueue(lease1.spec)
        role_ledger.settle(role_ledger.claim(), {
            "artifact_sha256": sha(raw),
            "evidence_sha256": tampered_role_sha,
        })
        self.assertIsNone(cached(role_ledger, self.store, lease1.spec))
        self.assertEqual(role_ledger.report()["states"], {"hold": 1})

        # Case C: Splice solver attestation from other_env (job2) into job1's Record and rehash!
        tampered_env = deepcopy(base_record)
        tampered_env["outcomes"][0]["output_sha256"] = other_record["outcomes"][0]["output_sha256"]
        tampered_env_sha = self.store.put(dump(tampered_env))
        env_ledger = Ledger(self.root / "swap_env.db", clock=lambda: self.now, day_limit=16)
        env_ledger.enqueue(lease1.spec)
        env_ledger.settle(env_ledger.claim(), {
            "artifact_sha256": sha(raw),
            "evidence_sha256": tampered_env_sha,
        })
        self.assertIsNone(cached(env_ledger, self.store, lease1.spec))
        self.assertEqual(env_ledger.report()["states"], {"hold": 1})

    def test_legacy_untyped_corrupt_missing_and_expired_lease_resume(self):
        store_dir = self.root / "durable_cas"
        pstore = PrivateStore(store_dir)
        raw, desc = self._packet_and_desc()
        job = receive(self.ledger, pstore, dump(self.draft), dump(desc), raw,
                      dump(self.rules), self.engines, ENV)
        lease = self.ledger.claim(lease_seconds=3)
        # Expire first lease, confirm Stale without writes, then resume cleanly on re-claim.
        self.now += 4
        with self.assertRaises(Stale):
            process(self.ledger, pstore, lease, self.engines, ENV)
        resumed_lease = self.open_ledger().claim(lease_seconds=60)
        self.assertEqual(resumed_lease.job, job)
        rec = process(self.ledger, pstore, resumed_lease, self.engines, ENV)
        self.assertEqual(rec.state, "pending_review")
        self.assertIsNotNone(cached(self.open_ledger(), PrivateStore(store_dir), resumed_lease.spec))

        # Construct a legacy Record whose outcome output_sha256 points directly to untyped raw bytes
        # (pre-P0-B format). Verify cached() refuses & holds WITHOUT rewriting the legacy CAS object!
        modern_record = decode(pstore.get(rec.evidence_sha256))
        raw_legacy_bytes = b"legacy-untyped-solver-bytes"
        raw_legacy_sha = pstore.put(raw_legacy_bytes)
        legacy_record = deepcopy(modern_record)
        legacy_record["outcomes"][0]["output_sha256"] = raw_legacy_sha
        legacy_rec_bytes = dump(legacy_record)
        legacy_rec_sha = pstore.put(legacy_rec_bytes)

        legacy_ledger = Ledger(self.root / "legacy.db", clock=lambda: self.now, day_limit=16)
        legacy_ledger.enqueue(resumed_lease.spec)
        legacy_ledger.settle(legacy_ledger.claim(), {
            "artifact_sha256": sha(raw),
            "evidence_sha256": legacy_rec_sha,
        })
        self.assertIsNone(cached(legacy_ledger, pstore, resumed_lease.spec))
        self.assertEqual(legacy_ledger.report()["states"], {"hold": 1})
        # Legacy CAS blobs remain byte-for-byte untouched!
        self.assertEqual(pstore.get(raw_legacy_sha), raw_legacy_bytes)
        self.assertEqual(pstore.get(legacy_rec_sha), legacy_rec_bytes)

        # Missing nested payload_sha256 inside RoleAttestation invalidates cache -> hold!
        att_sha = modern_record["outcomes"][0]["output_sha256"]
        att_obj = decode(pstore.get(att_sha))
        (store_dir / att_obj["payload_sha256"]).unlink()
        self.assertIsNone(cached(self.ledger, pstore, resumed_lease.spec))
        self.assertEqual(self.ledger.report()["states"], {"hold": 1})


if __name__ == "__main__":
    unittest.main()
