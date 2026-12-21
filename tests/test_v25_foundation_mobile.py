"""360 CSS px overflow guard on actual application markup with an empty synthetic catalog."""
import os
import shutil

from playwright.sync_api import sync_playwright

from denken3.personal_web import _page


def metrics(page):
    return page.evaluate("""() => {
                    const root = document.documentElement, w = root.clientWidth;
                    const visible = [...document.querySelectorAll(".picker button, .picker select")]
                        .filter(el => el.getClientRects().length > 0);
                    return {
                      width: w, portrait: matchMedia("(orientation: portrait)").matches,
                      content: Math.max(document.body.scrollWidth, root.scrollWidth),
                      background: getComputedStyle(document.body).backgroundColor,
                      controls: visible.length, outside: visible.filter(el => {
                        const r=el.getBoundingClientRect();
                        return r.width<1 || r.left < -0.5 || r.right > w+0.5;
                      }).map(el => el.tagName)
                    };
                }""")


def test_v25_portrait_layout():
    html, policy = _page(public_online=True, unified_entry=True, production=True)
    origin = "https://mobile-smoke.invalid"
    unexpected = []
    errors = []

    def serve(route):
        url = route.request.url
        if route.request.method == "GET" and url == origin + "/":
            route.fulfill(content_type="text/html; charset=utf-8", body=html,
                          headers={"Content-Security-Policy": policy})
        elif route.request.method == "GET" and url == origin + "/api/courses":
            route.fulfill(json={"courses": [], "history": [], "assembly": {}, "personal": True},
                          headers={"X-CBT-View-Scope": "entitled"})
        else:
            if not url.startswith(origin + "/"):
                unexpected.append(url)
            route.abort()

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            context = browser.new_context(viewport={"width": 360, "height": 780},
                                          device_scale_factor=1, is_mobile=True, has_touch=True,
                                          service_workers="block", color_scheme="light")
            context.route("**/*", serve)
            page = context.new_page()
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(origin + "/")
            for subject in ("電力", "法規"):
                page.get_by_role("button", name=subject, exact=True).click()
                page.get_by_role("button", name="分野別演習（計算分野特化）", exact=True).click()
                assert page.locator(".picker h3").inner_text() == subject + " ｜ 分野別演習（計算分野特化）"
                sizes = metrics(page)
                assert sizes["portrait"] and sizes["width"] == 360, sizes
                assert sizes["content"] <= sizes["width"], sizes
                assert sizes["background"] == "rgb(255, 255, 255)", sizes
                assert sizes["controls"] > 0 and not sizes["outside"], sizes
            assert not errors and not unexpected, (errors, unexpected)
            path = os.environ.get("V25_SMOKE_SCREENSHOT")
            if path:
                page.screenshot(path=path, animations="disabled")
            # A clipped root can hide an oversized interactive control; guard both metrics.
            page.locator(".picker button:visible").first.evaluate(
                "el => { el.style.setProperty('transition', 'none', 'important'); el.style.setProperty('transform', 'translateX(-640px)', 'important'); }")
            assert "BUTTON" in metrics(page)["outside"]
        finally:
            browser.close()
