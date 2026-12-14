import unittest
from .bank_ir import (bind, canonical, compare, ContractError, decode, preflight, sha,
                      ledger_request, ledger_result)
from .fault_suite import faults, fixture


class StubGenerator:
    engine_id = "fixture-producer"
    code_sha256 = sha(b"fixture-generator")
    pick = 1

    def produce(self, seed, slot):
        d, obj, _ = fixture()
        obj["row"]["parts"][0]["correct"] = self.pick
        packet = canonical(obj)
        return dict(d, digest=sha(packet)), packet


class StubVerifier:
    engine_id = "fixture-verifier"
    code_sha256 = sha(b"fixture-verifier")

    def solve(self, blind):
        if any(token in blind for token in (b'"correct"', b'"id"', b'"solution_figure"', b'"teaching"',
                 b"hidden-fixture", b"withheld", b'"meta"', b'"digest"')):
            raise AssertionError("nonblind")
        return [1], b"test only"


class TestBank(unittest.TestCase):
    def test_three_subjects(self):
        for subject in ("theory","power","law"):
            d, obj, rules = fixture(subject)
            ir, blind = bind(d, canonical(obj), rules)
            self.assertEqual(ir["status"], "HOLD")
            self.assertEqual(sha(blind), ir["blind_sha256"])
            StubVerifier().solve(blind)
            rules["slots"][0]["number"] = "99"
            self.assertEqual(ir["slot"]["number"], "1")

    def test_negative_matrix(self):
        for descriptor, raw, rules, reason in faults():
            with self.subTest(reason=reason):
                with self.assertRaisesRegex(ContractError, "^"+reason+"$"):
                    preflight(descriptor, raw, rules)

    def test_strict_input(self):
        for sample in (b'{"k":1,"k":2}', b'{"cost":1.3}', b'NaN', b'{}'*262145, b'"\\ud800"'):
            with self.assertRaises(ContractError):
                decode(sample)

    def test_blind_disagreement_and_hold(self):
        gen, ver = StubGenerator(), StubVerifier()
        _, _, rules = fixture()
        slot = rules["slots"][0]
        raw_answers = []
        for choice in (1, 2):
            gen.pick = choice
            descriptor, packet = gen.produce(1, slot)
            draft, blind = bind(descriptor, packet, rules)
            spec = ledger_request(draft, recipe=gen.code_sha256, checker=ver.code_sha256, environment=sha(b"test"))
            raw_answers.append(blind)
            decision = compare(gen, ver, 1, rules, slot)
            self.assertEqual(decision["status"], "HOLD")
            if choice == 2:
                self.assertEqual(decision["result"], "disagree")
                with self.assertRaises(ContractError):
                    ledger_result(spec, packet, draft, decision)
            else:
                receipt = ledger_result(spec, packet, draft, decision)
                self.assertEqual(set(receipt), {"artifact_sha256","evidence_sha256"})
                with self.assertRaises(ContractError):
                    ledger_result(spec, packet, draft, dict(decision, status="APPROVED"))
                with self.assertRaises(ContractError):
                    ledger_result(spec, packet+b" ", draft, decision)
        self.assertEqual(raw_answers[0], raw_answers[1])

    def test_synthetic_receipt_reaches_pending_review_only(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from ledger.batch_ledger import Ledger, run_batch
        gen, ver = StubGenerator(), StubVerifier()
        _, _, rules = fixture()
        slot = rules["slots"][0]
        descriptor, packet = gen.produce(1, slot)
        draft = preflight(descriptor, packet, rules)
        spec = ledger_request(draft, recipe=gen.code_sha256, checker=ver.code_sha256, environment=sha(b"test"))
        decision = compare(gen, ver, 1, rules, slot)
        blobs = {sha(b):b for b in (packet, canonical(decision), b"test only")}
        with TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            ledger = Ledger(Path(tmp)/"test.db")
            job = ledger.enqueue(spec)
            self.assertEqual(run_batch(ledger, lambda q: ledger_result(q, packet, draft, decision)), 1)
            self.assertEqual(ledger.report()["states"], {"pending_review":1})
            self.assertEqual(ledger.cached(job, lambda h: h in blobs and sha(blobs[h])==h),
                             ledger_result(spec, packet, draft, decision))

    def test_same_code_rejected(self):
        gen, ver = StubGenerator(), StubVerifier()
        ver.code_sha256 = gen.code_sha256
        _, _, rules = fixture()
        with self.assertRaisesRegex(ContractError, "same_engine"):
            compare(gen, ver, 1, rules, rules["slots"][0])


if __name__ == "__main__":
    unittest.main()
