"""Synthetic examples only. No catalog text or production data."""
from copy import deepcopy
import json
from time import monotonic

import pytest

from denken3 import c_mutation_line as line, c_producer


def _mock(spec, mode="numeric", seed=10):
    g = line.generate("line", mode, spec, seed, 64, monotonic()+10)
    row = g["row"]
    row["number"] = 8
    part, = row["parts"]
    part["points"] = 5
    opened = dict(id="test", sitting="power:2001:annual", subject="power", day=None, row=row)
    visible, = json.loads(c_producer.projection([opened]))
    return visible, part, g


@pytest.mark.parametrize("spec", [dict(pf1_pct=65, pf2_pct=83), dict(pf1_pct=78, p1_over_p2=1.21)])
@pytest.mark.parametrize("mode", line.MODES)
def test_reproduction_display_crosscheck(spec, mode):
    positions = set()
    for seed in range(25):
        v, p, g = _mock(spec, mode, seed)
        assert g == _mock(spec, mode, seed)[2]
        check = line.verify_visible(v)
        assert check["choice"] == p["correct"]
        assert check["unit"] == g["unit"]
        assert len(set(o["text"] for o in p["choices"])) == 5
        assert (g["unit"] == "倍") == (("pf2_pct" in spec) != (mode == "inverse"))
        assert (g["params"]["loss2_over_loss1_pct"] == 100) == (mode != "condition")
        line.verify_opened(v, check, p)
        assert not c_producer._screen(p, v["row"]["figure"])["errors"]
        positions.add(p["correct"])
    assert len(positions) > 1


@pytest.mark.parametrize("spec", [
    None, {}, dict(pf1_pct=0, pf2_pct=80), dict(pf1_pct=101, pf2_pct=80),
    dict(pf1_pct=90, pf2_pct=90), dict(pf1_pct=70, pf2_pct=True),
    dict(pf1_pct=71, pf2_pct=74, script="x"), dict(pf1_pct=75, p1_over_p2=0),
    dict(pf1_pct=90, p1_over_p2=0.7), dict(pf1_pct=90, p1_over_p2=1.001),
    dict(pf1_pct=90, p1_over_p2=float("nan")), dict(pf1_pct=90, p1_over_p2=float("inf")),
    dict(pf1_pct=75, p1_over_p2="1.11"), dict(pf1_pct=90, p1_over_p2=-0.99)])
def test_invalid_input_is_held(spec):
    assert line.generate("line", "numeric", spec, 1, 8, monotonic()+1)["hold"] == "invalid-input"


def _known(seek=True):
    # Synthetic independently set two-state circuit: per-phase V=100, I=10, R=1,
    # P1=1800; at PF=.75 and same loss P2=2250. Alternate input P1/P2=.80.
    label, other, cells, prompt = (("変化後の力率 [%]", "75", ["0.60", "1.25", "1.40", "1.50", "1.85"], line._RATIO)
        if seek else ("有効電力比 P₁/P₂", "0.80", ["60.0", "70.0", "73.0", "75.0", "85.0"], line._FACTOR))
    figure = ('<table><tbody><tr><th scope="row">変化前の力率 [%]</th><td>60</td></tr>'
              f'<tr><th scope="row">{label}</th><td>{other}</td></tr>'
              '<tr><th scope="row">線路損失の比（後/前）[%]</th><td>100</td></tr></tbody></table>')
    choices = [dict(id=f"c{n}", text=x+(" 倍" if seek else " %"), math="", cells=[])
               for n, x in enumerate(cells, 1)]
    return dict(id="known", sitting="power:2002:annual", subject="power", day=None,
                row=dict(number=4, stem=line._STEM, figure=figure,
                         parts=[dict(number="", columns=[], points=5, prompt=prompt,
                                     formula="", choices=choices)]))


def test_known_cases_without_generator(monkeypatch):
    def no_generator(*_):
        raise AssertionError("author logic used in blind check")
    for name in ("generate", "_source", "_draw", "_render", "_misconceptions", "_lines", "rounded"):
        monkeypatch.setattr(line, name, no_generator)
    assert line.verify_visible(_known())["choice"] == 2
    assert line.verify_visible(_known(False))["choice"] == 4
    # Increase current by 20%; P2 becomes 2700, losses become 144%.
    v = _known()
    v["row"]["figure"] = v["row"]["figure"].replace(">100<", ">144<")
    assert line.verify_visible(v)["choice"] == 4


@pytest.mark.parametrize("fault", [
    "value", "unit", "sign", "physics", "ratio", "impossible", "ambiguous", "collision",
    "stale", "quantity", "hidden", "dependent", "option-unit", "precision", "swap"])
def test_display_defects(fault):
    v = _known(fault != "impossible")
    row = v["row"]
    part = row["parts"][0]
    choices = part["choices"]
    if fault == "value":
        row["figure"] = row["figure"].replace(">60<", ">62<")
    elif fault == "unit":
        row["figure"] = row["figure"].replace("[％]", "[kW]").replace("[%]", "[kW]")
    elif fault == "sign":
        row["figure"] = row["figure"].replace(">75<", ">-75<")
    elif fault == "physics":
        row["stem"] = row["stem"].replace("線間電圧", "相電圧")
    elif fault == "ratio":
        row["figure"] = row["figure"].replace("後/前", "前/後")
    elif fault == "impossible":
        row["figure"] = row["figure"].replace(">60<", ">90<")
    elif fault == "ambiguous":
        choices[4]["text"] = choices[1]["text"]
    elif fault == "collision":
        choices[4]["text"] = choices[2]["text"]
    elif fault == "stale":
        choices[1]["text"] = "1.26 倍"
    elif fault == "quantity":
        part["prompt"] = line._FACTOR
    elif fault == "hidden":
        part["correct"] = 1
    elif fault == "dependent":
        row["parts"].append(deepcopy(part))
    elif fault == "option-unit":
        choices[3]["text"] = "1.50 %"
    elif fault == "precision":
        choices[0]["text"] = "0.600 倍"
    else:
        choices[0], choices[1] = choices[1], choices[0]
    with pytest.raises(ValueError):
        line.verify_visible(v)


def test_opened_defects_and_blind_boundary():
    v, p, _ = _mock(dict(pf1_pct=62, pf2_pct=92))
    check = line.verify_visible(v)
    for kind in ("key", "step", "reason", "wrong"):
        changed = deepcopy(p)
        if kind == "key":
            changed["correct"] = p["correct"]%5+1
        elif kind == "step":
            changed["lines"][1] += "0"
        elif kind == "reason":
            changed["rationales"][0] = "x"
        else:
            i, j = [x for x in range(5) if x != p["correct"]-1][:2]
            why = changed["rationales"]
            why[i], why[j] = why[j], why[i]
        with pytest.raises(ValueError):
            line.verify_opened(v, check, changed)


def test_finite_and_unsupported():
    args = ("line", "condition", dict(pf1_pct=61, pf2_pct=77), 8)
    assert line.generate(*args, 0, monotonic()+5)["hold"] == "physical-exhausted"
    assert line.generate(*args, 3, monotonic()-1)["hold"] == "deadline"
    assert line.generate(*args, 3, float("inf"))["hold"] == "invalid-input"
    assert line.generate("line", "optional-b", {}, 8, 3, monotonic()+1)["hold"] == "unsupported"
    # Exact half-step in 2-place ratio measurement: 81/72 = 1.125.
    assert line._render(dict(pf1_pct=72, pf2_pct=81, loss2_over_loss1_pct=100),
                        "numeric", bytes(range(32))) is None
    edge = _known()
    edge["row"]["figure"] = edge["row"]["figure"].replace(">60<", ">72<").replace(">75<", ">81<")
    edge["row"]["parts"][0]["choices"][1]["text"] = "1.13 倍"
    with pytest.raises(ValueError):
        line.verify_visible(edge)
