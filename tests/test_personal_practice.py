from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import io
import json

import pytest

from denken3 import joint_next3_v1
from denken3.joint9_v2_bridge import held_candidate
from denken3.joint_next12_v1 import (
    CHANGED_AND_NEW_14_IDS, FROZEN_PILOT_THEORY_ID, JOINT9_FROZEN_IDS, generate_any_24,
    list_all_24_families, project_examinee, render_examinee_html,
)
from denken3.joint_next12_v1.presentation import joint_svg
from denken3.models import canonical
from denken3.personal_intake import AUDIT_KEY, IDENTITY, _bind, _index
from denken3.personal_practice import validate_courses
from denken3.personal_web import personal_web
from denken3.practice_teaching import TeachingEdition, question_patch


@pytest.mark.parametrize("family", [f for group in list_all_24_families().values() for f in group])
def test_joined_display_preserves_frozen_parts_and_subject(family):
    seed = 731
    item = generate_any_24(family, seed)
    assert item == generate_any_24(family, seed)
    assert item["subject"] == {"TH": "理論", "PW": "電力", "LW": "法規"}[family[:2]]
    public = project_examinee(item)
    assert not {"seed", "audit_input_hash", "answer", "private_meta", "independent_check", "family_id"} & public.keys()
    if family in JOINT9_FROZEN_IDS or family == FROZEN_PILOT_THEORY_ID:
        result = (held_candidate(family, seed) if family in JOINT9_FROZEN_IDS
                  else joint_next3_v1.candidate(family, seed))
        assert item["audit_input_hash"] == result.private_record["hash"]
        assert public["parts"] == result.view["parts"]
        assert public["prompt"] == result.view["stem"]
        assert public["figure_svg"] == result.view["figure"]
        html = render_examinee_html(item["subject"], [item])
        assert all(part["prompt"] in html for part in public["parts"])
        assert all(c in html for part in public["parts"] for c in (part["columns"] or []))


def test_examinee_projection_escapes_user_text_and_rejects_bad_svg():
    item = generate_any_24(FROZEN_PILOT_THEORY_ID, 731)
    item["parts"][0]["prompt"] = "<script>probe()</script>"
    assert "<script>probe()" not in render_examinee_html("理論", [item])
    assert "&lt;script&gt;probe()" in render_examinee_html("理論", [item])
    with pytest.raises(ValueError):
        joint_svg('<svg xmlns="http://www.w3.org/2000/svg" onload="probe()"></svg>')
    with pytest.raises(ValueError):
        joint_svg('<!DOCTYPE svg><svg xmlns="http://www.w3.org/2000/svg"></svg>')


@pytest.mark.parametrize("mutation", ("answer", "order", "version", "hold", "severity"))
def test_audit_needs_frozen_hash_order_and_independent_pass(mutation):
    item = generate_any_24(CHANGED_AND_NEW_14_IDS[0], 731)
    target = {k: item[k] for k in IDENTITY} | {"question": "Q1", "html_file": "fixture.html"}
    known = item["answer"][0]
    row = {k: item[k] for k in AUDIT_KEY} | {"question": "Q1", "verdict": "pass",
                                           "severity": "none", "independent_answer": f"({known}) "}
    receipt = target | {"verdict": "pass", "independent_answer": [known],
                        "subquestion_records": [row | {"choice_position": known}]}
    originals = {(item["family_id"], "Q1"): row}
    verified = deepcopy(item)
    assert _bind(item, target, receipt, verified, originals) == "pass"
    if mutation == "answer":
        row["independent_answer"] = f"({known % 5 + 1}) "
    elif mutation == "order":
        verified["choice_order"].reverse()
    elif mutation == "version":
        receipt["version"] = "joint-next3-v1"
    elif mutation == "hold":
        receipt["law_status"] = "HOLD"
    else:
        row["severity"] = "major"
    with pytest.raises(ValueError):
        _bind(item, target, receipt, verified, originals)
    with pytest.raises(ValueError):
        _index([row, row], lambda r: r["question"])


@pytest.fixture
def practice_document():
    def question(n):
        return {"number": f"Q{n}", "stem": "合成テスト", "figure": "", "solution_figure": "",
                "proof": {"digest": str(n)*64, "source": "frozen-first", "status": "ai-pass-personal"},
                "parts": [{"number": "(a)" if n > 1 else "", "prompt": "合成の設問", "columns": [],
                           "choices": [{"text": str(i), "cells": [], "math": ""} for i in range(5)],
                           "points": 5, "correct": 3, "formula": "", "lines": ["private-synthetic-marker"],
                           "rationales": []}]}
    return {"schema": "personal-mvp-v1", "revoked": [], "courses": [
        {"label": "操作確認", "note": "", "seconds": 40, "optional": [1,2], "shuffled": False,
         "questions": [question(n) for n in (1, 2, 3)]}]}


def _seal(document):
    return sha256(canonical(document)).hexdigest()


@pytest.mark.parametrize("status", ["hold", "unmatched", "revoked"])
def test_dispositions_cannot_enter_personal_allowlist(practice_document, status):
    prior = _seal(practice_document)
    question = practice_document["courses"][0]["questions"][0]
    if status == "revoked":
        practice_document["revoked"] = [question["proof"]["digest"]]
    else:
        question["proof"]["status"] = status
    with pytest.raises(ValueError, match="seal"):
        validate_courses(practice_document, prior)
    with pytest.raises(ValueError, match="valid personal audit"):
        validate_courses(practice_document, _seal(practice_document))


@pytest.mark.parametrize("revised", [False, True])
def test_personal_app_scores_saved_route_and_does_not_serve_keys(practice_document, revised):
    courses = validate_courses(practice_document, _seal(practice_document))
    now = [10]
    password = "personal-fixture-passphrase"
    auth = "Basic " + b64encode(("owner:" + password).encode()).decode()
    edition = None
    if revised:
        changes = _teaching(courses[0])
        edition = TeachingEdition(changes, _seal(changes), courses)
    app = personal_web(courses, password, clock=lambda: now[0], edition=edition)

    def request(path, payload=None, credentials=auth, origin=None):
        raw = b"" if payload is None else json.dumps(payload).encode()
        status = []
        env = {"HTTP_AUTHORIZATION": credentials, "PATH_INFO": path, "wsgi.url_scheme": "http",
               "REQUEST_METHOD": "GET" if payload is None else "POST", "CONTENT_TYPE": "application/json",
               "CONTENT_LENGTH": str(len(raw)), "wsgi.input": io.BytesIO(raw)}
        if origin:
            env["HTTP_ORIGIN"] = origin
        result = b"".join(app(env, lambda code, headers: status.append((code, dict(headers)))))
        assert status[0][1]["Cache-Control"] == "private, no-store"
        return status[0][0][:3], result

    assert request("/", credentials="")[0] == "401"
    assert b"private-synthetic-marker" not in request("/")[1]
    opened = json.loads(request("/api/start", {"index": 0})[1])
    assert "review" not in opened
    assert "synthetic-review-only" not in json.dumps(opened)
    id = opened["id"]
    assert request("/api/session", {"id": id}, credentials="other")[0] == "401"
    assert request("/api/session", {"id": id}, origin="http://other")[0] == "409"
    assert request("/api/save", {"id": id, "selected": "", "answers": {"2.1": "3"}})[0] == "409"
    state = {"id": id, "selected": "Q3", "answers": {"1.1": "3", "3.1": "3"}}
    assert b"private-synthetic-marker" not in request("/api/save", state)[1]
    now[0] += 40
    assert request("/api/save", state)[0] == "409"
    status, closed = request("/api/session", {"id": id})
    assert status == "200"
    graded = json.loads(closed)
    assert graded["result"] == {"score": 10, "maximum": 10, "unanswered": 0}
    assert set(graded["review"]) == {"1.1", "3.1"}
    expected = "synthetic-review-only" if revised else "private-synthetic-marker"
    assert graded["review"]["1.1"]["lines"] == [expected]
    assert request("/api/submit", state)[0] == "409"


def test_unselected_b_keeps_full_maximum_without_assigning_a_question(practice_document):
    from denken3.personal_practice import make_attempt, marked

    course, = validate_courses(practice_document, _seal(practice_document))
    view, keys = course.view()
    attempt = make_attempt(view, keys, deadline=40)
    attempt.save({"1.1": "3"}, now=39, allow_unselected=True)
    with pytest.raises(ValueError, match="outside"):
        attempt.save({"2.1": "3"}, now=39, allow_unselected=True)
    assert attempt.submit({}, now=40, allow_unselected=True) == {
        "score": 5, "maximum": 10, "unanswered": 0, "unselected": 1,
    }
    assert set(marked(view, keys, {"1.1": "3"}, None)) == {"1.1"}


def test_legacy_numeric_teaching_agrees_with_fixed_and_alternate_seed():
    from denken3.personal_teaching import LESSONS, explanations

    for family in LESSONS:
        for seed in (731, 2671):
            item = generate_any_24(family, seed)
            lessons = explanations(family, item)
            assert len(lessons) == len(item["answer"])
            assert all(lines and len(reasons) == 5 and formula for lines, reasons, formula in lessons)


def test_first_power_and_facility_worked_examples_against_generated_display():
    from denken3.law_fixed import FAMILIES as LAW, SLOTS as LAW_SLOTS
    from denken3.personal_worked_examples import STEPS, worked
    from denken3.power_revision2 import FAMILIES as POWER, SLOTS as POWER_SLOTS
    from denken3.subject_candidates import generate

    coverage = 0
    for subject, families, slots in (("power", POWER, POWER_SLOTS), ("law", LAW, LAW_SLOTS)):
        for name, allocation in slots:
            if name not in STEPS:
                continue
            item = generate(subject, name, families[name], 193, allocation)
            positions = [next(i for i, c in enumerate(p.choices, 1) if c.id == p.answer) for p in item.parts]
            coverage += len(worked(item, families[name], positions))
            with pytest.raises(ValueError, match="audited display"):
                worked(item, families[name], [i % 5 + 1 for i in positions])
    assert coverage == 17


def _teaching(course):
    question = course.questions[0]
    proof = question["proof"]["digest"]
    return {"schema": "personal-teaching-v1", "questions": {
        proof: question_patch(question, [{"lines": ["synthetic-review-only"],
                                         "rationales": ["synthetic reason"] * 5}])}}


def test_revised_teaching_keeps_presentation_and_scoring(practice_document):
    courses = validate_courses(practice_document, _seal(practice_document))
    original, = courses
    patch = _teaching(original)
    edition = TeachingEdition(patch, _seal(patch), courses)
    public, keys = original.view()
    reviewed, new_keys = edition.apply(original).view()
    assert reviewed == public and original.maximum == edition.apply(original).maximum
    assert new_keys["1.1"]["correct"] == keys["1.1"]["correct"]
    assert new_keys["1.1"]["lines"] == ["synthetic-review-only"]
    assert keys["1.1"]["lines"] == ["private-synthetic-marker"]
    original.questions[0]["parts"][0]["correct"] = 2
    with pytest.raises(ValueError, match="changed"):
        edition.apply(original)


@pytest.mark.parametrize("tamper", ["hash", "unknown", "previous", "answer", "blank"])
def test_invalid_teaching_revision_fails_closed(practice_document, tamper):
    courses = validate_courses(practice_document, _seal(practice_document))
    patch = _teaching(courses[0])
    records = patch["questions"]
    entry, = records.values()
    if tamper == "unknown":
        records["f" * 64] = entry
    if tamper == "previous":
        entry["previous"] = "0" * 64
    if tamper == "answer":
        entry["parts"][0]["correct"] = 5
    if tamper == "blank":
        entry["parts"][0]["rationales"][3] = " "
    with pytest.raises(ValueError):
        TeachingEdition(patch, "0" * 64 if tamper == "hash" else _seal(patch), courses)


def test_theory_review_substitutions_match_independent_solvers_and_display():
    from denken3.theory.generate import generate
    from denken3.theory.personal_worked import worked_parts

    recipes = ("capacitor-energy", "magnetic-force", "coupled-ramp-heat", "loaded-divider",
               "bridge-rebalanced", "pulse-resistor-power", "asymmetric-delta-line",
               "rlc-frequency-change", "diode-bias-transfer", "transistor-load-line",
               "delta-identify-reconnect", "meter-calibration-load", "capacitor-reconnection",
               "summing-amplifier-limit")
    for seed in (173, 194):
        for recipe in recipes:
            item = generate(recipe, seed, revision=4)
            shown = [{"correct": next(i for i, c in enumerate(p.choices, 1) if c.id == p.answer),
                      "lines": p.explanation, "rationales": [c.rationale for c in p.choices]}
                     for p in item.parts]
            for part in worked_parts(item, shown):
                assert len(part["lines"]) >= 3 and all(part["rationales"])
                assert all(not line.startswith("指定の単位で計算すると約") for line in part["lines"])
            shown[0]["correct"] = shown[0]["correct"] % 5 + 1
            with pytest.raises(ValueError, match="presentation"):
                worked_parts(item, shown)
