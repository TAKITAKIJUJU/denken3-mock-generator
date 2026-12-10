from copy import deepcopy
from pathlib import Path
import json
import sqlite3

import pytest
from pydantic import ValidationError

from denken3.catalog.adapt import literal_answer_code, load_document, strict_loads
from denken3.catalog.checks import Arithmetic, MNARequest, select_numeric
from denken3.catalog.schema import CatalogDocument, Target
from denken3.catalog.store import Catalog
from denken3.recipes import build_numeric


def legacy(*, version=3, topic="試験分野", local_id="test-1"):
    target = dict(target_id="main", question_text="抵抗を求めよ。",
                  choices=[dict(number=i, text=f"{i} Ω") for i in range(1, 6)],
                  printed_answer_header_choice=3, printed_solution_derived_choice=3,
                  recommended_choice_number=3)
    return {
        "metadata": {"schema_version": f"{version}.0.0", "source_pdf": f"{topic}.pdf",
                     "total_pdf_pages": 3, "subject": "理論", "chapter": topic},
        "problems": [{
            "problem_id": local_id, "question_category": "A問題", "source_pdf_pages": {"problem":[1],"answer":[2]},
            "source_verbatim": {"problem_statement": "電気抵抗を求めよ 100% A_B",
                                "answer_targets_verbatim": [target]},
            "normalized": {"exam_history": [{"year_code":"H22","question_number":1,"category":"A問題",
                                              "western_year":2010}], "answer_targets":[target],
                           "conditions_and_parameters":{"load":6}},
            "ai_analysis": {"themes":["抵抗の合成"],"original_question_generation":{
                "non_numerical_transformations":["測定条件を変更"]}},
        }],
    }


def install(db, value):
    return db.import_bytes(json.dumps(value, ensure_ascii=False).encode())


@pytest.mark.parametrize("version", [2, 3])
def test_legacy_versions_and_new_schema(tmp_path, version):
    raw = legacy(version=version)
    norm = raw["problems"][0]["normalized"]
    if version == 2:
        norm["exam_occurrences"] = ["H22-A1"]
        del norm["exam_history"]
        del norm["answer_targets"]
    doc = load_document(raw)
    assert doc.source.input_version == str(version)
    assert doc.problems[0].occurrences[0].code == "H22-A1"
    assert doc.problems[0].conditions[0].value == 6
    assert load_document(doc.model_dump(mode="json")) == doc
    db = Catalog(tmp_path / "tests.sqlite3")
    install(db, raw)
    assert db.overview()[0]["choices"] == 5


def test_nine_document_batches_and_state(tmp_path):
    db = Catalog(tmp_path / "batch.sqlite3")
    topics = "静電気 電磁気 直流回路 単相交流 三相交流 過渡現象 電気計測 電子理論 電子回路".split()
    for topic in topics:
        install(db, legacy(topic=topic, version=2 if topic == "三相交流" else 3))
    overview = db.overview()
    assert len(overview) == 9
    assert sum(o["pages_reported"] for o in overview) == 27
    assert sum(o["choices"] for o in overview) == 45
    assert sum(o["occurrences"] for o in overview) == 9
    assert sum(o["held"] for o in overview) == 9
    assert db.search("抵抗の合成", production=True) == []


@pytest.mark.parametrize("raw", [b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":1e1000}', b'[1]', b'{"x":'])
def test_bad_json(raw):
    with pytest.raises(ValueError):
        strict_loads(raw)


def test_reference_integrity_quote_and_short_search(tmp_path):
    db = Catalog(tmp_path / "tests.sqlite3")
    raw = legacy()
    p = raw["problems"][0]
    p["normalized"]["structured_circuit_topology"] = {
        "original_circuit":{"nodes":[{"node_id":"n1"}],"sources":[{"connected_nodes":["n1","n2"]}]},
        "equivalent_circuit":{"nodes":[{"node_id":"g"}],"components":[{"connected_nodes":["g"]}]}}
    install(db, raw)
    assert len(db.search("H22-A1")) == 1
    assert len(db.search("条件を変更")) == 1
    assert len(db.search("抵抗")) == 1
    assert len(db.search("%")) == 1
    assert len(db.search("_")) == 1
    assert db.search('"') == []
    with db.connect() as conn:
        unresolved = conn.execute("SELECT reported_node FROM node_references WHERE resolved_node IS NULL").fetchall()
        assert [r[0] for r in unresolved] == ["n2"]
        assert {r[0] for r in conn.execute("SELECT role FROM circuits")} == {"original","equivalent"}
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []


def test_v2_answer_diagram_and_calculation_summary_remain_editorial(tmp_path):
    raw = legacy(version=2)
    problem = raw["problems"][0]
    problem["normalized"]["structured_circuit_topology"] = {
        "diagram_role": "answer_diagram_only",
        "nodes": [{"node_id": "n1"}],
        "reference_directions": [{"from_node": "phase_label", "to_node": "n1"}],
    }
    problem["independent_calculation"] = {"targets": [{"target_id": "main", "computed_choice": 3}]}
    db = Catalog(tmp_path / "v2.sqlite3")
    install(db, raw)
    record = db.get(db.search("H22-A1")[0]["id"])
    assert record["body"]["circuits"][0]["role"] == "additional"
    assert record["body"]["independent_calculation"][0]["code_review"] == "missing"
    assert {finding["code"] for finding in record["findings"] if finding["blocking"]} == {
        "circuit_node_unresolved", "external_calculation_summary_only",
    }
    assert record["structure_verified"] == record["specialist_verified"] == 0
    assert db.search("H22-A1", production=True) == []


def test_v2_normalized_choice_change_blocks_production(tmp_path):
    raw = legacy(version=2)
    normalized = raw["problems"][0]["normalized"]
    normalized["answer_targets"] = deepcopy(normalized["answer_targets"])
    normalized["answer_targets"][0]["choices"][1]["text"] = "2π Ω"
    db = Catalog(tmp_path / "v2-choice.sqlite3")
    install(db, raw)
    row = db.get(db.search("H22-A1")[0]["id"])
    assert {f["code"] for f in row["findings"] if f["blocking"]} == {"source_choice_text_disagrees"}
    assert db.search("H22-A1", production=True) == []


def test_invalid_target_rejected(tmp_path):
    db = Catalog(tmp_path / "tests.sqlite3")
    raw = legacy()
    raw["problems"][0]["normalized"]["answer_targets"][0]["choices"][0]["number"] = 2
    with pytest.raises(ValidationError, match="duplicate choice"):
        install(db, raw)
    assert db.overview() == []


def test_diff_update_duplicate_and_transaction_rollback(tmp_path, monkeypatch):
    path = tmp_path / "checkpoint.sqlite3"
    db = Catalog(path)
    raw = legacy()
    raw["problems"].append(deepcopy(raw["problems"][0]))
    raw["problems"][1]["problem_id"] = "test-2"
    assert install(db, raw)["inserted"] == 2
    assert install(Catalog(path), raw)["unchanged"] == 2
    updated = deepcopy(raw)
    updated["problems"][0]["source_verbatim"]["problem_statement"] = "電流を求める。"
    assert install(db, updated)["updated"] == 1
    assert db.search("電流")[0]["revision"] == 2
    assert db.search("電気抵抗")[0]["revision"] == 1
    rejected = deepcopy(updated)
    rejected["problems"][0]["source_verbatim"]["problem_statement"] = "破棄される更新"
    original = db._children
    with monkeypatch.context() as patch:
        def stop(conn, ident, rev, item, checks):
            original(conn, ident, rev, item, checks)
            raise RuntimeError("interrupted")
        patch.setattr(db, "_children", stop)
        with pytest.raises(RuntimeError):
            install(db, rejected)
    assert Catalog(path).search("破棄される更新") == []
    retired = deepcopy(updated)
    retired["problems"].pop()
    assert install(db, retired)["retired"] == 1
    assert len(db.overview()) == 1
    with pytest.raises(ValueError, match="superseded"):
        install(db, raw)


@pytest.mark.parametrize("code", [
    "V=2\nresult={'matched_choice':3}", "choice_number=2\nresult={'answer':choice_number}",
    "def f():\n    return 5", "print(2)", "result={'matched_choices':[2,3]}",
])
def test_fixed_answer_code_detection(code):
    assert literal_answer_code(code) == "literal_choice"


def test_external_code_inert_and_false_approval_refused(tmp_path):
    target_file = tmp_path / "must-not-exist"
    code = f"from pathlib import Path\nPath({str(target_file)!r}).touch()\nresult={{'matched_choice':2}}"
    raw = legacy()
    raw["problems"][0]["independent_calculation"] = {"targets":[{"target_id":"main","python_code":code}]}
    raw["problems"][0]["approval_status"] = "approved"
    db = Catalog(tmp_path / "tests.sqlite3")
    install(db, raw)
    assert not target_file.exists()
    row = db.get(db.search("H22-A1")[0]["id"])
    assert any(x["code"] == "literal_choice_in_external_code" for x in row["findings"])
    with pytest.raises(ValueError, match="unresolved"):
        db.review(row["id"], row["content_hash"], gate="production", reviewer="reviewer", evidence="local")
    with pytest.raises(ValueError, match="stale"):
        db.review(row["id"], "0"*64, gate="specialist", reviewer="reviewer", evidence="local")


def test_law_extension_uses_two_temporal_roles():
    doc = load_document(legacy()).model_dump(mode="json")
    doc["subject"] = "law"
    doc["problems"][0]["subject_fields"] = {
        "kind": "law",
        "bases": [
            {"temporal_role":"as_examined","title":"試験用","article":"第1条","effective_on":"2010-01-01"},
            {"temporal_role":"current","title":"試験用","article":"第2条","exceptions":["例外"]},
        ],
    }
    valid = load_document(doc)
    assert valid.problems[0].subject_fields.bases[0].effective_on.year == 2010
    doc["subject"] = "machines"
    with pytest.raises(ValidationError):
        load_document(doc)


def numeric(units=None):
    units = units or [("1","A"), ("2","A"), ("3000","mA"), ("4","A"), ("5","A")]
    return Target(id="main", prompt="求めよ", kind="numeric",
                 choices=[dict(number=i, quantity=v, unit=u, text=f"{v} {u}")
                          for i,(v,u) in enumerate(units,1)])


def test_independent_numeric_selection_and_duplicate_tie():
    request = Arithmetic(operation="ohms_current", operands=["6","2"])
    target = numeric()
    assert select_numeric(target, request, mode="exact", places=0)["choice"] == 3
    tie = Arithmetic(operation="ohms_current", operands=["5","2"])
    assert select_numeric(target, tie, mode="nearest", places=0)["reason"] == "nearest_tie"
    assert select_numeric(target, request, mode="nearest", places=0, uncertainty="0.6")["status"] == "hold"
    target.choices[0].quantity, target.choices[0].text = "3", "3 A"
    assert select_numeric(target, request, mode="exact", places=0)["reason"] == "duplicate_after_display_or_conversion"
    target.choices[0].text = "8 A"
    assert select_numeric(target, request, mode="exact", places=0)["status"] == "hold"
    with pytest.raises(ValidationError):
        Arithmetic(operation="ohms_current", operands=["1+1","2"])


def test_mna_reuses_existing_checked_circuit():
    item = build_numeric("series-parallel", 15)
    target = numeric()
    request = MNARequest(circuit=item.circuit, component="r1", quantity="current")
    assert select_numeric(target, request, mode="nearest", places=0, uncertainty="0.01")["choice"] == 3


def test_generated_schema_matches_repository():
    path = Path(__file__).resolve().parents[1] / "schemas/source-catalog.v1.json"
    assert json.loads(path.read_text()) == CatalogDocument.model_json_schema()


def test_review_gates_bind_to_bytes_and_current_revision(tmp_path):
    import pymupdf

    db = Catalog(tmp_path / "tests.sqlite3")
    raw = legacy()
    raw["problems"][0]["normalized"]["answer_targets"][0]["kind"] = "numeric"
    source = tmp_path / "synthetic.pdf"
    with pymupdf.open() as pdf:
        for _ in range(3):
            pdf.new_page()
        pdf.save(source)
    db.import_bytes(json.dumps(raw, ensure_ascii=False).encode(), pdf=source)
    row = db.get(db.search("H22-A1")[0]["id"])
    args = (row["id"], row["content_hash"])
    official = [{
        "code": "H22-A1",
        "question_document_sha256": "a"*64, "answer_document_sha256": "b"*64,
        "question_url": "https://www.shiken.or.jp/test/question",
        "answer_url": "https://www.shiken.or.jp/test/answer",
        "answers": {"main": [3]},
    }]
    with pytest.raises(ValueError, match="each occurrence"):
        db.review(*args, gate="official", reviewer="reviewer", evidence="synthetic fixture")
    db.review(*args, gate="official", reviewer="reviewer", evidence="synthetic fixture", official=official)
    db.review(*args, gate="specialist", reviewer="reviewer", evidence="synthetic fixture")
    db.review(*args, gate="production", reviewer="reviewer", evidence="synthetic fixture")
    assert len(db.search("H22-A1", production=True)) == 1
    raw["problems"][0]["source_verbatim"]["problem_statement"] += "更新"
    db.import_bytes(json.dumps(raw, ensure_ascii=False).encode(), pdf=source)
    assert db.search("H22-A1", production=True) == []
    assert db.overview()[0]["official_verified"] == 0
