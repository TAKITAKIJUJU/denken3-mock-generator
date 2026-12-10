from copy import deepcopy
import json

import pytest

from denken3.catalog.adapt import load_document
from denken3.catalog.power_v3 import AUTHORING_ALIASES
from denken3.catalog.store import Catalog


def extraction(*, split_code=False):
    choices = [{"choice_number": n, "choice_text": f"説明 {n}"} for n in range(1, 6)]
    group = "A"
    history = {"exam_year_code": "R5下" if split_code else "R5下-A3",
               "question_type": group, "problem_slot": "問3", "is_re_exam": False}
    return {
        "schema_version": "3.0.0", "subject": "電力", "chapter": "Chapter 1 試験用設備",
        "source_pdf": {"file_name": "試験用.pdf", "total_pages": 4, "sha256": "0" * 64},
        "reference_textbook": {"file_name": "試験用参考書.pdf", "pdf_page_range": [1, 4]},
        "problems": [{
            "source_verbatim": {
                "problem_id": "test-01", "question_type": group, "pdf_pages": [2, 3],
                "problem_statement": "試験用設備の説明を選べ。",
                "answer_targets_verbatim": [{
                    "target_id": "main", "book_stated_answer": 2,
                    "choices_verbatim": [f"({r['choice_number']}) {r['choice_text']}" for r in choices],
                }],
            },
            "normalized": {
                "exam_history": [history],
                "answer_targets": [{"target_id": "main", "question_stem": "説明を選べ。", "choices": choices}],
                "power_domain_metadata": {
                    "equipment_and_components": ["試験用変圧器"],
                    "operating_principles": "試験用動作原理",
                    "technical_causal_chain": ["条件", "結果"],
                    "efficiency_and_losses": {"損失": "試験用"},
                    "protection_and_control": "試験用保護",
                    "system_and_equipment_diagrams": ["試験用系統図"],
                    "characteristic_curves": ["試験用特性曲線"],
                    "structured_circuit_topology": {"original_circuit": {
                        "nodes": [{"node_id": "primary"}, {"node_id": "secondary"}],
                        "elements": [{"from_node": "primary", "to_node": "secondary"}],
                    }},
                },
            },
            "independent_calculation": {"answer_targets": [{
                "target_id": "main", "verification_mode": "knowledge_evidence_verification",
                "computed_choice": 2,
                "choice_rationales": [{"choice_number": n, "is_correct": n == 2, "technical_basis": "AI根拠"}
                                      for n in range(1, 6)],
                "python_code": "result = {'answer': 2}",
            }]},
            "ai_analysis": {
                "original_question_generation": {alias: "試験用分析" for alias in AUTHORING_ALIASES.values()},
                "textbook_cross_reference": "試験用参照箇所",
            },
            "unconfirmed_items": ["公式出典"],
        }],
    }


@pytest.mark.parametrize("split_code", [False, True])
def test_power_extraction_preserves_source_and_analysis(split_code):
    raw = extraction(split_code=split_code)
    doc = load_document(raw)
    problem, = doc.problems
    history, = problem.occurrences
    assert (history.code, history.year, history.session) == ("R5下-A3", 2023, "second")
    assert history.reported == raw["problems"][0]["normalized"]["exam_history"][0]
    assert problem.source_verbatim == raw["problems"][0]["source_verbatim"]
    assert problem.problem_pages == [2, 3] and problem.answer_pages == []
    assert doc.source.filename == "試験用.pdf"
    assert not doc.source.pdf_hash_verified
    assert problem.subject_fields.equipment == ["試験用変圧器"]
    extensions = problem.ai_analysis.extensions
    assert extensions["power_domain_metadata"] == raw["problems"][0]["normalized"]["power_domain_metadata"]
    assert extensions["reference_textbook"] == raw["reference_textbook"]
    assert all(problem.ai_analysis.original_question_generation.model_dump().values())
    target, = problem.targets
    assert target.kind == "knowledge" and target.choices[1].truth is True
    assert target.printed_answer == target.suggested_answer == [2]
    assert load_document(doc.model_dump(mode="json")) == doc


def test_power_findings_and_external_code_remain_editorial(tmp_path):
    raw = extraction()
    source = raw["problems"][0]["source_verbatim"]
    normalized = raw["problems"][0]["normalized"]
    source["answer_targets_verbatim"][0]["choices_verbatim"][1] = "(2) 異なる原文"
    elements = normalized["power_domain_metadata"]["structured_circuit_topology"]["original_circuit"]["elements"]
    elements[0]["to_node"] = "primary"
    elements.append({"from_node": "primary", "to_node": "missing"})
    normalized["exam_history"][0]["problem_slot"] = "問4"
    marker = tmp_path / "untrusted-code-ran"
    claim = raw["problems"][0]["independent_calculation"]["answer_targets"][0]
    claim["python_code"] = f"from pathlib import Path\nPath({str(marker)!r}).touch()\nresult = {{'answer': 2}}"
    db = Catalog(tmp_path / "catalog.sqlite3")
    data = json.dumps(raw, ensure_ascii=False).encode()
    assert db.import_bytes(data)["inserted"] == 1
    assert db.import_bytes(data)["unchanged"] == 1
    assert not marker.exists()
    row = db.get(db.search("試験用動作原理", subject="power")[0]["id"])
    assert {f["code"] for f in row["findings"] if f["blocking"]} >= {
        "source_choice_text_disagrees", "power_circuit_coincident_endpoints", "circuit_node_unresolved",
        "power_occurrence_fields_disagree", "literal_choice_in_external_code",
    }
    assert db.search("R5下-A3", subject="power", production=True) == []
    with pytest.raises(ValueError, match="unresolved"):
        db.review(row["id"], row["content_hash"], gate="production", reviewer="reviewer", evidence="local")


def test_missing_verbatim_choices_are_not_fabricated():
    raw = extraction()
    missing = deepcopy(raw)
    original = missing["problems"][0]["source_verbatim"].pop("answer_targets_verbatim")[0]
    missing["problems"][0]["source_verbatim"]["printed_answer_header"] = {"main": original["book_stated_answer"]}
    problem, = load_document(missing).problems
    assert "answer_targets_verbatim" not in problem.source_verbatim
    assert len(problem.targets[0].choices) == 5
    assert any(f.code == "source_choices_not_transcribed" and f.blocking for f in problem.findings)
