"""Artificial inputs only. No catalogue content or approval keys."""
from hashlib import sha256
import json

import pytest

from denken3.catalog.store import Catalog
from denken3.completion_source import inventory, inspect_overlay
from denken3.models import digest
from denken3.phase3_source import R6_THEORY
from test_source_catalog import legacy


def test_versions_events_unknowns_and_duplicate_positions_are_not_verified(tmp_path):
    path = tmp_path / "example.sqlite3"
    cat = Catalog(path)
    for topic in ("one","two","three"):
        v = legacy(topic=topic)
        if topic=="three":
            v["problems"][0]["normalized"]["exam_history"] = [
                dict(year_code="R4",question_number=1,category="A問題",western_year=2022)]
        cat.import_bytes(json.dumps(v).encode())
    def read():
        return inventory(path, sha256(path.read_bytes()).hexdigest())
    totals, private = read()
    assert totals["theory"]["competing_sources"] == 2
    assert totals["theory"]["observed_years"] == [2010]
    assert totals["theory"]["unlocated_events"] == len(private["unlocated"]) == 1
    assert all(s["delivery"] == "HOLD" for s in private["queue"])
    assert private["queue"][-1]["missing_positions"]
    assert totals["law"]["target_interval"] is None and totals["law"]["observed_years"] == []
    with pytest.raises(ValueError):
        inventory(path,"0"*64)
    with cat.connect() as db:
        db.execute("UPDATE choices SET data='{}' WHERE number=3")
    with pytest.raises(ValueError):
        read()


def overlay():
    profile=R6_THEORY
    rules=profile.rules()
    pins={k:digest(k) for k in ("paper","key","policy","db")}
    original=dict(**pins,rule=digest(rules),edition="paper-image-v1",rows=[])
    comparison=dict(**pins,rule=digest(rules),sitting=rules["sitting"],rows=[])
    cards=[]
    for i, slot in enumerate(rules["slots"],1):
        n=len(slot["points"])
        row=dict(number=i,pages=[i],rendered=[digest(i)],paper_key=[1]*n)
        comparison["rows"].append(row)
        src=dict(slot=i,basis="official-image",crosswalk=digest(row),pages=[i],images=[digest(i)],
                 observations="local",order=[[1,2,3,4,5]]*n,print_key=[1]*n,
                 stem_pin=digest(str(i)),choice_pins=[digest([1,2,3,4,5])]*n)
        original["rows"].append(src)
        part=dict(unit="x",prompt="new",points=5,options=[2,4,6,8,10])
        cards.append(dict(slot=i,group=slot["group"],basis="C-primary",source=digest(src),
                          skills="x",family=str(i),state="HOLD",rights=False,approved=False,
                          change="value",lesson="example",linkage="linked" if n==2 else "single",
                          blind=dict(common=f"changed{i}",data={"n":i},figure=None,subquestions=[part]*n),
                          answers=[3]*n,reasons=[["test"]*5]*n))
    pins.update(comparison=digest(comparison),edition=digest(original))
    for card in cards:
        card["edition"]=pins["edition"]
    pins.update(cards=list(map(digest,cards)))
    def solver(i,b):
        assert b["data"]["n"]==i
        return [[c==6 for c in p["options"]] for p in b["subquestions"]]
    return dict(sitting=profile,comparison=comparison,original=original,cards=cards,pins=pins,solve=solver)


def test_held_overlay_both_routes_and_position_warning():
    result=inspect_overlay(**overlay())
    assert result["delivery"]=="HOLD" and result["slots"]==18 and result["units"]==22
    assert result["routes"]==[dict(majors=17,units=20,maximum=100,minutes=90,position_warning=True)]*2


def test_resealed_invalid_candidates_do_not_count():
    for edit in (
        lambda a:a.pop(),
        lambda a:a[1].update(source=a[2]["source"]),
        lambda a:a[0].update(group="B"),
        lambda a:a[3].update(family=a[1]["family"]),
        lambda a:a[3].update(basis="synthetic"),
        lambda a:a[2].update(rights=True),
        lambda a:a[8]["blind"].update(common="9"),
        lambda a:a[0]["blind"]["subquestions"][0].update(options=[1,2,3,4,5]),
        lambda a:a[-1]["answers"].pop(),
        lambda a:a[-1]["answers"].__setitem__(1,2),
        lambda a:a[-1]["blind"]["subquestions"][0].update(points=10),
    ):
        p=overlay()
        edit(p["cards"])
        p["pins"]["cards"]=list(map(digest,p["cards"]))
        with pytest.raises(ValueError):
            inspect_overlay(**p)
