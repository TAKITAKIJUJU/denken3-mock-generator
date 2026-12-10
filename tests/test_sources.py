import json

import pymupdf

from denken3.exam import ROOT
from denken3.sources import CanonicalPastQuestion, SourceIndex, extract


def test_source_extraction_failure_and_review(tmp_path):
    path = tmp_path / "source.pdf"
    options = dict(page=1, kind="synthetic", origin="generated in test")
    assert extract(path, **options)["status"] == "needs_human_review"
    pdf = pymupdf.open()
    pdf.new_page()
    pdf.save(path)
    low = extract(path, **options)
    assert low["status"] == "needs_human_review"
    assert low["confidence"] is None and not low["text"].strip()
    pdf[0].insert_text((72, 72), "インピーダンス", fontname="japan")
    path = tmp_path / "text.pdf"
    pdf.save(path)
    image = tmp_path / "cache.png"
    cache = extract(path, image_path=image, **options)
    assert cache["status"] == "needs_human_review"
    assert cache["text"].strip() and len(cache["sha256"]) == 64 and cache["regions"]
    assert image.read_bytes().startswith(b"\x89PNG")


def test_twenty_query_relevance_cases(tmp_path):
    index = SourceIndex(tmp_path / "index.db", json.loads((ROOT / "config/topics.json").read_text()))
    for id_, text, codes in [
        ("sample-a", '電気抵抗と滑り インピーダンス 効率100% abc"def a_b a\\b', ["H22-B15", "R5上-B15"]),
        ("sample-b", "コンデンサ 電荷 磁束", ["R6下-A1"]),
        ("sample-c", "静電容量 モータ 電圧", ["R6下-A2"]),
    ]:
        record = CanonicalPastQuestion(id=id_, text=text, occurrences=[
            dict(code=code, subject="theory", source_id="synthetic") for code in codes
        ])
        assert not record.identical_confirmed
        index.put(record)
    tests = [
        ("H22-B15", ["sample-a"]), ("R5上-B15", ["sample-a"]), ("R5下-B15", []),
        ("抵抗", ["sample-a"]), ("滑り", ["sample-a"]), ("インピーダンス", ["sample-a"]),
        ("100%", ["sample-a"]), ('abc"def', ["sample-a"]), ("_", ["sample-a"]), ("\\", ["sample-a"]),
        ("", []), ("  ", []), ("コンデンサ", ["sample-b", "sample-c"]), ("キャパシタ", ["sample-b"]),
        ("静電容量", ["sample-c", "sample-b"]), ("磁束", ["sample-b"]), ("電", ["sample-a", "sample-b", "sample-c"]),
        ("モータ", ["sample-c"]), ("不存在", []), ("R6下-A2", ["sample-c"]),
    ]
    for term, expected in tests:
        assert [r["id"] for r in index.search(term)] == expected, term
    index.trigram = False
    assert index.search('abc"def')[0]["id"] == "sample-a"
    assert index.search("100%")[0]["id"] == "sample-a"


def test_source_index_refuses_unreviewed_official_claims_and_conflicts(tmp_path):
    import pytest

    from pydantic import ValidationError

    index = SourceIndex(tmp_path / "sources.db", {"synonyms": [], "related": []})
    first = CanonicalPastQuestion(id="first", text="確認待ち", occurrences=[
        dict(code="R5上-B15", subject="theory", source_id="local")
    ])
    index.put(first)
    index.put(first)
    for update in ({"official_answer": "1"}, {"review": "official_verified"}, {"subject": "typo"}):
        invalid = first.model_copy(deep=True, update={"id": "invalid"})
        for key, value in update.items():
            setattr(invalid.occurrences[0], key, value)
        with pytest.raises((ValidationError, ValueError)):
            index.put(invalid)
    with pytest.raises(ValueError, match="identity claims"):
        index.put(first.model_copy(update={"identical_confirmed": True}))
    with pytest.raises(ValueError, match="different content"):
        index.put(first.model_copy(update={"text": "誤登録"}))
    collision = first.model_copy(update={"id": "second", "text": "誤登録"})
    with pytest.raises(ValueError, match="different canonical"):
        index.put(collision)
    assert index.search("R5上-B15") == [{"id": "first", "relevance": "occurrence"}]
    assert not index.search("誤登録")
    assert index.search("確認待ち") == [{"id": "first", "relevance": "literal"}]


def test_extract_rejects_output_that_aliases_input(tmp_path, monkeypatch):
    import sys

    import pytest

    from denken3.__main__ import main

    source = tmp_path / "source.pdf"
    source.write_bytes(b"source data")
    alias = tmp_path / "image.png"
    alias.hardlink_to(source)
    with pytest.raises(ValueError, match="paths must be distinct"):
        extract(source, page=1, kind="synthetic", origin="test", image_path=alias)
    monkeypatch.setattr(sys, "argv", ["denken3", "extract", str(source), "--page", "1",
                                     "--kind", "synthetic", "--origin", "test", "--cache", str(alias)])
    with pytest.raises(SystemExit) as failure:
        main()
    assert failure.value.code == 1
    assert source.read_bytes() == b"source data"
