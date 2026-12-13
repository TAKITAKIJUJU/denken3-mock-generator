"""Test the newly generated, answer-free C review plates in a local browser."""
import shutil

import pytest
from playwright.sync_api import sync_playwright

from denken3.phase3_c import PROFILES, review_pack, stage_frame


@pytest.fixture(scope="module")
def plates():
    return tuple(review_pack(name, stage_frame(name))[0] for name in PROFILES)


def test_phase3_blind_plates_android_widths(plates):
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            for width in (320,390,412):
                page=browser.new_page(viewport={"width":width,"height":840},is_mobile=True,has_touch=True)
                leaks=[]
                page.on("request",lambda r:leaks.append(r.url))
                for html in plates:
                    page.set_content(html)
                    assert page.locator("section").count()==18
                    assert page.locator("section ol, section table").count()==22
                    assert page.locator("section svg").count()>0
                    assert page.locator("script, input, iframe, [data-answer], [data-correct]").count()==0
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                    assert not leaks
                page.close()
        finally:
            browser.close()
