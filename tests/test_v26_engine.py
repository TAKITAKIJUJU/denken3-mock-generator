"""Public statutory headings and synthetic fixtures only, never a learner bank."""
import json
from xml.etree import ElementTree as ET

import pytest
import sympy as sp

from denken3.engine_foundation.v26 import diagrams as fig, knowledge as kn, route
from denken3.engine_foundation.v26.assembly import assemble
from denken3.engine_foundation.v26.numeric import check_chain, comparison
from denken3.engine_foundation.v26.trends import summarize

DATE = "2026-04-01"
# e-Gov, 339AC0000000170_20250606_505AC0000000044, main provisions.
HEADINGS = {3: "事業の許可", 39: "事業用電気工作物の維持", 40: "技術基準適合命令",
            41: "費用の負担等", 42: "保安規程", 43: "主任技術者", 44: "主任技術者免状",
            51: "使用前安全管理検査", 57: "調査の義務"}
DOMAINS = ("hydro", "thermal", "substation", "transmission", "distribution", "protection")


def source(excerpt, kind="principle", locator="unit test"):
    return dict(kind=kind, publication="電気事業法" if kind == "statute" else "fixture",
                version="339AC0000000170_20250606_505AC0000000044" if kind == "statute" else "fixture",
                as_of=DATE, locator=locator, scope="表題または定義式のみ", excerpt=excerpt,
                status="verified", reviewer="test-fixture")


def samples(subject):
    registry, drafts = {}, []
    for i, (article, heading) in enumerate([*HEADINGS.items(), (15, "1.5")]):
        key = f"sample{i}"
        labels = list(HEADINGS.values())
        domain = "statutes"
        contexts = ["一般送配電事業の開始", "事業用電気工作物の適合状態の保持", "修理・改造等の命令",
                    "他者の物件設置によって必要となる措置の支出", "工事、維持及び運用の保安を定める規程",
                    "保安の監督を担う者の選任", "電気・ダム水路等の資格の種類", "届出工事を経た設備の使用前の確認",
                    "一般用設備の調査", "耐圧"]
        stem = f"{contexts[i]}に関する電気事業法第{article}条の見出しを選べ。"
        ref = source(f"第{article}条 {heading}", "statute", f"第{article}条")
        if i == 8 and subject == "law":
            domain = "technical_standards"
            heading = "150"
            labels = ["150", "300", "600", "100", "500"]
            stem = "高低圧混触時の遮断時間による緩和を用いない場合、B種接地抵抗の上限式の分子はどれか。"
            ref = source("B種 基本式 150/Ig", "interpretation", "表17-1")
        if i == 9 and subject == "law":
            # Existing law_facility.dielectric profile, METI table 15-1.
            domain = "technical_standards"
            labels = ["1.5", "1.1", "1.3", "1.8", "2.2"]
            stem = "解釈第15条の表15-1で交流高圧架空電路の試験電圧の通常の倍率（　）を選べ。"
            ref = source("交流高圧架空電路 1.5", "interpretation", "表15-1")
        if subject == "power":
            domain = DOMAINS[i % 6]
            labels = [heading, "P1", "P2", "P3", "P4"]
            stem = f"{domain} {chr(65+i)*10} の定義を選べ。"
            ref = source(heading)
        facts = [dict(id=f"x{j}", text=label, truth=label == heading,
                      support=heading, reason=f"{ref['locator']}の該当語は{heading}であり、{label}との一致を調べる")
                 for j, label in enumerate(labels)]
        card = kn.Card(id=key, subject=subject, topic=key, domain=domain, stems=[stem],
                       mode="fill" if i == 9 and subject == "law" else "correct",
                       source=ref, facts=facts, minutes=3 if i < 5 else 4,
                       difficulty="basic" if i < 5 else "stretch" if i == 6 else "standard")
        registry[key] = card.model_dump()
        ids = [f.id for f in card.facts if not f.truth][:4]
        ids.insert(i%5, next(f.id for f in card.facts if f.truth))
        drafts.append(kn.compose(card, dict(stem_index=0, ordered_ids=ids, answer_index=i%5)))
    return registry, drafts


def law(seed=42):
    registry, drafts = samples("law")
    return route.generate("law", seed=seed, as_of=DATE, registry=registry, drafts=drafts,
                          formulas={k: source(v) for k, v in fig.FORMULAS.items()})


@pytest.mark.parametrize("seed", [0, 3, 8, 9, 10, 42])
def test_law_route(seed):
    form = law(seed)
    assert form["time_minutes"] == 65 and form["approval"] is False
    majors = form["majors"]
    assert [p["points"] for g in majors for p in g["parts"]] == [6]*10+[6, 7, 6, 7, 7, 7]
    assert all(g["evidence"] and g["source_type"] == "knowledge" for g in majors[:10])
    assert all(g["dependency"]["rounded_verified"] for g in majors[10:])
    assert form["scored_routes"][0]["points"] == 100
    assert 48 <= form["scored_routes"][0]["estimated_minutes"] <= 60
    assert all(g["difficulty"] == "basic" for g in majors[:3])
    assert any(g["difficulty"] == "stretch" for g in majors[3:7])
    assert any(g["difficulty"] == "basic" for g in majors[7:10])


def test_hold_constraints():
    pool = law()["majors"]
    for g in pool[-3:]:
        g["family"] = "opamp_" + g["family"]
    with pytest.raises(ValueError, match="INFEASIBLE"):
        assemble("law", pool)
    for g in pool[-3:]:
        g["family"] = g["topic"]
        g["minutes"] = 12
    with pytest.raises(ValueError, match="INFEASIBLE"):
        assemble("law", pool)


@pytest.mark.parametrize("field", ["reason", "truth", "fact", "text", "stem", "answer_index",
                                    "extra", "stale", "duplicate", "unsupported", "date"])
def test_strict_knowledge(field):
    registry, rows = samples("law")
    row = rows[0]
    if field == "stale":
        registry[row["card"]]["source"]["version"] = "other"
    elif field == "duplicate":
        registry[row["card"]]["facts"][2]["text"] = " 事業の許可。"
    elif field == "unsupported":
        registry[row["card"]]["facts"][0]["support"] = "nonexistent"
    elif field in {"reason", "truth", "fact", "text"}:
        row["options"][1][field] = {"reason": None, "truth": True, "fact": "x0", "text": "?"}[field]
    elif field != "date":
        row[field] = 1
    with pytest.raises(ValueError):
        kn.validate(row, registry, as_of=DATE if field != "date" else "2027-01-01")


def test_numeric():
    a = sp.Rational(1, 3)
    for factor in (100, 101):
        labels = ["33.33", "33.00", "31", "50", "60"]
        with pytest.raises(ValueError):
            check_chain(a, "0.33", lambda v: v*factor, 100*a, labels, 0)
    with pytest.raises(ValueError):
        comparison((2, 3), lambda x: x, lambda x: x+1, 1)
    with pytest.raises(ValueError):
        comparison((2, 2), lambda x: x, lambda x: x, 1)


def test_svg_reads():
    for subject, kinds in fig.A.items():
        for k in kinds:
            p = fig.reading(subject, k, 2)["parts"][0]
            assert len(p["choices"]) == 5 and ET.fromstring(p["svg"]) is not None
            assert p["svg"] != fig.svg(k, 5)
            if k == "transient":
                assert f'{fig._values(p["svg"])["tau"]} ms' not in p["stem"]
            else:
                assert all(f"{x} " not in p["stem"] for x in fig._values(p["svg"]).values())


def test_holdout():
    r = dict(subject="law", year=2025, period="first", question_no=2, section="A",
             official=True, kind="K", has_figure=False)
    other = dict(r, year=2026, kind="C", has_figure=True)
    train = summarize([r])
    split = summarize([r, other], {2026})
    assert train.calibration == split.calibration
    assert split.holdout["law", "opening"].ratios()["figures"] == 1
    for rows in ([r, r], [dict(r, official=False)], [dict(r, kind="U")]):
        with pytest.raises(ValueError):
            summarize(rows)


@pytest.mark.parametrize("subject", ["power", "theory"])
def test_original_pool_integration(subject):
    registry, drafts = samples("power") if subject == "power" else ({}, [])
    form = route.generate(subject, seed=20261221, as_of=DATE, registry=registry, drafts=drafts)
    assert form["time_minutes"] == 90
    assert len(form["scored_routes"]) == (2 if subject == "theory" else 1)
    assert all(67 <= r["estimated_minutes"] <= 85 and r["points"] == 100 for r in form["scored_routes"])
    assert all(g["dependency"]["rounded_verified"] for g in form["majors"][14:])
    assert route.calculation_rows(form)
    if subject == "theory":
        assert form["majors"][16]["domain"] != form["majors"][17]["domain"]
        assert any(p.get("svg") for g in form["majors"][:14] for p in g["parts"])
    if subject == "power":
        assert sum(g["source_type"] == "knowledge" for g in form["majors"]) == 10
        assert sum(bool(g["parts"][0].get("svg")) for g in form["majors"][:14]) >= 3


def test_written_ledger_join():
    from denken3.engine_foundation.v26.trends import written_rows
    split = summarize(written_rows({("power", "20260322", 1): True,
                                    ("power", "20260830", 2): False}), {2026})
    assert split.calibration["power", "A"].knowledge == 1
    assert split.holdout["power", "A"].calculations == 1


def test_adjacent_and_topic_cap():
    pool = law()["majors"]
    pool[-1]["topic"] = pool[-2]["topic"] = "shared"
    form = assemble("law", pool)
    assert [g["topic"] == "shared" for g in form["majors"][-3:]] == [True, False, True]
    pool[-3]["topic"] = "shared"
    with pytest.raises(ValueError, match="INFEASIBLE"):
        assemble("law", pool)


def test_wrong_or_unverified_source():
    registry, rows = samples("law")
    registry[rows[0]["card"]]["source"]["status"] = "pending"
    with pytest.raises(ValueError):
        kn.validate(rows[0], registry, as_of=DATE)
    with pytest.raises(ValueError, match="formula"):
        fig.facility("network", 4, {"network":source("wrong")}, DATE)


def test_holdout_never_changes_selection():
    from denken3.engine_foundation.v26.trends import evaluate_holdout
    row = dict(subject="law", period="second", year=2024, question_no=3,
               section="A", kind="K", official=True, has_figure=False)
    baseline = law()["majors"]
    left, right = [summarize([row, dict(row, year=2025, kind=k)], {2025}) for k in ("C", "K")]
    first = assemble("law", baseline, trends=left)
    assert first == assemble("law", baseline, trends=right)
    assert evaluate_holdout(first, left)["A"]["delta"]["knowledge"] == 1
    assert evaluate_holdout(first, right)["A"]["delta"]["knowledge"] == 0


def test_nb09_calculation_roundtrip():
    from denken3.engine_foundation.v26.pipeline import Calculation, rewrites

    form = law()
    rows = route.calculation_rows(form)
    assert len(rows) == 6 and all(set(r) == {"id", "subject", "stem"} for r in rows)
    row = rows[0]

    def infer(stage, requests):
        if stage == "rewrite":
            return [json.dumps(dict(stem=row["stem"].replace("を選べ。", "はどれか。")))]
        return [json.dumps(dict(numbers=True, units=True, conditions=True, target=True, natural=True))]

    patch = rewrites([Calculation.model_validate(row)], infer)[row["id"]]
    copy = route.preview_rewrites(form, [patch])
    assert route.calculation_rows(form)[0] == row
    assert copy["status"] == "wording_review_only" and not copy["approval"]
    assert route.calculation_rows(copy)[0]["stem"] == patch["stem"]
    for bad in ([patch, patch], [dict(patch, stem="20 kV")], [dict(patch, original_hash="stale")]):
        with pytest.raises(ValueError):
            route.preview_rewrites(form, bad)
