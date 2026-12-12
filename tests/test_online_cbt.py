"""Mobile browser acceptance against local Workers, D1 and R2."""

from pathlib import Path
import shutil
import subprocess
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import pytest
from playwright.sync_api import expect, sync_playwright

from denken3.personal_web import _page


ROOT = Path(__file__).resolve().parents[1]
SITE = "https://cbt.tshr-admin.com"


@pytest.mark.parametrize("width", [320, 412])
def test_online_cbt_mobile(width, tmp_path):
    if not shutil.which("node") or not (ROOT / "online/node_modules/miniflare").is_dir():
        pytest.skip("install the locked online test dependencies with npm ci --prefix online")
    html, policy = _page()
    (tmp_path / "index.html").write_bytes(html)
    (tmp_path / "csp.txt").write_text(policy)
    proc = subprocess.Popen(
        ["node", "online/mobile-fixture.mjs", str(tmp_path)], cwd=ROOT,
        stdout=subprocess.PIPE, text=True,
    )
    try:
        port = int(proc.stdout.readline())

        def proxy(route):
            request = route.request
            headers = dict(request.headers)
            headers["fixture-owner"] = "true"
            target = f"http://127.0.0.1:{port}" + request.url[len(SITE):]
            try:
                result = urlopen(Request(target, data=request.post_data_buffer, headers=headers,
                                         method=request.method), timeout=10)
            except HTTPError as exc:
                result = exc
            with result:
                route.fulfill(status=result.code, headers=dict(result.headers), body=result.read())

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=shutil.which("chromium"))

            def new_page():
                context = browser.new_context(viewport={"width":width,"height":844}, is_mobile=True, has_touch=True)
                context.route(SITE + "/**", proxy)
                page = context.new_page()
                page.goto(SITE)
                return context, page

            def press(page, name):
                page.get_by_role("button", name=name, exact=True).click()

            context, page = new_page()
            press(page, "理論 合成CBT 開始")
            press(page, "開始する")
            expect(page.locator("#question-heading")).to_have_text("問1")
            expect(page.locator(".review-details")).to_have_count(0)
            page.locator('input[value="3"]').first.check()
            expect(page.locator("#save-status")).to_have_text("保存済")
            context.close()

            context, page = new_page()
            press(page,"再開")
            expect(page.locator("input:checked")).to_have_count(1)
            press(page,"次へ")
            press(page,"このB問題を選ぶ")
            expect(page.locator("#save-status")).to_have_text("保存済")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            press(page,"問題一覧")
            press(page,"終了確認へ")
            press(page,"提出して採点")
            expect(page.locator(".result-score")).to_have_text("5 / 15点")
            press(page,"問題別に復習")
            expect(page.locator(".review-details")).to_have_count(2)
            context.close()
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=15)
