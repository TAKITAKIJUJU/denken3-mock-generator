import pytest
import sympy as s

from denken3.joint9 import CLOZE, SPECS, Skill, candidate, labels, render, settle_law, validate_scope, validate_joint_audit


@pytest.mark.parametrize("name", (*SPECS,CLOZE))
def test_all_families_are_repeatable(name):
    for seed in (50680,731,2671):
        view,answers=candidate(name,seed)
        assert candidate(name,seed)==(view,answers)
        assert all(len(p["choices"])==5 for p in view["parts"])
        assert all(1<=n<=5 for n in answers)


def test_rejects_ambiguous_scope_citation_and_rounding_ties():
    with pytest.raises(ValueError):
        validate_scope("single_phase","round_trip")
    with pytest.raises(ValueError):
        Skill.parse({"domain":"theory"})
    assert settle_law(None,citation="電気事業法第42条")=="HOLD_PENDING_REFERENCE_DATE"
    assert settle_law("2026-04-01",citation="この条の第1項")=="REJECT_DANGLING_CITATION"
    assert settle_law("2025-08-31",citation="電気事業法第42条",evidence_verified=True).startswith("HOLD")
    with pytest.raises(ValueError):
        labels(s.Rational("1.0001"),list(map(s.Rational,("1.0002","2","3","4"))))


def test_stale_hash_and_nonphysical_inputs():
    _,private=render("power",731)
    with pytest.raises(ValueError, match="coverage"):
        validate_joint_audit([],private)
    records=[{"question":q,"audit_input_hash":r["hash"],"independent_answer":r["answer"]} for q,r in private.items()]
    assert validate_joint_audit(records,private)==5
    records[0]["audit_input_hash"]="0"*64
    with pytest.raises(ValueError, match="hash"):
        validate_joint_audit(records,private)
    family=SPECS["TH_BJT_BIAS_AMP_B"]
    data=dict(zip(family.keys,(pool[0] for pool in family.values),strict=True))
    with pytest.raises(ValueError, match="missing"):
        family.solve(**{k:v for k,v in data.items() if k!="Vbe"})
    with pytest.raises(ValueError, match="active-region"):
        family.solve(**(data|{"Vbe":5}))
