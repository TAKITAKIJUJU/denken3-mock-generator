"""Synthetic, non-catalogue evidence only. Real observations stay outside Git."""
from copy import deepcopy

import pytest

from denken3.models import digest
from denken3.phase3_source import R7_THEORY, SITTINGS
from denken3.phase3b_source import reconcile


def packet(sitting=R7_THEORY):
    rules = sitting.rules()
    rows, indexed = [], []
    for n, slot in enumerate(rules["slots"], 1):
        k = len(slot["points"])
        refs = [{"item": digest(["demo", n]), "revision": 1, "hash": digest(["v", n])}]
        indexed.append(dict(number=n, status="associated", catalog_refs=refs,
                            key_comparisons=["key_position_matches"]*k))
        rows.append(dict(number=n, points=slot["points"][:], group=slot["group"],
                         catalog=deepcopy(refs), position="associated", independent_approval=False,
                         rights=False, delivery="HOLD", reason="synthetic", pages=[n],
                         rendered=[digest(n)], payload=digest(["body", n]), diagram="NA", stem="same",
                         paper_key=[1]*k, catalog_key=[1]*k, state="equivalent",
                         order=[[1, 2, 3, 4, 5] for _ in range(k)]))
    hashes = {k: digest(k) for k in ("paper", "key")}
    a = dict(rules=rules, slots=indexed, official_file_sha256=hashes)
    r = dict(**hashes, rule=digest(rules), timing=sitting.profile.minutes, sitting=rules["sitting"],
             rows=rows, version="fixture", review_by="fixture", rule_pages=[1],
             db=digest("db"), policy=digest("policy"), archive=digest("archive"))
    pins = {k: r[k] for k in ("db", "archive", "paper", "key", "policy")}
    pins.update(review=digest(r), candidates={}, payloads=[x["payload"] for x in rows])
    return dict(sitting=sitting, association=a, review=r, pins=pins)


@pytest.mark.parametrize("sitting", SITTINGS)
def test_no_candidate_or_approval_by_semantic_match_alone(sitting):
    stats = reconcile(**packet(sitting))
    assert stats["states"] == {"equivalent": stats["slots"]}
    assert stats["numeric_candidates"] == stats["rights"] == stats["expert_approvals"] == 0
    assert not stats["candidate_coverage_complete"] and stats["delivery"] == "HOLD"


@pytest.mark.parametrize("change", [
    {"order": [[1, 1, 2, 3, 4]]}, {"order": [[1, 2, 3, 5, 4]]}, {"paper_key":[2]},
    {"stem":"changed"}, {"diagram":"review"}, {"number":2}, {"pages":[]},
    {"group":"B"}, {"points":[99]}, {"rights":True}, {"position":"missing"},
])
def test_resealing_does_not_make_a_changed_row_equivalent(change):
    p = packet()
    p["review"]["rows"][0].update(change)
    p["pins"]["review"] = digest(p["review"])
    with pytest.raises(ValueError):
        reconcile(**p)


@pytest.mark.parametrize("k", ["paper", "db", "archive", "policy", "key", "rule"])
def test_stale_inputs(k):
    p = packet()
    p["review"][k] = digest("other")
    p["pins"]["review"] = digest(p["review"])
    with pytest.raises(ValueError):
        reconcile(**p)


def test_permuted_order_and_same_position_variant_cannot_replace_original():
    p = packet()
    rows = p["review"]["rows"]
    rows[0].update(order=[[1, 2, 3, 5, 4]], state="permuted")
    rows[1].update(stem="changed", state="changed")
    p["pins"]["review"] = digest(p["review"])
    assert reconcile(**p)["states"] == dict(permuted=1, changed=1, equivalent=16)
    p["candidates"] = [{"slot": 1}]
    with pytest.raises(ValueError):
        reconcile(**p)


def test_candidate_uses_separate_frozen_input_and_replays_all_b_parts():
    p = packet()
    r, pins = p["review"], p["pins"]
    row = r["rows"][-1]
    blind = dict(common="synthetic", data={"a": 2, "b": 6}, figure=None, subquestions=[
        dict(options=[1,2,3,4,5], unit="u", points=pt, prompt="mean") for pt in row["points"]])
    def solve(t):
        assert t == blind
        return [("u", sum(t["data"].values())/2, "mean")]*2
    p["solve"] = solve
    pins.update(generator=digest("gen"), verifier=digest("verify"))
    report = dict(generator=pins["generator"], verifier=pins["verifier"], methods=[
        dict(way="mean", value=4, guard=4e-12, unit="u", distance_by_position=[3,2,1,0,1])]*2)
    c = dict(slot=row["number"], group=row["group"], blind=blind, seal=digest(blind),
             approval=0, rights=0, release="HOLD", verification=report, recipe="demo",
             skills="mean", teaching="demo", source=digest(r), source_slot=digest(row),
             solution=[dict(position=4, unrounded=4, margin=1)]*2, traps=[["a","b","c","正","d"]]*2)
    p["candidates"] = [c]
    pins["candidates"] = {str(c["slot"]): digest(c)}
    assert reconcile(**p)["checked_units"] == 2
    c["solution"].pop()
    pins["candidates"][str(c["slot"])] = digest(c)
    with pytest.raises(ValueError):
        reconcile(**p)
