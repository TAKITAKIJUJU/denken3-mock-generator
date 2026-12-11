"""Final-polish regressions independent of the archived audit answers."""

from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright
import pytest

from denken3.theory.figures import composed_figure, rc_curves

GEOMETRY = (Path(__file__).parent / "browser/svg_geometry.js").read_text()


@pytest.fixture(scope="module")
def geometry():
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page()
        def inspect(svg):
            page.set_content(svg)
            return page.evaluate(GEOMETRY)
        yield inspect
        browser.close()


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
