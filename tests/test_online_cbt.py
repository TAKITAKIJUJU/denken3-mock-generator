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
    exercise_mobile(width, tmp_path)


@pytest.mark.parametrize("width,selection", [(w, b) for w in (320, 390, 412) for b in (17, 18)])
def test_phase1_mobile(width, selection, tmp_path):
    exercise_mobile(width, tmp_path, selection)


def exercise_mobile(width, tmp_path, selection=None):
    if not shutil.which("node") or not (ROOT / "online/node_modules/miniflare").is_dir():
        pytest.skip("install the locked online test dependencies with npm ci --prefix online")
    html, policy = _page(public_online=True)
    (tmp_path / "index.html").write_bytes(html)
    (tmp_path / "csp.txt").write_text(policy)
    proc = subprocess.Popen(
        ["node", "online/mobile-fixture.mjs", str(tmp_path), "empty" if selection == "empty" else "phase1" if selection else "legacy"], cwd=ROOT,
        stdout=subprocess.PIPE, text=True,
    )
    try:
        port = int(proc.stdout.readline())

        def proxy(route):
            request = route.request
            headers = request.all_headers()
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

            def new_page(storage=None):
                context = browser.new_context(viewport={"width":width,"height":844}, is_mobile=True, has_touch=True, storage_state=storage)
                context.route(SITE + "/**", proxy)
                page = context.new_page()
                page.goto(SITE)
                return context, page

            def press(page, name):
                page.get_by_role("button", name=name, exact=True).click()

            context, page = new_page()
            if selection == "empty":
                expect(page.get_by_text("現在、受験できる教材は登録されていません。")).to_be_visible()
                expect(page.locator(".course-row")).to_have_count(0)
                browser.close()
                return
            if selection:
                page.set_default_timeout(8000)
                with page.expect_response("**/api/plans") as plan, page.expect_response("**/api/viewed") as seen:
                    press(page, "理論 合成模試 開始")
                    press(page, "開始する")
                assert plan.value.ok and seen.value.ok
                assert plan.value.json()["graded"] == 20
                for n in range(1, selection + 1):
                    expect(page.locator("#question-heading")).to_have_text(f"問{n}")
                    if n == selection:
                        press(page, "このB問題を選ぶ")
                    if n <= 16 or n == selection:
                        for j in range(1 if n <= 14 else 2):
                            value = (n - 1 + j) % 5 + 1
                            page.locator(f'input[name="{n}.{j+1}"][value="{value}"]').check()
                            expect(page.locator("#save-status")).to_have_text("保存済")
                    if n == 1:
                        press(page, "メニュー")
                        press(page, "保存して中断")
                        press(page, "保存して一覧へ")
                        page.reload()
                        press(page, "再開")
                        expect(page.locator("input:checked")).to_have_count(1)
                    if n != selection:
                        press(page, "次へ")
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                press(page, "問題一覧")
                page.get_by_role("dialog", name="問題一覧").get_by_role("button", name="終了確認へ", exact=True).tap()
                press(page, "提出して採点")
                expect(page.locator(".result-score")).to_have_text("100 / 100点")
                press(page, "問題別に復習")
                expect(page.locator(".review-details").first).to_be_visible()
                press(page, "受験一覧・履歴へ")
                expect(page.get_by_text("100 / 100点", exact=False).first).to_be_visible()
                context.close()
                browser.close()
                return
            press(page, "理論 合成CBT 開始")
            press(page, "開始する")
            expect(page.locator("#question-heading")).to_have_text("問1")
            expect(page.locator(".review-details")).to_have_count(0)
            page.locator('input[value="3"]').first.check()
            expect(page.locator("#save-status")).to_have_text("保存済")
            press(page,"メニュー")
            press(page,"保存して中断")
            press(page,"保存して一覧へ")
            press(page,"履歴の復旧コード")
            field = page.get_by_label("復旧コード",exact=True)
            expect(field).not_to_have_value("")
            code = field.input_value()
            context.close()

            context, page = new_page()
            expect(page.get_by_role("button",name="再開",exact=True)).to_have_count(0)
            press(page,"復旧コードから履歴を開く")
            page.get_by_label("控えた復旧コード").fill(code)
            press(page,"履歴を開く")
            press(page,"再開")
            expect(page.locator("input:checked")).to_have_count(1)
            press(page,"次へ")
            press(page,"このB問題を選ぶ")
            expect(page.locator("#save-status")).to_have_text("保存済")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            press(page,"問題一覧")
            page.get_by_role("dialog", name="問題一覧").get_by_role("button", name="終了確認へ", exact=True).tap()
            press(page,"提出して採点")
            expect(page.locator(".result-score")).to_have_text("5 / 15点")
            press(page,"問題別に復習")
            expect(page.locator("#question-heading")).to_have_text("問1")
            expect(page.locator(".review-details")).to_have_count(1)
            press(page,"次へ")
            expect(page.locator("#question-heading")).to_have_text("問2")
            expect(page.locator(".review-details")).to_have_count(2)
            press(page,"次へ")
            expect(page.locator("#question-heading")).to_have_text("問3")
            expect(page.locator(".review-details")).to_have_count(0)
            context.close()
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=15)


def test_empty_online_bank(tmp_path):
    exercise_mobile(390, tmp_path, "empty")
