"""Synthetic inputs only. Never grant evidence or admission."""
from copy import deepcopy
from fractions import Fraction
import json
import re
import time

import pytest

from denken3 import c_mutation_engine as engine
from denken3.c_producer import projection
from denken3.models import canonical

SMALL = dict(gross_m=330, flow_m3s=75, loss_percent=4,
             generator_pct=96, motor_pct=96, pump_pct=91, turbine_pct=91)
CYCLE = dict(gross_m=300, pump_m3s=70, gen_m3s=85, loss_percent=3.5,
             pump_combined_pct=84, gen_combined_pct=90, gen_hours=6)


def make(spec=SMALL, mode="numeric", seed=9, attempts=128):
    return engine.generate("hydro", mode, spec, seed, attempts, time.monotonic()+60)


def blind(result):
    q = deepcopy(result["row"])
    q["number"] = 4
    q["parts"][0]["points"] = 5
    (v,) = json.loads(projection([dict(id="sample", subject="power", day=None,
                                     sitting="power:2044:first", row=q)]))
    return v


@pytest.mark.parametrize("spec", [SMALL, CYCLE])
@pytest.mark.parametrize("mode", ["numeric", "condition", "inverse"])
def test_deterministic_multiple_sources_and_targets(spec, mode):
    seen, positions = set(), set()
    for seed in range(12):
        result = make(spec, mode, seed)
        assert "hold" not in result
        assert canonical(result) == canonical(make(dict(reversed(list(spec.items()))), mode, seed))
        assert 1 <= result["physical"] <= result["attempts"] <= 128
        p = result["params"]
        assert p["gross_m"] != spec["gross_m"]
        assert (p["loss_g_permille"] != p["loss_p_permille"]) == (mode == "condition")
        assert ("総落差" in result["target"]) == (mode == "inverse")
        v = blind(result)
        assert all(key not in canonical(v) for key in [b'"correct"', b'"params"', b'"lines"', b'"rationales"'])
        checked = engine.verify_visible(v)
        part = result["row"]["parts"][0]
        assert len(part["lines"]) >= 4 and all(part["rationales"]) and len(part["rationales"]) == 5
        assert checked["choice"] == part["correct"]
        assert checked["unit"] == result["unit"]
        assert sum(checked["option_verdicts"]) == 1 and checked["unique"]
        assert len(checked["judgements"]) == 5
        assert str(p["pump_m3s"]) in "".join(part["lines"])
        positions.add(checked["choice"])
        seen.add(canonical(p))
    assert len(seen) == 12 and len(positions) >= 3


@pytest.mark.parametrize("bad", [
    {"flow_m3s": 0}, {"flow_m3s": -1}, {"gross_m": 1000}, {"gross_m": 331},
    {"loss_percent": float("nan")}, {"loss_percent": float("inf")}, {"loss_percent": 100},
    {"loss_percent": 2.11}, {"pump_pct": 0}, {"pump_pct": 99}, {"motor_pct": 100},
    {"generator_pct": False}, {"gross_m": "300"}, {"order": "not allowed"},
    {"formula": "untrusted"}, {"flow_m3s": 7.5}, {"motor_pct": 98},
])
def test_rejects_invalid_physics_and_unspecified_input(bad):
    assert make({**SMALL, **bad}) == dict(hold="invalid-input", attempts=0, physical=0)


def test_rejects_empty_search_or_time_budget(monkeypatch):
    assert make(CYCLE, attempts=0)["hold"] == "physical-exhausted"
    assert make(CYCLE, attempts=1001)["hold"] == "invalid-input"
    assert engine.generate("hydro", "numeric", SMALL, 0, 50, time.monotonic()-1)["hold"] == "deadline"
    assert make(SMALL, "unsupported")["hold"] == "unsupported"
    assert make({**CYCLE, "pump_m3s": 20, "gen_m3s": 150})["hold"] == "invalid-input"
    monkeypatch.setattr(engine, "_render", lambda *args: None)
    exhausted = make(CYCLE, attempts=16)
    assert exhausted["hold"] == "search-exhausted" and exhausted["physical"] > 0
    assert exhausted["attempts"] == 16


def test_blind_solver_does_not_run_author(monkeypatch):
    v = blind(make(CYCLE, "inverse"))
    def must_not_run(*args):
        raise AssertionError
    for name in ("_source", "_admissible", "_efficiencies", "_draw", "_literal", "_tenths", "_render", "generate"):
        monkeypatch.setattr(engine, name, must_not_run)
    assert engine.verify_visible(v)["unique"]


@pytest.mark.parametrize("defect", [
    "stem", "figure", "unit", "gravity", "missing_condition", "extra_markup", "inverse",
    "duplicated", "all_wrong", "unit_column", "changed_precision", "hidden", "B", "ignored",
])
def test_detects_display_only_defects(defect):
    result = make(CYCLE)
    v = blind(result)
    row = v["row"]
    p = row["parts"][0]
    ix = result["row"]["parts"][0]["correct"] - 1
    choices = p["choices"]
    cells = choices[ix]["cells"]
    if defect == "stem":
        row["stem"] = re.sub(r"[0-9]+ m、", "110 m、", row["stem"])
    elif defect == "figure":
        row["figure"] = re.sub(r"<td>[0-9]+</td>", "<td>110</td>", row["figure"], count=1)
    elif defect == "unit":
        row["figure"] = row["figure"].replace("m³/s", "L/s")
    elif defect == "gravity":
        row["stem"] = row["stem"].replace("9.8", "9.81")
    elif defect == "missing_condition":
        row["stem"] = row["stem"].split("自然流入")[0]
    elif defect == "extra_markup":
        row["figure"] += "<table></table>"
    elif defect == "inverse":
        row["stem"] = row["stem"].replace("総落差", "発電時の有効落差", 1)
    elif defect == "duplicated":
        choices[(ix+1)%5]["cells"] = list(cells)
    elif defect == "all_wrong":
        cells[1] = str(int(float(cells[1])) + 1)+".0"
    elif defect == "unit_column":
        p["columns"][1] = p["columns"][1].replace("kW", "MW")
    elif defect == "changed_precision":
        p["prompt"] = p["prompt"].replace("第2", "第1")
    elif defect == "hidden":
        p["correct"] = ix+1
    elif defect == "B":
        p["number"] = "(b)"
    elif defect == "ignored":
        choices[0]["math"] = "<math></math>"
    with pytest.raises(ValueError, match="display-check-failed"):
        engine.verify_visible(v)


def test_rejects_half_step_and_almost_equal_combinations():
    assert engine._tenths(Fraction(11, 20)) is None
    assert engine._tenths(Fraction(549, 1000)) != engine._tenths(Fraction(551, 1000))
    v = blind(make())
    c = v["row"]["parts"][0]["choices"]
    c[1]["cells"] = list(c[0]["cells"])
    n = int(c[1]["cells"][0].replace(".", "")) + 1
    c[1]["cells"][0] = f"{n//10}.{n%10}"
    with pytest.raises(ValueError):
        engine.verify_visible(v)
