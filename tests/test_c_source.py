"""No private material. Reuse the artificial catalog fixture and the project's scoring models."""
from pathlib import Path
import sqlite3

import pytest

from denken3 import c_source as cs
from denken3.catalog.store import Catalog
from test_source_catalog import install, legacy


def example(tmp_path, monkeypatch):
    path = tmp_path / "index.sqlite3"
    db = Catalog(path)
    item = legacy()
    raw = item["problems"][0]
    raw["source_verbatim"]["publisher_note"] = "DO_NOT_EXPORT"
    raw["ai_analysis"]["original_question_generation"]["modifiable_parameters"] = "DO_NOT_EXPORT"
    raw["normalized"]["exam_history"] += [
        {"raw_code": "R5上-A2"}, {"raw_code": "R5下-A3", "western_year": 2024},
        {"raw_code": "R5-A1"}]
    install(db, item)
    raw["source_verbatim"]["publisher_note"] += "!"
    install(db, item)
    conflict = legacy(topic="other")
    conflict["problems"][0]["normalized"]["exam_history"] = [{"raw_code": "R5上-A2"}]
    install(db, conflict)
    monkeypatch.setattr(cs, "DATABASE", cs.sha256_file(path))
    return path


def test_catalog_readonly_preserves_revision_and_unlocated(tmp_path, monkeypatch):
    path = example(tmp_path, monkeypatch)
    with cs.readonly(path) as db:
        with pytest.raises(sqlite3.OperationalError):
            db.execute("DELETE FROM items")
        now = cs.candidates(db, "theory", 2023, "first")
        later = cs.candidates(db, "theory", 2023, "second", 3)
        older = cs.candidates(db, "theory", 2010, "annual", 1)
        assert not cs.candidates(db, "theory", 2023, "second", 2)["candidates"]
        assert now["counts"]["unlocated_subject_or_term"] == 1
        assert len(now["candidates"]) == 2 and all(r["competing"] for r in now["candidates"])
        row, = later["candidates"]
        assert row["ambiguous"] and row["item"] == older["candidates"][0]["item"]
        assert row["occurrence_hash"] != older["candidates"][0]["occurrence_hash"]
        assert row["revision"] == 2 and row["delivery"] == "HOLD"
        assert "modifiable_parameters" in row["analysis_fields"]
        assert "DO_NOT_EXPORT" not in str(row) and "solution" not in str(row)
        assert db.execute("SELECT count(*) FROM eligible_items").fetchone() == (0,)
    assert cs.sha256_file(path) == cs.DATABASE


def test_unpinned_wal_and_wrong_checkpoint_refused(tmp_path, monkeypatch):
    path = example(tmp_path, monkeypatch)
    Path(str(path) + "-wal").touch()
    with pytest.raises(ValueError), cs.readonly(path):
        pytest.fail()
    with pytest.raises(ValueError):
        cs.recover(path)
    other = tmp_path / "other"
    other.write_bytes(b"not the pinned DB")
    with pytest.raises(ValueError), cs.readonly(other):
        pytest.fail()
    with pytest.raises(FileExistsError):
        cs._new_file(path)


def form(sitting, paper, key):
    rules = sitting.rules()
    rows = [dict(**s, positions=[1]*len(s["points"]), paper_pages=[1]) for s in rules["slots"]]
    return dict(schema="printed-c-1", method="written", rules=rules, rules_hash=cs.digest(rules),
                sitting=rules["sitting"], session=rules["profile"]["session"], catalog=cs.DATABASE,
                paper_sha256=cs.sha256_file(paper), answer_sha256=cs.sha256_file(key),
                acquired="2026-10-01", schedule_url=rules["profile"]["paper_url"],
                corrections_url=rules["profile"]["answers_url"], corrections="none-found-in-listing",
                source_cutoff=rules["profile"]["legal_reference_day"], key_pages=[1], rule_pages=[1],
                rows=rows)


def sheets(tmp_path):
    import pymupdf
    paper, key = tmp_path / "test-paper.pdf", tmp_path / "test-key.pdf"
    for file in (paper, key):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((100, 100), file.name)
            doc.save(file)
    return paper, key


def test_missing_link_with_visual_reference_only_not_catalog_or_admission(tmp_path, monkeypatch):
    import pymupdf
    from denken3.phase3_source import R7_THEORY
    path = example(tmp_path, monkeypatch)
    paper, key = sheets(tmp_path)
    data = form(R7_THEORY, paper, key)
    with cs.readonly(path) as db:
        def reconcile(pin=None):
            return cs.reconcile(db, data, pin or cs.digest(data), paper, key)
        old = cs.digest(data)
        assert reconcile()["counts"]["missing"] == 18
        with pymupdf.open(paper) as doc:
            visual = dict(kind="table", page_images=[cs.sha256(doc[0].get_pixmap().samples).hexdigest()],
                          choices=[5], date=data["acquired"],
                          checks=["source", "all-options", "figures-or-na", "answer-table"])
        data["rows"][1]["visual"] = visual
        result = reconcile()
        assert result["counts"]["official-overlay"] == 1 and result["counts"]["missing"] == 17
        assert result["slots"][1]["candidates"] == [] and result["slots"][1]["delivery"] == "HOLD"
        with pytest.raises(ValueError):
            reconcile(old)
        visual["page_images"] = ["0"*64]
        with pytest.raises(ValueError):
            reconcile()
        del data["rows"][1]["visual"]
        data["rows"][1]["paper_pages"] = [2]
        with pytest.raises(ValueError):
            reconcile()
        assert db.execute("SELECT count(*) FROM reviews").fetchone() == (0,)


def test_incomplete_or_mismatched_printed_forms_fail_closed(tmp_path):
    from copy import deepcopy
    from denken3.phase3_source import R7_THEORY, R7_LAW
    paper, key = sheets(tmp_path)
    data = form(R7_THEORY, paper, key)
    for change in (
        lambda p: p["rows"].pop(),
        lambda p: p["rows"][-1].update(points=[4, 6]),
        lambda p: p["rows"][-1].update(group=None),
        lambda p: p["rows"][-1].update(positions=[1]),
        lambda p: p["rows"][-1].update(positions=[1, True]),
        lambda p: p.update(catalog="0"*64),
        lambda p: p.update(method="CBT"),
        lambda p: p.update(corrections="unresolved"),
        lambda p: p.update(sitting="theory:2025:second"),
        lambda p: p.update(session="2024-11-09"),
        lambda p: p["rules"]["profile"].update(minutes=45),
        lambda p: p["rows"][1].update(number="1"),
    ):
        altered = deepcopy(data)
        change(altered)
        with pytest.raises(ValueError):
            cs._frame(altered)
    with pytest.raises(ValueError):
        cs._paper_evidence(data, key, paper)
    legal = form(R7_LAW, paper, key)
    assert cs._frame(legal)[0] == R7_LAW
    legal["source_cutoff"] = "2026-04-01"
    with pytest.raises(ValueError):
        cs._frame(legal)


def test_three_session_shapes_are_read_from_input(tmp_path):
    from denken3.phase3_source import R7_THEORY, R7_POWER, R7_LAW
    paper, key = sheets(tmp_path)
    for sitting, minutes, units, scored in (
            (R7_THEORY, 90, 22, 20), (R7_POWER, 90, 20, 20), (R7_LAW, 65, 16, 16)):
        record, keys = cs._frame(form(sitting, paper, key))
        assert len(keys) == units
        assert (record.profile.minutes, record.profile.graded_targets) == (minutes, scored)


def test_cli_projection_counts_only_and_never_overwrites(tmp_path, monkeypatch, capsys):
    path = example(tmp_path, monkeypatch)
    out = tmp_path / "index.json"
    argv = ["lookup", "theory", "2023", "second", "--number", "3",
            "--db", str(path), "--private-out", str(out)]
    cs.main(argv)
    console = capsys.readouterr().out
    assert "DO_NOT_EXPORT" not in out.read_text() and "occurrence_hash" not in console
    assert cs.json.loads(console)["counts"]["candidates"] == 1
    assert out.stat().st_mode & 0o077 == 0
    with pytest.raises(SystemExit) as result:
        cs.main(argv)
    assert result.value.code == 1
