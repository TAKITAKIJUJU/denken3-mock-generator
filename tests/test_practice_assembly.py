"""Exercise the personal planner with a synthetic sealed bank."""

from copy import deepcopy

import pytest

from denken3.models import digest
from denken3.practice_assembly import PracticeBank, _alternate_sets


@pytest.fixture
def enrollment():
    courses = []
    members = {}
    for ci, shuffled in enumerate((False, True)):
        questions = []
        for i in range(5):
            part = {"number": "", "prompt": "合成", "columns": [],
                    "choices": [{"text": str(n), "cells": [], "math": ""} for n in range(5)],
                    "points": 1, "correct": 1, "formula": "", "lines": [], "rationales": []}
            key = digest([ci, i])
            questions.append({"number": f"Q{i+1}" if not shuffled else "", "stem": "合成",
                              "figure": "", "solution_figure": "", "parts": [part],
                              "proof": {"digest": key, "status": "ai-pass-personal",
                                        "source": "next14" if shuffled else "frozen-first"}})
            members[key] = {"id": f"fixture-{ci}-{i}", "family": f"family-{i}", "subject": "theory",
                            "edition": "fixture-edition", "topic": "circuits", "level": "standard-applied",
                            "section": "A"}
        courses.append({"label": f"合成 {ci}", "note": "", "seconds": 40, "shuffled": shuffled,
                        "optional": [], "questions": questions})
    doc = {"schema": "personal-mvp-v1", "courses": courses, "revoked": []}
    inventory = {"schema": "practice-inventory-v1", "allowlist": digest(doc), "members": members,
                 "enemies": [[digest([1, 0]), digest([1, 1])]]}
    return doc, inventory


def open_fixture(enrollment):
    doc, inventory = enrollment
    return PracticeBank(doc, digest(doc), inventory, digest(inventory))


def test_fixed_protection_shuffles_and_seed_round_trip(enrollment):
    bank = open_fixture(enrollment)
    plan = bank.fixed_plan(0, 41)
    assert plan["keys"] == bank.fixed_plan(0, 42)["keys"]
    assert bank.course(plan).maximum == 5
    shuffle = bank.fixed_plan(1, 41)
    assert set(shuffle["keys"]) == set(bank.fixed_plan(1, 42)["keys"])
    subset = bank.assemble("theory", "random", seed=41, size=3)
    assert subset == bank.assemble("theory", "random", seed=41, size=3)
    assert set(subset["keys"]) < set(shuffle["keys"])
    assert not (set(subset["keys"]) & set(plan["keys"]))
    assert bank.course(subset).maximum == 3


def test_unseen_checks_question_and_family_then_reports_shortage(enrollment):
    bank = open_fixture(enrollment)
    unseen = bank.assemble("theory", "unseen", seed=153, size=5, seen_ids=["fixture-1-0"],
                          seen_families=["family-1", "family-2", "family-3"])
    assert unseen["keys"] == [digest([1, 4])]
    assert "4問不足" in bank.course(unseen).note
    assert not bank.assemble("theory", "unseen", seed=1, seen_families=[f"family-{i}" for i in range(5)])["keys"]
    assert not bank.assemble("theory", "random", seed=1, topic="unsupported")["keys"]


def test_courses_reject_unsealed_revoked_enemy_and_fixed_member(enrollment):
    bank = open_fixture(enrollment)
    subset = bank.assemble("theory", "random", seed=3)
    for keys in ([digest([1, 0]), digest([1, 1])], [digest([0, 3])], ["f" * 64]):
        with pytest.raises(ValueError):
            bank.course(subset | {"keys": keys})
    bogus = deepcopy(enrollment)
    bogus[0]["revoked"] = [digest([1, 0])]
    with pytest.raises(ValueError, match="valid personal audit"):
        open_fixture(bogus)
    with pytest.raises(ValueError, match="sealed allowlist"):
        PracticeBank(enrollment[0], digest(enrollment[0]), enrollment[1], "b" * 64)


def test_synthetic_distinct_full_patterns_and_budget():
    pools = [(f"base-{i}", f"one-{i}", f"two-{i}") for i in range(5)]
    fixed = [choices[0] for choices in pools]
    patterns, _ = _alternate_sets(pools, fixed, lambda keys: len(set(keys)) == len(keys), limit=10)
    assert len(patterns) > 1
    assert all(len(pattern) == 5 and pattern != frozenset(fixed) for pattern in patterns)
    assert all(len(a & b) / len(a | b) <= .7 for i, a in enumerate(patterns) for b in patterns[i+1:])
    assert _alternate_sets(pools, fixed, lambda keys: True, budget=1) == ([], True)


def test_persistent_practice_replays_and_reserves_exposure_on_open(enrollment, tmp_path):
    from base64 import b64encode
    from io import BytesIO
    import json

    from denken3.personal_web import personal_web
    from denken3.practice_state import PracticeJournal

    bank = open_fixture(enrollment)
    path = tmp_path / "history.sqlite3"
    password = "sufficient-private-fixture-password"
    auth = "Basic " + b64encode(("owner:" + password).encode()).decode()
    now = [20.]
    journal = PracticeJournal(path)
    app = personal_web(bank.courses, password, bank=bank, journal=journal, clock=lambda: now[0])

    def request(route, body=None, credential=auth):
        data = json.dumps(body).encode() if body is not None else b""
        env = {"PATH_INFO": route, "REQUEST_METHOD": "POST" if data else "GET",
               "CONTENT_LENGTH": str(len(data)), "CONTENT_TYPE": "application/json",
               "HTTP_AUTHORIZATION": credential, "wsgi.input": BytesIO(data)}
        status = []
        result = b"".join(app(env, lambda code, headers: status.append((code, dict(headers)))))
        assert status[0][1]["Cache-Control"] == "private, no-store"
        return int(status[0][0].split()[0]), json.loads(result)

    params = {"subject": "theory", "mode": "unseen", "size": 3, "request": "first-practice-token"}
    status, first = request("/api/start", params)
    assert status == 200 and len(first["view"]["questions"]) == 3
    assert "review" not in first and "seed" not in first and "family" not in first
    assert request("/api/start", params)[1]["id"] == first["id"]
    assert request("/api/start", params | {"size": 2})[0] == 409
    assert request("/api/session", {"id": first["id"]}, credential="")[0] == 401
    assert request("/api/history/exposure")[0] == 404
    with journal.transaction() as db:
        assert len(journal.exposures(db)["families"]) == 3
    _, second = request("/api/start", params | {"request": "second-practice-token"})
    assert len(second["view"]["questions"]) <= 2
    assert "不足" in second["view"]["note"]
    answers = {"id": first["id"], "selected": None, "answers": {"1.1": "1"}, "flags": ["1"],
               "write_version": first["write_version"]}
    status, saved = request("/api/save", answers)
    assert status == 200 and saved["write_version"] == 1
    assert request("/api/save", answers)[0] == 409
    app = personal_web(bank.courses, password, bank=bank, journal=PracticeJournal(path), clock=lambda: now[0])
    restored = request("/api/session", {"id": first["id"]})[1]
    assert restored["answers"] == {"1.1": "1"} and restored["flags"] == ["1"] and restored["write_version"] == 1
    now[0] += 1500
    finished = request("/api/session", {"id": first["id"]})[1]
    assert finished["result"] == {"score": 1, "unanswered": 2, "maximum": 3}
    assert "review" in finished
    assert request("/api/save", answers | {"write_version": 1})[0] == 409
    assert len(request("/api/courses")[1]["history"]) == 2


def test_personal_automation_checkpoint_checks_both_seals_and_ledger(enrollment, tmp_path):
    from denken3.models import canonical
    from denken3.personal_checkpoint import AUTOMATION, pack, validate

    root = tmp_path / "build"
    target = tmp_path / "extracted"
    root.mkdir()
    target.mkdir()
    doc, inventory = enrollment
    for f in AUTOMATION:
        (root / f).write_bytes(b"synthetic-member")
    (root / "allowlist.json").write_bytes(canonical(doc))
    (root / "inventory.json").write_bytes(canonical(inventory))
    (root / "seal.json").write_bytes(canonical({"allowlist": digest(doc), "inventory": digest(inventory)}))
    ledger = [{"input": q["proof"]["digest"], "part": 1} for c in doc["courses"] for q in c["questions"]]
    (root / "teaching-ledger.json").write_bytes(canonical(ledger))
    archive = tmp_path / "automation.tar.gz"
    pack(root, archive)
    assert validate(archive, target) == {"files_verified": len(AUTOMATION), "courses_verified": 2}
    (root / "teaching-ledger.json").write_bytes(canonical(ledger[1:]))
    bad = tmp_path / "incomplete.tar.gz"
    pack(root, bad)
    wrong = tmp_path / "wrong"
    wrong.mkdir()
    with pytest.raises(ValueError, match="coverage"):
        validate(bad, wrong)


def test_supplemental_and_basic_courses_never_enter_existing_assembly(enrollment):
    doc, inventory = deepcopy(enrollment)
    for i, tier in enumerate(("patch-normal", "patch-basic")):
        base = deepcopy(doc["courses"][0])
        q = base["questions"][i]
        key = digest(tier)
        record = inventory["members"][q["proof"]["digest"]]
        q["proof"] = q["proof"] | {"digest": key, "source": tier}
        doc["courses"].append(base | {"questions": [q]})
        inventory["members"][key] = record | {"id": tier, "family": tier}
    inventory["allowlist"] = digest(doc)
    bank = open_fixture((doc, inventory))
    assert bank.fixed_plan(2, 1)["mode"] == "supplemental"
    plan = bank.fixed_plan(3, 1)
    assert plan["mode"] == "basics"
    assert bank.course(plan).maximum == 1
    assert set(bank.drills["theory"]).isdisjoint({digest("patch-basic"), digest("patch-normal")})
    assert bank.offline_index()["subjects"]["theory"]["index"] == 1
    with pytest.raises(ValueError, match="snapshot"):
        bank.course(plan | {"mode": "fixed"})
    doc["courses"][3]["shuffled"] = True
    inventory["allowlist"] = digest(doc)
    with pytest.raises(ValueError, match="separate partial"):
        open_fixture((doc, inventory))
