"""Synthetic receipts in a throwaway DB; never an authority for real content."""
from copy import deepcopy
from pathlib import Path

import pytest

from denken3 import c_personal_bank as bank, c_mutation as cm
from denken3.c_producer import _json, _raw, canonical, digest
from test_c_mutation_batch import batch  # noqa: F401 (isolated synthetic catalog fixture)


@pytest.fixture
def bank_case(batch, tmp_path):
    job = batch.job
    src, ledger, packet = batch.data
    route = cm.family("line")
    job.update(family="line", seeds=[11, 15, 22], spec=dict(pf1_pct=65, pf2_pct=83),
               topics=list(route.topics))
    src[0].update(parameterSpec=job["spec"], topic=job["topics"][0])
    slot = ledger["slots"][0]
    slot["candidates"][0]["topic"] = src[0]["topic"].split(":")[1]
    slot["editorial_pin"] = digest([ledger["packet_hash"], 1, slot["candidates"]])
    root = tmp_path / "private"
    root.mkdir(mode=0o700)

    def store(data):
        uid = _raw(data)
        (root / uid).write_bytes(data)
        return uid

    for k, value in (("source", src), ("ledger", ledger), ("packet", packet)):
        job[k+"_sha256"] = store(canonical(value))
        job[k] = str(root / job[k+"_sha256"])
    runs = batch.execute()["runs"]
    for record in runs:
        assert record["status"] == "candidate"
        for k, pin in record["files"].items():
            assert store((batch.root / record["job"] / k).read_bytes()) == pin
    sample = dict(schema="owner-sample-audit-v1", families={"line": dict(
        state="pass", modes=job["modes"], module_sha256=_raw(Path(route.module.__file__).read_bytes()),
        reviewed=[runs[0]["job"]], exclude=[])})
    job.update(scope=bank.SCOPE, rights=bank.RIGHTS, uses=["E", "F"])
    trust = dict(schema="c-bank-authority-v1", scope=bank.SCOPE, rights=bank.RIGHTS,
                 uses=["E", "F"], reviewed="2026-12-15", revoked=[], sources=[job], candidates=runs,
                 policySha=_raw(Path(bank.__file__).read_bytes()), sampleSha=store(canonical(sample)))

    def execute(name="output", pin=None):
        (root / "trust.json").write_bytes(canonical(trust))
        return bank.build(root, pin or digest(trust), batch.db, tmp_path/name)

    return trust, root, execute, store


def test_owner_scope_and_deterministic_receipt(bank_case, tmp_path, monkeypatch):
    trust, root, run, _ = bank_case
    before = canonical(trust)
    # Archived verdict can be reused; do not solve or generate a second time.
    def forbidden(*_):
        raise AssertionError("unexpected solver call")
    monkeypatch.setattr(cm.family("line").module, "generate", forbidden)
    monkeypatch.setattr(cm.family("line").module, "verify_visible", forbidden)
    assert run() == run() == dict(candidates=3, mechanical=3, distinct=3, approved=3,
                                 byFamily={"line": dict(machine=3, approved=3)}, holds={})
    assert before == (root/"trust.json").read_bytes()
    rows = _json((tmp_path/"output/approved.json").read_bytes())
    decisions = _json((tmp_path/"output/evidence.json").read_bytes())
    for x, evidence in zip(rows, decisions, strict=True):
        a = x["approval"]
        assert a["policy"] == "personal_study_approved" and a["scope"] == "owner-isolated"
        assert a["difficulty"] == "uncalibrated" and a["uses"] == ["E", "F"]
        assert a["practiceApproved"] is True and "改変" in a["attribution"]
        assert a["packageSha"] == digest(x["draft"]) and a["evidenceSha"] == digest(evidence)
        assert evidence["authoritySha"] == digest(trust)
    trust["revoked"] = [rows[0]["approval"]["packageSha"]]
    assert run("revoked")["approved"] == 2
    assert _json((tmp_path/"output/approved.json").read_bytes()) == rows


@pytest.mark.parametrize("cause", [
    "authority", "scope", "rights", "source", "policy", "receipt", "review", "allowedModes",
    "duplicate", "same-id", "corruption", "engine", "ambiguous", "units", "binding", "explanation", "options",
    "figure", "multiple", "key", "diagram", "flags", "wrong-rubric", "mapping", "unverified"])
def test_private_gate_faults(bank_case, cause):
    trust, root, run, store = bank_case
    pin = digest(trust)
    bad = trust["candidates"][1]
    files = bad["files"]
    count = 2
    if cause in ("authority", "scope", "policy"):
        if cause == "authority":
            trust["candidates"][0]["state"] = "personal_study_approved"
        elif cause == "scope":
            trust["uses"] = ["C", "E", "F"]
        else:
            trust["policySha"] = digest("stale")
        with pytest.raises(ValueError):
            run(pin=pin if cause == "authority" else None)
        return
    if cause in ("review", "allowedModes"):
        sample = _json((root/trust["sampleSha"]).read_bytes())
        sample["families"]["line"].update({"state": "hold"} if cause == "review" else {"modes": []})
        trust["sampleSha"] = store(canonical(sample))
        count = 0
    elif cause in ("rights", "source", "mapping"):
        field, value = {"rights": ("rights", "unknown"), "source": ("packet_sha256", digest("missing")),
                        "mapping": ("spec", {})}[cause]
        trust["sources"][0][field] = value
        count = 0
    elif cause == "duplicate":
        dup = deepcopy(bad)
        dup["job"] = digest("copied display")
        trust["candidates"].append(dup)
        assert run()["holds"] == {"duplicate-display": 1}
        return
    elif cause == "engine":
        bad["version"] = digest("different solver")
    elif cause == "flags":
        bad["editorial_flags"] = ["W_NONSINGLE_REVIEW"]
    elif cause == "corruption":
        (root / files["opened.json"]).write_bytes(b"stale")
    elif cause == "unverified":
        bad["metrics"]["verified"] = 0
    else:
        receipt = _json((root / files["machine-check.json"]).read_bytes())
        check = receipt["check"]
        if cause == "units":
            check["unit"] = "unrelated"
        elif cause == "ambiguous":
            check["unique"] = False
        elif cause == "multiple":
            check["option_verdicts"] = [True]*5
        elif cause == "receipt":
            receipt["openedMatch"] = False
        elif cause == "binding":
            receipt["blind_sha256"] = digest("unrelated")
        else:
            opened = _json((root / files["opened.json"]).read_bytes())
            row = opened[0]["row"]
            part = row["parts"][0]
            if cause == "same-id":
                first = trust["candidates"][0]
                opened[0]["id"] = _json((root / first["files"]["opened.json"]).read_bytes())[0]["id"]
            elif cause == "explanation":
                part["lines"] = ["not computed from this display"]
            elif cause == "options":
                part["choices"][1] = part["choices"][0]
            elif cause == "figure":
                row["figure"] = ""
            elif cause == "key":
                part["correct"] = 1 + part["correct"] % 5
            elif cause == "diagram":
                row["solution_figure"] = "unchecked"
            elif cause == "wrong-rubric":
                part["points"] += 1
            receipt["opened_sha256"] = files["candidate.private.json"] = files["opened.json"] = store(canonical(opened))
            receipt["blind_sha256"] = files["blind.json"] = store(cm.projection(opened))
        files["machine-check.json"] = store(canonical(receipt))
    result = run()
    assert result["approved"] == count
    if cause == "same-id":
        assert result["holds"] == {"same-variant-id": 1} and result["distinct"] == 3
