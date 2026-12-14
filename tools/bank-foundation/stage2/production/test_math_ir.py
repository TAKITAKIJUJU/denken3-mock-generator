"""Synthetic AST fixtures and preflight only. No solver, answer or bank assets."""
from pathlib import Path
from typing import get_args
import unittest
from unittest.mock import patch

from contracts.bank_ir import ContractError, canonical as dump, decode, sha
from . import ir, pipeline, test_production, test_strict_evidence

# Snapshot of the reviewed contract, never obtained from the draft/CAS at intake.
PIN = "9a88ef0013b9824ca8a6d302dbbf623e04279a330e9865f29a82d329b8bef788"
OLD_PIN = "54e2ec43821a2582e03c10f6b34305666cade6108023e1c975ae51d65e3d7179"
SCHEMA = Path(__file__).with_name("production.schema.json")
X, Z = {"decimal": "0.5"}, {"real": "0.25", "imag": "-0.001"}
BOUND = {"producer": "fixture-producer", "category": "N", "slot": {"points": [1]}}


def fixture3():
    exprs = [
        *(dict(op=op, left=Z, right=X) for op in ("add", "sub", "mul", "div")),
        dict(op="pow", base=Z, exponent=-12),
        *(dict(op=op, arg=X) for op in ("sqrt", "exp")),
        *(dict(op=op, arg={"ref": "z"}) for op in ("conj", "re", "im", "abs")),
        *(dict(op="log", argument=X, base=b) for b in ("e", "2", "10")),
        dict(op="sin", unit="rad", angle=dict(op="deg_to_rad", arg={"ref": "a"})),
        dict(op="cos", unit="rad", angle={"ref": "b"}),
    ]
    return dict(test_production.fixture_draft(), schema="production-ir/3",
                phasor=dict(magnitude="rms", sign="+jwt"), unknowns=["w"],
                quantities=[dict(symbol="z", unit="1", rect=Z),
                            dict(symbol="w", unit="1", rect=None),
                            dict(symbol="a", unit="deg", value="0.5"),
                            dict(symbol="b", unit="rad", value="0.75")],
                constraints=[dict(lhs=e, relation="eq", rhs=e) for e in exprs])


class MathIR(unittest.TestCase):
    def setUp(self):
        self.draft = fixture3()

    def check(self, node, relation="eq", rhs=X):
        d = dict(self.draft, constraints=[dict(lhs=node, relation=relation, rhs=rhs)])
        ir.validate(d, BOUND)

    def test_old_canonical_source_and_recipe(self):
        t = test_production.Production()
        t.setUp()
        self.addCleanup(t.doCleanups)
        for route, pin in (
                ("recipe", "d0800f436e260edc401eaff188a5aa2c2638a38e6d20b0f16f08aac8c9ef0893"),
                ("source", "c59cbd36269f74cc8ba3d8285a2b169c5c3428cd2d99c438b9b5d72c7c8b1dcd")):
            if route == "source":
                t.source()
            self.assertEqual(sha(dump(t.draft)), pin)
            t.queue()
            self.assertEqual(sha(dump(t.draft)), pin)

    def test_no_shape_overlap_or_coercion(self):
        for tp in (ir.ExpressionV3, ir.Quantity | ir.ComplexQuantity, ir.Draft | ir.DraftV3):
            keys = [frozenset(ir.members(tag)) for tag in get_args(tp)]
            self.assertEqual(len(set(keys)), len(keys))
        for bad in (dict(self.draft, schema="production-ir/2"),
                    dict(self.draft, schema="production-ir/4"),
                    dict(self.draft, phasor=dict(magnitude="unknown", sign="+jwt")),
                    dict(self.draft, phasor=dict(magnitude="peak", sign="unknown")),
                    dict(self.draft, admission="APPROVED"),
                    dict(self.draft, quantities=[dict(self.draft["quantities"][0], value="0")]),
                    dict(self.draft, quantities=[dict(symbol="q.a", unit="1", value="0")]),
                    dict(self.draft, quantities=[dict(symbol="w", unit="1", rect=dict(Z, imag="inf"))])):
            with self.assertRaises(ContractError):
                ir.validate(bad, BOUND)

    def test_all_nodes_and_roundtrip(self):
        d = decode(dump(self.draft))
        ir.validate(d, BOUND)
        self.assertEqual(dump(d), dump(self.draft))
        for phasor in (None, dict(magnitude="peak", sign="-jwt")):
            ir.validate(dict(d, phasor=phasor), BOUND)
        self.check(dict(op="abs", arg=Z), "gt")
        self.check(dict(op="pow", base=X, exponent=12))

    def test_shape_schema(self):
        self.assertEqual(decode(SCHEMA.read_bytes()), ir.schema())
        try:
            from jsonschema import Draft202012Validator
        except ImportError:
            self.skipTest("optional JSON Schema development validator unavailable")
        Draft202012Validator.check_schema(ir.schema())
        validator = Draft202012Validator(ir.schema())
        validator.validate(self.draft)
        validator.validate(test_production.fixture_draft())
        for node in ("x+y", dict(Z, ref="a"), dict(op="log", argument=X),
                     dict(op="pow", base=Z, exponent=-13), dict(op="cos", angle=X, unit="deg")):
            d = dict(self.draft, constraints=[dict(lhs=node, relation="eq", rhs=X)])
            self.assertFalse(validator.is_valid(d))

    def test_limits_and_unsupported_nodes(self):
        for bad in ("x+y", dict(op="f", arg=X), dict(op="sin", angle=X),
                    dict(op="cos", angle=X, unit="deg"), dict(op="log", argument=X),
                    dict(op="log", base="1", argument=X), dict(op="cos", angle={"ref":"a"}, unit="rad"),
                    dict(op="deg_to_rad", arg={"ref":"b"}), dict(op="sqrt", arg=Z),
                    dict(op="log", base="e", argument=Z), dict(op="exp", arg={"ref":"w"}),
                    dict(Z, decimal="1"), {"ref":"missing"}, {"ref":"z.real"}, {"real":"1"},
                    *(dict(op="pow", base=X, exponent=n) for n in (-13, 13, True, "1", 10**99)),
                    *(dict(Z, real=n) for n in ("0.1234567891234","1e8","1"*17,"+3","NaN","Inf",1))):
            with self.subTest(node=bad), self.assertRaises(ContractError):
                self.check(bad)

    def test_complex_order_both_sides(self):
        for op in ("lt", "le", "gt", "ge"):
            for node in (Z, {"ref":"w"}, dict(op="pow", base=Z, exponent=2),
                         dict(op="conj", arg=Z), dict(op="div", left=X, right=Z)):
                for a, b in ((node,X), (X,node)):
                    with self.assertRaisesRegex(ContractError, "complex_order"):
                        self.check(a, op, b)

    def test_depth_and_aggregate_node_boundaries(self):
        node = X
        for _ in range(8):
            node = dict(op="abs", arg=node)
        self.check(node)
        with self.assertRaisesRegex(ContractError, "expression_depth"):
            self.check(dict(op="abs", arg=node))
        d = dict(self.draft, constraints=[dict(lhs=X, relation="eq", rhs=X) for _ in range(512)])
        ir.validate(d, BOUND)
        d["constraints"][-1]["rhs"] = dict(op="abs", arg=X)
        with self.assertRaisesRegex(ContractError, "expression_nodes"):
            ir.validate(d, BOUND)

    def test_v3_strict_external_pin_and_blind_boundary(self):
        t = test_strict_evidence.StrictEvidenceTests()
        t.setUp()
        self.addCleanup(t.doCleanups)
        self.assertEqual(pipeline.contract_digest(), PIN)
        self.assertNotEqual(PIN, OLD_PIN)
        t.draft = dict(self.draft, facts=t.draft["facts"])
        t.policy["draft_sha256"] = sha(dump(t.draft))
        with self.assertRaisesRegex(ContractError, "strict_required"):
            pipeline.receive(t.ledger, t.store, dump(t.draft), dump(t.desc), t.packet,
                             dump(t.rules), t.checks, test_production.ENV)
        with self.assertRaises(ContractError):
            t.queue()
        t.policy.update(schema="production-strict-policy/2", contract_sha256=PIN)
        with self.assertRaisesRegex(ContractError, "policy_contract"):
            t.queue(contract_sha256=OLD_PIN)
        t.execute()
        self.assertTrue(t.reuse())
        for adapter in t.checks.values():
            self.assertTrue(adapter.seen)
            for visible in adapter.seen:
                ir.typed(decode(visible), ir.Visible)
        original = Path.read_bytes
        with patch.object(Path, "read_bytes", lambda f: (
                b"changed" if f.name == SCHEMA.name else original(f))):
            self.assertIsNone(t.reuse())
            with self.assertRaisesRegex(ContractError, "policy_contract"):
                t.queue()


if __name__ == "__main__":
    unittest.main()
