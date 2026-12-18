"""Android-sized Playwright paths using the real shell and local isolated Worker."""
from pathlib import Path
import shutil
import subprocess
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import pytest
from playwright.sync_api import expect, sync_playwright

from denken3.personal_web import _page

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://cbt.tshr-admin.com"


@pytest.fixture()
def worker(tmp_path):
    if not shutil.which("node") or not (ROOT / "online/node_modules/miniflare").is_dir():
        pytest.skip("install the locked online test dependencies with npm ci --prefix online")
    html, policy = _page(public_online=True)
    (tmp_path / "index.html").write_bytes(html)
    (tmp_path / "csp.txt").write_text(policy)
    proc = subprocess.Popen(
        ["node", "online/mobile-fixture.mjs", str(tmp_path), "phase2"],
        cwd=ROOT, stdout=subprocess.PIPE, text=True,
    )
    try:
        yield int(proc.stdout.readline())
    finally:
        proc.terminate()
        proc.wait(timeout=15)


def press(page, name):
    page.get_by_role("button", name=name, exact=True).tap()


def fits(page):
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def submit(page):
    press(page, "問題一覧")
    page.get_by_role("dialog").get_by_role("button",name="終了確認へ",exact=True).tap()
    page.get_by_role("dialog").get_by_role("button",name="提出して採点",exact=True).tap()
    expect(page.locator(".result-score")).to_be_visible()
    expect(page.locator("#study-nav")).to_be_hidden()
    fits(page)


@pytest.mark.parametrize("width,choice", [(320, 17), (390, 18), (412, 17)])
def test_phase2_mobile_routes_and_analysis(worker, width, choice):
    failures = []
    lose_response = set()
    seen = []
    opener = build_opener(ProxyHandler({}))

    def proxy(route):
        req = route.request
        if not req.url.startswith(SITE + "/"):
            failures.append("unexpected external request")
            route.abort()
            return
        path = req.url[len(SITE):]
        target = f"http://127.0.0.1:{worker}" + path
        if path in ("/api/start", "/api/plans", "/api/save"):
            seen.append((path, req.post_data_json))
        try:
            response = opener.open(Request(target, data=req.post_data_buffer,
                                          headers=req.all_headers(), method=req.method), timeout=15)
        except HTTPError as exc:
            response = exc
        with response:
            if path in lose_response:
                # Drop the reply after commit, not the write before dispatch.
                lose_response.remove(path)
                route.abort("internetdisconnected")
            else:
                route.fulfill(status=response.code, headers=dict(response.headers), body=response.read())

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        context = browser.new_context(viewport={"width": width, "height": 844}, is_mobile=True,
                                      has_touch=True, service_workers="block")
        context.route("**/*", proxy)
        page = context.new_page()
        page.on("pageerror", lambda error: failures.append(str(error)))
        page.set_default_timeout(8000)
        page.goto(SITE)
        nav = page.locator("#study-nav")
        expect(nav.get_by_role("link")).to_have_count(5)
        expect(nav).to_be_visible()
        assert nav.locator("a").evaluate_all("els => els.every(a=>a.offsetHeight>=48 && a.offsetWidth>=48)")
        fits(page)

        def visit(label):
            nav.get_by_role("link", name=label, exact=True).tap()
            expect(nav.locator('[aria-current="page"]')).to_have_text(label)
            fits(page)

        visit("分析")
        expect(page.get_by_text("この条件に該当する採点済みデータはありません。")).to_be_visible()
        expect(page.locator("table")).to_have_count(0)
        visit("演習")
        page.get_by_label("主分野", exact=True).select_option("dc")
        page.get_by_label("希望大問数").select_option("8")
        page.locator("summary").tap()
        page.get_by_label("編成番号（任意）").fill("4294967296")
        press(page, "編成を確認")
        expect(page.get_by_text("半角整数", exact=False)).to_be_visible()
        assert not seen
        page.get_by_label("編成番号（任意）").fill("0")
        lose_response.add("/api/plans")
        press(page, "編成を確認")
        expect(page.get_by_text("編成結果を取得できません", exact=False)).to_be_visible()
        press(page, "編成を確認")
        dialog = page.get_by_role("dialog")
        expect(dialog).to_contain_text("7大問 · 7解答欄 · 35点")
        expect(dialog).to_contain_text("1大問不足")
        expect(dialog).to_contain_text("編成番号 0")
        assert len(seen) == 2 and seen[0] == seen[1]
        expect(page.locator("#remaining")).to_have_count(0)
        lose_response.add("/api/start")
        press(page, "開始する")
        press(page, "開始を再送")
        expect(page.locator("#remaining")).to_be_visible()
        assert len(seen) == 4 and seen[2] == seen[3]
        expect(nav).to_be_hidden()
        lose_response.add("/api/save")
        page.locator('.choice input').first.check()
        expect(page.locator("#save-status")).to_have_text("未保存")
        press(page, "保存を再試行")
        expect(page.locator("#save-status")).to_have_text("保存済")
        expect(page.locator("#message")).to_be_empty()
        assert len(seen) == 6 and seen[4] == seen[5]
        fits(page)
        page.reload()
        expect(page.locator("input:checked")).to_have_count(1)
        page.go_back()
        expect(nav).to_be_visible()
        visit("ホーム")
        press(page, "再開")
        expect(page.locator("input:checked")).to_have_count(1)
        submit(page)
        expect(page.locator(".result-score")).to_contain_text("/ 35点")
        press(page, "問題別に復習")
        expect(page.locator(".review-details").first).to_be_visible()
        expect(nav).to_be_hidden()
        press(page, "受験一覧・履歴へ")
        visit("模試")
        expect(page.get_by_role("button", name="理論 合成模試 開始")).to_be_enabled()
        pool = page.locator("section").filter(has_text="D オリジナル · 可変模試")
        pool.get_by_label("出題方式").select_option("unseen_strict")
        press(pool, "編成を確認")
        expect(pool.get_by_role("status")).to_contain_text("供給不足")
        pool.get_by_label("出題方式").select_option("unseen")
        press(pool, "編成を確認")
        expect(dialog).to_contain_text("18大問")
        expect(dialog).to_contain_text("既見 7")
        press(page, "開始する")
        expect(nav).to_be_hidden()
        press(page, "問題一覧")
        page.locator(".jump-grid button").nth(choice - 1).tap()
        press(page, "このB問題を選ぶ")
        expect(page.locator("#save-status")).to_have_text("保存済")
        submit(page)
        expect(page.locator(".result-score")).to_have_text("0 / 100点")
        press(page, "成績分析へ")
        expect(page.locator("table")).to_have_count(2)
        expect(page.locator("#app")).to_contain_text("学習活動時間 未計測")
        expect(page.locator("#app")).to_contain_text("除外2欄")
        expect(page.locator("#app")).to_contain_text("比較対象外")
        expect(page.locator("#app")).to_contain_text("直流回路 · 弱点候補")
        fits(page)
        page.get_by_label("形式", exact=True).select_option("E")
        page.get_by_label("期間", exact=True).select_option("30")
        page.get_by_label("副分野", exact=True).select_option("foundations")
        press(page, "絞り込む")
        expect(page.locator("table")).to_have_count(1)
        expect(page.locator("table")).to_contain_text("部分演習")
        page.get_by_role("link", name="直流回路を演習").tap()
        expect(page.get_by_label("主分野", exact=True)).to_have_value("dc")
        press(page, "編成を確認")
        expect(page.locator(".study-panel [role=status]")).to_contain_text("供給不足")
        page.get_by_label("出題方式").select_option("random")
        press(page, "編成を確認")
        expect(dialog).to_contain_text("既見 4")
        press(page, "閉じる")
        visit("履歴")
        expect(page.get_by_role("button", name="結果を表示")).to_have_count(2)
        expect(page.locator("#app")).to_contain_text("可変模試")
        expect(page.locator("#app")).to_contain_text("部分演習")
        expect(page.get_by_role("button", name="履歴の復旧コード", exact=True)).to_be_visible()
        assert not failures
        context.close()
        browser.close()
