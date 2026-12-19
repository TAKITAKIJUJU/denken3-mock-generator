"""PDF-first annotation boundary: nothing here is an exam paper or an approval.

The bytes below are locally manufactured and carry no exam material. The trust
dictionary is a test double for a separately verified registry; passing this
double does not authenticate a paper, review process, or difficulty.
"""
from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import json

import pymupdf
import pytest
from hypothesis import given, settings, strategies as st

from denken3.engine_foundation.annual_pdf_validator import (
    assess_independent, compare_annotations, load_profile,
)

# Independent of the implementation's constant: dropping an axis must break a test.
EIGHT_AXES = (
    "response", "principles", "operations", "representations", "dependency",
    "cases", "arithmetic", "scaffolding",
)
MOCK_POSITION = "qa:fixture:15"
MOCK_LOCATOR = "Question 15"


def _pin(data):
    return sha256(data).hexdigest()


def _profile_pin(profile):
    return _pin(json.dumps(profile, sort_keys=True, separators=(",", ":"),
                           ensure_ascii=False, allow_nan=False).encode())


@lru_cache(maxsize=1)
def _mock_paper():
    with pymupdf.open() as doc:
        doc.new_page().insert_text((40, 60), "Question 14 / test fixture, page one")
        doc.new_page().insert_text((40, 60), MOCK_LOCATOR + " voltage 72 V / fixture, page two")
        return doc.tobytes()


def _records():
    pdf = _mock_paper()
    candidate_bytes = b'{"fixture":"variant","position":15,"parts":["a","b"]}'
    fig = {"geometry": [{"id": "left", "kind": "node", "anchors": []},
                        {"id": "right", "kind": "node", "anchors": []},
                        {"id": "edge", "kind": "segment", "anchors": ["left", "right"]}],
           "labels": [{"id": "quantity", "anchor": "edge", "role": "current"}]}
    def parts():
        def part(name):
            linked = name == "b"
            return {
                "part_id": name,
                "axes": {"response": ["numeric"], "principles": ["conservation"],
                         "operations": ["extract", "substitute"],
                         "representations": ["diagram"],
                         "dependency": ["from-a"] if linked else ["none"],
                         "cases": ["none"], "arithmetic": ["ratio"],
                         "scaffolding": ["guided"]},
                "depends_on": [{"part_id": "a", "quantity": "current"}] if linked else [],
                "figure": deepcopy(fig),
            }
        return [part("a"), part("b")]
    source = {"schema_version": "1", "side": "source_pdf", "position": MOCK_POSITION,
              "annotator_id": "observer", "artifact_sha256": _pin(pdf),
              "synthetic": False, "parts": parts(),
              "pdf": {"page": 2, "question_number": 15, "corpus_numeric_difference": False}}
    variant = {"schema_version": "1", "side": "variant", "position": MOCK_POSITION,
               "annotator_id": "examiner", "artifact_sha256": _pin(candidate_bytes),
               "synthetic": False, "parts": parts(), "variant_id": "example-variant",
               "source_pdf_sha256": _pin(pdf)}
    trust = {"provenance": "official_pdf_review", "position": MOCK_POSITION, "page": 2,
             "question_number": 15, "locator_text": MOCK_LOCATOR, "pdf_sha256": _pin(pdf),
             "candidate_sha256": _pin(candidate_bytes),
             "source_review": {"annotator_id": "observer", "profile_sha256": _profile_pin(source)},
             "candidate_review": {"annotator_id": "examiner", "profile_sha256": _profile_pin(variant)}}
    return source, variant, {"pdf_bytes": pdf, "candidate_bytes": candidate_bytes, "trust": trust}


def _repin(source, candidate, evidence):
    # Only to exercise schema/semantic checks after passing the mock pin gate.
    for key, profile in (("source_review", source), ("candidate_review", candidate)):
        evidence["trust"][key] = {"annotator_id": profile["annotator_id"],
                                  "profile_sha256": _profile_pin(profile)}


def _held(s, v, evidence):
    out = assess_independent(s, v, **evidence)
    assert (out.status, out.empirical_difficulty) == ("HOLD", "UNMEASURED")
    assert out.reasons


def test_synthetic_identical_axes_are_not_evidence():
    s, v, e = _records()
    s["synthetic"] = v["synthetic"] = True
    e["trust"]["provenance"] = "synthetic_control"
    _repin(s, v, e)
    out = compare_annotations(s, v)
    assert (out.status, out.empirical_difficulty) == ("AXES_MATCH_ONLY", "UNMEASURED")
    _held(s, v, e)


@pytest.mark.parametrize("axis", EIGHT_AXES)
def test_each_independent_axis_is_necessary(axis):
    src, var, ev = _records()
    var["parts"][1]["axes"][axis] = ["different"]
    assert compare_annotations(src, var).status == "HOLD"
    _repin(src, var, ev)
    _held(src, var, ev)


@pytest.mark.parametrize("field", ["operations", "principles", "response", "arithmetic", "scaffolding"])
@pytest.mark.parametrize("value", [[], ["pending"], ["none"], {"first": "known"}])
def test_equal_incomplete_annotations_never_pass_semantic_check(field, value):
    s, v, e = _records()
    for ann in (s, v):
        ann["parts"][0]["axes"][field] = deepcopy(value)
    _repin(s, v, e)
    assert compare_annotations(s, v).status == "HOLD"
    _held(s, v, e)


def test_operation_sequence_is_not_a_bag_of_tags():
    s, v, e = _records()
    v["parts"][0]["axes"]["operations"].reverse()
    _repin(s, v, e)
    assert compare_annotations(s, v).status == "HOLD"
    _held(s, v, e)


@pytest.mark.parametrize("change", ["geometry-kind", "geometry-incidence", "label-role",
                                   "label-anchor", "dependency-quantity", "missing-b"])
def test_independently_pinned_diagram_and_chain_drift(change):
    s, v, e = _records()
    b = v["parts"][1]
    fig = b["figure"]
    if change == "geometry-kind":
        fig["geometry"][2]["kind"] = "conductor"
    elif change == "geometry-incidence":
        fig["geometry"][2]["anchors"] = ["left"]
    elif change == "label-role":
        fig["labels"][0]["role"] = "potential"
    elif change == "label-anchor":
        fig["labels"][0]["anchor"] = "right"
    elif change == "dependency-quantity":
        b["depends_on"][0]["quantity"] = "voltage"
    else:
        v["parts"].pop()
    _repin(s, v, e)
    assert compare_annotations(s, v).status == "HOLD"
    _held(s, v, e)


@pytest.mark.parametrize("fault", ["dangling-label", "dangling-anchor", "repeat-geometry",
                                   "repeat-label", "missing-dependency-target",
                                   "forward-dependency", "self-dependency", "duplicate-part"])
def test_equal_malformed_annotations_must_not_confirm_one_another(fault):
    s, v, e = _records()
    for p in (s, v):
        a, b = p["parts"]
        f = b["figure"]
        if fault == "dangling-label":
            f["labels"][0]["anchor"] = "absent"
        elif fault == "dangling-anchor":
            f["geometry"][2]["anchors"][0] = "absent"
        elif fault == "repeat-geometry":
            f["geometry"].append(deepcopy(f["geometry"][0]))
        elif fault == "repeat-label":
            f["labels"].append(deepcopy(f["labels"][0]))
        elif fault == "missing-dependency-target":
            b["depends_on"][0]["part_id"] = "main"
        elif fault == "forward-dependency":
            a["depends_on"] = [{"part_id": "b", "quantity": "current"}]
        elif fault == "self-dependency":
            b["depends_on"][0]["part_id"] = "b"
        else:
            b["part_id"] = "a"
    _repin(s, v, e)
    _held(s, v, e)


@pytest.mark.parametrize("fault", ["no-pdf", "swapped-pdf", "wrong-candidate-bytes",
                                   "same-bytes", "wrong-profile-pin", "wrong-reviewer",
                                   "same-reviewer", "self-compare", "synthetic-source",
                                   "synthetic-candidate", "synthetic-trust", "no-registry",
                                   "source-includes-variant-id", "candidate-claims-source-pdf"])
def test_registry_is_separate_from_annotation(fault):
    s, v, e = _records()
    t = e["trust"]
    if fault == "no-pdf":
        e["pdf_bytes"] = None
    elif fault == "swapped-pdf":
        e["pdf_bytes"] = b"%PDF-1.7\nnot a fixture"
    elif fault == "wrong-candidate-bytes":
        e["candidate_bytes"] += b"!"
    elif fault == "same-bytes":
        e["candidate_bytes"] = e["pdf_bytes"]
        v["artifact_sha256"] = t["candidate_sha256"] = t["pdf_sha256"]
        _repin(s, v, e)
    elif fault == "wrong-profile-pin":
        t["candidate_review"]["profile_sha256"] = t["source_review"]["profile_sha256"]
    elif fault == "wrong-reviewer":
        t["source_review"]["annotator_id"] = "other"
    elif fault == "same-reviewer":
        v["annotator_id"] = s["annotator_id"]
        _repin(s, v, e)
    elif fault == "self-compare":
        v = deepcopy(s)
        _repin(s, v, e)
    elif fault.startswith("synthetic-"):
        if fault.endswith("trust"):
            t["provenance"] = "synthetic_control"
        else:
            (s if fault.endswith("source") else v)["synthetic"] = True
        _repin(s, v, e)
    elif fault == "no-registry":
        e["trust"] = None
    elif fault == "source-includes-variant-id":
        s["variant_id"] = v["variant_id"]
        _repin(s, v, e)
    else:
        v["pdf"] = deepcopy(s["pdf"])
        _repin(s, v, e)
    _held(s, v, e)


@pytest.mark.parametrize("fault", ["wrong-locator", "page-one-is-not-question-fifteen",
                                   "question-position-disagreement", "not-a-pdf-with-valid-pin",
                                   "missing-pdf-authority-on-difference"])
def test_primary_bytes_and_pdf_locator_cannot_be_replaced_by_corpus_metadata(fault):
    s, v, e = _records()
    t = e["trust"]
    if fault == "wrong-locator":
        t["locator_text"] = "Question 97"
    elif fault == "page-one-is-not-question-fifteen":
        t["page"] = s["pdf"]["page"] = 1
    elif fault == "question-position-disagreement":
        t["question_number"] = s["pdf"]["question_number"] = 14
    elif fault == "not-a-pdf-with-valid-pin":
        e["pdf_bytes"] = b'{"copied_ocr_text": "Question 15"}'
        t["pdf_sha256"] = s["artifact_sha256"] = _pin(e["pdf_bytes"])
    else:
        s["pdf"]["corpus_numeric_difference"] = True
    _repin(s, v, e)
    _held(s, v, e)


@settings(max_examples=22, deadline=None, derandomize=True)
@given(page=st.one_of(st.booleans(), st.integers(max_value=0),
                      st.integers(min_value=3, max_value=10**7)))
def test_no_out_of_document_or_boolean_page(page):
    s, v, e = _records()
    s["pdf"]["page"] = e["trust"]["page"] = page
    _repin(s, v, e)
    _held(s, v, e)


@pytest.mark.parametrize("bad", [None, True, {}, [], "0"*63, "A"*64, "0"*65])
def test_malformed_expected_profile_pin(bad):
    s, v, e = _records()
    e["trust"]["source_review"]["profile_sha256"] = bad
    _held(s, v, e)

def test_unimportant_diagram_record_order_preserves_structure_only():
    s, v, _ = _records()
    v["parts"][0]["figure"]["geometry"].reverse()
    assert compare_annotations(s, v).status == "AXES_MATCH_ONLY"


@pytest.mark.parametrize("malformed", [
    b'{"synthetic":true,"synthetic":false}',
    b'{"outer":{"page":2,"page":1}}',
    b'{"page":NaN}', b'{"page":Infinity}', b'[]', b'null', b'{"oops":'
])
def test_strict_serialized_boundary(malformed):
    with pytest.raises(ValueError):
        load_profile(malformed)


def test_stale_candidate_link_to_other_source_edition_is_held_even_after_repin():
    s, v, e = _records()
    v["source_pdf_sha256"] = _pin(b"alternate edition")
    _repin(s, v, e)
    _held(s, v, e)


def test_valid_wire_format_roundtrip_with_independent_roles():
    s, v, _ = _records()
    assert load_profile(json.dumps(s).encode()) == s
    assert load_profile(json.dumps(v)) == v


@pytest.mark.parametrize("delta", [False, True])
def test_mock_integrity_reaches_real_page_locator_without_issuing_match(monkeypatch, delta):
    """With all prior checks satisfied, observe the true PDF-text lookup.

    The observation wrapper withholds the fixture rather than returning success
    to the public gate. No synthetic source gets a public STRUCTURE_MATCH.
    """
    from denken3.engine_foundation import annual_pdf_validator as validator
    s, v, e = _records()
    if delta:
        s["pdf"].update(corpus_numeric_difference=True, resolution="pdf_controls",
                        numeric_differences=[{"quantity": "voltage", "pdf_literal": "72",
                                              "corpus_literal": "27"}])
        e["trust"]["locator_text"] = "Question 15 voltage 72 V"
        _repin(s, v, e)
    original_lookup = validator._locate_pdf
    observed = []
    def lookup(*args):
        observed.append(original_lookup(*args))
        return False  # test registry is not official evidence
    monkeypatch.setattr(validator, "_locate_pdf", lookup)
    _held(s, v, e)
    assert observed == [True]


@pytest.mark.parametrize("fault", ["no-primary-authority", "missing-differences", "equal-literals",
                                   "numeric-value-from-other-page", "false-with-differences",
                                   "substring-number", "non-numeric-literal", "false-flag-wrong-type", "same-decimal"])
def test_incomplete_or_unlocated_discrepancy_is_held(fault):
    s, v, e = _records()
    delta = {"quantity": "voltage", "pdf_literal": "72", "corpus_literal": "27"}
    pdf = s["pdf"]
    pdf.update(corpus_numeric_difference=True, resolution="pdf_controls",
               numeric_differences=[delta])
    e["trust"]["locator_text"] = "Question 15 voltage 72 V"
    if fault == "no-primary-authority":
        pdf["resolution"] = "corpus_controls"
    elif fault == "missing-differences":
        pdf["numeric_differences"].clear()
    elif fault == "equal-literals":
        delta["corpus_literal"] = delta["pdf_literal"]
    elif fault == "same-decimal":
        delta["corpus_literal"] = "72.0"
    elif fault == "numeric-value-from-other-page":
        delta["pdf_literal"] = "14"  # page 1, not the pinned question
    elif fault == "false-with-differences":
        pdf["corpus_numeric_difference"] = False
    elif fault == "substring-number":
        delta["pdf_literal"] = "2"  # not an observation of 2 inside 72
    elif fault == "non-numeric-literal":
        delta["pdf_literal"] = "voltage"
    else:
        pdf["corpus_numeric_difference"] = 1  # int is not a JSON boolean
    _repin(s, v, e)
    _held(s, v, e)


@pytest.mark.parametrize("lines,locator", [
    (["Question 150 / not the pinned question"], "Question 15"),
    (["Question 14 / use the diagram from Question 15"], "Question 15"),
    (["Question 14 / see the line below", "Refer to Question 15 results."], "Question 15"),
    (["Question 15", "Question 16 / voltage 72 V"], "Question 15 Question 16 voltage 72 V"),
    (["Question 15 / ambiguous heading", "Question 15 / another heading"], "Question 15"),
])
def test_question_number_matches_the_correct_unique_heading(lines, locator):
    s, v, e = _records()
    with pymupdf.open() as paper:
        paper.new_page().insert_text((40, 60), "Control / first fixture sheet")
        pg = paper.new_page()
        for i, text in enumerate(lines):
            pg.insert_text((40, 60 + 20*i), text)
        e["pdf_bytes"] = paper.tobytes()
    h = _pin(e["pdf_bytes"])
    e["trust"]["pdf_sha256"] = s["artifact_sha256"] = v["source_pdf_sha256"] = h
    e["trust"]["locator_text"] = locator
    _repin(s, v, e)
    _held(s, v, e)
