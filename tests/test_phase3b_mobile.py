"""P3B-12: inspect only standalone synthetic review papers in isolated Chromium."""
import shutil

from playwright.sync_api import sync_playwright

from denken3.phase3b import Request, SHAPE, _payload
from denken3.phase3_source import R7_POWER, R7_LAW


def test_phase3b_complete_synthetic_review_papers_mobile():
    plates = {
        scope: _payload(Request(scope=scope, seed=0, request=f"phase3b-mobile-{scope}"), None)[0]
        for scope in SHAPE
    }
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            for width in (320, 390, 412):
                page = browser.new_page(viewport={"width": width, "height": 844}, is_mobile=True, has_touch=True)
                requests, failures = [], []
                page.on("request", lambda event: requests.append(event.url))
                page.on("pageerror", lambda event: failures.append(str(event)))
                for scope, pair in plates.items():
                    major, targets, _ = SHAPE[scope]
                    profile = (R7_POWER if scope == "power" else R7_LAW).profile
                    expected_targets = [1] * len(profile.a) + [2] * len(profile.required_b)
                    for html in pair.values():
                        page.set_content(html)
                        assert page.locator("section").count() == major
                        assert page.locator("section ol, section table").count() == targets
                        assert page.locator("section").evaluate_all(
                            "nodes => nodes.map(n => n.querySelectorAll('ol, table').length)"
                        ) == expected_targets
                        assert page.locator("section ol, section table").evaluate_all(
                            "nodes => nodes.every(n => n.tagName === 'OL' ? n.querySelectorAll(':scope > li').length === 5 : n.querySelectorAll('tbody tr').length === 5)"
                        )
                        assert page.locator("section svg").count() > 0
                        assert page.locator("script, input, iframe, [data-answer], [data-correct]").count() == 0
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        page.add_style_tag(content="html {font-size: 200%}")
                        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                        assert not requests and not failures
                page.close()
        finally:
            browser.close()
