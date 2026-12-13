"""Purely synthetic inputs; the real checkpoint never enters this suite."""
from hashlib import sha256
import json

import pytest

from denken3 import source_preflight as intake
from test_completion_source import overlay


def test_pin_before_parse_refuse_changed_member_and_symlink(tmp_path):
    entry = tmp_path / "fixture.json"
    entry.write_bytes(b"[]")
    manifest = tmp_path / "SHA256SUMS"

    def pin(name):
        manifest.write_text(f"{sha256(b'[]').hexdigest()}  {name}\n")
        return sha256(manifest.read_bytes()).hexdigest()

    stamp = pin(entry.name)
    reader = intake._manifest(tmp_path, stamp)
    assert reader(entry.name) == []
    with pytest.raises(ValueError):
        intake._manifest(tmp_path, "0" * 64)
    entry.write_bytes(b"{}")
    with pytest.raises(ValueError):
        reader(entry.name)
    with pytest.raises(ValueError):
        intake._manifest(tmp_path, stamp)
    entry.write_bytes(b"[]")
    (tmp_path / "link").symlink_to(entry)
    with pytest.raises(ValueError):
        intake._manifest(tmp_path, pin("link"))
    with pytest.raises(ValueError):
        intake._manifest(tmp_path, pin("../fixture.json"))
    with pytest.raises(ValueError):
        intake._manifest(tmp_path, pin("/fixture.json"))


def synthetic(monkeypatch):
    data = overlay()
    monkeypatch.setattr(intake, "DATABASE", data["pins"]["db"])
    data["pins"]["old_manifest"] = intake.REVIEWS
    original = data["original"]
    original.update(signed_approval=False, rights=False, delivery="HOLD")
    data["pins"]["edition"] = intake.digest(original)
    reports, questions, rows = {}, [], []
    for n, card in enumerate(data["cards"], 1):
        card["edition"] = data["pins"]["edition"]
        questions.append(dict(slot=n, **card["blind"]))
        reports[str(n)] = []
        for lane, part in enumerate(card["blind"]["subquestions"], 1):
            reports[str(n)].append(dict(unit=part["unit"], option_votes=[False, False, True, False, False]))
            rows.append(dict(lane=lane, q=n, selected=3, unit=part["unit"]))
    data["pins"]["cards"] = list(map(intake.digest, data["cards"]))
    base = {"original.json": original, "blind.json": {"questions": questions}}
    revised = {"comparison.json": dict(prior=intake.BASE, old_audit_valid_for_revision=False,
                results=dict(slots=18, units=22, delivery="HOLD", expert_approvals=0, rights=0)),
               "cards-r2.json": data["cards"], "pins-r2.json": data["pins"],
               "freeze.json": {"rows": rows}, "expert-r2.json": {"reports": reports}}
    return base, revised, data["comparison"]


def test_previous_votes_not_new_approval(monkeypatch):
    base, revised, review = synthetic(monkeypatch)
    assert intake._overlay(base.__getitem__, revised.__getitem__, review) == {
        "held_items": 18, "prior_votes_replayed": 22, "routes": 2, "new_blind_review": False}


@pytest.mark.parametrize("change", [
    lambda x: x["freeze.json"]["rows"].pop(),
    lambda x: x["freeze.json"]["rows"].reverse(),
    lambda x: x["freeze.json"]["rows"].append({}),
    lambda x: x["freeze.json"]["rows"][0].update(selected=4),
    lambda x: x["expert-r2.json"]["reports"]["1"][0].update(option_votes=[True] * 5),
    lambda x: x["comparison.json"].update(old_audit_valid_for_revision=True),
    lambda x: x["comparison.json"]["results"].update(rights=1),
    lambda x: x["cards-r2.json"][0].update(approved=True),
])
def test_refuse_stale_or_relabelled_evidence(monkeypatch, change):
    base, revised, review = synthetic(monkeypatch)
    change(revised)
    with pytest.raises(ValueError):
        intake._overlay(base.__getitem__, revised.__getitem__, review)


def test_read_error_never_echoes_input_or_partial_counts(tmp_path, capsys):
    assert intake.main([str(tmp_path / "private-test")] * 4) == 2
    captured = capsys.readouterr()
    assert captured.err == ""
    assert json.loads(captured.out) == {"state": "HOLD", "error": "private_inputs_not_verified"}
