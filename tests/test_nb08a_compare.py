"""Synthetic tests: no study material, private file IDs or inference needed."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
import unittest

from tools import nb08a_compare as subject


def _draft(row, label):
    key = row["answer_index"]
    return {
        "tab_a_beginner": {"why_this_rule": f"Explanation {label}",
                           "steps": ["First step", f"Second step {label}"],
                           "unit_and_sign_pitfalls": ["Unit check"]},
        "tab_b_exam": {"first_look": "Shortcut", "fast_steps": ["Compute ratio"],
                       "verification": "Magnitude check",
                       "choice_explanations": [
                           {"index": i, "is_correct": i == key, "reason": f"Reason {i}",
                            "correction": None if i == key else f"Repair {i}"} for i in range(5)]},
        "related_formulas": ["Reference rule"],
        "quality_checks": {"model": f"forbidden_metadata_{label}"},
        "source_answer_index": key, "source_answer_choice": row["choices"][key],
        "reference_result": row["reference_value"], "reported_unit": row["reference_unit"],
    }


def fixture():
    rows = [
        {"id": f"A:synthetic-{i}", "subject": "theory" if i < 10 else "power",
         "kind": "calculation", "stem": f"Synthetic private prompt no. {i}",
         "choices": ["1 J", "2 J", "3 J", "4 J", "5 J"], "answer_index": 0,
         "reference_value": "1", "reference_unit": "J", "source_ref": "DO_NOT_DISCLOSE"}
        for i in range(20)
    ]
    source = {"schema": subject._INPUT, "rows": rows}
    legacy = {"schema": subject._LEGACY, "track": "A", "auto_apply_prohibited": True,
              "model": "forbidden_legacy_model", "entries": []}
    cand = {"schema": subject._CANDIDATES, "model": "forbidden_candidate_model", "entries": []}
    gates = {"schema": subject._GATES, "entries": []}
    for i, row in enumerate(rows):
        binding = {"id": row["id"], "input_sha256": subject._digest(row)}
        side = {"subject": row["subject"]}
        old = {**binding, **side, "draft": _draft(row, "control"),
               "status": "DRAFT_REVIEW_REQUIRED",
               "runtime": {"model": "do-not-leak-runtime"}}
        old["entry_sha256"] = subject._digest(old)
        legacy["entries"].append(old)
        cand["entries"].append({**binding, **side, "draft": _draft(row, "variant")})
        gates["entries"].append({**binding, "status": "PASSED", "errors": []})
    unpaired = deepcopy(legacy["entries"][0])
    unpaired["id"] = "A:outside-frozen-sample"
    _legacy_pin(unpaired)
    legacy["entries"].append(unpaired)
    return source, legacy, cand, gates


def _legacy_pin(entry):
    entry["entry_sha256"] = subject._digest({k: v for k, v in entry.items() if k != "entry_sha256"})


def serialized(data, *, repin=True):
    src, legacy, candidates, gates = data
    if repin:
        candidates["input_sha256"] = gates["input_sha256"] = subject._sha(subject._encoded(src))
        gates["candidates_sha256"] = subject._sha(subject._encoded(candidates))
    return tuple(map(subject._encoded, data))


def _review(mapping, decision_specs):
    grades = {"answer": "PASS", "formula_units": "PASS", "distractor_alignment": "PASS",
              "beginner_tab": 3, "exam_tab": 3}
    ballot = {"schema": subject._REVIEW, "blind_sha256": mapping["blind_sha256"], "entries": []}
    for index, (decision, edits) in decision_specs.items():
        route = next(x for x in mapping["entries"] if x["id"] == f"A:synthetic-{index}")
        side = route["candidate_side"]  # Synthetic fixture acts as an independent reviewer.
        other = "B" if side == "A" else "A"
        outcome = side if decision == "candidate" else other if decision == "legacy" else decision
        record = {"review_id": route["review_id"], "winner": outcome}
        if decision != "NOT_EVALUATED":
            record["scores"] = {side: {**grades, "beginner_tab": 4, **edits}, other: dict(grades)}
        ballot["entries"].append(record)
    return ballot


def _run(data, review_spec):
    raw = serialized(data)
    blind, mapping = subject.prepare(*raw)
    review = subject._encoded(_review(mapping, review_spec))
    return subject.merge_preview(*raw, subject._encoded(blind), subject._encoded(mapping), review,
                                 review_sha256=subject._sha(review))


class TestBlindComparison(unittest.TestCase):
    def test_blind_packet_masks_run_identity_and_mapping(self):
        both = serialized(fixture())
        blind, mapping = subject.prepare(*both)
        blob = subject._encoded(blind)
        self.assertEqual(len(blind["entries"]), 20)
        self.assertEqual(mapping["blind_sha256"], subject._sha(blob))
        for secret in (b"A:synthetic", b"model", b"runtime", b"selection", b"candidate_side",
                       b"input_sha256", b"DO_NOT_DISCLOSE", b"quality_checks"):
            self.assertNotIn(secret, blob)
        self.assertEqual(set(blind["entries"][0]["drafts"]), {"A", "B"})
        first_review_id = blind["entries"][0]["review_id"]
        a = next(x for x in mapping["entries"] if x["review_id"] == first_review_id)
        self.assertRegex(a["review_id"], r"^[0-9a-f]{32}$")
        self.assertEqual(len({x["review_id"] for x in blind["entries"]}), 20)

    def test_gate_dominance_tie_and_not_evaluated(self):
        result = _run(fixture(), {
            0: ("candidate", {}), 1: ("candidate", {"formula_units": "FAIL"}),
            2: ("candidate", {"distractor_alignment": "FAIL"}), 3: ("candidate", {"answer": "FAIL"}),
            4: ("candidate", {"beginner_tab": 3}), 5: ("candidate", {"exam_tab": 2}),
            6: ("TIE", {}), 7: ("legacy", {}), 8: ("NOT_EVALUATED", {})})
        self.assertTrue(result["preview_only"] and result["auto_apply_prohibited"])
        self.assertEqual(result["selection_counts"], {"CANDIDATE_PREVIEW": 1, "LEGACY": 19})
        self.assertEqual(result["entries"][0]["draft"]["tab_a_beginner"]["why_this_rule"], "Explanation variant")
        self.assertEqual(result["entries"][1]["draft"]["tab_a_beginner"]["why_this_rule"], "Explanation control")
        self.assertEqual({x["status"] for x in result["entries"]}, {"DRAFT_REVIEW_REQUIRED"})

    def test_a_deliberate_review_never_unholds_source_or_legacy(self):
        src, old, new, gate = data = fixture()
        old["entries"][1].update(status="HOLD", reason="EXISTING_HOLD", draft=None)
        _legacy_pin(old["entries"][1])
        src["rows"][2]["hold"] = True
        for part in (old, new, gate):
            part["entries"][2]["input_sha256"] = subject._digest(src["rows"][2])
        _legacy_pin(old["entries"][2])
        gate["entries"][3].update(status="HOLD", errors=["FIXTURE_GATE"])
        gate["entries"][4].update(status="HUMAN_REVIEW_ONLY", errors=["NEEDS_WITNESS"])
        blind, mapping = subject.prepare(*serialized(data))
        paired = {x["id"] for x in mapping["entries"]}
        for i in (1, 2, 3):
            self.assertNotIn(f"A:synthetic-{i}", paired)
        self.assertIn("A:synthetic-4", paired)
        self.assertEqual(len(blind["entries"]), 17)
        self.assertEqual(len(blind["one_sided_review_only"]), 1)
        single = blind["one_sided_review_only"][0]
        self.assertNotIn("model", subject._encoded(single).decode())
        self.assertEqual(mapping["one_sided"][0]["review_id"], single["review_id"])
        self.assertEqual(mapping["one_sided"][0]["id"], "A:synthetic-1")
        result = _run(data, {0: ("candidate", {}), 4: ("candidate", {})})
        self.assertEqual(result["selection_counts"], {"CANDIDATE_PREVIEW": 1, "KEEP_HOLD": 2, "LEGACY": 17})
        self.assertEqual(result["entries"][1]["reason"], "EXISTING_HOLD")
        self.assertNotIn("draft", result["entries"][2])

    def test_consistent_pins_do_not_allow_frozen_answer_mutation(self):
        for k, changed in (("source_answer_index", 1), ("reference_result", "9"),
                           ("reported_unit", "kJ"), ("source_answer_choice", "2 J")):
            with self.subTest(field=k):
                data = fixture()
                data[2]["entries"][0]["draft"][k] = changed
                with self.assertRaisesRegex(subject.ComparisonError, "^DRAFT_ALTERS_FROZEN_FIELDS$"):
                    subject.prepare(*serialized(data))

    def test_unitless_source_hash_is_kept_and_legacy_null_is_accepted(self):
        data = fixture()
        src, old, new, gate = data
        src["rows"][0]["reference_unit"] = ""
        for packet in (old, new, gate):
            packet["entries"][0]["input_sha256"] = subject._digest(src["rows"][0])
        for packet in (old, new):
            packet["entries"][0]["draft"]["reported_unit"] = None
        _legacy_pin(old["entries"][0])
        blind, _ = subject.prepare(*serialized(data))
        self.assertTrue(any(row["source"]["reported_unit"] is None for row in blind["entries"]))

    def test_identical_drafts_are_not_paired(self):
        data = fixture()
        old, candidate = data[1:3]
        candidate["entries"][0]["draft"] = deepcopy(old["entries"][0]["draft"])
        candidate["entries"][0]["draft"]["quality_checks"] = {"different provenance": "not reviewed"}
        blind, mapping = subject.prepare(*serialized(data))
        self.assertEqual(len(blind["entries"]), 19)
        self.assertNotIn("A:synthetic-0", {x["id"] for x in mapping["entries"]})

    def test_original_exact_bytes_row_digest_and_journal_hash_are_all_bound(self):
        raw = serialized(fixture())
        with self.assertRaisesRegex(subject.ComparisonError, "ARTIFACT_PIN_MISMATCH"):
            subject.prepare(raw[0] + b"\n", *raw[1:])
        for mutation, expected in (
            (lambda d: d[0]["rows"][0].update(stem="modified"), "FROZEN_ROW_MISMATCH"),
            (lambda d: d[2]["entries"].pop(), "FROZEN_ID_SET_MISMATCH"),
            (lambda d: d[3]["entries"].append(deepcopy(d[3]["entries"][1])), "INVALID_OR_DUPLICATE_ID"),
            (lambda d: d[1]["entries"][0]["runtime"].update(model="modified"), "LEGACY_JOURNAL_PIN_MISMATCH"),
            (lambda d: d[3]["entries"][0].update(errors=["Faked"]), "DETERMINISTIC_GATE_STATE_INVALID"),
        ):
            data = fixture()
            mutation(data)
            with self.subTest(expected=expected), self.assertRaisesRegex(subject.ComparisonError, expected):
                subject.prepare(*serialized(data))

    def test_json_boundary_denies_duplicate_keys_nonfinite_and_surrogates(self):
        for bad in (b'{"rows":null,"rows":[]}', b'{"extra": NaN}',
                    b'{"value": 1e1000}', br'{"x":"\ud800"}'):
            with self.subTest(bad=bad), self.assertRaises(subject.ComparisonError):
                subject.prepare(bad, *serialized(fixture())[1:])

    def test_blind_ballot_cannot_be_replayed_against_other_mapping_or_payload(self):
        data = fixture()
        raw = serialized(data)
        blind, mapping = subject.prepare(*raw)
        review = subject._encoded(_review(mapping, {0: ("candidate", {})}))
        review_pin = subject._sha(review)
        with self.assertRaisesRegex(subject.ComparisonError, "REVIEW_PIN_MISMATCH"):
            subject.merge_preview(*raw, subject._encoded(blind), subject._encoded(mapping), review + b"\n",
                                  review_sha256=review_pin)
        bad_map = deepcopy(mapping)
        record = bad_map["entries"][0]
        record["candidate_side"] = "A" if record["candidate_side"] == "B" else "B"
        with self.assertRaisesRegex(subject.ComparisonError, "BLIND_PACKET_CONTENT_MISMATCH"):
            subject.merge_preview(*raw, subject._encoded(blind), subject._encoded(bad_map), review,
                                  review_sha256=review_pin)
        data[3]["entries"][0]["metadata"] = "unexpected extra signed bytes"
        with self.assertRaisesRegex(subject.ComparisonError, "PAIRING_ARTIFACT_PIN_MISMATCH"):
            subject.merge_preview(*serialized(data), subject._encoded(blind), subject._encoded(mapping), review,
                                  review_sha256=review_pin)
        new_blind, new_map = subject.prepare(*raw)
        with self.assertRaisesRegex(subject.ComparisonError, "WRONG_REVIEW_PACKET"):
            subject.merge_preview(*raw, subject._encoded(new_blind), subject._encoded(new_map), review,
                                  review_sha256=review_pin)

    def test_rejects_invalid_score_and_repeated_ballot(self):
        raw = serialized(fixture())
        blind, mapping = subject.prepare(*raw)
        for edits, duplicate in (({"beginner_tab": True}, False), ({"beginner_tab": 6}, False), ({}, True)):
            ballot = _review(mapping, {0: ("candidate", edits)})
            if duplicate:
                ballot["entries"].append(deepcopy(ballot["entries"][0]))
            review = subject._encoded(ballot)
            with self.subTest(edits=edits, duplicate=duplicate), self.assertRaises(subject.ComparisonError):
                subject.merge_preview(*raw, subject._encoded(blind), subject._encoded(mapping), review,
                                      review_sha256=subject._sha(review))

    def test_cli_uses_new_private_outputs_and_never_echoes_payload(self):
        filenames = ("source", "legacy", "candidates", "gates", "blind", "mapping")
        with TemporaryDirectory() as tmp:
            files = {n: Path(tmp) / (n + "-private.json") for n in filenames}
            for n, blob in zip(filenames, serialized(fixture())):
                files[n].write_bytes(blob)
            base = [token for name, path in files.items() for token in ("--" + name, str(path))]
            log = StringIO()
            with redirect_stdout(log), redirect_stderr(log):
                self.assertEqual(subject.main(["prepare", *base]), 0)
                self.assertEqual(subject.main(["prepare", *base]), 2)
                later = Path(tmp) / "new-private.json"
                ballots = Path(tmp) / "private-review.json"
                mapping = json.loads(files["mapping"].read_bytes())
                review = subject._encoded(_review(mapping, {0: ("candidate", {})}))
                ballots.write_bytes(review)
                cmd = ["merge-preview", *base, "--review", str(ballots),
                       "--review-sha256", subject._sha(review), "--output"]
                self.assertEqual(subject.main([*cmd, str(later)]), 0)
                self.assertEqual(subject.main([*cmd, str(later)]), 2)
                self.assertEqual(subject.main([*cmd, str(files["source"])]), 2)
            self.assertIn('"CANDIDATE_PREVIEW": 1', log.getvalue())
            for secret in ("Synthetic", "A:synthetic", "forbidden_", str(Path(tmp))):
                self.assertNotIn(secret, log.getvalue())
            for n in ("blind", "mapping"):
                self.assertEqual(stat.S_IMODE(files[n].stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(later.stat().st_mode), 0o600)

    def test_reviews_default_to_keep_legacy_when_no_pairs_present(self):
        data = fixture()
        for row in data[3]["entries"]:
            row.update(status="HOLD", errors=["NO_WITNESS"])
        self.assertEqual(_run(data, {})["selection_counts"], {"LEGACY": 20})


if __name__ == "__main__":
    unittest.main()
