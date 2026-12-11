from itertools import combinations
import json
import shutil

from playwright.sync_api import expect, sync_playwright
import pytest

from denken3.exam import ROOT, VerifiedItem, build
from denken3.job import generate, run
from denken3.models import Item
from denken3.verify import verify

URL = "https://phase0.invalid/exam"


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    directory = tmp_path_factory.mktemp("browser-fixture")
    job, out = directory / "job", directory / "out"
    generate(job)
    exam_id = run(job, out)["exam"]
    return (out / f"{exam_id}.html").read_text(), (out / f"{exam_id}-blind.html").read_text()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        yield browser
        browser.close()


def open_exam(browser, html, width, *, storage_blocked=False, clock=None):
    context = browser.new_context(offline=True, viewport={"width": width, "height": 850},
                                  is_mobile=True, has_touch=True)
    page = context.new_page()
    errors, external = [], []
    context.on("request", lambda request: external.append(request.url) if request.url != URL else None)
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.on("dialog", lambda dialog: (errors.append(dialog.type), dialog.dismiss()))
    if storage_blocked:
        page.add_init_script('Object.defineProperty(window, "localStorage", {get() {throw new DOMException("Blocked");}})')
    context.route(URL, lambda route: route.fulfill(body=html, content_type="text/html; charset=utf-8"))
    if clock is not None:
        page.clock.install(time=clock)
    page.goto(URL)
    assert not page.evaluate("navigator.onLine")
    return context, page, errors, external


def choose(page, data, good, *, skip=()):
    for index, id_ in enumerate(data["mandatory"] + data["optional"]):
        parts = data["items"][id_]
        page.locator("[data-jump]").nth(index).click()
        article = page.locator(f'[data-item="{id_}"]')
        expect(article).to_be_visible()
        for name, rule in parts.items():
            if (id_, name) in skip:
                continue
            options = article.locator(f'[data-part="{name}"] input')
            if good:
                choice = article.locator(f'[data-part="{name}"] input[value="{rule["answer"]}"]')
            else:
                choice = next(c for c in options.all() if c.get_attribute("value") != rule["answer"])
            choice.check()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if article.locator("svg").count():
            expect(article.locator("svg")).to_be_visible()
            assert article.locator("svg").bounding_box()["width"] <= width_of(page)


def width_of(page):
    return page.evaluate("innerWidth")


def grade(page, score, *, blank=None):
    page.get_by_role("button", name="採点する", exact=True).click()
    if blank is not None:
        expect(page.locator("#status")).to_have_text(f"未解答が {blank} 件あります。")
        page.get_by_role("button", name="未解答のまま採点").click()
    expect(page.locator("#score")).to_have_text(f"{score} / 100 点")


@pytest.mark.parametrize("width", [320, 360, 390, 412, 1024])
def test_mobile_scoring_and_restore(built, browser, width):
    context, page, errors, external = open_exam(browser, built[0], width)
    try:
        data = json.loads(page.locator("#exam-data").text_content())
        expect(page.locator("#review")).to_be_empty()
        page.get_by_role("button", name="採点する").click()
        expect(page.locator("#status")).to_contain_text("B候補を選んで")
        choose(page, data, True, skip={("dc-network", "current"), ("dc-network", "power")})
        page.locator("#selection").select_option("dc-network")
        page.locator("#selection").select_option("ac-loop")
        page.reload()
        expect(page.locator("#selection")).to_have_value("ac-loop")
        expect(page.locator('[data-item="dc-network"]')).to_be_visible()
        assert page.locator('[data-item="charge"] input:checked').count() == 1
        grade(page, 100)
        expect(page.locator("#review math mfrac")).to_be_visible()
        expect(page.locator("#review math mfrac msqrt")).to_be_visible()
        expect(page.locator("#review svg")).to_be_visible()
        expect(page.locator("#review [data-review-part]")).to_have_count(4)
        assert width_of(page) == width
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="同じ問題で再受験").click()
        expect(page.locator("input:checked")).to_have_count(0)
        choose(page, data, False)
        page.locator("#selection").select_option("dc-network")
        grade(page, 0)
        page.get_by_role("button", name="同じ問題で再受験").click()
        choose(page, data, True, skip={("charge", "main"), ("ac-loop", "current")})
        page.locator("#selection").select_option("ac-loop")
        grade(page, 50, blank=2)
        assert not errors and not external
        ids = page.locator("[id]").evaluate_all("nodes => nodes.map(n => n.id)")
        assert len(set(ids)) == len(ids)
    finally:
        context.close()


def test_storage_failure_and_unselected_candidate(built, browser):
    context, page, errors, external = open_exam(browser, built[0], 320, storage_blocked=True)
    try:
        data = json.loads(page.locator("#exam-data").text_content())
        choose(page, data, True)
        page.locator("#selection").select_option("ac-loop")
        page.locator("#selection").select_option("dc-network")
        grade(page, 100)
        expect(page.locator("#review [data-review-part]")).to_have_count(4)
        assert not errors and not external
    finally:
        context.close()


def test_blind_projection_excludes_private_fields(built, browser):
    with browser.new_context(offline=True) as context:
        page = context.new_page()
        page.set_content(built[1])
        assert page.locator("section").count() == 4
        assert page.locator("svg").count() == 2
        assert page.locator("script").count() == 0
        for private in ("negative-control", "exam-data", "solution", "misconception", "ac-loop", "choice-1"):
            assert private not in built[1]


def test_official_shape_synthetic_scoring_and_html_escape(browser):
    sample = Item.model_validate_json((ROOT / "fixtures/charge.json").read_bytes())
    rules = dict(id="synthetic-full", title="採点仕様の試験", total_points=100,
                 mandatory=[f"a-{n}" for n in range(1, 15)] + ["b-15", "b-16"],
                 select_one=["b-17", "b-18"])
    entries = {}
    for id_ in rules["mandatory"] + rules["select_one"]:
        a = id_.startswith("a")
        raw = sample.parts[0].model_dump()
        parts = [dict(raw, id="first", points=5)]
        if not a:
            parts.append(dict(raw, id="second", points=5))
        item = Item.model_validate(dict(sample.model_dump(), id=id_, family=id_, section="A" if a else "B",
                                        stem='<em>文字として表示</em>' if id_ == "a-1" else sample.stem,
                                        parts=parts))
        entries[id_] = VerifiedItem(item, verify(item, rules))
    _, html, _ = build(rules, entries)
    context, page, errors, external = open_exam(browser, html, 390)
    try:
        expect(page.locator("[data-item=a-1] p")).to_have_text("<em>文字として表示</em>")
        expect(page.locator("[data-item=a-1] em")).to_have_count(0)
        data = json.loads(page.locator("#exam-data").text_content())
        choose(page, data, True)
        page.locator("#selection").select_option("b-17")
        page.locator("#selection").select_option("b-18")
        grade(page, 100)
        expect(page.locator("#review [data-review-part]")).to_have_count(20)
        assert not errors and not external
    finally:
        context.close()


def test_numeric_options_are_identical_in_exam_and_blind_pack(tmp_path, browser):
    from denken3.choices import shown_number
    from denken3.job import save_json

    job, out = tmp_path / "job", tmp_path / "output"
    generate(job)
    staged = job / "staging" / "dc-network.json"
    item = Item.model_validate_json(staged.read_bytes())
    part = item.parts[0]
    correct = next(c for c in part.choices if c.id == part.answer)
    correct.value = str(int(correct.value) * 1000)
    correct.unit = "mA"
    save_json(staged, item.model_dump())
    exam_id = run(job, out)["exam"]
    context, page, errors, external = open_exam(browser, (out / f"{exam_id}.html").read_text(), 320)
    try:
        blind = context.new_page()
        blind.set_content((out / f"{exam_id}-blind.html").read_text())
        for item_index, item_id in ((2, "ac-loop"), (3, "dc-network")):
            item = Item.model_validate_json((job / "staging" / f"{item_id}.json").read_bytes())
            page.locator("[data-jump]").nth(item_index).click()
            for part_index, part in enumerate(item.parts):
                expected = [f"{shown_number(c, part.places)} {c.unit}" for c in part.choices]
                labels = page.locator(f'[data-item="{item_id}"] fieldset').nth(part_index).locator("label")
                assert [text.strip() for text in labels.all_inner_texts()] == expected
                assert blind.locator("section").nth(item_index).locator("ol").nth(part_index).locator("li").all_inner_texts() == expected
        assert not errors and not external
    finally:
        context.close()


@pytest.mark.parametrize("width", [320, 412])
def test_orthogonal_labels_and_b_numbering_in_html(built, browser, width):
    context, page, errors, external = open_exam(browser, built[0], width)
    try:
        for index, item in ((2, "ac-loop"), (3, "dc-network")):
            page.locator("[data-jump]").nth(index).click()
            article = page.locator(f'[data-item="{item}"]')
            expect(article.locator("legend").first).to_contain_text("(a)")
            expect(article.locator("legend").last).to_contain_text("(b)")
            limits = article.locator("svg").bounding_box()
            labels = article.locator("svg text")
            rects = {t.text_content().split()[0]: t.bounding_box() for t in labels.all()}
            assert set(rects) == ({"V1", "R1", "L1"} if index == 2 else {"V1", "R1", "R2", "R3", "R4"})
            for rect in rects.values():
                assert rect["height"] >= 8
                assert rect["x"] >= limits["x"] - 1
                assert rect["x"] + rect["width"] <= limits["x"] + limits["width"] + 1
            for a, b in combinations(rects.values(), 2):
                assert (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"]
                        or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])
            if item == "dc-network":
                assert rects["R3"]["x"] == pytest.approx(rects["R4"]["x"], abs=1)
                assert rects["R3"]["y"] < rects["R2"]["y"] < rects["R4"]["y"]
        blind = context.new_page()
        blind.set_content(built[1])
        expect(blind.locator("section").nth(2).get_by_text("(a)", exact=False)).to_be_visible()
        expect(blind.locator("section").nth(3).get_by_text("(b)", exact=False)).to_be_visible()
        assert not errors and not external
    finally:
        context.close()


@pytest.mark.parametrize("width", [320, 360, 390, 412])
def test_technical_session_marks_and_timeout(browser, width):
    from denken3.exam_session import technical_preview

    item = Item.model_validate_json((ROOT / "fixtures/charge.json").read_bytes())
    rules = dict(id="session-fixture", title="操作検証用", mandatory=["qa"], select_one=["xb", "yb"],
                 total_points=30)
    entries = {}
    for identifier in rules["mandatory"] + rules["select_one"]:
        parts = [item.parts[0].model_dump() | {"points": 10}]
        if identifier != "qa":
            parts.append(parts[0] | {"id": "second"})
        data = item.model_dump() | {"id": identifier, "family": identifier, "parts": parts,
                                    "section": "A" if identifier == "qa" else "B"}
        candidate = Item.model_validate(data)
        entries[identifier] = VerifiedItem(candidate, verify(candidate, rules))
    html = technical_preview(rules, entries, minutes=1)
    context, page, errors, external = open_exam(browser, html, width, clock=1760000000000)
    try:
        page.locator("html").evaluate("(root) => root.style.fontSize = '20px'")
        mark = page.locator("#practice-mark")
        assert mark.bounding_box()["height"] >= 44
        mark.tap()
        expect(mark).to_have_attribute("aria-pressed", "true")
        page.reload()
        expect(mark).to_have_attribute("aria-pressed", "true")
        page.locator("#selection").select_option("xb")
        expect(page.locator("#practice-unanswered")).to_contain_text("2(b)")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.clock.fast_forward(61000)
        expect(page.locator("#score")).to_have_text("0 / 30 点")
        expect(page.locator("#practice-history")).to_contain_text("1回")
        expect(page.locator("#review [data-review-part]")).to_have_count(3)
        page.locator("#retry").click()
        expect(mark).to_have_attribute("aria-pressed", "false")
        page.clock.fast_forward(61000)
        expect(page.locator("#practice-notice")).to_contain_text("Bが未選択")
        expect(page.locator("#practice-history")).to_contain_text("1回")
        assert not errors and not external
    finally:
        context.close()
