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


@pytest.mark.parametrize("when", [0, 1, 2])
def test_generator_drift_never_returns_a_receipt(draft, monkeypatch, when):
    work, root = draft
    calls = iter([work.code] * when + ["3" * 64])
    monkeypatch.setattr(runner, "version", lambda: next(calls))
    with pytest.raises(runner.InputChanged):
        runner.execute(work, "prepare")
    # A late change may leave a private packet but never a valid receipt.
    assert len(list(root.iterdir())) == int(when == 2)
    assert not list(root.glob(".working-*"))


def test_private_exit_codes_never_serialize_work_or_raw_errors(draft, monkeypatch, capsys):
    from io import BytesIO
    from types import SimpleNamespace

    work, _ = draft
    monkeypatch.setattr(runner.sys, "argv", ["runner", "inspect"])
    monkeypatch.setattr(runner.os, "umask", lambda _: None)
    for error, status in ((runner.InputChanged("private"), 3),
                          (runner.PacketMismatch("private"), 4),
                          (ValueError("timeout"), 5), (ValueError("resource_limit"), 6),
                          (ValueError("equipment HOLD: timeout"), 5),
                          (ValueError("wire HOLD: timeout"), 5),
                          (ValueError("equipment HOLD: resource_limit"), 6),
                          (ValueError("wire HOLD: resource_limit"), 6),
                          (ValueError("unrelated timeout"), 1),
                          (OSError("private"), 7), (RuntimeError("private"), 1)):
        def fail(*_, cause=error):
            raise cause

        monkeypatch.setattr(runner.sys, "stdin", SimpleNamespace(buffer=BytesIO(work.model_dump_json().encode())))
        monkeypatch.setattr(runner, "execute", fail)
        with pytest.raises(SystemExit) as exit_status:
            runner.main()
        out, err = capsys.readouterr()
        assert exit_status.value.code == status and not out and err == '{"error":"review_unavailable"}\n'


def test_stopped_solver_categories_survive_law_and_both_power_adapters(monkeypatch):
    from denken3 import phase3_law as law, phase3b_law_cases as cases, phase3b_power_knowledge as power
    from denken3.knowledge.logic import ProofUnavailable, Result

    for reason, code in [("timeout", 5), ("resource_limit", 6), ("unsupported", 8),
                         ("contradiction", 9), ("insufficient", 10)]:
        def unknown(*_, **__):
            return Result(diagnostic=reason)

        monkeypatch.setattr(law, "prove", unknown)
        monkeypatch.setattr(power, "prove", unknown)
        with pytest.raises(law.Hold) as held:
            cases.check_case(cases.generate_case("C", 2, 1), "C", 2, cases.authority("C", 2))
        assert isinstance(held.value, ProofUnavailable)
        assert runner._exit_code(held.value) == code
        for key in ("steam-path", "wire-materials"):
            with pytest.raises(ProofUnavailable) as error:
                power.check(key, *power.make(key, 1))
            assert runner._exit_code(error.value) == code


def test_invalid_envelope_and_readback_io(draft, monkeypatch):
    work, _ = draft
    duplicate = b'{"seed":99,' + work.model_dump_json().encode()[1:]
    for raw in (duplicate, b"", b"[]", b'{"seed":0}', b"X"*2049, b"\xff"):
        with pytest.raises(runner.InvalidInput) as err:
            runner._read_work(raw)
        assert runner._exit_code(err.value) == 2
    runner.execute(work, "prepare")

    def denied(*args):
        raise PermissionError("private path")

    monkeypatch.setattr(runner.phase3, "_json", denied)
    with pytest.raises(PermissionError) as err:
        runner.execute(work, "inspect")
    assert runner._exit_code(err.value) == 7


def test_installed_dependency_change_invalidates_packet(monkeypatch, tmp_path):
    pin = runner.version()
    old = runner.metadata.version
    monkeypatch.setattr(runner.metadata, "version", lambda pkg: "changed" if pkg == "z3-solver" else old(pkg))
    assert runner.version() != pin
    work = runner.Work(job="f600e8b9-4f16-47ac-a6dd-07c7dd0dba80", kind="variant",
                       subject="power", seed=10, code=pin, catalog="2"*64)
    monkeypatch.setattr(runner, "_location", lambda key: tmp_path / key)
    with pytest.raises(runner.InputChanged):
        runner.execute(work, "prepare")
    assert not list(tmp_path.iterdir())


def test_proof_arenas_never_carry_answers_solvers_or_constraints(monkeypatch):
    from denken3.knowledge import logic

    seen = []
    original = logic._Solver.__init__

    def watch(self, *args):
        original(self, *args)
        seen.append((self.context, self.solver))

    monkeypatch.setattr(logic._Solver, "__init__", watch)
    signature = logic.Signature(booleans=["x"])
    x = logic.Boolean(op="bool", name="x")
    for _ in range(2):
        with logic.isolated_proof_arena():
            for flag in (True, False):
                result = logic.prove(signature, [], x, logic.Bindings(booleans={"x": flag}))
                assert result.truth == ("TRUE" if flag else "FALSE")
            assert logic.prove(signature, [x, logic.Not(op="not", argument=x)], x).diagnostic == "contradiction"
            assert logic.prove(signature, [], x, resource_limit=1).diagnostic == "resource_limit"
            assert logic.prove(signature, [x], x).diagnostic == "entailed"
    assert logic.prove(signature, [], x).diagnostic == "insufficient"
    assert len(seen) == 11 and len({id(s) for _, s in seen}) == 11
    assert seen[0][0] is seen[4][0] and seen[5][0] is seen[9][0]
    assert len({id(ctx) for ctx, _ in seen}) == 3
