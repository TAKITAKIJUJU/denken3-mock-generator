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
def completion_mobile(tmp_path_factory,request):
    directory = tmp_path_factory.mktemp("completion-mobile")
    html, csp = _page(public_online=True)
    (directory / "index.html").write_bytes(html)
    (directory / "csp.txt").write_text(csp)
    proc = subprocess.Popen(["node","online/mobile-fixture.mjs",str(directory),"completion",getattr(request, "param", "unsigned")],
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
        page.reload()
        expect(team.get_by_label("生成する科目")).to_have_value(subject)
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
        page.evaluate("document.documentElement.style.fontSize='200%'")
        math = page.locator(".choice figure").first
        expect(math.locator("math")).to_be_visible()
        assert math.evaluate("(e) => e.scrollWidth > e.clientWidth")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        media = page.get_by_role("button",name="問題図を拡大",exact=True)
        media.tap()
        zoom = page.get_by_role("dialog",name="問題図の拡大表示")
        expect(zoom.locator("svg")).to_be_visible()
        zoom.get_by_role("button",name="拡大",exact=True).tap()
        zoom.get_by_role("button",name="閉じる",exact=True).tap()
        expect(media).to_be_focused()
        expect(page.locator("article svg")).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.evaluate("document.documentElement.style.fontSize=''")
        page.locator(".choice input").first.check()
        expect(page.locator("#save-status")).to_have_text("保存済")
        page.reload()
        expect(page.locator("input:checked")).to_have_count(1)
        if width == 320:
            # Exercise the real foreground collector, bounded and not the CBT clock.
            page.bring_to_front()
            expect(page.locator("#remaining")).to_be_visible()
            page.wait_for_timeout(2200)
            # Control the observed gap, rather than depending on sub-second
            # desktop focus timing. The first sample after blur must skip it.
            page.evaluate("""() => {
                if (!document.hasFocus()) throw new Error("fixture must be foreground");
                window.dispatchEvent(new Event("blur"));
                activity.last -= 1100;
                activitySample();
                if (activity.length !== 0) throw new Error("counted a background interval");
                activity.last -= 1100;
                activitySample();
                if (activity.length < 1 || activity.length >= 2)
                    throw new Error("did not resume foreground measurement");
            }""")
        if optional:
            page.get_by_role("button",name="問題一覧",exact=True).tap()
            page.locator(".jump-grid button").nth(17).tap()
            page.get_by_role("button",name="このB問題を選ぶ",exact=True).tap()
            expect(page.locator("#save-status")).to_have_text("保存済")
        page.get_by_role("button",name="問題一覧",exact=True).tap()
        page.get_by_role("dialog").get_by_role("button",name="終了確認へ",exact=True).tap()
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


@pytest.mark.parametrize("completion_mobile", ["unsigned", "signed-multi"], indirect=True, scope="module")
@pytest.mark.parametrize("width,subject,label", [(390,"theory","理論"),(390,"power","電力"),(390,"law","法規")])
def test_all_completion_routes_from_screen(completion_mobile,width,subject,label):
    """Every path starts from visible controls; API traffic is observed, never used to seed an attempt."""
    errors, traffic = [], []
    opener = build_opener(ProxyHandler({}))
    subjects = ["theory", "power", "law"]
    index = subjects.index(subject)
    ip_slot = 50 + index * 10
    lose_save_reply = False
    lose_start_reply = False

    def relay(route):
        nonlocal lose_save_reply, lose_start_reply
        req = route.request
        if not req.url.startswith(SITE+"/"):
            errors.append("external request")
            return route.abort()
        path = req.url[len(SITE):]
        headers = req.all_headers()
        headers["x-completion-fixture-client"] = str(ip_slot)
        try:
            reply = opener.open(Request(f"http://127.0.0.1:{completion_mobile}"+path,
                data=req.post_data_buffer, headers=headers, method=req.method),timeout=20)
        except HTTPError as e:
            reply=e
        with reply:
            traffic.append((path, req.method, reply.code, req.post_data_json if req.method=="POST" else None))
            if lose_save_reply and (path,req.method)==("/api/save","POST"):
                lose_save_reply=False
                return route.abort("internetdisconnected")
            if lose_start_reply and (path,req.method)==("/api/start","POST"):
                lose_start_reply=False
                return route.abort("internetdisconnected")
            route.fulfill(status=reply.code,headers=dict(reply.headers),body=reply.read())

    modes = [("A","fixed"),("B","variable_mock"),("C","fixed"),("D","fixed"),
             ("D","variable_mock"),("E","topic_drill"),("F","weakness_drill")]
    full_counts = {"theory": (18,20), "power": (17,20), "law": (13,16)}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        context = browser.new_context(viewport={"width":width,"height":844}, is_mobile=True,
            has_touch=True,service_workers="block")
        context.route("**/*",relay)
        page = context.new_page()
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.set_default_timeout(12000)
        page.goto(SITE+"/")

        for n, (mode, form) in enumerate(modes):
            ip_slot = 50 + index * 10 + n  # Distinct synthetic clients for unrelated route tests.
            starts = sum(p=="/api/start" for p,*_ in traffic)
            if mode in ("E","F"):
                page.locator("#study-nav").get_by_role("link",name="演習",exact=True).tap()
            else:
                page.locator("#study-nav").get_by_role("link",name="模試",exact=True).tap()
            if form == "fixed":
                listing = page.locator("section.home-section").filter(has_text="固定模試")
                listing.get_by_role("button",name=label,exact=True).tap()
                expect(listing.get_by_role("button",name=label,exact=True)).to_have_attribute("aria-pressed","true")
                if mode=="A" and subject != "theory":
                    page.reload()
                    expect(listing.get_by_role("button",name=label,exact=True)).to_have_attribute("aria-pressed","true")
                listing.get_by_role("button",name=f"{label} {mode} 合成模試 開始").tap()
            elif mode == "F":
                reinforce = page.locator("#reinforce")
                reinforce.get_by_label("弱点を調べる科目").select_option(subject+"-pool-E")
                reinforce.get_by_label("弱点補強の出題方式").select_option("random")
                reinforce.get_by_role("button",name="弱点から編成を確認").tap()
            else:
                pool = page.locator("section.study-panel").filter(
                    has_text={"B":"B 過去問ランダム","D":"D オリジナル","E":"E 分野別演習"}[mode]).filter(
                    has_text=label+(" 隔離演習" if mode=="E" else " 隔離可変"))
                expect(pool.get_by_label("科目",exact=True)).to_have_value(subject)
                pool.get_by_label("出題方式").select_option("random")
                if mode == "E":
                    pool.get_by_label("希望大問数").select_option("8")
                pool.get_by_role("button",name="編成を確認",exact=True).tap()
            confirm = page.get_by_role("dialog")
            expect(confirm).to_be_visible()
            expect(page.locator("#remaining")).to_have_count(0)
            assert sum(p=="/api/start" for p,*_ in traffic) == starts
            if mode in ("E","F"):
                expect(confirm).to_contain_text("部分演習")
            if mode == "A":
                lose_start_reply=True
            confirm.get_by_role("button",name="開始する",exact=True).tap()
            if mode == "A":
                expect(page.get_by_role("dialog",name="受験状態を確認")).to_be_visible()
                page.get_by_role("button",name="開始を再送",exact=True).tap()
            expect(page.locator("#remaining")).to_be_visible()
            if mode == "A":
                sent = [body for path, method, code, body in traffic if (path, method)==("/api/start","POST")]
                assert len(sent) == 2 and sent[0] == sent[1]
            expect(page.locator(".cbt-title")).to_contain_text(label)
            assert sum(p=="/api/start" for p,*_ in traffic) == starts+(2 if mode=="A" else 1)
            assert not page.locator(".review-details").count()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

            # Leave an incorrect answer and other unanswered items; choose row 5 on
            # fixed questions, whose first correct option is deterministically 1.
            if mode=="A":
                # Let the server save, then lose the response and retry from the
                # visible save controls. No request IDs or state set by script.
                lose_save_reply=True
            radio = page.locator(".choice input").nth(4)
            radio.check()
            if mode=="A":
                expect(page.get_by_role("button",name="保存を再試行")).to_be_visible()
                page.get_by_role("button",name="保存を再試行").tap()
            expect(page.locator("#save-status")).to_have_text("保存済")
            if mode == "A":
                sent = [body for path, method, code, body in traffic if (path, method)==("/api/save","POST")]
                assert len(sent) == 2 and sent[0] == sent[1]
            page.reload()
            expect(page.locator(".choice input").nth(4)).to_be_checked()
            if mode == "C":
                # Browser history navigation, then resume from the visible row.
                page.go_back()
                expect(page.locator("#remaining")).to_have_count(0)
                page.locator("#study-nav").get_by_role("link",name="履歴").tap()
                page.get_by_role("button",name="再開",exact=True).tap()
                expect(page.locator(".choice input").nth(4)).to_be_checked()
            if mode not in ("E","F"):
                majors, graded = full_counts[subject]
                page.get_by_role("button",name="問題一覧",exact=True).tap()
                grid = page.locator(".jump-grid button")
                expect(grid).to_have_count(majors)
                last = (16 if n%2==0 else 17) if subject=="theory" else majors-1
                grid.nth(last).tap()
                if subject=="theory":
                    page.get_by_role("button",name="このB問題を選ぶ",exact=True).tap()
                    expect(page.locator("#save-status")).to_have_text("保存済")
                else:
                    expect(page.get_by_role("button",name="このB問題を選ぶ",exact=True)).to_have_count(0)
                expect(page.locator(".choice input")).to_have_count(10)
            page.get_by_role("button",name="問題一覧",exact=True).tap()
            page.get_by_role("dialog").get_by_role("button",name="終了確認へ",exact=True).tap()
            with page.expect_response("**/api/submit") as submitted:
                page.get_by_role("dialog").get_by_role("button",name="提出して採点",exact=True).tap()
            assert submitted.value.ok
            review_receipt = submitted.value.json()["review"]
            expect(page.get_by_role("heading",name="採点結果")).to_be_visible()
            if mode not in ("E","F"):
                expect(page.locator(".result-score")).to_contain_text("/ 100点")
                expect(page.locator(".result-stats div").filter(has_text="未回答")).to_have_text(f"未回答{graded-1}欄")
            else:
                assert not page.locator(".result-score").inner_text().endswith("/ 100点")
            if mode=="A":
                expect(page.locator(".result-stats div").filter(has_text="不正解")).to_have_text("不正解1欄")
            answer_only = any(part.get("answerOnly") for part in review_receipt.values())
            label_review = "答え合わせを見る" if answer_only else "問題別に復習"
            if answer_only:
                assert all(not part.get("lines") for part in review_receipt.values() if part.get("answerOnly"))
            page.get_by_role("button",name=label_review,exact=True).tap()
            expect(page.locator(".review-details").first).to_be_visible()
            if mode not in ("E","F"):
                page.get_by_role("button",name="復習一覧",exact=True).tap()
                page.get_by_role("dialog").locator(".jump-grid button").nth(1).tap()
                expect(page.locator("#question-heading")).to_have_text("問2")
                expect(page.locator(".review-summary").first).to_contain_text("未回答")
            page.get_by_role("button",name="受験一覧・履歴へ",exact=True).tap()
            row = page.locator("section.home-section").filter(has=page.get_by_role("heading",name="受験履歴",exact=True)).locator(".course-row").first
            expect(row).to_contain_text(label)
            expect(row).to_contain_text(mode+" ")
            expect(row).to_contain_text("固定模試" if form=="fixed" else "可変模試" if form=="variable_mock" else "部分演習")
            row.get_by_role("button",name="結果を表示",exact=True).tap()
            expect(page.get_by_role("heading",name="採点結果")).to_be_visible()
            page.get_by_role("button",name="成績分析へ",exact=True).tap()
            page.get_by_label("分析科目").select_option(subject)
            page.get_by_label("形式").select_option(mode)
            page.get_by_role("button",name="絞り込む",exact=True).tap()
            expect(page.get_by_role("heading",name="採点欄の集計")).to_be_visible()
            expect(page.get_by_label("分析科目")).to_have_value(subject)
            expect(page.get_by_label("形式")).to_have_value(mode)

        if subject == "theory":
            # The online shell cannot save a new selection while disconnected.
            # The public route still loads; an interrupted API read is retryable.
            def block_catalog(route): route.abort("internetdisconnected")
            page.route("**/api/courses",block_catalog)
            page.locator("#study-nav").get_by_role("link",name="模試",exact=True).tap()
            expect(page.get_by_text("一覧を取得できません。",exact=False)).to_be_visible()
            expect(page.get_by_role("heading",name="固定模試",exact=True)).to_have_count(0)
            page.unroute("**/api/courses",block_catalog)
            page.get_by_role("button",name="一覧を再取得",exact=True).tap()
            expect(page.get_by_role("heading",name="固定模試",exact=True)).to_be_visible()
        assert not errors
        assert all(code == 200 or code == 404 and path=="/favicon.ico" for path,_,code,_ in traffic), traffic
        context.close()
        browser.close()


@pytest.mark.parametrize("completion_mobile", ["signed-multi"], indirect=True, scope="module")
def test_mobile_rotation_and_lost_save_before_another_edit(completion_mobile):
    """Only acknowledge a lost write matching this tab; never promote another tab's work."""
    opener = build_opener(ProxyHandler({}))
    replies, errors = [], []
    lose = None

    def forward(route):
        nonlocal lose
        req = route.request
        if not req.url.startswith(SITE + "/"):
            errors.append("unexpected external request")
            return route.abort()
        path = req.url[len(SITE):]
        headers = req.all_headers()
        headers["x-completion-fixture-client"] = "58"
        if path == "/api/save" and lose == "request":
            lose = None
            return route.abort("internetdisconnected")
        try:
            response = opener.open(Request(f"http://127.0.0.1:{completion_mobile}" + path,
                data=req.post_data_buffer, headers=headers, method=req.method), timeout=20)
        except HTTPError as exc:
            response = exc
        with response:
            if path in ("/api/save", "/api/session", "/api/submit"):
                replies.append((path, response.code))
            if path == "/api/save" and lose == "response":
                lose = None
                return route.abort("internetdisconnected")
            route.fulfill(status=response.code, headers=dict(response.headers), body=response.read())

    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        context = browser.new_context(viewport={"width":320, "height":680}, is_mobile=True,
                                      has_touch=True, service_workers="block")
        context.route("**/*", forward)
        page = context.new_page()
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(12000)
        page.goto(SITE + "/mock")
        listing = page.locator("section.home-section").filter(has_text="固定模試")
        listing.get_by_role("button", name="電力", exact=True).tap()
        listing.get_by_role("button", name="電力 C 合成模試 開始").tap()
        page.get_by_role("button", name="開始する", exact=True).tap()
        expect(page.locator("#remaining")).to_be_visible()
        page.evaluate("document.documentElement.style.fontSize='200%'")
        for width, height in [(320,680), (680,320), (390,844), (412,844)]:
            page.set_viewport_size({"width":width, "height":height})
            assert page.locator(".cbt-footer button").evaluate_all("""buttons =>
                buttons.length === 3 && buttons.every(b => b.scrollWidth <= b.clientWidth &&
                  b.offsetWidth >= 48 && b.offsetHeight >= 48 &&
                  b.getBoundingClientRect().bottom <= innerHeight + 1)""")
        page.set_viewport_size({"width":320, "height":680})
        page.get_by_role("button", name="問題図を拡大", exact=True).tap()
        zoom = page.locator(".zoom-pan")
        assert zoom.evaluate("e => e.clientHeight >= 95")
        page.set_viewport_size({"width":680, "height":320})
        assert zoom.evaluate("e => e.clientHeight >= 95")
        page.get_by_role("button", name="閉じる", exact=True).tap()
        page.set_viewport_size({"width":320, "height":680})
        page.evaluate("document.documentElement.style.fontSize=''")
        status = page.locator("#save-status")
        controls = page.locator(".choice input")

        lose = "response"
        controls.nth(4).check()
        expect(status).to_have_text("未保存")
        expect(page.get_by_role("button", name="保存を再試行")).to_be_in_viewport(ratio=1)
        controls.first.check()
        expect(status).to_have_text("保存済")
        assert replies[-3:] == [("/api/save", 200), ("/api/session", 200), ("/api/save", 200)]
        page.reload()
        expect(controls.first).to_be_checked()

        # This save never left the device. A second tab saved something different.
        lose = "request"
        controls.nth(1).check()
        expect(status).to_have_text("未保存")
        other = context.new_page()
        other.goto(SITE + "/history")
        other.get_by_role("button", name="再開", exact=True).tap()
        other.locator(".choice input").nth(2).check()
        expect(other.locator("#save-status")).to_have_text("保存済")
        page.bring_to_front()
        prior = len(replies)
        controls.nth(3).check()
        expect(page.locator("#message")).to_contain_text("別タブ")
        assert replies[prior:] == [("/api/session", 200)]
        expect(status).to_have_text("未保存")
        expect(controls.nth(3)).to_be_checked()
        page.close()
        other.reload()
        expect(other.locator(".choice input").nth(2)).to_be_checked()

        # Submit directly after a lost acknowledgement, without making another edit.
        lose = "response"
        other.locator(".choice input").nth(1).check()
        expect(other.locator("#save-status")).to_have_text("未保存")
        for label in ("問題一覧", "終了確認へ", "提出して採点"):
            other.get_by_role("button", name=label, exact=True).tap()
        expect(other.locator(".result-score")).to_be_visible()
        assert replies[-3:] == [("/api/save", 200), ("/api/session", 200), ("/api/submit", 200)]
        expect(other.locator(".result-stats div").filter(has_text="回答済み")).to_have_text("回答済み1欄")
        assert not errors
        context.close()
        browser.close()
