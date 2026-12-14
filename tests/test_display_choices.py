"""No private questions, answers or approval fixtures. Ranks retain the observed order defects."""
from copy import deepcopy
from itertools import permutations

import pytest

from denken3.display_choices import inspect_choices, ordered_choices, position_review, projection_checks
from denken3.exam import VerifiedItem, public_item
from denken3.models import digest
from denken3.phase3_d import DC, build_probe
from denken3.phase3b_law import law_html, law_packs


# Rank-only v2 cases, preserving the six observed permutations, not their keys.
@pytest.mark.parametrize("slot,ranks", [
    ("3","12354"), ("4","32451"), ("7","12453"),
    ("14","31245"), ("16b","41235"), ("17a","12453"),
])
def test_display_order_repair_is_independent_of_key(slot, ranks):
    ids = [f"id-{slot}-{d}" for d in ranks]
    labels = [f"{d} mA" for d in ranks]
    reasons = [f"why-{d}" for d in ranks]
    assert inspect_choices(labels)["errors"] == ["E_NUMERIC_ORDER"]
    for answer_id in ids:
        got = ordered_choices(labels, ids, answer_id, reasons)
        assert got["options"] == [f"{d} mA" for d in "12345"]
        assert got["rationale"] == [f"why-{d}" for d in "12345"]
        assert got["ids"][got["choice"]-1] == answer_id
    assert labels == [f"{d} mA" for d in ranks]
    for mode in ("A","B","C"):
        report = inspect_choices(labels, mode=mode)
        assert report["permutation"] == list(range(5)) and not report["errors"]
        assert ("W_SOURCE_ORDER_REVIEW" in report["warnings"]) == (mode=="C")


def test_exact_sort_is_transitive_across_si_signed_exponents_and_fraction():
    base = ["−0.3 [mA]", "−2 × 10⁻⁴ A", "0 [A]", "＋０．１ µA", "1/2 uA"]
    for labels in permutations(base):
        r = inspect_choices(labels)
        assert [labels[j] for j in r["permutation"]] == base
        assert bool(r["errors"]) == (labels != tuple(base))
    assert inspect_choices(base)["values"] == ["-3/10000", "-1/5000", "0", "1/10000000", "1/2000000"]
    assert inspect_choices(base[::-1], mode="C")["order"]=="descending"


@pytest.mark.parametrize("labels,error", [
    (["1 Ω","0.001 kohm","2 Ω","3 Ω","4 Ω"],"E_EQUIVALENT_DISPLAY"),
    (["0 V","−0.00 V","0.20 V","0.3 V","0.5 V"],"E_EQUIVALENT_DISPLAY"),
    (["½ V","5e-1 V","2 V","3 V","4 V"],"E_EQUIVALENT_DISPLAY"),
    (["1","2","3","4","1/0"],"E_INVALID_SCALAR"),
    (["1","2","3","4","1e999"],"E_INVALID_SCALAR"),
    (["1 V","2 A","3 V","4 V","5 V"],"E_INCOMPATIBLE_UNIT"),
    (["甲","乙","乙 ","丁","戊"],"E_DUPLICATE_LABEL"),
    (["甲","乙","丙","丁","正解：戊"],"E_EXPLICIT_CUE"),
])
def test_conflicts_stop_a_new_draft(labels,error):
    assert error in inspect_choices(labels)["errors"]
    with pytest.raises(ValueError):
        ordered_choices(labels,list("ABCDE"),"C",list("abcde"))


def test_compound_preserved_cues_private_and_distribution_never_reshuffled():
    labels = ["2・左","1・右","2・右","4・上","1・下"]
    result = inspect_choices(labels,figure="<svg><text>正答は③</text></svg>")
    assert result["kind"] == "compound" and result["permutation"] == list(range(5))
    assert result["errors"] == ["E_EXPLICIT_CUE"]
    flags = inspect_choices(["閉じる","開ける","ただし例外を除く場合に限り閉じる","増える","等しい"],correct=3)
    assert {"W_KEY_LENGTH_CUE","W_KEY_QUALIFIER_CUE"} <= set(flags["warnings"])
    flags = inspect_choices(["1 V","2 V","3 V","4 V","＋100.00 kV"],correct=5)
    assert not flags["errors"]
    assert set(flags["warnings"]) >= {"W_KEY_"+s+"_CUE" for s in ("SIGN","RANGE","UNIT","DIGITS","DECIMALS")}
    positions = [1,1,1,1,1,2]
    assert len(position_review(positions)["warnings"])==2
    assert positions == [1,1,1,1,1,2]


def test_id_rationale_and_scoring_alignment_in_final_json():
    p = build_probe(DC, 2)
    obj = public_item(VerifiedItem(p.item, {"figure":p.figure}))
    part = p.item.parts[0]
    key = next(i for i,c in enumerate(part.choices,1) if c.id == part.answer)
    obj["parts"][0].update(correct=key, rationales=[c.rationale for c in part.choices])
    assert projection_checks(p.item, obj, "D")[0]["order"]=="ascending"
    for change in ("rationale","choice","key","label"):
        altered = deepcopy(obj)
        row = altered["parts"][0]
        if change=="rationale":
            row["rationales"][0] += "a"
        elif change=="choice":
            row["choices"].reverse()
        elif change=="key":
            row["correct"] = key%5+1
        else:
            row["choices"][0]["text"] = "0.001 V"
        with pytest.raises(ValueError):
            projection_checks(p.item, altered, "D")


def test_active_law_revision_rebinds_every_receipt_and_keeps_source_c():
    raw, _ = law_packs()
    blind, review = law_packs(ordered=True)
    assert review["status"]=="HOLD" and review["approvals"]==0
    assert raw["papers"]["C"] == blind["papers"]["C"]
    paper = review["papers"]["D"]
    assert len(paper["display_checks"])==16
    assert sum(r["order"]=="ascending" for r in paper["display_checks"])==6
    assert all(not r["errors"] for r in paper["display_checks"])
    html = law_html(blind, "D")
    for row, proof in zip(blind["papers"]["D"], paper["reviews"], strict=True):
        assert row["hash"] == digest(proof["inputs"]) and row["hash"] in html
        for part in row["parts"]:
            if not part["columns"]:
                assert "".join("<li>"+c["text"]+"</li>" for c in part["choices"]) in html


def test_exact_jis_display_contract_shared_with_worker():
    import json
    from pathlib import Path

    vectors = json.loads((Path(__file__).resolve().parents[1]/"fixtures/display-choices.json").read_text())
    for case in vectors:
        result = inspect_choices(case["labels"], mode=case.get("mode", "D"))
        assert result["kind"] == case["kind"], case["id"]
        assert result["order"] == case.get("order"), case["id"]
        assert result["errors"] == case.get("errors", []), case["id"]
        assert result["permutation"] == case.get("permutation", list(range(5))), case["id"]
        assert result["review_required"] == bool(case.get("errors") or case.get("review")), case["id"]
        if "values" in case:
            assert result["values"] == case["values"], case["id"]
    with pytest.raises(ValueError, match="invalid_display_contract"):
        inspect_choices(["1","2","3","4","0"*8001])
    assert inspect_choices(["1","2","3","4","9"*129])["errors"] == ["E_INVALID_SCALAR"]


def test_jis_negative_is_a_permutation_not_a_defect_in_the_frozen_original():
    source = ["21 600", "28 800", "36 000", "50 400", "64 800"]
    labels = [source[-1], *source[:-1]]
    ids = ["stable-"+s for s in labels]
    notes = ["reason-"+s for s in labels]
    for key in ids:
        got = ordered_choices(labels, ids, key, notes)
        assert got["options"] == source
        assert got["rationale"] == ["reason-"+s for s in source]
        assert got["ids"][got["choice"]-1] == key
        assert labels == [source[-1], *source[:-1]]
    for mode in "ABC":
        assert inspect_choices(labels, mode=mode)["permutation"] == [0,1,2,3,4]


def test_projection_independently_checks_expected_value_points_and_extra_media():
    p = build_probe(DC, 2)
    obj = public_item(VerifiedItem(p.item, {"figure":p.figure}))
    same_labels_wrong_physics = p.item.model_copy(deep=True)
    same_labels_wrong_physics.parts[0].expected = "999999999"
    with pytest.raises(ValueError, match="display_verifier"):
        projection_checks(same_labels_wrong_physics, obj, "D")
    obj["parts"][0]["points"] = p.item.parts[0].points + 1
    with pytest.raises(ValueError, match="display_part"):
        projection_checks(p.item, obj, "D")
    obj["parts"][0]["points"] = p.item.parts[0].points
    obj["parts"][0]["choices"][0]["math"] = "<math><mn>42</mn></math>"
    with pytest.raises(ValueError, match="display_quantity"):
        projection_checks(p.item, obj, "D")
