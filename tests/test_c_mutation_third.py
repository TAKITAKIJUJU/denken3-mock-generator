"""Synthetic, non-catalogue verification boundaries for the steam mutator."""
from copy import deepcopy
import json
import time

import pytest

from denken3 import c_mutation_third as steam
from denken3.c_producer import projection

GRID = dict(inlet_kjkg=3300, outlet_kjkg=2300, generator_pct=96, generator_mw=24, flow_th=108)
SHAFT = dict(inlet_kjkg=3400, outlet_kjkg=2250, turbine_pct=85, shaft_mw=60)


def draft(s, mode, seed):
    return steam.generate("steam-turbine", mode, s, seed, 64, time.monotonic()+5)


def show(row):
    row["number"] = 1
    row["parts"][0]["points"] = 5
    return json.loads(projection([dict(id="sample", subject="power", sitting="sample",
                                        day=None, row=row)]))[0]


@pytest.mark.parametrize("spec", (GRID, SHAFT))
@pytest.mark.parametrize("mode", ("numeric", "inverse"))
def test_reproducible_templates(spec, mode):
    ranks, stems = set(), set()
    for seed in range(12):
        result = draft(spec, mode, seed)
        assert result == draft(dict(reversed(list(spec.items()))), mode, seed)
        assert 1 <= result["physical"] <= result["attempts"] <= 64
        visible = show(result["row"])
        check = steam.verify_visible(visible)
        part, = result["row"]["parts"]
        assert check["unit"] == result["unit"] and sum(check["option_verdicts"]) == 1
        steam.verify_opened(visible, check, part)
        ranks.add(check["choice"])
        stems.add(visible["row"]["stem"])
    assert len(ranks) >= 3 and len(stems) >= 5


def known():
    # Hand-built display, not a product of either author callback. 180 t/h
    # corresponds to 50 kg/s. At 1 MJ/kg and 80%, the balance closes at 40 MW.
    records = [("タービン入口 [kJ/kg]", 3300), ("復水器入口（タービン出口） [kJ/kg]", 2300),
               ("使用蒸気量 [t/h]", 180), ("タービン効率 [%]", 80)]
    table = "<table><tbody>" + "".join(f'<tr><th scope="row">{k}</th><td>{v}</td></tr>'
                                        for k, v in records) + "</tbody></table>"
    a = dict(number="", columns=[], formula="", prompt="軸動力 [MW] を小数第2位で四捨五入した値を選べ。",
             choices=[dict(id=f"c{i}", text=f"{x}.0 MW", math="", cells=[])
                      for i, x in enumerate([24, 36, 40, 48, 50], 1)])
    return show(dict(figure=table, parts=[a], stem=(
        "定常運転の汽力発電設備で、入口と出口の比エンタルピーは同一基準で 3300 kJ/kg と 2300 kJ/kg。"
        "抽気・再熱はなく、運動・位置エネルギーの変化は無視する。タービン効率は蒸気のエネルギー減少に対する軸動力の割合とする。")))


def test_hand_balance(monkeypatch):
    monkeypatch.setattr(steam, "_teaching", None)
    monkeypatch.setattr(steam, "_draw", None)
    assert steam.verify_visible(known())["choice"] == 3


@pytest.mark.parametrize("test", ("stem", "figure", "unit", "fault", "sign", "condition",
                                  "duplicate", "tie", "precision", "target", "injection", "parts"))
def test_closed_grammar(test):
    v = known()
    r = v["row"]
    a, = r["parts"]
    opt = a["choices"]
    if test == "stem":
        r["stem"] = r["stem"].replace("3300", "3350")
    if test == "figure":
        r["figure"] = r["figure"].replace("2300", "2350")
    if test == "unit":
        r["figure"] = r["figure"].replace("t/h", "kg/s")
    if test == "fault":
        r["figure"] = r["figure"].replace(">80<", ">101<")
    if test == "sign":
        r["figure"] = r["figure"].replace(">180<", ">-180<")
    if test == "condition":
        r["stem"] = r["stem"].replace("再熱はなく", "再熱があり")
    if test == "duplicate":
        opt[1]["text"] = opt[2]["text"]
    if test == "tie":
        # 180 t/h × 1010 kJ/kg × 90% is exactly 45.45 MW.
        r["stem"] = r["stem"].replace("3300", "3310")
        r["figure"] = r["figure"].replace("3300", "3310").replace(">80<", ">90<")
        opt[2]["text"] = "45.5 MW"
    if test == "precision":
        opt[2]["text"] = "40.1 MW"
    if test == "target":
        a["prompt"] = a["prompt"].replace("軸動力", "発電機出力")
    if test == "injection":
        a["correct"] = 3
    if test == "parts":
        r["parts"].append(deepcopy(a))
    with pytest.raises(ValueError):
        steam.verify_visible(v)


def test_unsealed_reasons_do_not_override_solver():
    row = draft(GRID, "numeric", 1)["row"]
    v = show(row)
    check = steam.verify_visible(v)
    a, = row["parts"]
    for key in ("lines", "rationales", "correct"):
        changed = deepcopy(a)
        if key == "correct":
            changed[key] = a[key] % 5 + 1
        else:
            changed[key][0] += "!"
        with pytest.raises(ValueError):
            steam.verify_opened(v, check, changed)


@pytest.mark.parametrize("bad", [dict(shaft_mw=0), dict(turbine_pct=True), dict(shaft_mw=1.5),
                                 dict(inlet_kjkg=2250), dict(turbine_pct=101), dict(extra="unsafe")])
def test_bounds(bad):
    assert draft({**SHAFT, **bad}, "numeric", 0)["hold"] == "invalid-input"


def test_reject_scope_and_deadline():
    assert draft(GRID, "condition", 0)["hold"] == "unsupported"
    assert steam.generate("steam-turbine", "inverse", GRID, 1, 1, 0)["hold"] == "deadline"
    assert draft({**GRID, "flow_th": 30}, "numeric", 2)["hold"] == "invalid-input"
