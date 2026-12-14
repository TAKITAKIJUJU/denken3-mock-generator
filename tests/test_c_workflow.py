"""No real questions, grants or approvals. Exercise the existing synthetic maker."""
from copy import deepcopy

import pytest

from denken3.c_producer import (_json, _raw, assemble, canonical, digest, projection,
                                read_witness)
from denken3.c_workflow import prepare
from test_c_producer import draft, fixture, run


def stage(root, data, *, selected=False):
    opened, ledger, packet = data
    name = ledger["sitting"]
    request = dict(kind="synthetic", set_id="set-1", revision=1, sitting=name,
                   targetDay=ledger["rules"]["profile"]["legal_reference_day"], proofs=[])
    for kind, obj in (("ledger", ledger), ("packet", packet)):
        (root / (name.replace(":", "-") + "." + kind + ".json")).write_bytes(canonical(obj))
        request[kind] = digest(obj)
    key = {k: packet[k] for k in ("sitting", "answer_sha256", "key_pages")}
    key["rows"] = [{k: row[k] for k in ("number", "positions")} for row in packet["rows"]]
    request["transcript"] = digest(key)
    (root / (name.replace(":", "-") + ".transcript.json")).write_bytes(canonical(key))
    if selected:
        request["proofs"] = run(root, *fixture(*data))
    return request


def edit(root, request, qs):
    (root / "opened.json").write_bytes(canonical(qs))
    request["opened"] = digest(qs)
    raw = canonical(request)
    return prepare(root, raw), root / "work" / _raw(raw)


def test_independent_set_ids_and_pending_paths(tmp_path):
    data = draft()
    r = stage(tmp_path, data, selected=True)
    keys = r["proofs"]
    legacy = assemble(tmp_path, keys, 1)
    assert "set_id" not in legacy
    assert legacy["schema"] == "c-sitting-v1"
    a = assemble(tmp_path, keys, 1, transcript=r["transcript"], set_id="red")
    changed = data[0][-1]
    changed["id"] += "-other"
    changed["row"]["stem"] += " fixture"
    keys[-1] = run(tmp_path, *fixture([changed], *data[1:]))[0]
    b = assemble(tmp_path, keys, 1, transcript=r["transcript"], set_id="blue")
    assert a["schema"] == b["schema"] == "c-sitting-v2"
    assert a["set_id"] != b["set_id"] and a["items"] != b["items"]
    with pytest.raises(ValueError):
        assemble(tmp_path, keys, 1, transcript=r["transcript"], set_id="red")
    assert assemble(tmp_path, keys, 2, transcript=r["transcript"], set_id="red")["revision"] == 2
    assert len(list((tmp_path / "pending").iterdir())) == 4
    for name in ["", "a_b", "z" * 49, "../b", "x\n", True]:
        with pytest.raises(ValueError):
            assemble(tmp_path, keys, 1, transcript=r["transcript"], set_id=name)


def test_blank_template_no_claims_or_answer_fields(tmp_path):
    data = draft("law")
    first = data[1]["slots"][0]
    first["candidates"][0].update(ocr="DO_NOT_COPY", analysis_fields=[
        "core_knowledge_tested", "DO_NOT_COPY", "choice", "publisher_answer"], code="DO_NOT_COPY")
    first["editorial_pin"] = digest([data[1]["packet_hash"], 1, first["candidates"]])
    r = stage(tmp_path, data)
    summary = prepare(tmp_path, canonical(r))
    directory = tmp_path / "work" / digest(r)
    template = _json((directory / "edit.json").read_bytes())
    assert all("correct" not in p for d in template for p in d["row"]["parts"])
    assert template[0]["source"]["official"] == [] and template[0]["source"]["comparison"] is None
    assert summary["slots"][0]["refs"][0]["analysisFields"] == ["core_knowledge_tested"]
    assert b"DO_NOT_COPY" not in canonical([template, summary])
    assert summary["summary"]["gaps"] == len(data[0]) and not (directory/"package-request.json").exists()


def test_only_revise_changed_major_including_dependent_part(tmp_path):
    data = draft("power")
    r = stage(tmp_path, data, selected=True)
    stable = prepare(tmp_path, canonical(r))
    assert stable == prepare(tmp_path, canonical(r))
    assert _json((tmp_path / "work" / digest(r) / "package-request.json").read_bytes())["proofs"] == r["proofs"]
    qs = data[0]
    q = qs[-1]
    assert len(q["row"]["parts"]) == 2
    q["row"]["parts"][0]["lines"] = ["PRIVATE_ONLY"]
    report, _ = edit(tmp_path, r, qs)
    assert report["slots"][-1]["issues"] == ["revision-conflict"]
    q["revision"] += 1
    report, dest = edit(tmp_path, r, qs)
    assert report["summary"]["state"] == {"reuse": len(qs)-1, "blind": 1}
    assert not (dest/"package-request.json").exists()
    assert (dest/"review"/digest(q)/"blind.json").read_bytes() == projection([q])
    assert b"PRIVATE_ONLY" not in projection([q])
    assert not (dest / "review" / digest(qs[0])).exists()
    assert read_witness(tmp_path, r["proofs"][-1], {})[0]["draft"]["revision"] == 1
    # Prior batch intact: incremental check consumes only the changed slot.
    r["proofs"][-1] = run(tmp_path, *fixture([q], *data[1:]))[0]
    final, _ = edit(tmp_path, r, qs)
    assert final["summary"]["gaps"] == 0 and final["summary"]["delivery"] == "HOLD"
    assert assemble(tmp_path, final["reusable"], 2, transcript=r["transcript"], set_id="set-1")["items"][-1]["row"] == q["row"]
    (tmp_path / "evidence" / r["proofs"][0]).write_bytes(b"{}")
    with pytest.raises(ValueError):
        prepare(tmp_path, canonical(r))


def test_warning_regression_must_not_package(tmp_path):
    data = draft()
    part = data[0][0]["row"]["parts"][0]
    for c, word in zip(part["choices"], "ABCDE", strict=True):
        c["text"] = "甲／乙 " + word + "例"
    part["choices"][part["correct"]-1]["text"] = "甲／乙 ただし"
    r = stage(tmp_path, data, selected=True)
    report, out = edit(tmp_path, r, data[0])
    assert set(report["slots"][0]["issues"]) == {"W_NONSINGLE_REVIEW", "W_KEY_QUALIFIER_CUE"}
    assert report["slots"][0]["state"] == "revise"
    assert not (out/"package-request.json").exists()
    with pytest.raises(ValueError):
        assemble(tmp_path, r["proofs"], 1, transcript=r["transcript"], set_id="set-1")


def test_official_paper_supersession_bound_only_to_selected_witness(tmp_path):
    qs, ledger, packet = draft()
    first = ledger["slots"][0]
    first["status"] = "ambiguous-period-or-section"
    first["candidates"][0]["ambiguous"] = True
    first["editorial_pin"] = digest([ledger["packet_hash"], 1, first["candidates"]])
    q = qs[0]
    q["occurrence"] = first["editorial_pin"]
    witness = dict(editorialPin=q["occurrence"], reason="fixture conflict", reviewer="fixture reader",
                   checked=["source", "all-options", "figures-or-na", "answer-table"], date="2026-12-15")
    q["source"].update(ref=None, topicReason="fixture topic", printed=[], permutation=[], paperOnly=witness)
    ledgers, files = fixture([q], ledger, packet)
    with pytest.raises(KeyError):
        run(tmp_path, ledgers, files)
    post = _json(files["postopen"])
    post["byId"][q["id"]]["paperOnlySha256"] = digest(witness)
    files["postopen"] = canonical(post)
    assert len(run(tmp_path, ledgers, files)) == 1
    witness["checked"].pop()
    ledgers, files = fixture([q], ledger, packet)
    post = _json(files["postopen"])
    post["byId"][q["id"]]["paperOnlySha256"] = digest(witness)
    with pytest.raises(ValueError):
        run(tmp_path, ledgers, dict(files, postopen=canonical(post)))


def test_projection_rejects_hidden_object_in_points():
    q = deepcopy(draft()[0][0])
    q["row"]["parts"][0]["points"] = {"answer": "PRIVATE_ONLY"}
    with pytest.raises(ValueError):
        projection([q])

def test_same_pdf_wrong_transcript_never_yields_plan_or_v2(tmp_path):
    data = draft("power")
    r = stage(tmp_path, data, selected=True)
    file = next(tmp_path.glob("*.transcript.json"))
    table = _json(file.read_bytes())
    # Same cited PDF and total key count, but a transcription error in the
    # second half of one dependent B. Even a fresh pin must not cure it.
    positions = table["rows"][-1]["positions"]
    positions[1] = positions[1] % 5 + 1
    file.write_bytes(canonical(table))
    for pin in (r["transcript"], digest(table)):
        with pytest.raises(ValueError):
            prepare(tmp_path, canonical(dict(r, transcript=pin)))
        with pytest.raises(ValueError):
            assemble(tmp_path, r["proofs"], 1, set_id="red", transcript=pin)
    with pytest.raises(ValueError):
        assemble(tmp_path, r["proofs"], 1, set_id="red")
    assert not (tmp_path / "pending").exists()
    assert not (tmp_path / "work").exists()
