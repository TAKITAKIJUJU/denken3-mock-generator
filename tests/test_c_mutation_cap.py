"""Synthetic charge-redistribution fixtures. No official question text or keys."""
from copy import deepcopy
from fractions import Fraction as F
import json
import time

import pytest

from denken3 import c_mutation_cap as cap
from denken3.c_producer import projection


LOSS = dict(c1_mf=5, c2_mf=3, q1_mc=200, q2_mc=0, target="loss")
SERIES = dict(c1_uf=3, c2_uf=7, series_v=26, target="final")
STORED = dict(ratio_n=3, ratio_d=2, q2_mc=0, target="stored")


def draft(spec, mode="numeric", seed=4):
    return cap.generate("cap", mode, spec, seed, 64, time.monotonic()+3)


def show(row):
    row["number"] = 5
    row["parts"][0]["points"] = 5
    return json.loads(projection([dict(id="sample", subject="theory", sitting="sample",
                                        day=None, row=row)]))[0]


@pytest.mark.parametrize("source,mode", [(s, k) for s in (LOSS, STORED) for k in cap.MODES]
                         + [(SERIES, "numeric"), ({**STORED, "ratio_n": 1, "ratio_d": 3}, "numeric")])
def test_seeded_charge_balance(source, mode):
    ranks, texts = set(), set()
    for i in range(15):
        d = draft(source, mode, i)
        assert 0 < d["physical"] <= d["attempts"] <= 64
        assert d == draft(dict(reversed(list(source.items()))), mode, i)
        vis = show(d["row"])
        assert "correct" not in vis["row"]["parts"][0]
        result = cap.verify_visible(vis)
        assert sum(result["option_verdicts"]) == 1
        a, = d["row"]["parts"]
        cap.verify_opened(vis, result, a)
        ranks.add(result["choice"])
        texts.add(vis["row"]["stem"])
    assert len(ranks) >= 2 and len(texts) >= 5


def test_numeric_gold_independent(monkeypatch):
    # 5 mF at 40 V, 3 mF initially empty. Final potential 25 V,
    # initial energy 4 J, final energy 2.5 J: 1.50 J lost.
    p = dict(LOSS)
    state = cap._render(p, "numeric", bytes(range(32)))
    vis = show(state["row"])
    for name in ("_draw", "_render", "_explain", "_diagram", "rounded"):
        monkeypatch.setattr(cap, name, None)
    res = cap.verify_visible(vis)
    assert vis["row"]["parts"][0]["choices"][res["choice"]-1]["text"] == "1.50 J"


@pytest.mark.parametrize("case", ["wire", "unit", "label", "open", "sign", "source",
                                  "zero", "charge", "duplicate", "precision", "new-key",
                                  "rationale", "superfluous", "target", "equivalent"])
def test_reject_bad_display(case):
    d = draft(LOSS, "condition")
    v = show(d["row"])
    r = v["row"]
    a, = r["parts"]
    opts = a["choices"]
    if case == "wire":
        r["figure"] = r["figure"].replace("H276V94", "H276V82")
    if case == "unit":
        r["stem"] = r["stem"].replace("mF", "μF")
    if case == "label":
        r["figure"] = r["figure"].replace('x="78"', 'x="222"')
    if case == "open":
        r["figure"] = r["figure"].replace("L204 31", "L210 44")
    if case == "sign":
        r["figure"] = r["figure"].replace(">-", ">")
    if case == "source":
        r["stem"] = r["stem"].replace("外部電源はない", "外部電源がある")
    if case == "zero":
        r["stem"] = r["stem"].replace(str(d["params"]["c1_mf"])+" mF", "0 mF", 1)
    if case == "charge":
        r["stem"] = r["stem"].replace(str(d["params"]["q1_mc"])+" mC", "97 mC")
    if case == "duplicate":
        opts[0]["text"] = opts[1]["text"]
    if case == "precision":
        opts[1]["text"] = opts[1]["text"].replace(" J", "0 J")
    if case == "new-key":
        answer = cap.verify_visible(v)["choice"]-1
        opts[answer]["text"] = "740.00 J"
    if case == "rationale":
        a["lines"] = ["injected"]
    if case == "superfluous":
        r["parts"].append(deepcopy(a))
    if case == "target":
        a["prompt"] = a["prompt"].replace("[J]", "[mJ]")
    if case == "equivalent":
        opts[1]["text"] = str(1000*F(opts[0]["text"].split()[0]))+" mJ"
    with pytest.raises(ValueError):
        cap.verify_visible(v)


def test_half_step_rejected_and_tight_pair_rejected():
    a = dict(choices=[dict(id=f"c{i}", math="", cells=[], text=z+" J")
                      for i, z in enumerate(["0.45", "0.70", "0.80", "2.00", "3.00"], 1)])
    with pytest.raises(ValueError):
        cap._judge(a, lambda x: x-F(141, 200), "J", "test")
    a["choices"][2]["text"] = "0.71 J"
    with pytest.raises(ValueError):
        cap._judge(a, lambda x: x-F(7, 10), "J", "test")


def test_direction_and_initial_connections():
    for field, old, new in [("stem", "直列", "並列"), ("figure", ">+<", ">−<")]:
        v = show(draft(SERIES)["row"])
        r = v["row"]
        r[field] = r[field].replace(old, new, 1)
        with pytest.raises(ValueError):
            cap.verify_visible(v)
    assert draft(SERIES, "inverse")["hold"] == "unsupported"


def test_inverse_observation_required():
    v = show(draft(STORED, "inverse")["row"])
    v["row"]["stem"] = v["row"]["stem"].split("接続後、下側")[0]
    with pytest.raises(ValueError):
        cap.verify_visible(v)


def test_opened_integrity():
    d = draft(STORED)
    v = show(d["row"])
    check = cap.verify_visible(v)
    for k in ("lines", "rationales", "correct"):
        part = deepcopy(d["row"]["parts"][0])
        if k == "correct":
            part[k] = part[k] % 5 + 1
        else:
            part[k][0] += " changed"
        with pytest.raises(ValueError):
            cap.verify_opened(v, check, part)


@pytest.mark.parametrize("source", [{**LOSS, "q1_mc": False}, {**STORED, "ratio_d": 0},
                                   {**STORED, "ratio_n": -1}, {**SERIES, "series_v": 0},
                                   {**LOSS, "q2_mc": -1}, {**LOSS, "external": "invalid"},
                                   {**SERIES, "regular": 4}, {**LOSS, "target": "final"}])
def test_reject_non_contract(source):
    assert draft(source)["hold"] == "invalid-input"


def test_timeout_closed():
    assert cap.generate("cap", "numeric", STORED, 1, 10, 0)["hold"] == "deadline"
