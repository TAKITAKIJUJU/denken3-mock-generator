"""Display-only synthetic controls independent of the author, seed and answer key."""
import copy

import pytest
from hypothesis import given, settings, strategies as st
from sympy import I, Rational as Q, pi

from denken3.engine_foundation.bank_blind import solve_learner_blind
from denken3.engine_foundation.bank_engineering import format_choice
from denken3.engine_foundation.bank_learner import render_learner


_INV = {"vin": "1/2", "rin": "10000", "rf": "20000", "rail": "15"}
_PARA = dict(r_ohm="1", l_h="1", c_f="1", v_rms="1", omega_rad_s="1")
_FIX = dict(vcc="10", vbe="7/10", rb="100000", rc="1000", beta="50")
_DIV = dict(vcc="10", vbe="7/10", r1="1000", r2="1000", rc="100", re="100", beta="9")
_Z = dict(vs="10", vz="5", rs="100", rl="1000", pmax="1")


def _public(kind, target, params, labels):
    case = {"kind": kind, "target": target, "params": params}
    return {"stem": render_learner(case),
            "choices": [{"id": str(i), "text": format_choice(n, target)}
                        for i, n in enumerate(labels, 1)]}


@pytest.mark.parametrize("kind,target,params,answer", [
    ("opamp_inv", "vout", _INV, -1),
    ("opamp_inv", "iin", _INV, Q(1, 20000)),
    ("opamp_noninv", "gain", _INV, 3),
    ("npn_fixed", "ib", _FIX, Q(93, 1000000)),
    ("npn_divider", "ic", _DIV, Q(258, 10000)),
    ("zener", "pz", _Z, Q(9, 40)),
    ("parallel_rlc", "pf", _PARA, 1),
    ("series_rl_parallel_c", "z_ohm", _PARA, 1 - I),
    ("series_rc_parallel_l", "z_ohm", _PARA, 1 + I),
    ("parallel_resonance", "f0_hz", {k:v for k,v in _PARA.items() if k != "omega_rad_s"}, 1/(2*pi)),
])
def test_visible_projection_only_matches_id_independent_of_position(kind, target, params, answer):
    # Deliberately do not make a generator record or pass a topology/answer ID.
    q = _public(kind, target, params, [8, answer, -4, 13, 67])
    assert solve_learner_blind(q) == "2"
    q["choices"].reverse()
    assert solve_learner_blind(q) == "2"


def test_solver_tracks_changes_to_the_printed_problem_with_no_hidden_fields():
    a = _public("opamp_inv", "vout", _INV, [1, -1, 2, -2, 3])
    b = _public("opamp_inv", "vout", {**_INV, "vin":"1"}, [1, -1, 2, -2, 3])
    assert a["choices"] == b["choices"] and a["stem"] != b["stem"]
    assert solve_learner_blind(a) == "2"
    assert solve_learner_blind(b) == "4"
    # Original labels no longer provide the solution of the new printed conditions.
    b["choices"][3]["text"] = format_choice(-7, "vout")
    with pytest.raises(ValueError, match="BLIND_HOLD"):
        solve_learner_blind(b)


@pytest.mark.parametrize("change", [
    "wrong_unit", "missing_given", "contradictory_prose", "hidden_condition",
    "answer", "explanation", "choice_metadata", "duplicate", "near_wrong_pair",
    "noncanonical_alias", "no_matching_answer", "repeated_id", "lost_choice",
    "infinite", "overprecision", "saturation",
])
def test_visible_tamper_or_leak_fails_closed(change):
    q = _public("opamp_inv", "vout", _INV, [1, -1, 2, 5, 3])
    original = copy.deepcopy(q)
    if change == "wrong_unit":
        q["choices"][3]["text"] = q["choices"][3]["text"].replace(" V", " A")
    elif change == "missing_given":
        # Wipe a dimensioned resistance value out of the actual learner text.
        q["stem"] = q["stem"].replace("10 kΩ", "")
    elif change == "contradictory_prose":
        q["stem"] += "ただし、出力は電源電圧で飽和する。"
    elif change == "hidden_condition":
        q["params"] = _INV
    elif change == "answer":
        q["answer_id"] = "2"
    elif change == "explanation":
        q["steps"] = []
    elif change == "choice_metadata":
        q["choices"][4]["correct"] = False
    elif change == "duplicate":
        q["choices"][4]["text"] = q["choices"][1]["text"]
    elif change == "near_wrong_pair":
        q["choices"][4]["text"] = format_choice(Q(201,100), "vout")
    elif change == "noncanonical_alias":
        q["choices"][4]["text"] = "1000 mV"
    elif change == "no_matching_answer":
        q["choices"][1]["text"] = format_choice(-7, "vout")
    elif change == "repeated_id":
        q["choices"][4]["id"] = "2"
    elif change == "lost_choice":
        q["choices"].pop()
    elif change == "infinite":
        q["choices"][0]["text"] = "NaN V"
    elif change == "overprecision":
        q["choices"][0]["text"] = "1.23456 V"
    elif change == "saturation":
        q["stem"] = render_learner({"kind":"opamp_inv", "target":"vout",
                                    "params":{**_INV,"rail":"1"}})
    assert q != original, "defect fixture must actually modify displayed data"
    with pytest.raises(ValueError, match="BLIND_HOLD"):
        solve_learner_blind(q)


@settings(max_examples=20, deadline=None, derandomize=True)
@given(k=st.integers(min_value=101, max_value=999))
def test_rounded_three_digit_ambiguity_on_dc_always_held(k):
    q = _public("opamp_inv", "vout", _INV, [k, -1, 2, 5, Q(100*k+1,100)])
    assert q["choices"][0]["text"] == q["choices"][4]["text"]
    with pytest.raises(ValueError, match="BLIND_HOLD"):
        solve_learner_blind(q)
