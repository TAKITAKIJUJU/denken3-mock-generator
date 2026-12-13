"""Synthetic lab fixtures only. No bank, private catalog, or delivery access."""
from dataclasses import replace
from fractions import Fraction as F
import json
import sqlite3

import pytest

from denken3 import phase3_d as d
from denken3.catalog.store import DDL
from denken3.models import digest


@pytest.mark.parametrize("name", d.FAMILIES)
def test_independent_visible_values_replay(name):
    # Both variants are checked; neither changes a fixed paper or grants access.
    for seed in (1, 2, 3, 7):
        probe = d.build_probe(name, seed)
        report = d.check_probe(probe)
        assert report == d.check_probe(d.build_probe(name, seed))
        assert report["status"] == "HOLD" and report["approved"] is False
        assert report["difficulty"]["actualSeconds"] is None
        for row in report["trace"]:
            assert len(set(row["exact"])) == 5
            lo, hi = map(F, row["interval"])
            assert lo <= F(row["exact"][0]) <= hi
        if name == d.AC:
            assert probe.item.parts[1].depends_on == probe.item.parts[0].id
            assert hi > lo
        private = json.dumps(probe.blind())
        assert all(word not in private for word in ("answer", "correct", "model-", "rationale", "explanation", "seed"))


def test_solver_does_not_trust_a_rekeyed_result():
    probe = d.build_probe(d.DC, 1)
    part = probe.item.parts[0]
    other = next(c for c in part.choices if c.id != part.answer)
    part.answer = other.id
    part.expected = other.value
    part.interval = [other.value]*2
    assert d.numeric_issue(part) is None
    with pytest.raises(ValueError, match="enclosure"):
        d.check_probe(probe)


@pytest.mark.parametrize("mutation", ("polarity", "wire", "measurement", "label", "graphic", "solution"))
def test_electrical_binding_is_not_just_a_text_hash(mutation):
    probe = d.build_probe(d.DC, 1)
    circuit = probe.item.circuit
    if mutation == "polarity":
        e = circuit.components[0]
        e.minus, e.plus = e.plus, e.minus
        probe = replace(probe, figure=d.diagram(circuit))
    elif mutation == "wire":
        circuit.components[-1].minus = circuit.ground
    elif mutation == "measurement":
        probe.item.parts[0].measurement = "r4"
    elif mutation == "label":
        probe = replace(probe, figure=probe.figure.replace("Ω", "V"))
    elif mutation == "graphic":
        probe = replace(probe, figure=probe.figure.replace("</svg>", "<script/></svg>"))
    else:
        probe = replace(probe, solution=probe.figure)
    with pytest.raises(ValueError):
        d.check_probe(probe)


@pytest.mark.parametrize("mutation", ("basis", "zero", "domain", "choice", "unit", "formula", "reason",
                                      "step", "interval", "parent", "seed", "tail"))
def test_refuse_stale_fingerprints_and_impossible_ac(mutation):
    probe = d.build_probe(d.AC, 1)
    item = probe.item
    part = item.parts[1]
    if mutation == "basis":
        item.stem = item.stem.replace("実効値", "最大値")
    elif mutation in {"zero", "domain"}:
        p = item.parameters | {"i": "0" if mutation == "zero" else "999"}
        item.stem = d.FAMILIES[d.AC].stem.format(**p)
    elif mutation == "choice":
        part.choices[0].value = part.choices[1].value
    elif mutation == "unit":
        part.choices[0].unit = "A"
    elif mutation == "formula":
        probe = replace(probe, formula=probe.formula[::-1])
    elif mutation == "reason":
        part.choices[0].rationale, part.choices[1].rationale = part.choices[1].rationale, part.choices[0].rationale
    elif mutation == "step":
        part.explanation.pop()
    elif mutation == "interval":
        part.interval = ["0", "999999"]
    elif mutation == "parent":
        part.depends_on = None
    elif mutation == "seed":
        item.seed = True
    else:
        part.choices[0].value = "NaN"
    with pytest.raises(ValueError):
        d.check_probe(probe)


def test_curated_similarity_defers_unknown_edges_and_enemies():
    rows, measures = d.experiment()
    classes = {r["case"]: r for r in rows}
    assert classes["source-polarity"]["topology"] is False
    assert classes["target-terminal"]["topology"] is False
    assert classes["masked-dc"]["topology"] is True
    assert classes["masked-ac"]["class"] == "variant"
    assert classes["enemy"]["enemy"] and classes["enemy"]["hold"]
    assert classes["unstructured"]["class"] == "unknown"
    assert classes["qualifier"]["conditionCuesDiffer"] is True
    assert classes["same-unit-different-goal"]["class"] == "distinct"
    assert measures["deferredRate"] > 0
    assert measures["falseNegative"] == measures["falsePositive"] == 0
    assert sum(measures["prediction"].values()) == len(rows)


def test_finite_search_reports_failure_instead_of_padding():
    chosen, diag = d._pick(d.DC, 0, budget=1)
    assert chosen is None and diag["attempts"] == sum(diag["rejected"].values()) == 1
    for bad in (True, -1, 0, d.MAX_ATTEMPTS+1):
        with pytest.raises(ValueError):
            d._pick(d.AC, 1, budget=bad)
    for bad in (False, -1, 2**32):
        with pytest.raises(ValueError):
            d._pick(d.DC, bad)


def test_private_pack_separation_and_fixed_route_review(tmp_path):
    report = d.prepare_d(tmp_path)
    assert report["status"] == report["catalog"]["novelty"] == "HOLD"
    assert report["locallyChecked"] == report["candidateStructures"] == 2
    assert report["reviewPending"] == 2 and report["approved"] == 0
    assert report["inventory"]["paperTwoItems"] == 18
    assert report["inventory"]["skillHold"] > 0 and report["inventory"]["topics"] == 9
    expert = json.loads((tmp_path/"expert.json").read_bytes())
    blind = json.loads((tmp_path/"blind.json").read_bytes())
    assert expert["summary"] == report
    assert len(blind) == len(expert["items"]) == 2
    assert (tmp_path/"fixed-r4"/"blind.html").exists()
    assert len(expert["fixed"]["routes"]) == 2
    for route in expert["fixed"]["routes"]:
        assert (route["items"], route["graded"], route["maximum"]) == (17, 20, 100)
        assert route["longestRun"] <= 2 and not route["warnings"]
        assert len(route["topics"]) == 9
    assert report["fixed"]["targets"] == 22 and report["fixed"]["minutes"] == 90
    assert not any(word in json.dumps(report) for word in ("stem", "explanation", "nearest", "choices"))
    with pytest.raises(ValueError, match="fresh"):
        d.prepare_d(tmp_path)


def test_catalog_screen_is_versioned_read_only_not_a_truth_set(tmp_path):
    path = tmp_path/"synthetic.sqlite3"
    item = d.build_probe(d.DC, 1).item
    payload = json.dumps({"stem": item.stem})
    doc, key, source, body = map(digest, ("dummy-doc", "dummy-key", "source", payload))
    with sqlite3.connect(path) as db:
        db.executescript(DDL)
        db.execute("INSERT INTO documents VALUES(?, 'theory','dc','dummy','{}',?,1)", (doc, source))
        db.execute("INSERT INTO imports VALUES(?,1,?,'{}')", (doc, source))
        db.execute("INSERT INTO items VALUES(?,?,'fixture',1,1)", (key, doc))
        db.execute("INSERT INTO versions VALUES(?,1,?,?,0,0)", (key, body, payload))
        db.execute("PRAGMA user_version=1")
    baseline = path.read_bytes()
    summary, _ = d._catalog_screen(path, [item])
    assert summary["truthLabels"] == 0 and summary["pairs"]["strong"] == 1
    assert summary["missRate"] is None and summary["novelty"] == "HOLD"
    assert baseline == path.read_bytes()
    with db:
        db.execute("UPDATE documents SET latest_version=2")
    with pytest.raises(ValueError, match="revision"):
        d._catalog_screen(path, [item])
    with db:
        db.execute("PRAGMA user_version=999")
    db.close()
    with pytest.raises(ValueError, match="schema"):
        d._catalog_screen(path, [item])
