"""Synthetic screens only. No real study material, keys or authority grants."""
import json

import pytest

from denken3 import c_personal_sets as ps
from denken3.c_producer import assemble, canonical, digest
from test_c_producer import draft
from test_c_workflow import stage


def synthetic(tmp_path, monkeypatch, subject):
    """Adapt the existing contract fixture, including an isolated fake PDF pin."""
    root = tmp_path / subject
    bundle = root / "bundle"
    bundle.mkdir(parents=True)
    items, ledger, packet = draft(subject)
    name = f"{subject}:2023:second"
    rules = ledger["rules"]
    rules.update(sitting=name, year=2023, term="second")
    paper = "q01.pdf" if subject == "theory" else "q02.pdf"
    base = "https://www.shiken.or.jp/chief/upload/20240324_ch_third_"
    rules["profile"].update(id=subject+"-r5-lower",session="2024-03-24", paper_url=base+paper, answers_url=base+"a01.pdf")
    (root / paper).write_bytes(canonical(["test", subject]))
    (root / "a01.pdf").write_bytes(canonical("test"))
    # Production code otherwise explicitly rejects these artificial source files.
    monkeypatch.setitem(ps.ORIGINALS, subject, digest(["test", subject]))
    monkeypatch.setattr(ps, "ANSWER_PDF", digest("test"))
    for obj in (packet, ledger):
        obj.update(sitting=name, rules_hash=digest(rules), paper_sha256=ps.ORIGINALS[subject],
                   answer_sha256=ps.ANSWER_PDF)
    ledger["packet_hash"] = digest(packet)
    for item, slot in zip(items, ledger["slots"], strict=True):
        slot["editorial_pin"] = digest([digest(packet), slot["number"], slot["candidates"]])
        item.update(sitting=name, source_paper=ps.ORIGINALS[subject])
        item["source"].update(rule=digest(rules), answers=ps.ANSWER_PDF)
    req = stage(bundle, (items, ledger, packet), selected=True)
    pkg = assemble(bundle, req["proofs"], 1, set_id="fixture", transcript=req["transcript"])
    dec = dict(schema="personal-c-use-v1", scope=ps.USE, uses=["C"], state="active",
               difficulty="uncalibrated", terms=ps.TERMS, rights=ps.RIGHTS, assets="own-text-and-diagrams",
               reviewed="2026-12-15", notes="TEST ONLY", revision=1, set_id="fixture", subject=subject,
               paperSha=ps.ORIGINALS[subject], answersSha=ps.ANSWER_PDF, packageSha=digest(pkg),
               reviewedWarnings=[], errata="checked")
    return root, dec, pkg


def test_old_receipts_unchanged_and_sittings_separate(tmp_path, monkeypatch):
    theory, t, a = synthetic(tmp_path, monkeypatch, "theory")
    power, p, b = synthetic(tmp_path, monkeypatch, "power")
    roots, index = dict(theory=theory, power=power), dict(theory=t, power=p)
    snap = {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    records, status = ps.select(roots, index)
    assert [x["pkg"] for x in records] == [a, b]
    assert [x["majors"] for x in status.values()] == [18, 17]
    for result in records:
        assert result["approval"]["scope"] == "owner-isolated"
        assert result["approval"]["policy"] == "personal_study_approved"
        assert "receipt" not in result and result["approval"]["uses"] == ["C"]
    assert snap == {f: f.read_bytes() for f in tmp_path.rglob("*") if f.is_file()}
    for pin in [t["packageSha"], t["paperSha"], digest(t), a["keyTranscriptSha256"], a["items"][0]["evidence"]]:
        records, status = ps.select(roots, index, [pin])
        assert [x["pkg"] for x in records] == [b]
        assert status["theory"]["reason"] == "REVOKED"


def test_scope_sources_and_legacy_proofs(tmp_path, monkeypatch):
    root, dec, pkg = synthetic(tmp_path, monkeypatch, "theory")
    for key, change in [("subject", "law"), ("scope", "public"), ("uses", ["C", "E"]),
                        ("rights", "unknown"), ("state", "withdrawn"), ("difficulty", "certified"),
                        ("errata", "unchecked"), ("paperSha", digest("other")),
                        ("answersSha", digest("other")), ("assets", "unknown"), ("revision", True)]:
        with pytest.raises(ps.Hold):
            ps.admit("theory", root, {**dec, key: change})
    proof = root / "bundle" / "evidence" / pkg["items"][0]["evidence"]
    ref = json.loads(proof.read_bytes())["pins"]["preopen"]
    (root / "bundle" / "evidence" / ref).write_bytes(b"{}")
    with pytest.raises(ps.Hold, match="PIN_MISMATCH"):
        ps.admit("theory", root, dec)


@pytest.mark.parametrize("case", ["missing", "optional", "key", "diagram", "body", "feedback", "duplicate"])
def test_repinning_candidate_does_not_replace_sealed_witness(tmp_path, monkeypatch, case):
    root, dec, pkg = synthetic(tmp_path, monkeypatch, "theory")
    row = pkg["items"][-1]["row"]
    part = row["parts"][-1]
    if case == "missing":
        pkg["items"].pop()
    elif case == "optional":
        pkg["rules"]["slots"][-1]["group"] = None
    elif case == "key":
        part["correct"] = 1 + part["correct"] % 5
    elif case == "diagram":
        row["figure"] = "<svg></svg>"
    elif case == "body":
        part["prompt"] += "x"
    elif case == "feedback":
        part["lines"] = ["changed"]
    else:
        part["choices"][0] = part["choices"][1]
    next((root / "bundle" / "pending").iterdir()).write_bytes(canonical(pkg))
    with pytest.raises(ps.Hold, match="REPLAY_MISMATCH|INCOMPLETE_FRAME"):
        ps.admit("theory", root, {**dec, "packageSha": digest(pkg)})


def test_wrong_external_pin_and_forged_review_do_not_open(tmp_path):
    f = tmp_path / "review.json"
    f.write_bytes(canonical({"state": "active"}))
    with pytest.raises(ps.Hold, match="PIN_MISMATCH"):
        ps._read(f, digest({"state": "withdrawn"}))


def test_trusted_operator_fails_closed_on_verifier_change(tmp_path, monkeypatch):
    index = dict(decisions={}, revoked=[], verifierSha=digest("obsolete"))
    f = tmp_path / "review.json"
    f.write_bytes(canonical(index))
    monkeypatch.setattr("sys.argv", ["test", "--theory", "missing", "--power", "missing",
                        "--review", str(f), "--out", str(tmp_path), "--trusted-review-sha", digest(index)])
    with pytest.raises(ps.Hold, match="VERIFIER_CHANGED"):
        ps.main()
    assert not (tmp_path / "sets.json").exists()
