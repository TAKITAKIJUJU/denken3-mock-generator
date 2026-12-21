import json
from hashlib import sha256
from pathlib import Path

import pytest

from denken3.engine_foundation.v26 import knowledge as kn, pipeline as nb


def test_notebook_dry_run_and_module_parity():
    notebook = Path("colab/nb09_mock_v26_pipeline.ipynb")
    raw = notebook.read_text()
    assert "nb08" not in raw and "/nb09_mock_v26" in raw
    cells = [c for c in json.loads(raw)["cells"] if c["cell_type"] == "code"]
    assert all(not c["outputs"] and c["execution_count"] is None for c in cells)
    schema = Path(kn.__file__).read_text()
    runner = Path(nb.__file__).read_text()
    embedded = runner.replace("from .knowledge import Card, Key, Strict, Text, compose, digest, normalize", "")
    embedded = embedded.replace(
        'digest([Path(__file__).read_text(), Path(__file__).with_name("knowledge.py").read_text()])',
        repr(sha256((schema + runner).encode()).hexdigest()))
    assert "".join(cells[1]["source"][1:]) == schema
    assert "".join(cells[2]["source"][1:]) == embedded
    env = {}
    for i, cell in enumerate(cells):
        code = compile("".join(cell["source"]), f"nb09-{i}", "exec")
        exec(code, env)
        assert env["DRY_RUN"] is True


def test_rewrite_guard():
    old = "直流電圧 +30 V で抵抗は 5 Ω とします。"
    new = old.replace("とします", "とする")
    assert nb.unchanged(old, new)
    for a, b in [("30", "3"), ("V", "kV"), ("直流", "交流"), ("+", "-"),
                 ("抵抗", "リアクタンス"), ("5", "５"), ("とする", "としない")]:
        assert not nb.unchanged(old, new.replace(a, b))
    with pytest.raises(ValueError):
        nb.read_json('{"x":true,"x":false}')


def test_rewrite_resume_and_rejection(tmp_path):
    rows = [dict(id=f"q{i}", subject="law", stem=f"{i} V とします。") for i in range(5)]
    calls = []

    def infer(stage, requests):
        calls.append(stage)
        if stage == "rewrite":
            return [json.dumps(dict(stem=json.loads(p.splitlines()[-1]).replace("とします", "とする")))
                    for p in requests]
        return [json.dumps(dict(numbers=True, units=True, conditions=i == 0, target=True, natural=True))
                for i in range(len(requests))]

    def interrupted(stage, requests):
        if len(calls) == 2:
            raise RuntimeError("preemption")
        return infer(stage, requests)

    def run(model, config="1"):
        return nb.run("A", rows, tmp_path, model, batch=2, micro=2, config={"version": config})

    with pytest.raises(RuntimeError):
        run(interrupted)
    result = run(infer)
    assert result["accepted"] == 3 and result["resumed"] == 1
    assert run(infer)["resumed"] == 3
    assert run(infer, "2")["resumed"] == 0
    path = next(Path(result["directory"]).glob("*.jsonl"))
    path.write_text("tamper")
    with pytest.raises(ValueError, match="corrupt"):
        run(infer)


def test_each_audit_can_veto(tmp_path):
    date = "2026-04-01"
    labels = ["a", "b", "c", "d", "e"]
    card = dict(id="card", subject="power", domain="thermal", topic="fixture",
                mode="incorrect", stems=["合成・誤りを選ぶ"], minutes=3, difficulty="standard",
                source=dict(kind="principle", publication="fixture", locator="test", version="v1",
                            as_of=date, excerpt="a b c d e", scope="test", status="verified", reviewer="fixture"),
                facts=[dict(id=i, text=i, truth=i!="a", support=i, reason=f"reason {i}") for i in labels])
    replies = dict(draft=dict(stem_index=0, ordered_ids=labels, answer_index=0),
                   ground=dict(truth=[False]+[True]*4, supports=labels),
                   reasons=dict(answer_index=0, unique=True, valid=[True]*5))
    for stage in ("ok", "ground", "reasons", "draft"):
        calls = []

        def infer(name, requests):
            calls.append(name)
            payload = json.loads(requests[0].splitlines()[-1])
            if name != "draft":
                assert not {"answer_index", "truth", "facts"} & payload.keys()
            if name == "ground":
                assert "reasons" not in payload
            result = replies[name].copy()
            if name == stage:
                result.update({"draft": {"ordered_ids": ["a"]*5}, "ground": {"supports": ["x"]*5},
                               "reasons": {"valid": [True]*4+[False]}}[stage])
            return [json.dumps(result)]

        report = nb.run("B", [card], tmp_path/stage, infer, config={"as_of":date})
        assert report["accepted"] == int(stage == "ok")
        raw = next(Path(report["directory"]).glob("*.jsonl")).read_text()
        if stage == "ok":
            assert calls == ["draft", "ground", "reasons"]
            kn.validate(json.loads(raw), {"card":card}, as_of=date)
        else:
            assert not raw and calls[-1] == stage
