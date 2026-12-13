"""Synthetic C only: no credentials, source database or approval needed."""
from copy import deepcopy
from fractions import Fraction
import json

import pytest

from denken3 import phase3_c as c
from denken3.models import Item, canonical, digest
from denken3.theory.numeric import values


ALPHA, BETA = c.PROFILES


@pytest.fixture(scope="module")
def frames():
    # Exercise the persisted representation, not just dataclass identity.
    return {key: json.loads(canonical(c.stage_frame(key))) for key in c.PROFILES}


def test_two_separate_synthetic_matrices_not_seed_clones(frames):
    sets = []
    for name, frame in frames.items():
        summary, evidence = c.check_frame(name, frame)
        assert summary["validated"] == summary["total"] == 18
        assert summary["topics"] == 9 and summary["fullSyntheticSitting"]
        assert summary["routes"] == 2 and summary["realDelivery"] == "HOLD"
        assert summary["expert"] == "pending" and summary["targets"] == 22
        assert summary["minutes"] == 90 and not evidence["failures"]
        assert all(r["graded"] == 20 and r["maximum"] == 100 and not r["warnings"]
                   for r in evidence["routes"])
        assert {m["checks"]["solver"] for m in evidence["matrix"]} >= {"MNA", "SMT", "physical-model"}
        rows = frame["rows"]
        assert len({r["origin"]["sourceHash"] for r in rows}) == 18
        assert all(r["changes"] and r["origin"]["sitting"] == "synthetic:" + name for r in rows)
        assert [r["origin"]["slot"]["points"] for r in rows] == [[5]]*14 + [[5, 5]]*4
        assert all(r["item"]["parts"][1]["depends_on"] == r["item"]["parts"][0]["id"]
                   for r in rows[14:])
        assert all(m["checks"]["linkedRounding"] for m in evidence["matrix"][14:])
        assert all(r["origin"]["sourceDemand"]["skills"] == m["checks"]["demand"]["skills"]
                   for r, m in zip(rows, evidence["matrix"], strict=True))
        assert all(k not in json.dumps(summary) for k in ("choices", "stem", "figure", "correct", "seed"))
        sets.append({r["origin"]["recipe"] for r in rows})
    assert len(sets[0] - sets[1]) >= 10 and len(sets[1] - sets[0]) >= 10
    old = {r["origin"]["position"]: r for r in frames[ALPHA]["rows"] if r["origin"]["phase2Source"]}
    assert set(old) == set(c.p2.CASES)
    for key, (recipe, source, changed) in c.p2.CASES.items():
        row = old[key]
        assert (row["origin"]["recipe"], row["origin"]["sourceSeed"], row["item"]["seed"]) == (
            recipe, source, changed)
        assert row["question"] == c.p2.stage_variant(key).question


def test_staged_content_and_explanation_have_no_authority(frames):
    bad = deepcopy(frames[ALPHA])
    rows = bad["rows"]
    rows[0]["origin"]["sourceVersion"] = True  # compares equal to int(1) in Python
    rows[1]["origin"]["sourceHash"] = rows[0]["origin"]["sourceHash"]
    rows[2]["origin"]["recipeVersion"] = "x"
    rows[3]["changes"] = []
    rows[4]["item"]["parameters"]["r"] = "0"
    rows[5]["question"]["parts"][0]["correct"] = 0
    rows[6]["question"]["figure"] = ""
    rows[7]["question"]["parts"][0]["rationales"][2] = ""
    rows[8]["question"]["parts"][0]["formula"] = ""
    rows[9]["question"]["parts"][0]["lines"] = []
    rows[10]["item"]["stem"] += " "
    rows[11]["question"]["parts"][0]["choices"].reverse()
    rows[12]["item"]["family"] = rows[2]["item"]["family"]
    rows[13]["origin"]["sitting"] = "real"
    rows[14]["item"]["parts"][1]["depends_on"] = None
    rows[15]["item"]["parts"][0]["points"] = 6
    rows[16]["question"]["parts"].pop()
    rows[17]["item"]["parts"][1]["expected"] = "0"
    report, evidence = c.check_frame(ALPHA, bad)
    assert report["validated"] == 0 and not report["fullSyntheticSitting"]
    assert report["status"] == "HOLD" and sum(evidence["failures"].values()) == 18


def test_optional_missing_and_stale_or_cross_profile_never_filled(frames):
    bad = deepcopy(frames[ALPHA])
    bad["rows"].pop()
    summary, evidence = c.check_frame(ALPHA, bad)
    assert summary["validated"] == 17 and not summary["fullSyntheticSitting"]
    assert evidence["failures"] == {"candidate_missing": 1}
    with pytest.raises(ValueError, match="frame_on_hold"):
        c.review_pack(ALPHA, bad)
    assert c.check_frame(BETA, frames[ALPHA])[0]["validated"] == 0
    with pytest.raises(ValueError, match="inapplicable"):
        c.stage_frame("actual-exam")


def test_duplicate_shuffled_source_and_wrong_b_route(frames):
    bad = deepcopy(frames[ALPHA])
    rows = bad["rows"]
    rows[1] = deepcopy(rows[0])
    rows[2], rows[3] = rows[3], rows[2]
    rows[14] = frames[BETA]["rows"][14]
    rows[16], rows[17] = rows[17], rows[16]
    summary, evidence = c.check_frame(ALPHA, bad)
    assert summary["validated"] == 12 and not summary["fullSyntheticSitting"]
    assert evidence["failures"] == {"source_or_position_mismatch": 6}


@pytest.mark.parametrize("path,value", [
    (("shape", "profile", "minutes"), 91),
    (("shape", "profile", "subject"), "law"),
    (("shape", "profile", "revision"), True),
    (("shape", "slots", -1, "group"), None),
    (("shape", "slots", -1, "points"), [6, 4]),
    (("fixed", "mandatory", 1), "wrong"),
    (("fixed", "total_points"), 101),
    (("kind",), "real"),
    (("dependencies", "quality-gates"), "stale"),
    (("dependencies", "adapter"), "stale"),
    (("budget",), 17),
    (("seed",), True),
])
def test_pinned_envelope(frames, path, value):
    bad = deepcopy(frames[ALPHA])
    node = bad["contract"]
    for k in path[:-1]:
        node = node[k]
    node[path[-1]] = value
    summary, evidence = c.check_frame(ALPHA, bad)
    assert summary["status"] == "HOLD" and not summary["fullSyntheticSitting"]
    assert evidence["frameFailure"]


def test_seed_endpoints_and_strictly_bounded_exhaustion():
    for seed in (-1, True, 1.5, 2**32):
        with pytest.raises(ValueError, match="invalid_search_limits"):
            c.stage_frame(ALPHA, seed=seed)
    # At the uint32 wrap boundary A1 returns the source itself; do not shuffle
    # or fill from another position to achieve a perfect count.
    staged = c.stage_frame(ALPHA, seed=2**32-1, budget=1)
    report, evidence = c.check_frame(ALPHA, staged)
    assert report["status"] == "HOLD" and not report["fullSyntheticSitting"]
    assert evidence["failures"]["search_limit"] >= 1
    assert staged["rows"][0]["rejected"] == {"unchanged_condition": 1}
    assert all(row["attempts"] == 1 for row in staged["rows"])


def test_false_unknown_change_and_unchanged_ordinal(frames):
    row = frames[BETA]["rows"][0]
    assert row["changes"] == ["unknown"]
    assert row["origin"]["sourceDemand"]["reciprocalStep"] != row["item"]["seed"] % 2
    item = Item.model_validate(row["item"])
    with pytest.raises(ValueError, match="missing_unknown"):
        c._changes(item.recipe, item, row["question"], item, row["question"])
    row = frames[ALPHA]["rows"][11]
    original = c.p2.stage_variant("A12", seed=row["origin"]["sourceSeed"]).question
    assert row["question"]["parts"][0]["correct"] == original["parts"][0]["correct"]
    assert row["question"]["stem"] != original["stem"]


def test_domain_endpoints_singularities_and_signed_compensation(frames):
    for name in ("plate-gap", "rlc-frequency-change", "ac-branch", "opamp-inverting"):
        model = c.NUMERIC[name]
        for endpoint in (min, max):
            params = {k: str(endpoint(v)) for k, v in model.pool.items()}
            values(model, params)
        for key in params:
            for invalid in ("0", "-1"):
                with pytest.raises(ValueError, match="outside"):
                    values(model, params | {key: invalid})
    model = c.NUMERIC["ac-compensation"]
    for compensation in ("100", "400"):
        p = values(model, dict(v="100", p="240", q="180", c=compensation))
        current, = model.forward(**p)
        assert current**2 * p["v"]**2 - p["p"]**2 == (p["q"] - p["c"])**2
    row = frames[BETA]["rows"][9]
    item = Item.model_validate(row["item"])
    c._domain(item.recipe, item, row["question"])
    p = item.parts[0]
    # A near-tie in the admissible interval but not at the rounded constant.
    p.significant = None
    p.places = 6
    shift = next(ch for ch in p.choices if ch.id != p.answer)
    shift.value = str(float(Fraction(p.expected) - Fraction(1, 1000)))
    assert c.numeric_issue(p) is None
    with pytest.raises(ValueError, match="approximation_boundary"):
        c._domain(item.recipe, item, row["question"])


def test_waveform_requires_graph_and_label_consistency(frames):
    row = frames[ALPHA]["rows"][6]
    assert "waveform" in row["changes"]
    svg = row["question"]["figure"]
    p = row["item"]["parameters"]
    c._waveform(svg, p)
    for bad in (svg.replace('stroke="#075985"', 'stroke="#000000"', 1),
                svg.replace(" V</text>", " mV</text>", 1),
                svg.replace("127.00,", "128.00,", 1)):
        with pytest.raises(ValueError, match="waveform_mismatch"):
            c._waveform(bad, p)


def test_enemy_recomputed_and_spoiler_boundary(frames, monkeypatch):
    frame = frames[BETA]
    blind, expert = c.review_pack(BETA, frame)
    assert blind.count("<section>") == 18
    assert all(k not in blind for k in ("<script", "rationales", "correct", "solution_figure", "seed"))
    assert expert["fingerprint"] == digest([frame, expert["evidence"], blind])
    pair = tuple(r["item"]["family"] for r in frame["rows"][:2])
    monkeypatch.setattr(c, "ENEMIES", c.ENEMIES + (pair,))
    report, evidence = c.check_frame(BETA, frame)
    assert report["validated"] == 18 and not report["fullSyntheticSitting"]
    assert evidence["frameFailure"] == "enemy_pair"


def test_independent_b_trace_denies_rekeyed_or_singular_input(frames):
    for frame in frames.values():
        for row in frame["rows"][14:]:
            item = Item.model_validate(row["item"])
            recipe = row["origin"]["recipe"]
            assert len(c._linked_trace(recipe, item)["resultsBeforeRounding"]) == 2
            item.parts[-1].expected = "0"
            with pytest.raises(ValueError, match="b_trace_mismatch"):
                c._linked_trace(recipe, item)
            item.parameters[next(iter(item.parameters))] = "0"
            with pytest.raises(ValueError, match="invalid_link_domain"):
                c._linked_trace(recipe, item)


def test_statement_readback_checks_each_polarity_and_unknown(frames):
    for frame in frames.values():
        for row in frame["rows"]:
            if row["item"]["kind"] != "knowledge":
                continue
            item = Item.model_validate(row["item"])
            part, = item.parts
            assert sum(c._knowledge_readback(item.recipe, item)["selectionPredicate"]) == 1
            part.answer = next(ch.id for ch in part.choices if ch.id != part.answer)
            with pytest.raises(ValueError, match="knowledge_readback_mismatch"):
                c._knowledge_readback(item.recipe, item)
    for seed in (1, 2, 3, 4):
        item = c.generate("logic-gate", seed, revision=4)
        c._knowledge_readback(item.recipe, item)
        item.parts[0].prompt = "誤っている" if seed % 2 else "正しい"
        with pytest.raises(ValueError, match="polarity_mismatch"):
            c._knowledge_readback(item.recipe, item)
