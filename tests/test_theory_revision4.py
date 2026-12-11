"""Final-polish regressions independent of the archived audit answers."""

from pathlib import Path
import json
import re
import shutil

from playwright.sync_api import sync_playwright
import pytest

from denken3.theory.figures import composed_figure, rc_curves

GEOMETRY = (Path(__file__).parent / "browser/svg_geometry.js").read_text()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        yield browser
        browser.close()


@pytest.fixture
def geometry(browser):
    page = browser.new_page()
    def inspect(svg):
        page.set_content(svg)
        return page.evaluate(GEOMETRY)
    yield inspect
    page.close()


@pytest.mark.parametrize("name,data,expected", [
    ("diode-bias-transfer", {"r": "3", "e": "5"}, "clip"),
    ("transistor-load-line", {"v": "5", "r": "2", "i": "15"}, "clip"),
    ("magnetic-force", {}, "text crosses stroke"),
])
def test_detects_archived_svg_defect(geometry, name, data, expected):
    assert any(expected in flag for flag in geometry(composed_figure(name, data)))
    assert not any(expected in flag for flag in geometry(composed_figure(name, data, revision=4)))


def test_detects_archived_plot_label_collision(geometry):
    assert any("text crosses stroke" in flag for flag in geometry(rc_curves("ア", "イ")))
    assert not geometry(rc_curves("ア", "イ", revision=4))


@pytest.mark.parametrize("seed", (20250831, 731, 2671))
def test_revision4_pack_is_locally_verified_and_blind(tmp_path, seed, browser):
    from denken3.theory.fixed import prepare
    from denken3.theory.release import load_items

    summary = prepare(tmp_path, seed=seed, revision=4)
    assert summary["local_outcomes"] == {"audit_pending": 18}
    assert summary["shape"] == {"A": 14, "mandatory_B": 2, "optional_B": 2, "select": 1, "maximum": 100}
    assert len(summary["topic_counts"]) == 9 and not summary["near_pairs"]
    items = load_items(tmp_path)
    assert sum(len(item.parts) for item in items.values()) == 22
    assert all(part.explanation and all(choice.rationale for choice in part.choices)
               for item in items.values() for part in item.parts)
    html = (tmp_path / "blind.html").read_text()
    manifest = json.loads((tmp_path / "review-workspace.json").read_text())
    hashes = re.findall(r"<code>([0-9a-f]{64})</code>", html)
    assert len(set(hashes)) == 18
    assert hashes == [entry["audit_sha256"] for entry in manifest["inputs"]]
    assert not {"solution_figure", "expected", "rationale", "review-workspace"} & set(
        re.findall(r'\b[a-z_][a-z_-]*\b', html)
    )
    for width, enlarged in ((320, False), (360, False), (390, False), (412, False), (360, True)):
        page = browser.new_page(viewport={"width": width, "height": 810})
        requests = []
        page.on("request", lambda request: requests.append(request.url))
        page.set_content(html)
        if enlarged:
            page.locator("html").evaluate("(root) => root.style.fontSize = '20px'")
        assert page.locator("section").count() == 18
        assert page.locator("section ol > li, section tbody > tr").count() == 110
        assert page.locator("math").count() == 5
        assert page.locator("mfrac").count() == 4
        assert not page.locator("script, #exam-data").count()
        assert page.locator("html").evaluate("(root) => root.scrollWidth") <= width
        assert page.evaluate(GEOMETRY) == []
        assert not requests
        page.close()
