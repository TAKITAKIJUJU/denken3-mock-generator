"""Isolated packet lifecycle; real CLI generation is also run from Miniflare."""
import json

import pytest

from denken3 import completion_runner as runner


@pytest.fixture()
def draft(monkeypatch, tmp_path):
    work = runner.Work(job="f600e8b9-4f16-47ac-a6dd-07c7dd0dba80", kind="variant",
                       subject="law", seed=7, code="1"*64, catalog="2"*64)
    monkeypatch.setattr(runner, "version", lambda: work.code)
    monkeypatch.setattr(runner, "_location", lambda key: tmp_path / key)

    def candidate(job, i):
        return {"test": i}, {"private": i}, ([] if i else ["review"]), job.subject

    monkeypatch.setattr(runner, "_candidate", candidate)
    return work, tmp_path


def test_comparison_and_changed_blind_readback(draft):
    work, root = draft
    with pytest.raises(ValueError):
        runner.execute(work, "inspect")
    prepared = runner.execute(work, "prepare")
    assert prepared == runner.execute(work, "inspect") == runner.execute(work, "prepare")
    assert prepared["delivery"] == "HOLD" and prepared["reason"] == "review_pending"
    assert "private" not in json.dumps(prepared)
    d = root / prepared["input"]
    result = json.loads((d / "expert/comparison.json").read_text())
    assert result["selection"] == 1 and result["candidates"][0]["reason"] == "more_flags"
    assert sorted(x.name for x in (d / "blind").iterdir()) == ["0.json", "1.json"]
    (d / "blind/1.json").write_text("{}")
    with pytest.raises(ValueError, match="readback"):
        runner.execute(work, "inspect")


def test_new_authorship_not_inferred_from_generated_comparison(draft):
    work, root = draft
    d = work.model_copy(update={"kind": "authoring"})
    result = runner.execute(d, "prepare")
    assert result["reason"] == "authoring_unavailable" and result["delivery"] == "HOLD"
    with pytest.raises(ValueError, match="input changed"):
        runner.execute(work.model_copy(update={"code": "3"*64}), "prepare")
    with pytest.raises(ValueError):
        runner.execute(d.model_copy(update={"seed": 99}), "inspect")
    assert len(list(root.iterdir())) == 1


def test_candidate_exhaustion_and_input_contract(draft, monkeypatch):
    work, _ = draft
    monkeypatch.setattr(runner, "_candidate", lambda _w, _i: (None, {}, ["blocked"], "fixture"))
    record = runner.execute(work, "prepare")
    assert record["reason"] == "editor_review" and record["delivery"] == "HOLD"
    for values in ({"seed": True}, {"seed": 2**31}, {"subject": "machines"}, {"job": "../x"},
                   {"rights": "approved"}, {"source": "../private"}, {"kind": "assembly"}):
        with pytest.raises(ValueError):
            runner.Work.model_validate({**work.model_dump(), **values})
