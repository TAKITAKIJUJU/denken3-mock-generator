"""Synthetic tests for Stage 3 P1 generic capability registry and bounded verifier harness."""
from __future__ import annotations

from contextlib import closing
from copy import deepcopy
from pathlib import Path
import sqlite3
import sys
import tempfile
import textwrap
import unittest

from contracts.bank_ir import sha
from stage2.production.isolated_runner import Entrypoint, IsolatedRunner, Limits
from . import capabilities, difficulty
from .harness import DetectorRegistry, run_harness
from .test_quality import examples as difficulty_examples


def _capability_row(**overrides) -> dict:
    base = {
        "schema": capabilities.VERSION,
        "admission": "HOLD",
        "subject": "theory",
        "topic": "dc_circuits",
        "route": "recipe",
        "feature": "verification",
        "revision": 1,
        "state": "prototype",
        "applicability": "synthetic_only",
        "evidence_kind": "synthetic_fixture",
        "evidence_sha256": [sha(b"synthetic-fixture-evidence-1")],
        "code_sha256": sha(b"verifier-module-v1"),
        "dependency_lock_sha256": sha(b"requirements-lock-v1"),
        "reason": None,
    }
    base.update(overrides)
    return base


class CapabilityAndHarnessTests(unittest.TestCase):
    def test_capability_revisions_shared_sqlite_and_missing_evidence_hold(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "quality_shared.sqlite"
            # Share the exact same private SQLite database with difficulty.py (no DB proliferation).
            diff_summary = difficulty.ingest(db_path, difficulty_examples())
            self.assertEqual(diff_summary["items"], 3)

            ev_v1 = sha(b"synthetic-ev-v1")
            ev_v2 = sha(b"reviewed-offline-ev-v2")
            r1 = _capability_row(revision=1, state="prototype", applicability="synthetic_only",
                                 evidence_kind="synthetic_fixture", evidence_sha256=[ev_v1])
            r2 = _capability_row(revision=2, state="verified",
                                 applicability="offline_candidate_review",
                                 evidence_kind="offline_reviewed_evidence",
                                 evidence_sha256=[ev_v2],
                                 code_sha256=sha(b"verifier-module-v2"))
            unk = _capability_row(subject="law", topic="*", route="direct_ai",
                                  feature="generation", revision=1, state="unsupported",
                                  applicability="none", evidence_kind="none",
                                  evidence_sha256=[], reason="generator_not_connected")

            out = capabilities.ingest(db_path, [r1, r2, unk])
            self.assertEqual(out["scopes"], 2)
            self.assertEqual(out["declared_states"], {"verified": 1, "unsupported": 1})
            # Idempotent re-ingest of identical revision succeeds; conflicting same revision fails.
            self.assertEqual(out, capabilities.ingest(db_path, [r1, r2]))
            conflict = deepcopy(r2)
            conflict["code_sha256"] = sha(b"tampered-code")
            with self.assertRaises(ValueError):
                capabilities.ingest(db_path, [conflict])

            # Missing evidence on readback downgrades effective_state to HOLD without rewriting DB.
            present = {ev_v1}  # ev_v2 is intentionally absent!
            with closing(sqlite3.connect(db_path)) as con:
                degraded = capabilities.readback(con, verify_evidence=lambda h: h in present)
                self.assertEqual(degraded["declared_states"], {"verified": 1, "unsupported": 1})
                self.assertEqual(degraded["effective_states"], {"HOLD": 1, "unsupported": 1})
                entry = next(e for e in degraded["entries"] if e["subject"] == "theory")
                self.assertEqual(entry["effective_state"], "HOLD")
                self.assertEqual(entry["applicability"], "none")
                self.assertEqual(entry["reason"], "missing_or_unverified_evidence")
                # Append-only triggers block UPDATE and DELETE.
                with self.assertRaises(sqlite3.IntegrityError):
                    con.execute("DELETE FROM capability_records_v1")
                with self.assertRaises(sqlite3.IntegrityError):
                    con.execute("UPDATE capability_records_v1 SET revision=99")
                # Difficulty records in the same DB remain untouched.
                self.assertEqual(difficulty.summary(con)["items"], 3)

            # Revision 3 in HOLD supersedes Revision 2 and never inherits verified!
            r3 = _capability_row(revision=3, state="HOLD", applicability="none",
                                 evidence_kind="none", evidence_sha256=[],
                                 reason="dependency_changed_recheck_required")
            after_hold = capabilities.ingest(db_path, [r3])
            self.assertEqual(after_hold["effective_states"], {"HOLD": 1, "unsupported": 1})

    def test_capability_anti_inflation_guards(self):
        # 1. Empty evidence cannot claim prototype or verified.
        with self.assertRaises(ValueError):
            capabilities.validate(_capability_row(
                state="prototype", evidence_kind="none", evidence_sha256=[]))
        # 2. OSS installation alone cannot claim verified.
        with self.assertRaises(ValueError):
            capabilities.validate(_capability_row(
                state="verified", applicability="synthetic_only",
                evidence_kind="oss_install", evidence_sha256=[sha(b"wheel-record")]))
        # 3. Synthetic fixture alone cannot claim verified for offline_candidate_review.
        with self.assertRaises(ValueError):
            capabilities.validate(_capability_row(
                state="verified", applicability="offline_candidate_review",
                evidence_kind="synthetic_fixture", evidence_sha256=[sha(b"synth")]))
        # 4. Unsupported AI/blueprint/knowledge_graph generation routes stay unsupported/HOLD.
        for route in ("direct_ai", "blueprint", "knowledge_graph"):
            with self.assertRaises(ValueError):
                capabilities.validate(_capability_row(
                    route=route, feature="generation", state="prototype",
                    applicability="synthetic_only"))
        # 5. Admission field can never be APPROVED.
        with self.assertRaises(ValueError):
            capabilities.validate(_capability_row(admission="APPROVED"))

    def test_harness_preserves_baseline_counts_and_supports_bounded_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            ckpt = Path(tmp) / "checkpoint.jsonl"
            partial = run_harness(checkpoint_path=ckpt, max_steps=11)
            self.assertFalse(partial["complete"])
            self.assertEqual(partial["specialist"], "HOLD")
            self.assertEqual(partial["completed_steps"], 11)
            self.assertEqual(partial["remaining_steps"], 25)

            resumed = run_harness(checkpoint_path=ckpt, max_steps=30)
            self.assertTrue(resumed["complete"])
            self.assertEqual(resumed["executed_in_call"], 25)
            self.assertEqual(resumed["completed_steps"], 36)
            self.assertEqual(resumed["release"], "FORBIDDEN")
            self.assertEqual(resumed["specialist"], "HOLD")
            # Baseline missed=3 and unimplemented=7 are strictly preserved!
            self.assertEqual(resumed["totals"]["stale"]["integrity"], {"DETECTED": 18})
            self.assertEqual(resumed["totals"]["rehash"]["structure"]["DETECTED"], 1)
            self.assertEqual(
                resumed["totals"]["rehash"]["semantics"],
                {"DETECTED": 6, "EQUIVALENT": 1, "MISSED": 3, "N/A": 1, "UNIMPLEMENTED": 7},
            )
            self.assertEqual(
                resumed["totals"]["rehash"]["invalidation"],
                {"N/A": 17, "UNIMPLEMENTED": 1},
            )

            # Different detector registry refuses to reuse incompatible checkpoint!
            other_reg = DetectorRegistry()
            with self.assertRaises(ValueError):
                run_harness(detectors=other_reg, checkpoint_path=ckpt, max_steps=5)

    def test_harness_isolated_subprocess_detector_registration_and_timeout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            code_dir = root / "detectors"
            code_dir.mkdir(mode=0o700)
            exe = Path(sys.executable).resolve()
            runner = IsolatedRunner(allowed_code_dir=code_dir, allowed_executables=(exe,))

            ok_code = textwrap.dedent("""
                import json, pathlib, sys
                pkt = json.loads(pathlib.Path(sys.argv[-1]).read_text(encoding="utf-8"))
                qa = pkt["meta"]["qa"]
                bad = qa["probe"] != qa["caption"]
                print(json.dumps({"schema": "detector-verdict/1", "detected": bad}))
            """).lstrip().encode("utf-8")
            ok_script = code_dir / "text_diag.py"
            ok_script.write_bytes(ok_code)

            slow_code = b"import time\ntime.sleep(5)\n"
            slow_script = code_dir / "slow_inv.py"
            slow_script.write_bytes(slow_code)

            reg = DetectorRegistry.from_stage2_defaults()
            # Replace text_diagram in a fresh registry + add timeout detector on review_invalidation
            custom = DetectorRegistry()
            custom.register_isolated(
                "text_diagram", runner=runner,
                entrypoint=Entrypoint(
                    role="diagram", name="iso-text-diag", version="v1",
                    executable=exe, script=ok_script, code_sha256=sha(ok_code),
                ),
            )
            custom.register_isolated(
                "review_invalidation", runner=runner,
                entrypoint=Entrypoint(
                    role="audit", name="iso-inv-timeout", version="v1",
                    executable=exe, script=slow_script, code_sha256=sha(slow_code),
                ),
                limits=Limits(wall_seconds=0.35, cpu_seconds=1),
            )
            report = run_harness(detectors=custom)
            self.assertEqual(report["specialist"], "HOLD")
            by_case = {(r["case"], r["mode"]): r for r in report["results"]}
            self.assertEqual(by_case[("caption", "rehash")]["semantics"], "DETECTED")
            self.assertGreaterEqual(by_case[("caption", "rehash")]["telemetry"]["elapsed_ms"], 0)
            self.assertEqual(by_case[("changed_revision", "rehash")]["invalidation"], "TIMEOUT")


if __name__ == "__main__":
    unittest.main()
