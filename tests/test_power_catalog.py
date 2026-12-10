from copy import deepcopy
import json

import pytest

from denken3.catalog.adapt import load_document
from denken3.catalog.checks import findings
from denken3.catalog.power_v3 import AUTHORING_ALIASES
from denken3.catalog import store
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
    assert target.kind == "knowledge"
    assert target.choices[1].answer_match is True and target.choices[1].truth is None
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


@pytest.mark.parametrize(("prompt", "form", "polarity", "held"), [
    ("正しい記述はどれか。", "statement_selection", "true", "knowledge_statement_truth_unconfirmed"),
    ("誤っているものを選べ。", "statement_selection", "false", "knowledge_statement_truth_unconfirmed"),
    ("空欄を埋める正しい組合せを選べ。", "fill_blank", None, None),
    ("正しい記述の組合せを選べ。", "combination", None, None),
    ("記述について判断せよ。", "undetermined", None, "knowledge_format_unconfirmed"),
    ("正しい記述と誤った記述を選べ。", "undetermined", None, "knowledge_format_unconfirmed"),
])
def test_knowledge_formats_preserve_answer_match_without_inferring_truth(prompt, form, polarity, held):
    raw = extraction()
    raw["problems"][0]["normalized"]["answer_targets"][0]["question_stem"] = prompt
    problem, = load_document(raw).problems
    target, = problem.targets
    assert (target.knowledge.format, target.knowledge.statement_polarity) == (form, polarity)
    assert [c.answer_match for c in target.choices] == [False, True, False, False, False]
    assert all(c.truth is None for c in target.choices)
    result = {f.code for f in findings(problem) if f.blocking}
    assert held in result if held else not any(code.startswith("knowledge_") for code in result)


@pytest.mark.parametrize(("prompt", "desired_truth"), [("正しいものを選べ。", True), ("誤ったものを選べ。", False)])
def test_reviewed_truth_uses_statement_polarity(prompt, desired_truth):
    raw = extraction()
    raw["problems"][0]["normalized"]["answer_targets"][0]["question_stem"] = prompt
    problem, = load_document(raw).problems
    target, = problem.targets
    for choice in target.choices:
        choice.truth = desired_truth if choice.answer_match else not desired_truth
    assert not any(f.code.startswith("knowledge_") for f in findings(problem))
    target.choices[1].answer_match = False
    assert "knowledge_truth_and_answer_match_disagree" in {f.code for f in findings(problem)}


@pytest.mark.parametrize("placement", ["root", "source_pdf", "problem"])
def test_reference_placements_and_published_answer(placement):
    raw = extraction()
    reference = raw.pop("reference_textbook")
    problem = raw["problems"][0]
    if placement == "root":
        raw["reference_textbook"] = reference
    elif placement == "source_pdf":
        raw["source_pdf"]["reference_textbook"] = reference
    else:
        reference = problem["ai_analysis"]["textbook_cross_reference"]
    original = problem["source_verbatim"]["answer_targets_verbatim"][0]
    original.pop("book_stated_answer")
    problem["source_verbatim"]["published_answer"] = "（2）"
    qualified = "test-01_A"
    original["target_id"] = qualified
    problem["normalized"]["answer_targets"][0]["target_id"] = qualified
    problem["independent_calculation"]["answer_targets"][0]["target_id"] = qualified
    one, = load_document(raw).problems
    assert one.ai_analysis.extensions["reference_textbook"] == reference
    assert one.targets[0].printed_answer == [2]


def test_published_answer_for_qualified_b_subparts():
    raw = extraction()
    problem, = raw["problems"]
    source, normal, claim = (problem[k] for k in ("source_verbatim", "normalized", "independent_calculation"))
    source.update(question_type="B", published_answer="(a) (2), (b) (4)")
    for layer, key in ((normal, "answer_targets"), (claim, "answer_targets")):
        item, = layer[key]
        layer[key] = [dict(item, target_id=f"test-01_{part}") for part in ("a", "b")]
    converted, = load_document(raw).problems
    assert [(t.id, t.printed_answer) for t in converted.targets] == [("test-01_a", [2]), ("test-01_b", [4])]


def test_knowledge_material_can_be_searched_and_read(tmp_path):
    raw = extraction()
    record = raw["problems"][0]["independent_calculation"]["answer_targets"][0]["choice_rationales"][0]
    record.update(technical_basis="技術根拠検索", conditions=["成立条件検索"], exceptions=["例外検索"],
                  correction_candidate="訂正候補検索", references=["対応原典検索"])
    db = Catalog(tmp_path / "catalog.sqlite3")
    db.import_bytes(json.dumps(raw, ensure_ascii=False).encode())
    for term in ("技術根拠検索", "成立条件検索", "例外検索", "訂正候補検索", "対応原典検索"):
        row = db.get(db.search(term, subject="power")[0]["id"])
        choice = row["body"]["targets"][0]["choices"][0]
        assert choice["knowledge_evidence"]["correction_candidate"] == "訂正候補検索"
        assert db.search(term, subject="power", production=True) == []


def test_power_import_upgrade_creates_only_changed_item_revision(tmp_path, monkeypatch):
    raw = extraction()
    numeric = deepcopy(raw["problems"][0])
    numeric["source_verbatim"]["problem_id"] = "test-numeric"
    claim = numeric["independent_calculation"]["answer_targets"][0]
    claim["verification_mode"] = "numerical_computation"
    del claim["choice_rationales"]
    raw["problems"].append(numeric)
    old = load_document(raw)
    target, = old.problems[0].targets
    target.knowledge = None
    for choice in target.choices:
        choice.truth, choice.answer_match = choice.answer_match, None
    data = json.dumps(raw, ensure_ascii=False).encode()
    db = Catalog(tmp_path / "catalog.sqlite3")
    with monkeypatch.context() as patch:
        patch.setattr(store, "load_document", lambda _: old)
        patch.setattr(store, "POWER_V3_IMPORTER_VERSION", store.IMPORTER_VERSION)
        assert db.import_bytes(data)["inserted"] == 2
    match = next(r for r in db.search("R5下-A3") if r["local_id"] == "test-01")
    row = db.get(match["id"])
    db.review(row["id"], row["content_hash"], gate="specialist", reviewer="test", evidence="first revision")
    result = db.import_bytes(data)
    assert result["updated"] == result["unchanged"] == 1
    new = db.get(match["id"])
    assert new["revision"] == 2 and new["specialist_verified"] == 0
    assert new["body"]["targets"][0]["choices"][1]["truth"] is None
    assert db.import_bytes(data)["unchanged"] == 2
    with pytest.raises(ValueError, match="reimport the original"):
        load_document(old.model_dump(mode="json"))
