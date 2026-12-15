"""Strictly synthetic mandatory paired-cell cases. No activation or source material."""
from copy import deepcopy
from fractions import Fraction
import json
from time import monotonic

import pytest

from denken3 import c_mutation_b as pair, c_producer
from denken3.c_mutation_families import family

SOURCE = dict(flow_m3s=22, gross_m=205, loss_m=9, hydro_pct=87, factor_pct=56,
              peak_mw=120, thermal_pct=39, fuel_kjl=37690)
FRAME = dict(sitting="power:2019:annual", slot=dict(section="B", group=None, points=[5, 5], number=16))


def _sample(seed=0):
    d = pair.generate(SOURCE, seed, **FRAME, deadline=monotonic()+3, max_attempts=64)
    v, = json.loads(c_producer.projection([d]))
    return d, v


def test_experimental_only():
    assert family("experimental-required-b") is None
    positions = [set(), set()]
    for seed in range(20):
        draft, view = _sample(seed)
        assert (draft, view) == _sample(seed)
        assert not {"plan", "solution_figure", "carry", "correct", "rationales", "lines"}.intersection(
            set(view) | set(view["row"]) | set().union(*(set(p) for p in view["row"]["parts"])))
        check = pair.verify_visible(view, **FRAME)
        assert check == pair.verify_opened(view, draft, **FRAME)
        assert check["delivery"] == draft["delivery"] == "HOLD"
        for pos, part in zip(positions, check["parts"], strict=True):
            assert part["unique"] and len(part["option_verdicts"]) == 5 and sum(part["option_verdicts"]) == 1
            pos.add(part["choice"])
    assert all(len(p) > 1 for p in positions)


def test_decoupled(monkeypatch):
    def fail(*_):
        raise AssertionError("generator leaked")
    d, v = _sample()
    for name in ("_plan", "_draw", "_render", "_explain", "generate", "scalar_choices", "rounded"):
        monkeypatch.setattr(pair, name, fail)
    check = pair.verify_visible(v, **FRAME)
    assert [p["choice"] for p in check["parts"]] == [p["correct"] for p in d["row"]["parts"]]


@pytest.mark.parametrize("fault", ["drop", "swap", "duplicate", "a-label", "b-label", "round-first", "inject",
                                   "change-shared", "points", "zero-eff", "units", "mixed-pair", "fraction-instead-of-decimal"])
def test_display_defects(fault):
    d, v = _sample()
    row = v["row"]
    a, b = row["parts"]
    if fault == "drop":
        row["parts"].pop()
    elif fault == "swap":
        row["parts"].reverse()
    elif fault == "duplicate":
        a["choices"][1]["text"] = a["choices"][0]["text"]
    elif fault in ("a-label", "b-label"):
        i = int(fault == "b-label")
        cell = row["parts"][i]["choices"][d["row"]["parts"][i]["correct"]-1]
        n, u = cell["text"].split()
        cell["text"] = (str(int(n)+1) if i else f"{float(n)+0.1:.1f}")+" "+u
    elif fault == "round-first":
        b["prompt"] = b["prompt"].replace("丸め前", "丸め後")
    elif fault == "inject":
        b["correct"] = 1
    elif fault == "change-shared":
        row["figure"] = row["figure"].replace(">56<", ">53<")
    elif fault == "points":
        a["points"] = 4
    elif fault == "zero-eff":
        row["figure"] = row["figure"].replace(">87<", ">0<")
    elif fault == "units":
        row["figure"] = row["figure"].replace("kJ/L", "MJ/L")
    elif fault == "fraction-instead-of-decimal":
        a["choices"][0]["text"] = a["choices"][0]["text"].replace(".", "/")
    elif fault == "mixed-pair":
        row["parts"][1] = _sample(1)[1]["row"]["parts"][1]
    with pytest.raises(ValueError):
        pair.verify_visible(v, **FRAME)


@pytest.mark.parametrize("fault", ["cycle", "no-edge", "wrong-index", "mixed-assumptions", "transfer",
                                   "round-early", "changed-unit", "after", "key", "rationale", "proof", "release"])
def test_opened_defects(fault):
    d, v = _sample()
    plan, p = d["plan"], d["row"]["parts"][1]
    if fault in {"cycle", "no-edge", "wrong-index"}:
        plan["dependencies"] = {"cycle": [[2], [1]], "no-edge": [[], []], "wrong-index": [[], [3]]}[fault]
    elif fault == "mixed-assumptions":
        plan["assumptions"] = _sample(1)[0]["plan"]["assumptions"]
    elif fault == "transfer":
        plan["carry"]["numerator"] += 1
    elif fault == "round-early":
        a = d["row"]["parts"][0]
        x = Fraction(a["choices"][a["correct"]-1]["text"].split()[0])
        plan["carry"].update(numerator=x.numerator, denominator=x.denominator)
    elif fault == "changed-unit":
        plan["carry"]["unit"] = "kWh"
    elif fault == "after":
        plan["carry"]["stage"] = "rounded"
    elif fault == "key":
        p["correct"] = p["correct"] % 5 + 1
    elif fault == "rationale":
        p["rationales"].reverse()
    elif fault == "proof":
        p["lines"][1] += "0"
    elif fault == "release":
        d["delivery"] = "approved"
    with pytest.raises(ValueError):
        pair.verify_opened(v, d, **FRAME)


@pytest.mark.parametrize("change", [dict(group="choose"), dict(points=[6, 4]), dict(section="A"),
                                     dict(points=[5]), dict(points=[5.0, 5])])
def test_frame(change):
    frame = deepcopy(FRAME)
    frame["slot"].update(change)
    assert pair.generate(SOURCE, 1, **frame, deadline=monotonic()+1, max_attempts=32)["hold"] == "unsupported-frame"


def test_bounds():
    def go(spec=SOURCE, attempts=64, dt=1):
        return pair.generate(spec, 0, **FRAME, deadline=monotonic()+dt, max_attempts=attempts)["hold"]
    assert go(dict(SOURCE, extra=1)) == "invalid-input"
    assert go(dict(SOURCE, thermal_pct=False)) == "invalid-input"
    assert go(dt=-1) == "deadline"
    assert go(attempts=0) == "physical-exhausted"
