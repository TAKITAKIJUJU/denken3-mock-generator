from random import Random
import importlib.util
import os

import pytest
import sympy as sp

from denken3.engine_foundation.theory_bank import (
    _format_learner_five, learner_blind_projection,
)


def test_close_labels_and_unit_equivalence_cannot_get_five_wrong_answers():
    answer=sp.Rational("0.00332649")
    close=sp.Rational("0.00328")
    alt=[("near",close),("second",sp.Rational("0.001")),
         ("third",sp.Rational("0.004")),("fourth",sp.Rational("0.006")),
         ("fifth",sp.Rational("0.009"))]
    five,ix,why,removed=_format_learner_five(answer,alt,Random(3),"ic")
    assert five[ix]["text"]=="3.33 mA"
    assert "3.28 mA" not in [x["text"] for x in five]
    assert len(why)==4 and {x["reason"] for x in removed}=={"near"}
    with pytest.raises(ValueError,match="fewer"):
        _format_learner_five(answer,alt[:-1],Random(3),"ic")


def test_blind_learner_projection_has_only_text_and_choices():
    projected=learner_blind_projection(dict(stem="abc",choices=[],
        params={"hidden":3},target="probe",kind="probe",answer_id="secret",
        steps=["secret"],audit_stem="秘密行"))
    assert projected == {"stem":"abc","choices":[]}


def test_polish_is_gated_as_a_whole_without_private_inputs():
    if any(importlib.util.find_spec(d) is None for d in ("lcapy","schemdraw","pint","rapidfuzz","ortools")):
        if os.getenv("V25_REQUIRE_ALL")=="1":
            pytest.fail("missing locked bank dependency")
        pytest.skip("optional theory dependencies missing")
    from denken3.engine_foundation.bank_blind import solve_learner_blind
    from denken3.engine_foundation.bank_engineering import too_close
    from denken3.engine_foundation.theory_bank import generate_bank
    result=generate_bank(20261218,tuple(f"合成比較レコード {i}" for i in range(579)),27,presentation="learner")
    assert result["presentation"]=="learner"
    assert result["compilation"]["status"]=="PASS"
    assert sum(len(x) for x in result["compilation"]["sets"].values())==10
    assert result["generated"]==result["accepted"]+result["hold_count"]
    winners=[x for x in result["items"] if x["status"]=="candidate"]
    assert len(winners)>=15
    for q in winners:
        assert solve_learner_blind(learner_blind_projection(q))==q["answer_id"]
        assert not any(t in q["stem"] for t in ("回路型:","問い:","条件:","c_f="))
        assert not any(t in q["svg"] for t in ("data-si=","data-quantity=","data-topology="))
        options=[x["text"] for x in q["choices"]]
        assert len(set(options))==5
        assert all(not too_close(a,b,q["target"]) for i,a in enumerate(options) for b in options[:i])
