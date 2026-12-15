"""Synthetic bridge tests. No actual source, review credentials or distribution."""
from contextlib import closing
from copy import deepcopy
import sqlite3
from types import SimpleNamespace

import pytest

from denken3 import c_mutation as cm
from denken3.c_producer import (_json, _raw, canonical, digest, projection, assemble)
from test_c_producer import draft, fixture, run as synthetic_reconcile
from test_c_workflow import stage, edit


@pytest.fixture
def batch(tmp_path, monkeypatch):
    # Use the synthetic source and scoring contract, not a clone of private source data.
    qs, ledger, packet = draft("power")
    root = tmp_path / "cache"
    root.mkdir(mode=0o700)
    database = tmp_path / "sample.sqlite3"
    leak = "DO_NOT_EXPORT_FIXTURE"
    data = {k: leak for k in cm.AUTHORING_FIELDS}
    data.update(modifiable_parameters=["流量", leak], reverse_problem_conversion={"x": "効率"},
                physical_constraints_on_modification="落差", original_answer=leak)
    body = canonical(dict(ai_analysis=dict(original_question_generation=data),
                          independent_calculation=leak, source_verbatim=leak)).decode()
    with closing(sqlite3.connect(database)) as db:
        db.execute("PRAGMA user_version=1")
        db.execute("CREATE TABLE current_items(id, revision, content_hash, body)")
        for q in qs:
            ref = q["source"]["ref"]
            db.execute("INSERT INTO current_items VALUES(?,?,?,?)",
                       (ref["item"], ref["revision"], ref["hash"], body))
        db.commit()
    pin = _raw(database.read_bytes())
    monkeypatch.setattr(cm.c_source, "DATABASE", pin)
    ledger["db_sha256"] = packet["catalog"] = pin
    ledger["packet_hash"] = digest(packet)
    for q, slot in zip(qs, ledger["slots"], strict=True):
        q["source"]["catalog"] = pin
        q["parameterSpec"] = {"synthetic": 1}
        slot["editorial_pin"] = digest([ledger["packet_hash"], slot["number"], slot["candidates"]])
    job = dict(sitting=ledger["sitting"], number=1, family="hydro", seeds=[7], modes=["numeric"],
               topics=[qs[0]["topic"]], spec=dict(synthetic=1))
    for kind, value in (("source", qs), ("ledger", ledger), ("packet", packet)):
        path = tmp_path / (kind + ".json")
        path.write_bytes(canonical(value))
        job[kind], job[kind+"_sha256"] = str(path), digest(value)

    calls = []
    template = deepcopy(qs[0]["row"])
    template.pop("number")
    part, = template["parts"]
    part.pop("points")
    part["correct"] = 3
    part["lines"] = ["private-feedback"]
    part["rationales"] = ["private-rationale"] * 5
    for i, choice in enumerate(part["choices"], 1):
        choice["text"] = str(i)

    def generate(family, mode, spec, seed, attempts, deadline):
        calls.append(seed)
        assert set(spec) == {"synthetic"}
        row = deepcopy(template)
        row["stem"] = f"fixture-{seed}"
        return dict(row=row, params={"x": seed}, attempts=1, physical=1, target="x",
                    unit="fixture", rounding="fixture")

    def verify(visible):
        data = canonical(visible)
        assert all(k not in data for k in (b"private-", b"plan", b"source", b"correct",
                                          b"solution", b"rationales", b"params", leak.encode()))
        return dict(choice=3, unique=True, option_verdicts=[False, False, True, False, False],
                    unit="fixture", method="synthetic", judgements=["synthetic"]*5)

    real_engine = (cm.engine.generate, cm.engine.verify_visible)
    monkeypatch.setattr(cm.engine, "generate", generate)
    monkeypatch.setattr(cm.engine, "verify_visible", verify)

    def execute(*jobs, **kw):
        return cm.run(canonical(list(jobs) or [job]), database, root, **kw)

    return SimpleNamespace(job=job, execute=execute, root=root, db=database, calls=calls,
                           real_engine=real_engine, generate=generate, verify=verify, data=(qs, ledger, packet), leak=leak)


def test_synthetic_mutation_bridge_requires_separate_review(batch, tmp_path):
    result = batch.execute()
    row, = result["runs"]
    assert result["admissions"] == 0 and row["status"] == "candidate"
    directory = batch.root / row["job"]
    assert not list(directory.glob("*receipt*"))
    assert batch.leak not in str(result)
    for file, pin in row["files"].items():
        raw = (directory / file).read_bytes()
        assert _raw(raw) == pin and batch.leak.encode() not in raw
    plan = _json((directory / "plan.json").read_bytes())
    assert plan["delivery"] == "HOLD"
    assert set(plan["analysisLeads"]) == set(cm.AUTHORING_FIELDS)
    assert "flow" in plan["analysisLeads"]["modifiable_parameters"]["mentions"]
    generated, = _json((directory / "opened.json").read_bytes())
    assert projection([generated]) == (directory / "blind.json").read_bytes()
    # Real workflow; fake review below tests packet format only, not admission.
    qs, ledger, packet = batch.data
    editorial = tmp_path / "workflow"
    editorial.mkdir()
    request = stage(editorial, batch.data)
    report, work = edit(editorial, request, [generated])
    assert report["slots"][0]["state"] == "blind" and not (work / "package-request.json").exists()
    assert (work / "review" / digest(generated) / "blind.json").read_bytes() == projection([generated])
    drafts = [generated, *qs[1:]]
    proofs = synthetic_reconcile(editorial, *fixture(drafts, ledger, packet))
    pkg = assemble(editorial, proofs, 1, set_id="synthetic", transcript=request["transcript"])
    assert pkg["schema"] == "c-sitting-v2" and pkg["items"][0]["row"] == generated["row"]
    assert not set(pkg).intersection({"approval", "receipt", "rights"})


def test_synthetic_mixed_batch_and_partial_cache(batch):
    j = batch.job
    bad = dict(j, source_sha256="0" * 64)
    bslot = dict(j, number=len(batch.data[0]))
    result = batch.execute(bad, bslot, dict(j, seeds=[7, 8]))
    assert [r["status"] for r in result["runs"]] == ["HOLD", "HOLD", "candidate", "candidate"]
    assert result["runs"][1]["reason"] == "dependent-or-optional-B"
    assert batch.calls == [7, 8]
    replay = batch.execute(dict(j, seeds=[8, 9]))
    assert [r["cached"] for r in replay["runs"]] == [True, False] and batch.calls == [7, 8, 9]
    assert replay["mechanical"]["attempts"] == 1
    assert replay["runs"][0]["job"] == result["runs"][-1]["job"]
    assert _raw(batch.db.read_bytes()) == cm.c_source.DATABASE


def test_synthetic_interrupted_before_result_and_resumed(batch, monkeypatch):
    original = cm._save

    def interrupt(path, payload):
        if path.name == "result.json" and len(batch.calls) == 2:
            raise InterruptedError
        return original(path, payload)

    job = dict(batch.job, seeds=[1, 2, 3])
    monkeypatch.setattr(cm, "_save", interrupt)
    with pytest.raises(InterruptedError):
        batch.execute(job)
    monkeypatch.setattr(cm, "_save", original)
    result = batch.execute(job)
    assert batch.calls == [1, 2, 2, 3]
    assert [x["cached"] for x in result["runs"]] == [True, False, False]
    assert all(x["cached"] for x in batch.execute(job)["runs"])
    assert batch.calls == [1, 2, 2, 3]


def test_synthetic_deadline_not_cached(batch, monkeypatch):
    now = [0]
    monkeypatch.setattr(cm, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def delayed(*a):
        now[0] += 5
        return batch.generate(*a)

    monkeypatch.setattr(cm.engine, "generate", delayed)
    job = dict(batch.job, seeds=[1, 2])
    assert all(row["status"] == "HOLD" and row["reason"] == "deadline"
               for row in batch.execute(job, seconds=1)["runs"])
    assert not list(batch.root.rglob("result.json"))
    assert all(not x["cached"] and x["status"] == "candidate" for x in batch.execute(job)["runs"])


@pytest.mark.parametrize("change", ["file", "injection", "missing", "version"])
def test_synthetic_invalid_cache_fails_closed(batch, change):
    result, = batch.execute()["runs"]
    directory = batch.root / result["job"]
    path = directory / "result.json"
    obj = _json(path.read_bytes())
    if change == "file":
        (directory / "blind.json").write_bytes(b"[]")
    elif change == "injection":
        obj["private"] = batch.leak
    elif change == "missing":
        obj["files"] = {}
    else:
        obj["version"] = "0" * 64
    path.write_bytes(canonical(obj))
    with pytest.raises(ValueError):
        batch.execute()


def test_synthetic_symlink_directory_not_followed(batch, tmp_path):
    result, = batch.execute()["runs"]
    path = batch.root / result["job"]
    outside = tmp_path / "outside"
    path.rename(outside)
    path.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        batch.execute()
    (outside / "result.json").unlink()
    with pytest.raises(ValueError):
        batch.execute()
    assert not (outside / "result.json").exists()


@pytest.mark.parametrize("change", [{"choice": 1}, {"unique": False}, {"unit": "different"},
                                    {"option_verdicts": [True, False, True, False, False]}])
def test_synthetic_blind_mismatch_does_not_emit_opened(batch, monkeypatch, change):
    monkeypatch.setattr(cm.engine, "verify_visible", lambda view: {**batch.verify(view), **change})
    result, = batch.execute()["runs"]
    assert result["status"] == "HOLD" and result["metrics"]["verified"] == 0
    assert "opened.json" not in result["files"]


def test_synthetic_budget_and_seed_guards(batch):
    for invalid in (dict(seconds=0), dict(seconds=True), dict(max_attempts=501)):
        with pytest.raises(ValueError):
            batch.execute(**invalid)
    for seeds in ([], [True], [2**63], [3, 3]):
        with pytest.raises(ValueError):
            batch.execute(dict(batch.job, seeds=seeds))
    with pytest.raises(ValueError):
        batch.execute(*[dict(batch.job, seeds=list(range(64))) for _ in range(9)])
    assert batch.calls == []


def test_synthetic_plan_and_origin_crosswire_rejected(batch):
    j = batch.job
    foreign = dict(j, spec={"synthetic": 2})
    other = dict(j, family="not-supported")
    untrusted = deepcopy(batch.data[0])
    untrusted[0]["source"]["python_code"] = batch.leak
    path = batch.root.parent / "untrusted.json"
    path.write_bytes(canonical(untrusted))
    injected = dict(j, source=str(path), source_sha256=digest(untrusted))
    result = batch.execute(foreign, other, injected, j)
    assert [r["status"] for r in result["runs"]] == ["HOLD", "HOLD", "HOLD", "candidate"]
    assert batch.leak not in str(result) and batch.calls == [7]


def test_synthetic_editorial_flags_are_not_approvals(batch, monkeypatch):
    # Emulate one unsupported display warning and one blocking issue. Neither
    # becomes a successful editorial preflight or an automatic publication.
    monkeypatch.setattr(cm.c_workflow, "_preflight", lambda *args: ["W_NONSINGLE_REVIEW"])
    received, = batch.execute()["runs"]
    assert received["metrics"]["verified"] == 1
    assert received["editorial_flags"] == ["W_NONSINGLE_REVIEW"]
    assert received["metrics"]["preflight"] == 0 and "opened.json" in received["files"]
    assert batch.execute()["runs"][0]["cached"] is True
    monkeypatch.setattr(cm.c_workflow, "_preflight", lambda *args: ["E_DUPLICATE_LABEL"])
    failed, = batch.execute(dict(batch.job, seeds=[17]))["runs"]
    assert failed["metrics"]["preflight"] == 0 and "opened.json" not in failed["files"]


def test_synthetic_verifier_failure_no_private_exception_text(batch, monkeypatch):
    def fail(*args):
        raise ValueError(batch.leak)

    monkeypatch.setattr(cm.engine, "verify_visible", fail)
    result = batch.execute()
    row, = result["runs"]
    assert row["status"] == "HOLD" and batch.leak not in str(result)
    assert "opened.json" not in row["files"] and "machine-check.json" not in row["files"]


def test_real_engine_into_synthetic_slot_without_bypassing_workflow(batch, monkeypatch, tmp_path):
    """Actual algorithm, synthetic site data. No issue of blind/postopen receipts."""
    generate, verify = batch.real_engine
    monkeypatch.setattr(cm.engine, "generate", generate)
    monkeypatch.setattr(cm.engine, "verify_visible", verify)
    spec = dict(gross_m=340, flow_m3s=80, loss_percent=2,
                pump_pct=88, turbine_pct=88, motor_pct=97, generator_pct=97)
    qs, ledger, packet = batch.data
    qs[0]["parameterSpec"] = spec
    path = tmp_path / "synthetic-slot.json"
    path.write_bytes(canonical(qs))
    job = dict(batch.job, source=str(path), source_sha256=digest(qs),
               spec=spec, modes=["numeric", "condition", "inverse"])
    result = batch.execute(job)
    assert result["mechanical"]["verified"] == 3
    assert all(r["status"] == "candidate" for r in result["runs"])
    assert result["admissions"] == 0
    editorial = tmp_path / "editor"
    editorial.mkdir()
    request = stage(editorial, (qs, ledger, packet))
    for row in result["runs"]:
        output = batch.root / row["job"]
        (generated,) = _json((output / "candidate.private.json").read_bytes())
        assert projection([generated]) == (output / "blind.json").read_bytes()
        assert generated["change"] == row["mutation"]
        report, directory = edit(editorial, request, [generated])
        slot = report["slots"][0]
        assert slot["issues"] == row["editorial_flags"]
        assert slot["state"] == ("revise" if slot["issues"] else "blind")
        assert not (directory / "package-request.json").exists()
        if slot["issues"] == ["W_NONSINGLE_REVIEW"]:
            routed, route_dir = edit(editorial, dict(request, reviewPairedNumeric=True), [generated])
            assert routed["slots"][0]["state"] == "blind"
            assert routed["slots"][0]["issues"] == slot["issues"]
            assert routed["summary"]["approvalsIssued"] == 0
            assert not (route_dir / "package-request.json").exists()
            (blind,) = list((route_dir / "review").glob("*/blind.json"))
            assert blind.read_bytes() == projection([generated])
            with pytest.raises(ValueError):
                edit(editorial, dict(request, reviewPairedNumeric="true"), [generated])
    assert all(r["cached"] for r in batch.execute(job)["runs"])


def test_cross_run_duplicate_display_ignores_shuffle_ids_and_order(batch, monkeypatch):
    original = cm.engine.generate
    def duplicate(family, mode, spec, seed, attempts, deadline):
        out = original(family, mode, spec, 7, attempts, deadline)
        if seed == 8:
            q = out["row"]["parts"][0]
            q["choices"].reverse()
            for k, c in enumerate(q["choices"], 1):
                c["id"] = f"c{k}"
            out["params"] = {"x": seed}
        return out
    monkeypatch.setattr(cm.engine, "generate", duplicate)
    j = dict(batch.job, seeds=[7, 8])
    cold = batch.execute(j)
    warm = batch.execute(dict(j, seeds=[8, 7]))
    assert cold["duplicateDisplays"] == warm["duplicateDisplays"] == 1
    expected = {r["job"]: r.get("duplicateOf") for r in cold["runs"]}
    assert expected == {r["job"]: r.get("duplicateOf") for r in warm["runs"]}
    assert all(r["cached"] for r in warm["runs"])


def test_common_half_steps_and_bounded_search():
    from fractions import Fraction as F
    from time import monotonic
    from denken3.c_mutation_common import rounded, bounded_search
    assert rounded(F(5, 4)) is None
    assert rounded(F(-126, 100)) == "-1.3"
    assert rounded(F(-1, 100)) == "0.0"
    result = bounded_search("fixture", "numeric", {}, 0, 3, monotonic()+2,
                            lambda *args: None, lambda *args: None)
    assert result == {"hold": "physical-exhausted", "attempts": 3, "physical": 0}


def test_display_tonnes_per_hour_is_scalar_not_vector_or_dimensionless():
    from denken3.display_choices import inspect_choices
    raw = [f"{x}.0 t/h" for x in range(30, 35)]
    assert inspect_choices(raw, mode="C", correct=3)["warnings"] == []
    assert inspect_choices(raw, mode="C", correct=3)["kind"] == "numeric"
    mixed = raw[:4] + ["34.0 kW"]
    assert "E_INCOMPATIBLE_UNIT" in inspect_choices(mixed, mode="C")["errors"]
    assert inspect_choices(raw[:4] + [raw[3]], mode="C")["errors"]
