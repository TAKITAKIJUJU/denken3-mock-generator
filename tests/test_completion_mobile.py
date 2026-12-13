"""Exercise the integrated learner entry, not a client or database mock."""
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


@pytest.fixture(scope="module")
def completion_mobile(tmp_path_factory):
    directory = tmp_path_factory.mktemp("completion-mobile")
    html, csp = _page(public_online=True)
    (directory / "index.html").write_bytes(html)
    (directory / "csp.txt").write_text(csp)
    proc = subprocess.Popen(["node","online/mobile-fixture.mjs",str(directory),"completion"],
                            cwd=ROOT, stdout=subprocess.PIPE,text=True)
    try:
        yield int(proc.stdout.readline())
    finally:
        proc.terminate()
        proc.wait(timeout=15)


@pytest.mark.parametrize("width,subject,label,optional", [
    (320,"theory","理論",True),(390,"power","電力",False),(412,"law","法規",False),
])
def test_completion_browser_entry(completion_mobile,width,subject,label,optional):
    errors=[]
    traffic=[]
    forget_reply=False
    opener=build_opener(ProxyHandler({}))

    def relay(route):
        nonlocal forget_reply
        req=route.request
        if not req.url.startswith(SITE+"/"):
            errors.append("external request")
            route.abort()
            return
        path=req.url[len(SITE):]
        headers=req.all_headers()
        headers["x-completion-fixture-width"]=str(width)
        try:
            reply=opener.open(Request(f"http://127.0.0.1:{completion_mobile}"+path,
                data=req.post_data_buffer,headers=headers,method=req.method),timeout=20)
        except HTTPError as e:
            reply=e
        with reply:
            traffic.append((path,req.method,reply.code,req.post_data_json if req.method=="POST" else None))
            if forget_reply and (path,req.method)==("/api/jobs","POST"):
                forget_reply=False
                route.abort("internetdisconnected")
            else:
                route.fulfill(status=reply.code,headers=dict(reply.headers),body=reply.read())

    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which("chromium"))
        context=browser.new_context(viewport={"width":width,"height":844},is_mobile=True,
            has_touch=True,service_workers="block")
        context.route("**/*",relay)
        page=context.new_page()
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.set_default_timeout(12000)
        page.goto(SITE+"/mock")
        # No timer starts when requesting, refreshing, or opening a prepared course.
        team=page.locator("section.study-panel").filter(has_text="生成依頼と準備済み教材")
        team.get_by_label("生成する科目").select_option(subject)
        forget_reply=True
        team.get_by_role("button",name="生成を依頼",exact=True).tap()
        expect(team.get_by_role("status")).to_contain_text("同じ条件で再送")
        team.get_by_role("button",name="生成を依頼",exact=True).tap()
        expect(team).to_contain_text("依頼受付")
        requests=[row[-1] for row in traffic if row[:2]==("/api/jobs","POST")]
        assert len(requests)==2 and requests[0]==requests[1]
        expect(page.locator("#remaining")).to_have_count(0)
        page.reload()
        expect(team).to_contain_text("管理ランナーの処理待ち")
        listing=page.locator("section.home-section").filter(has_text="固定模試")
        listing.get_by_role("button",name=label,exact=True).tap()
        listing.get_by_role("button",name=label+" C 合成模試 開始").tap()
        confirmation=page.get_by_role("dialog")
        expect(confirmation).to_be_visible()
        expect(page.locator("#remaining")).to_have_count(0)
        confirmation.get_by_role("button",name="開始する",exact=True).tap()
        expect(page.locator("#remaining")).to_be_visible()
        expect(page.locator("#study-nav")).to_be_hidden()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.locator(".choice input").first.check()
        expect(page.locator("#save-status")).to_have_text("保存済")
        page.reload()
        expect(page.locator("input:checked")).to_have_count(1)
        if width == 320:
            # Exercise the real foreground collector, bounded and not the CBT clock.
            page.bring_to_front()
            expect(page.locator("#remaining")).to_be_visible()
            page.wait_for_timeout(2200)
        if optional:
            page.get_by_role("button",name="問題一覧",exact=True).tap()
            page.locator(".jump-grid button").nth(17).tap()
            page.get_by_role("button",name="このB問題を選ぶ",exact=True).tap()
            expect(page.locator("#save-status")).to_have_text("保存済")
        page.get_by_role("button",name="問題一覧",exact=True).tap()
        page.get_by_role("button",name="終了確認へ",exact=True).tap()
        page.get_by_role("button",name="提出して採点",exact=True).tap()
        expect(page.locator(".result-score")).to_contain_text("100点")
        if width == 320:
            assert any(r[0] == "/api/activity" and r[2] == 200 for r in traffic)
        page.goto(SITE+"/history")
        review=page.locator("section.study-panel").filter(has_text="横断誤答復習")
        review.get_by_label("誤答の科目").select_option(subject)
        review.get_by_label("対象").select_option("unanswered")
        review.get_by_role("button",name="誤答を絞り込む").tap()
        review.get_by_role("button",name="該当問題を復習").first.tap()
        expect(page.locator(".review-details").first).to_be_visible()
        expect(page.locator("#study-nav")).to_be_hidden()
        page.goto(SITE+"/practice?subject="+subject+"#reinforce")
        reinforce=page.locator("#reinforce")
        expect(reinforce.get_by_label("弱点を調べる科目")).to_have_value(subject+"-pool-E")
        reinforce.get_by_role("button",name="弱点から編成を確認").tap()
        expect(reinforce.get_by_role("status")).to_contain_text("供給不足")
        if width == 320:
            # Establish genuine, graded weaknesses in this owner via the
            # browser's own origin. Then prepare and start via the UI only.
            page.evaluate("""async () => {
                for (let i=0;i<2;i++) {
                  const p=await api("plans",{poolId:"theory-pool-E",request:crypto.randomUUID(),
                    topic:"ac",size:6,policy:"random",seed:i});
                  const a=await api("start",{planId:p.planId,request:crypto.randomUUID()});
                  await api("submit",{id:a.id,selected:null,answers:{},flags:[],write_version:0});
                }
                await api("plans",{poolId:"theory-pool-B",request:crypto.randomUUID(),policy:"random",seed:1});
            }""")
            page.goto(SITE+"/history")
            expect(page.get_by_role("button",name="準備済み教材を開始").first).to_be_visible()
            expect(page.locator("#remaining")).to_have_count(0)
            page.goto(SITE+"/practice?subject=theory#reinforce")
            reinforce.get_by_label("弱点補強の出題方式").select_option("random")
            reinforce.get_by_role("button",name="弱点から編成を確認").tap()
            expect(page.get_by_role("dialog")).to_contain_text("部分演習")
            expect(page.locator("#remaining")).to_have_count(0)
            page.get_by_role("dialog").get_by_role("button",name="開始する",exact=True).tap()
            expect(page.locator("#remaining")).to_be_visible()
            expect(page.locator("#study-nav")).to_be_hidden()
        page.evaluate("document.documentElement.style.fontSize='200%'")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors
        context.close()
        browser.close()
