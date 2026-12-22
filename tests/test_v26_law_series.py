"""Synthetic series and independent Decimal readback of all design profiles."""
from decimal import Decimal as D, ROUND_HALF_UP
from random import Random
from xml.etree import ElementTree as ET

import pytest

from denken3.engine_foundation.v26 import diagrams, knowledge, law_pairs, route
from test_v26_engine import DATE, samples
from test_v26_explanations import FORMULA_FIXTURES
from test_v26_release_projection import _fixture_corrections
from test_v26_series import project


def synthetic(count, start=0):
    registry, drafts = {}, []
    base, rows = samples("law")
    for item in base.values():
        for fact in item["facts"]:
            fact["text"] = "試験用の記号は" + fact["text"] + "とする。"
    for n in range(start, start+count*10):
        row = rows[n%10]
        key = f"case{n}"
        card = knowledge.Card.model_validate(dict(base[row["card"]], id=key, topic=key,
            stems=[chr(0x4e00+n)*12 + ("（　）" if n%10 == 9 else "")]))
        registry[key] = card.model_dump()
        drafts.append(knowledge.compose(card, dict(stem_index=0,
            ordered_ids=[o["fact"] for o in row["options"]], answer_index=row["answer_index"])))
    return dict(registry=registry, drafts=drafts, knowledge_corrections=_fixture_corrections(registry),
                formulas=FORMULA_FIXTURES, as_of=DATE, seed=42)


def test_disjoint_law():
    forms = route.generate_series("law", count=3, **synthetic(3))
    groups = [g for f in forms for g in f["majors"]]
    assert len({g["family"] for g in groups}) == 39
    assert not route.legacy._candidate_conflicts(groups)
    for f in forms:
        assert f["time_minutes"] == 65 and f["scored_routes"][0]["points"] == 100
        assert [g["section"] for g in f["majors"]] == ["A"]*10 + ["B"]*3
        assert [p["points"] for g in f["majors"] for p in g["parts"]] == [6]*10+[6,7,6,7,7,7]
    project({"law": forms})


def test_extend_first_and_hold():
    first = route.generate("law", **synthetic(1))
    assert {g["family"] for g in first["majors"][10:]} == set(diagrams.ORIGINAL)
    used = {g["family"] for g in first["majors"]}
    args = synthetic(2, 10)
    more = route.generate_series("law", count=2, previous=used, **args)
    assert {g["family"] for f in more for g in f["majors"][10:]} == set(law_pairs.RULES)
    assert not route.legacy._candidate_conflicts([g for f in [first,*more] for g in f["majors"]])
    for bad in (dict(as_of="2026-04-02"), dict(formulas={}), dict(count=3)):
        with pytest.raises(ValueError, match="HOLD"):
            route.generate_series("law", **{**args, "previous":used, "count":2, **bad})


@pytest.mark.parametrize("kind", law_pairs.RULES)
def test_display_grid(kind):
    def label(value):
        return str(value.quantize(D(".01"), rounding=ROUND_HALF_UP))

    seen = set()
    for seed in range(200):
        order = list(range(5))
        Random(seed).shuffle(order)
        for variant, pos in enumerate(order):
            k = Random(seed+variant).randint(2, 8)
            if (k,pos) in seen:
                continue
            seen.add((k,pos))
            p, q = diagrams.facility(kind, seed, FORMULA_FIXTURES, DATE, variant=variant)["parts"]
            assert p["svg"] == q["svg"]
            values = [e.text.split() for e in ET.fromstring(p["svg"]).iter() if e.get("data-quantity")]
            (x, u), (y, v) = values
            x, y = D(x), D(y)
            a, b, units = {
                "cable_test": (x+x/2, x*3, ("V","min","V","V")),
                "earth_bank": (D(150)/x, 150*y/x, ("A","本","Ω","Ω")),
                "interrupt": (1000*x/y, (10*y-x)*1000/y, ("V","mΩ","A","A")),
                "motor_trunk": (x+x/4, y+x*D("1.25"), ("A","A","A","A")),
                "branch_span": (x*D(".35"), y-x*D(".35"), ("A","A","A","A")),
                "insulation": (x*D("1e-6")/(y*D("1e-6")), D("2.5")*x/y, ("V","μA","MΩ","倍")),
            }[kind]
            assert (u,v) == units[:2]
            assert p["answer_index"] == pos
            for field, result, unit in zip((p,q),(a,b),units[2:]):
                assert f"[{unit}]" in field["stem"]
                i = field["answer_index"]
                factors = [1,D(".8"),D(".6"),D(".5"),D(".4")][:i+1]+[D("1.25"),D("1.5"),2,D("2.5")][:4-i]
                assert [c["text"] for c in field["choices"]] == [label(r*result) for r in sorted(factors)]
                assert field["choices"][i]["text"] == label(result)
                assert field["explanation2way"]["detailed"]["steps"][-1]["math"].endswith(label(result)+" "+unit)
    assert len(seen) == 35
    for attr in ("locator","version","excerpt"):
        invalid = {kind: {**FORMULA_FIXTURES[kind], attr:"changed"}}
        with pytest.raises(ValueError):
            diagrams.facility(kind, 0, invalid, DATE)
