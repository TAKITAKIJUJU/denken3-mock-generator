"""Synthetic-only DC regression: no original papers, credentials or approvals."""
from copy import deepcopy
import json
import time

import pytest
from denken3 import c_mutation_dc as dc
from denken3.c_producer import projection

BASE = dict(left_v=15, right_v=10, left_ohm=7, right_ohm=8,
            center_ohm=4, right_positive_top=False, target="current")


def make(mode="numeric", seed=17, spec=BASE):
    return dc.generate("dc", mode, spec, seed, 64, time.monotonic()+5)


def project(result):
    row = deepcopy(result["row"])
    row["number"] = 1
    part, = row["parts"]
    part["points"] = 5
    display, = json.loads(projection([dict(id="fixture", subject="theory",
                                            sitting="synthetic", day=None, row=row)]))
    return display, part


@pytest.mark.parametrize("target", ["voltage", "current"])
@pytest.mark.parametrize("mode", dc.MODES)
def test_dc_roundtrip(target, mode):
    spec = dict(BASE, target=target)
    keys = set()
    for seed in range(1, 6):
        r = make(mode, seed, spec)
        assert "hold" not in r and make(mode, seed, spec) == r
        assert r["params"]["right_positive_top"] is (mode == "condition")
        shown, part = project(r)
        proof = dc.verify_visible(shown)
        assert proof["choice"] == part["correct"] and sum(proof["option_verdicts"]) == 1
        dc.verify_opened(shown, proof, part)
        keys.add(proof["choice"])
    assert len(keys) > 1


def fixture():
    # Hand-specified equal series resistances behind two sources: open port
    # potential 9 V, equivalent resistance 1.5 ohm; 6 ohm load -> 7.2 V.
    # Only borrow the empty scaffolding, not any authoring calculations.
    shown, _ = project(make())
    row = shown["row"]
    row["figure"] = dc._diagram(12, 6, 3, 3, 6)
    row["stem"] = ("図の理想直流電源は左が 12 V（上が正極）、右が 6 V（上が正極）。"
                   "抵抗は左から順に 3 Ω、6 Ω（a-b間）、3 Ω である。導線の抵抗は無視する。")
    part, = row["parts"]
    part["prompt"] = "bを基準にしたaの電位を小数第3位で四捨五入し、単位 V で示したものを選べ。"
    for c, n in zip(part["choices"], ["1.00", "3.80", "7.20", "8.00", "9.00"], strict=True):
        c["text"] = n + " V"
    return shown


def test_dc_visible_only(monkeypatch):
    shown = fixture()
    def forbidden(*_):
        raise AssertionError("author call from verifier")
    for name in ("_node", "_draw", "_render", "_diagram", "_worked", "_options", "rounded"):
        monkeypatch.setattr(dc, name, forbidden)
    assert dc.verify_visible(shown)["choice"] == 3
    shown["seed"] = 0
    with pytest.raises(ValueError):
        dc.verify_visible(shown)


@pytest.mark.parametrize(("field", "before", "after"), [
    ("figure", "H198", "H196"), ("figure", "V140", "V130"),
    ("figure", ">3 Ω", ">4 Ω"), ("figure", 'y="84">+', 'y="84">−'),
    ("figure", ">6 V", ">6 A"), ("figure", ">a<", ">b<"),
    ("stem", "12 V", "11 V"), ("stem", "3 Ω", "0 Ω"),
    ("stem", "上が正極", "下が正極"), ("stem", "a-b", "a-a")])
def test_dc_visual_defects(field, before, after):
    v = fixture()
    row = v["row"]
    assert before in row[field]
    row[field] = row[field].replace(before, after, 1)
    with pytest.raises(ValueError):
        dc.verify_visible(v)


@pytest.mark.parametrize(("idx", "text"), [(2, "7.21 V"), (0, "7.20 V"), (4, "8.00 V"),
                                           (3, "-8.00 V"), (2, "7.20 W"), (2, "7.204 V")])
def test_dc_option_defects(idx, text):
    v = fixture()
    v["row"]["parts"][0]["choices"][idx]["text"] = text
    with pytest.raises(ValueError):
        dc.verify_visible(v)


def test_dc_exact_half_tie_and_cancellation():
    for a, b, x, y, z, label in [(2, 1, 1, 6, 6, "1.63 V"), (6, -6, 3, 3, 4, "0.01 V")]:
        v = fixture()
        r = v["row"]
        r.update(figure=dc._diagram(a, b, x, y, z), stem=dc._stem(a, b, x, y, z, "voltage", None))
        r["parts"][0]["choices"][2]["text"] = label
        with pytest.raises(ValueError):
            dc.verify_visible(v)


def test_dc_feedback_only_after_opening():
    v, part = project(make("inverse"))
    proof = dc.verify_visible(v)
    for field in ("rationales", "lines", "correct"):
        altered = deepcopy(part)
        if field == "correct":
            altered[field] = 1 + altered[field] % 5
        else:
            altered[field][0] += " stale"
        with pytest.raises(ValueError):
            dc.verify_opened(v, proof, altered)


def test_dc_contract_bounds():
    for change in ({"right_positive_top":1}, {"target":"both"}, {"center_ohm":0},
                   {"left_v":True}, {"left_ohm":-1}, {"right_v":49}, {"node":"other"}):
        assert make(spec={**BASE, **change})["hold"] == "invalid-input"
    assert make("structure")["hold"] == "unsupported"
    assert dc.generate("dc", "numeric", BASE, 1, 6, 0)["hold"] == "deadline"
    assert dc.generate("dc", "numeric", BASE, 1, 0, 1)["attempts"] == 0
