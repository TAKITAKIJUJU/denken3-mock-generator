"""Mock original rows; run the real importer without private assets or Cloudflare."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools import owner_past_law_review as review

IMPORTER = Path(__file__).resolve().parents[1] / "tools" / "owner_past.py"


class LawReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.ids = [f"{i:064x}" for i in range(1, 120)]
        self.registry = {
            k: dict(source_id=k, instrument_refs=["I"], source_version=1, source_hash="a"*64)
            for k in self.ids
        }
        self.links = self.root / "links.jsonl"
        self.links.write_text("".join(json.dumps(row)+"\n" for row in
            [*self.registry.values(), *[dict(instrument_refs=[]) for _ in range(134)]]))
        self.archive = self.root / "review.zip"
        common = dict(scope=review.SCOPE, ready_for_production=False,
                      production_writes=0, exam_cutoff_equivalence="not_asserted")
        self.approval = dict(common, release=[
            dict(source_id=k, review_verdict="RELEASE", source_hash="a"*64, source_version=1)
            for k in self.ids[:117]], excluded=[
                dict(source_id=self.ids[117], review_verdict="EXCLUDE_REVISED")])
        self.ledger = dict(common, excluded=self.approval["excluded"], unreviewed=[], hold=[
            dict(id=self.ids[118], scope="law_original", review_verdict="KEEP_HOLD"),
            *[dict(id=f"mock_{i}", scope="explanation", review_verdict="KEEP_HOLD") for i in range(5)]])
        self.make_zip()

    def make_zip(self):
        with ZipFile(self.archive, "w") as z:
            z.writestr("approval-manifest.delta.json", json.dumps(self.approval))
            z.writestr("hold-ledger.delta.json", json.dumps(self.ledger))
        self.digest = hashlib.sha256(self.archive.read_bytes()).hexdigest()

    def load(self):
        with patch.object(review, "REVIEW_SHA256", self.digest):
            return review.load_review(self.archive, self.registry).released

    def test_hash_rejects_changed_archive(self):
        self.archive.write_bytes(self.archive.read_bytes() + b"changed")
        with self.assertRaisesRegex(ValueError, "digest"):
            self.load()

    def test_exact_partition(self):
        self.assertEqual(self.load(), set(self.ids[:117]))

    def test_wrong_source_version(self):
        self.registry[self.ids[0]]["source_version"] += 1
        with self.assertRaisesRegex(ValueError, "changed"):
            self.load()

    def test_wrong_source_hash(self):
        self.registry[self.ids[0]]["source_hash"] = "b"*64
        with self.assertRaisesRegex(ValueError, "changed"):
            self.load()

    def test_duplicate_release(self):
        self.approval["release"][1] = self.approval["release"][0]
        self.make_zip()
        with self.assertRaises(ValueError):
            self.load()

    def test_no_excluded_promotion_even_at_same_count(self):
        self.approval["release"][0]["source_id"] = self.ids[117]
        self.make_zip()
        with self.assertRaisesRegex(ValueError, "partition"):
            self.load()

    def test_explanation_hold_not_a_source_release(self):
        self.ledger["hold"][1]["id"] = self.ids[0]
        self.make_zip()
        with self.assertRaisesRegex(ValueError, "scope"):
            self.load()

    def test_production_flag_rejected(self):
        self.ledger["ready_for_production"] = True
        self.make_zip()
        with self.assertRaisesRegex(ValueError, "scope"):
            self.load()

    def _mock_inputs(self):
        for name, doc in {
            "law_svg_figures": {},
            "law_explanations": {"problems": [
                dict(year="R1-A4", subquestions=[dict(key=2, allowed=True)]),
                dict(year="R1-A5", subquestions=[dict(key=1, allowed=True, hold=True)]),
                dict(id="mock_0", year="R1-A8", subquestions=[dict(key=None, allowed=True)]),
            ], "common_blocks": {}},
            "power_explanations": {"problems": []},
            "theory_explanations": {"problems": []},
        }.items():
            (self.root/(name+".json.gz")).write_bytes(gzip.compress(json.dumps(doc).encode()))
        (self.root/"launch.json").write_text("[]")
        (self.root/"active.json").write_text('[{"pin":"mock","p":{"subject":"mock"},"year":2020,"term":"annual"}]')
        db = self.root/"data"/"past_exams"
        db.mkdir(parents=True)
        for sub in ("power","theory"):
            (db/(sub+".jsonl")).write_text("")
        def row(n, k, year=2019):
            return dict(year=year, period="annual", question_no=n, catalog_source_id=k,
                        has_figure=False, choices=[], stem="mock", section="A",
                        parts=[dict(answer=1, prompt="", choices=list("abcde"), explanation="mock")])
        rows = [
            row(1,self.ids[0]), row(2,self.ids[117]), row(3,self.ids[118]),
            row(4,self.ids[1]), row(5,self.ids[2]), row(6,self.ids[3]), row(6,self.ids[4]),
            row(7,self.ids[5]), row(7,self.ids[118]), row(8,self.ids[7]), row(1,self.ids[6],2001),
        ]
        (db/"law.jsonl").write_text("".join(json.dumps(x)+"\n" for x in rows))

    def _run(self, *args):
        stubs = {name: types.ModuleType(name) for name in (
            "pymupdf","PIL","tools.law_math","tools.specialist.japanese")}
        stubs["PIL"].Image = object()
        stubs["tools.law_math"].dictionary = lambda root: []
        stubs["tools.law_math"].resolve = lambda *args: self.fail("unexpected formula")
        stubs["tools.specialist.japanese"].normalize_reason = lambda s: s
        stubs["tools.specialist.japanese"].lint_knowledge = lambda *args: None
        last = Path.cwd()
        try:
            os.chdir(self.root)
            with (patch.dict(sys.modules, stubs), patch.object(review,"REVIEW_SHA256",self.digest),
                  patch.object(sys,"argv",[str(IMPORTER),str(self.root),str(self.root),str(self.links),*args])):
                runpy.run_path(str(IMPORTER),run_name="__main__")
        finally:
            os.chdir(last)

    def _records(self, name):
        return json.loads((self.root/name).read_text())

    def test_original_cli_keeps_all_meti_and_original_names(self):
        self._mock_inputs()
        self._run()
        self.assertEqual(self._records("papers.json"), [])
        self.assertEqual(self._records("holds.json"), [["law",2019,"annual",n,"METI"] for n in range(1,9)])
        self.assertFalse((self.root/"papers-reviewed.json").exists())

    def test_legacy_extension_still_requires_and_retains_historical_base(self):
        self._mock_inputs()
        with self.assertRaises(FileNotFoundError):
            self._run("--extend31")
        base = [dict(renderedMath=["mock"]*239), *[{} for _ in range(56)]]
        (self.root/"resolved.json").write_text(json.dumps(base))
        self._run("--extend31")
        self.assertEqual(self._records("all31.json"), base)
        self.assertEqual(self._records("holds31extra.json"), [["law",2001,"annual",1,"METI"]])

    def test_reviewed_cli_changes_only_meti_with_other_guards_intact(self):
        self._mock_inputs()
        opt = ("--law-review-zip",str(self.archive))
        self._run(*opt)
        modern = self._records("papers-reviewed.json")
        self.assertEqual([r["numbers"] for r in modern], [["1"]])
        self.assertEqual(self._records("holds-reviewed.json"), [
            ["law",2019,"annual",2,"METI"], ["law",2019,"annual",3,"METI"],
            ["law",2019,"annual",4,"mismatch"], ["law",2019,"annual",5,"hold"],
            ["law",2019,"annual",6,"duplicate"], ["law",2019,"annual",7,"METI"],
            ["law",2019,"annual",8,"hold"],
        ])
        self.assertFalse((self.root/"papers.json").exists())
        self._run("--extend31",*opt)
        full = self._records("all31-reviewed.json")
        self.assertEqual(full[:1], modern)
        self.assertEqual([r["year"] for r in full], [2019,2001])
        self.assertEqual(self._records("holds31extra-reviewed.json"), [])
        self.assertFalse((self.root/"all31.json").exists())

    def test_bad_zip_stops_before_output(self):
        self.archive.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError,"digest"):
            self._run("--law-review-zip",str(self.archive))
        self.assertFalse((self.root/"owner").exists())


if __name__ == "__main__":
    unittest.main()
