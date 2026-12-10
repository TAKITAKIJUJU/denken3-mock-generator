from copy import deepcopy
from hashlib import sha256
import json

import pytest

from denken3.catalog.adapt import load_document
from denken3.catalog.checks import Arithmetic, findings, select_numeric
from denken3.catalog.law_options import compare_code_options
from denken3.catalog.law_v3 import reported_boolean, verify_law_manifest
from denken3.catalog.store import Catalog


def law_extraction(topic="法規試験分野", *, numeric=False):
    choices = [{"number": value, "text": f"{value} A", "numeric_value": value, "unit": "A"}
               for value in range(1, 6)]
    historical = dict(applicable_laws_and_articles=["旧条文"], effective_reference_date="試験当時",
                      verification_status="unverified_official", numerical_standards=[23])
    current = dict(applicable_laws_and_articles=["現行条文"], verification_reference_date="2026-12-10",
                   verification_status="officially_verified_partial", official_sources=[{"title": "外部参照"}],
                   numerical_standards=[25])
    claim = dict(target_id="sample_a", verification_mode="numerical_computation" if numeric
                 else "internal_consistency_check", python_verification_code="x = 1")
    if not numeric:
        claim["choice_rationales"] = [
            dict(choice_number=n, statement_truth="false" if n == 2 else "true", matches_question_target=n == 2,
                 legal_or_technical_basis="技術根拠", validity_conditions_and_exceptions="条件と例外",
                 correction_proposal="訂正候補")
            for n in range(1, 6)
        ]
    return {"schema_version": "3.0.0", "subject": "法規", "field": topic,
            "source_pdf": {"file_name": f"{topic}.pdf", "total_pages": 8}, "problems": [{
                "problem_id": "sample",
                "source_verbatim": dict(pdf_pages=[2, 3], problem_pages=[2], answer_pages=[3],
                                        problem_text="試験用記述", printed_explanation_text="私有解説",
                                        answer_targets=[dict(target_id="sample_a", sub_label="A",
                                                             printed_answer_raw="答え (2)", choices=choices)]),
                "normalized": dict(
                    exam_history=dict(exam_year_code="H26-A10", question_type="A"),
                    additional_exam_years=["R5上-A10"],
                    law_domain_metadata={"formal_law_names": ["試験用法令"], "responsible_entities": ["試験用責任主体"]},
                    legal_version_tracking=dict(as_examined=historical, current=current,
                                                amendment_history={"has_known_amendment": True}),
                    answer_targets=[dict(target_id="sample_a", normalized_question_text="試験用設問",
                                         correct_choice_number=2, question_polarity="numerical_closest" if numeric
                                         else "select_incorrect", choices=deepcopy(choices))],
                ),
                "independent_calculation": {"target_verifications": [claim]},
                "ai_analysis": {"original_question_generation": {}},
                "unconfirmed_items": [],
            }]}


@pytest.mark.parametrize(("provided", "expected"), [
    ("false", False), ("true", True), (False, False), (True, True), (0, None), ("0", None),
])
def test_statement_truth_coercion_is_explicit(provided, expected):
    assert reported_boolean(provided) is expected


@pytest.mark.parametrize(("directive", "form"), [
    ("select_incorrect", "statement_selection"), ("fill_in_blanks", "fill_blank"),
    ("combination_match", "combination"), ("diagram_match", "diagram_selection"),
])
def test_law_truth_claim_stays_distinct_from_verified_truth(directive, form):
    raw = law_extraction()
    raw["problems"][0]["normalized"]["answer_targets"][0]["question_polarity"] = directive
    problem, = load_document(raw).problems
    target, = problem.targets
    choice = target.choices[1]
    assert choice.truth is None and choice.answer_match is True
    assert choice.knowledge_evidence.reported_statement_truth is False
    assert target.knowledge.format == form
    assert target.knowledge.statement_polarity == ("false" if form == "statement_selection" else None)
    assert problem.source_verbatim["printed_explanation_text"] == "私有解説"


def test_external_law_sources_and_exam_cutoff_remain_unconfirmed(tmp_path):
    db = Catalog(tmp_path / "catalog.sqlite3")
    db.import_bytes(json.dumps(law_extraction(), ensure_ascii=False).encode())
    row = db.get(db.search("試験用責任主体", subject="law")[0]["id"])
    law = row["body"]["subject_fields"]
    assert law["reported_versions"]["as_examined"]["citations"] == ["旧条文"]
    assert law["reported_versions"]["current"]["citations"] == ["現行条文"]
    assert law["reported_versions"]["current"]["verification_status"] == "officially_verified_partial"
    assert "official_exam_cutoff" not in law and law["bases"] == []
    assert not row["official_verified"]
    assert db.search("現行条文", subject="law", production=True) == []
    with pytest.raises(ValueError, match="unresolved"):
        db.review(row["id"], row["content_hash"], gate="production", reviewer="reviewer", evidence="test")


def test_pure_calculation_non_applicability_and_multivalue_format():
    raw = law_extraction(numeric=True)
    normalized = raw["problems"][0]["normalized"]
    for role in ("as_examined", "current"):
        normalized["legal_version_tracking"][role]["applicable_laws_and_articles"] = ["該当なし（物理計算）"]
    choices = normalized["answer_targets"][0]["choices"]
    for n, choice in enumerate(choices, 1):
        choice["text"] = f"{n} A、{n+1} V"
        choice["numeric_value"] = None
    problem, = load_document(raw).problems
    target, = problem.targets
    assert problem.subject_fields.non_applicability_reason == "該当なし（物理計算）"
    assert not problem.subject_fields.bases
    assert "law_temporal_bases_incomplete" not in {f.code for f in findings(problem)}
    assert "source_choice_text_disagrees" in {f.code for f in findings(problem)}
    assert target.numeric_format == "multiple_values"
    request = Arithmetic(operation="ohms_current", operands=["6", "2"])
    assert select_numeric(target, request, mode="exact", places=0)["reason"] == "non_scalar_choice_format"


def test_repeated_occurrence_preserved_and_missing_page_marks_provisional(tmp_path):
    db = Catalog(tmp_path / "catalog.sqlite3")
    raw = law_extraction()
    raw["problems"][0]["unconfirmed_items"] = [{"category": "missing_source_page", "detail": "年度は暫定"}]
    other = law_extraction("別分野")
    other["problems"][0]["unconfirmed_items"] = [{"category": "missing_source_page", "detail": "図が未確認"}]
    for payload in (raw, other):
        db.import_bytes(json.dumps(payload, ensure_ascii=False).encode())
    found = db.search("H26-A10", subject="law")
    assert len(found) == 2
    assert len({record["id"] for record in found}) == 2
    pending = db.get(next(r["id"] for r in found if r["topic"] == raw["field"]))
    assert pending["body"]["occurrences"][0]["reported"]["status"] == "provisional_missing_source_page"
    assert pending["body"]["occurrences"][1]["reported"]["occurrence_role"] == "additional"
    assert "law_source_page_missing" in {f["code"] for f in pending["findings"]}
    only_diagram = db.get(next(r["id"] for r in found if r["topic"] == other["field"]))
    assert "status" not in only_diagram["body"]["occurrences"][0]["reported"]


def test_option_table_comparison_and_external_code_not_executed(tmp_path):
    marker = tmp_path / "must-not-exist"
    code = f"from pathlib import Path\nPath({str(marker)!r}).touch()\nchoices = {{1: 1.0, 2: 3.0}}"
    choices = [{"number": 1, "text": "1 A"}, {"number": 2, "text": "2 A"}]
    assert compare_code_options(code, choices) == [{"variable": "choices", "status": "different"}]
    assert compare_code_options("eval_choices = {1: 1.0 / math.sqrt(x ** 2)}",
                                [{"number": 1, "text": "1/sqrt(x^2)"}]) == [
        {"variable": "eval_choices", "status": "matched"},
    ]
    raw = law_extraction(numeric=True)
    raw["problems"][0]["independent_calculation"]["target_verifications"][0]["python_verification_code"] = code
    db = Catalog(tmp_path / "catalog.sqlite3")
    db.import_bytes(json.dumps(raw, ensure_ascii=False).encode())
    assert not marker.exists()
    row = db.get(db.search("H26-A10", subject="law")[0]["id"])
    assert "law_code_options_need_review" in {f["code"] for f in row["findings"]}


def test_manifest_hash_matches_attachment_name_alias():
    data = b"law input"
    manifest = {"subject": "法規", "schema_version": "3.0.0", "fields": [
        {"file_name": "技術基準・解釈.json", "size_bytes": len(data), "sha256": sha256(data).hexdigest()},
    ]}
    verify_law_manifest(manifest, {"技術基準_解釈.json": data})
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        verify_law_manifest(manifest, {"技術基準_解釈.json": b"law inpuT"})
