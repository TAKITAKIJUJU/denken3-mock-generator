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
