import shutil
import pytest
from playwright.sync_api import sync_playwright
from denken3.personal_web import _page
from tools.production_cbt import build, validate_slot


def review():
    reasons = ["正しい。理由" + str(n) for n in range(5)]
    easy = dict(goal="目的", originalHint="見通し", steps=[dict(idea="判断")],
                choice_reason=reasons.copy(), conclusion="正答は②です。", checks=["確認"])
    tactical = dict(priority="標準", first_glance_cues=["手がかり"],
                    combat_steps=[dict(step=1, action="整理"), dict(step=2, action="判定")],
                    conditions_and_risks=dict(valid_conditions="条件", error_risks="注意"),
                    transfer_to_unseen="応用", what_you_can_ignore=[], fallback_if_blocked="")
    return dict(correct=2, chosen="2", rationales=reasons, formula="", lines=["補足"],
                tabs=dict(easy=easy, tactical=tactical))


@pytest.mark.parametrize("bad", ["①", "①②", "合わないはです。", "②。。", "②123456"])
def test_release_gate(bad):
    key = review()
    validate_slot(key)
    key["tabs"]["easy"]["conclusion"] = bad
    with pytest.raises(ValueError):
        validate_slot(key)
    key = review()
    key["tabs"]["easy"]["choice_reason"][0] = "正しい。正しい記述。理由0"
    with pytest.raises(ValueError):
        validate_slot(key)


def test_legal_hold():
    r = dict(catalog="a"*64, index=0, subject="law", kind="topic", topic="分野", title="法規演習",
             status="approved", hold=False, keys=["b"*64], current=True,
             referenceDay="2025-01-01", validThrough="2099-01-01",
             slots={"1.1":dict(review(), basis="根拠")})
    assert "entry.mjs" in build([r])
    for defect in (dict(hold=True), dict(current=False), dict(validThrough="2025-01-01")):
        with pytest.raises(ValueError):
            build([r | defect])


@pytest.mark.parametrize("color_scheme", ["light", "dark"])
def test_production_mobile(color_scheme):
    html, csp = _page(public_online=True, unified_entry=True, production=True)
    def route(r):
        if r.request.url.endswith("/"):
            r.fulfill(body=html, content_type="text/html; charset=utf-8",
                      headers={"Content-Security-Policy": csp})
        elif r.request.url.endswith("/api/courses"):
            r.fulfill(json=dict(courses=[], history=[], assembly={}, personal=True),
                      headers={"X-CBT-View-Scope": "entitled"})
        else:
            r.abort()
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = browser.new_page(viewport=dict(width=360, height=780), color_scheme=color_scheme)
        page.set_default_timeout(3500)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.route("**/*", route)
        page.goto("https://denken3-final.test/")
        assert not errors, errors
        mode_buttons = page.locator('.picker [aria-label="出題形式"] button')
        assert mode_buttons.all_inner_texts() == [
            "過去問そのまま",
            "過去問傾向の自然再現模試",
            "分野別演習（計算分野特化）",
        ]
        assert "年度別過去問改変模試" not in page.locator("body").inner_text()
        min_btn_height = page.evaluate(
            "Math.min(...[...document.querySelectorAll('.picker button')].map(b=>b.getBoundingClientRect().height))"
        )
        assert min_btn_height >= 44
        assert page.evaluate("!/[★☆🏆🎯🔥]/.test(document.body.innerText)")
        for subject in ("理論", "電力", "法規"):
            page.get_by_role("button", name=subject, exact=True).click()
            for kind in ("過去問そのまま", "過去問傾向の自然再現模試", "分野別演習（計算分野特化）"):
                page.get_by_role("button", name=kind, exact=True).click()
                assert page.locator(".picker h3").inner_text() == subject+" ｜ "+kind
                assert page.locator(".supply").inner_text() == "準備中／0件"
                if kind == "過去問そのまま":
                    years = page.locator(".picker select")
                    assert years.locator("option").all_inner_texts() == ["全年度"]
                assert page.evaluate("document.documentElement.scrollWidth<=360")
        assert "弱点補強" not in page.locator("body").inner_text()
        assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(255, 255, 255)"
        page.evaluate("""()=>{
          app.replaceChildren();
          picker.subject="theory";
          picker.kind="past";
          courseList=[2025,1995,2010,1994].map(year=>({subject:"theory",kind:"past",year,label:String(year)}));
          courseList.push(...["上期","下期"].map(term=>({subject:"theory",kind:"past",year:2025,label:"2025"+term})));
          fixedCourses();
        }""")
        assert page.locator(".supply").inner_text() == "6件"
        assert page.locator(".picker select option").all_inner_texts() == [
            "全年度", "2025年度", "2010年度", "1995年度", "1994年度",
        ]
        assert page.locator(".picker .course-row strong").all_inner_texts() == [
            "2025下期", "2025上期", "2025", "2010", "1995", "1994",
        ]
        page.locator(".picker select").last.select_option("1995")
        assert page.locator(".supply").inner_text() == "1件"
        assert "1995" in page.locator(".picker [aria-live]").inner_text()
        page.get_by_role("button", name="全年度に戻す").click()
        assert page.locator(".supply").inner_text() == "6件"
        assert page.get_by_role("button", name="2025下期 開始").is_visible()
        page.evaluate("""r=>{
          app.replaceChildren();
          renderReview(r,app,6);
          renderReview({...r,chosen:'1'},app,7);
        }""", dict(review(), legal=dict(basis="検証条文", day="2025-01-01")))
        assert "検証条文" in page.locator(".law-reference").first.inner_text()
        for tab in ["実戦攻略", "わかりやすい解説"]:
            page.get_by_role("tab", name=tab).first.click()
            assert page.get_by_role("tab", name=tab).first.get_attribute("aria-selected") == "true"
            assert page.get_by_role("tab", name="わかりやすい解説").last.get_attribute("aria-selected") == "true"
            assert page.locator(".review-summary").first.is_visible()
            assert page.evaluate("document.documentElement.scrollWidth<=360")
        assert not errors, errors
        browser.close()
