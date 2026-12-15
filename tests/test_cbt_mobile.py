"""Browser acceptance for the personal CBT UI using synthetic questions."""

import json
from datetime import datetime, timezone
import re
import shutil

from playwright.sync_api import expect, sync_playwright
import pytest

from denken3.personal_practice import Course
from denken3.personal_web import offline_page

URL = "https://cbt-fixture.invalid/"
KEY = "denken3.personal." + "a" * 20
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 100"><rect x="20" y="20" '
       'width="380" height="60" fill="#e2edf6" stroke="#234"/><text x="40" y="54">操作確認用の図</text></svg>')
MATH = ('<math xmlns="http://www.w3.org/1998/Math/MathML"><mfrac><mn>6</mn><mn>2</mn></mfrac></math>')


def sample_course():
    def question(n, count, optional, *, matrix=False):
        parts = []
        for i in range(count):
            prompt = "操作確認の設問です。小問ごとに回答を保存できます。"
            columns = ["区分", "表示", "条件"] if matrix else []
            choices = [{"text": str(k), "cells": [f"分類{k}", "合成データ", "表示を確認"] if matrix else [],
                        "math": MATH if k == 3 and not matrix else ""} for k in range(1, 6)]
            parts.append({"number": ("(a)", "(b)")[i] if count == 2 else "", "prompt": prompt,
                          "columns": columns, "choices": choices, "points": 5, "correct": 3,
                          "lines": ["合成用の復習メッセージ。これは画面試験のための説明です。"],
                          "rationales": ["合成理由" + str(k) for k in range(1, 6)], "formula": MATH})
        return {"number": f"Q{n}", "stem": "この問題はボタンと保存動作を確認するための合成問題です。",
                "figure": SVG, "solution_figure": SVG, "parts": parts}

    return Course("理論 合成CBT", "画面試験だけに使用するコースです。", 180,
                  (question(1,1,False,matrix=True), question(2,2,False),
                   question(3,2,True), question(4,2,True)), (2,3))


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        yield browser
        browser.close()


@pytest.fixture
def open_ui(browser):
    contexts = []

    def open_page(*, width=320, height=844, storage=""):
        html = offline_page([sample_course()], "a" * 64)
        ctx = browser.new_context(viewport={"width": width, "height": height}, is_mobile=True, has_touch=True,
                                  offline=True)
        contexts.append(ctx)
        ctx.route(URL, lambda r: r.fulfill(body=html, content_type="text/html; charset=utf-8"))
        page = ctx.new_page()
        page.clock.install(time=datetime.fromtimestamp(1700000000, timezone.utc))
        if storage:
            page.add_init_script(storage)
        page.goto(URL)
        return page

    yield open_page
    for context in contexts:
        context.close()


def b(page, name):
    return page.get_by_role("button", name=name, exact=True)


def start(page):
    b(page, "理論 合成CBT 開始").click()
    expect(page.get_by_role("dialog")).to_contain_text("採点 5欄 / 表示 7欄")
    assert page.locator("article").count() == 0
    b(page, "開始する").click()
    expect(page.locator("article")).to_have_count(1)


def ask_end(page):
    b(page, "問題一覧").click()
    page.get_by_role("dialog", name="問題一覧").get_by_role("button", name="終了確認へ", exact=True).click()
    expect(page.get_by_role("dialog", name="受験の終了確認")).to_be_visible()


def jump(page, text, *, review=False):
    title = "復習一覧" if review else "問題一覧"
    b(page,title).click()
    page.locator(".jump-grid").get_by_role("button",name=text,exact=False).click()


def answer(page, *, part=0, value=3):
    page.locator("fieldset").nth(part).locator(f'input[value="{value}"]').check()


def test_one_question_navigation_confirmation_and_b_rules(open_ui):
    page = open_ui()
    assert not page.locator("#offline").count()
    start(page)
    expect(b(page,"前へ")).to_be_disabled()
    assert not page.locator(".review-details").count()
    answer(page)
    expect(page.locator("#question-heading")).to_have_text("問1")
    b(page,"見直し").click()
    b(page,"問題一覧").click()
    tile = page.locator(".jump-grid button[aria-current]")
    expect(tile).to_have_attribute("data-state", "done")
    expect(tile).to_have_attribute("data-marked", "true")
    expect(tile.locator("small span")).to_have_text(["回答済み", "見直し"])
    b(page,"未回答").click()
    assert not page.locator(".jump-grid").get_by_text("問1").count()
    b(page,"閉じる").click()
    b(page,"次へ").click()
    answer(page,part=0,value=2)
    expect(page.locator("#unanswered")).to_contain_text("回答 2 / 5欄 · B未選択")
    b(page,"問題一覧").click()
    expect(page.locator(".jump-grid").get_by_role("button",name="問2",exact=False)).to_contain_text("一部回答 1/2")
    b(page,"閉じる").click()
    ask_end(page)
    assert not b(page,"提出して採点").count()
    b(page,"選択Bへ移動").click()
    expect(page.locator("#question-heading")).to_have_text("問3")
    expect(page.locator("fieldset input").first).to_be_disabled()
    b(page,"このB問題を選ぶ").click()
    answer(page,part=0)
    answer(page,part=1)
    b(page,"次へ").click()
    b(page,"このB問題を選ぶ").click()
    b(page,"閉じる").click()
    b(page,"前へ").click()
    expect(page.locator("input:checked")).to_have_count(2)
    b(page,"次へ").click()
    b(page,"このB問題を選ぶ").click()
    b(page,"回答を消して変更").click()
    b(page,"前へ").click()
    expect(page.locator("input:checked")).to_have_count(0)
    expect(page.locator("fieldset input").first).to_be_disabled()
    b(page,"次へ").click()
    answer(page,part=0)
    b(page,"回答を消す").first.click()
    expect(page.locator("input:checked")).to_have_count(0)
    answer(page,part=0)
    ask_end(page)
    b(page,"受験を続ける").click()
    expect(page.locator("#question-heading")).to_have_text("問4")
    ask_end(page)
    b(page,"未回答へ戻る").click()
    expect(page.locator(".jump-grid button")).to_have_count(2)
    b(page,"閉じる").click()
    ask_end(page)
    b(page,"提出して採点").click()
    expect(page.locator(".result-score")).to_have_text("10 / 25点")
    b(page,"問題別に復習").click()
    b(page,"復習一覧").click()
    b(page,"間違い").click()
    expect(page.locator(".jump-grid button")).to_have_count(1)
    page.locator(".jump-grid button").click()
    expect(page.locator("details[open]")).to_have_count(2)
    jump(page,"問3",review=True)
    expect(page.locator("#question-heading")).to_have_text("問3")
    assert not page.locator(".review-details").count()
    assert not page.locator("input:enabled").count()
    expect(b(page,"このB問題で再受験へ")).to_be_visible()
    b(page,"このB問題で再受験へ").click()
    expect(page.get_by_role("dialog")).to_contain_text("問3")
    b(page,"閉じる").click()
    b(page,"採点結果へ").click()
    b(page,"別の選択Bで再受験へ").click()
    b(page,"開始する").click()
    expect(page.locator("#question-heading")).to_have_text("問3")
    page.reload()
    expect(page.locator("#question-heading")).to_have_text("問3")
    expect(page.locator("input:checked")).to_have_count(0)
    expect(page.locator("input").first).to_be_disabled()
    expect(page.locator(".review-details")).to_have_count(0)
    b(page,"このB問題を選ぶ").click()
    expect(page.locator("input").first).to_be_enabled()
    assert len(page.evaluate("(key) => Object.keys(JSON.parse(localStorage.getItem(key)))", KEY)) == 2


def test_resume_legacy_and_deadline_are_idempotent(open_ui):
    session = {"index":0,"order":[0,1,2,3],"answers":{"1.1":"3"},"selected":None,"flags":["Q1"],
               "started":1700000000000,"deadline":1700000180000,"final":False}
    page = open_ui(storage=f"if (!localStorage.getItem({json.dumps(KEY)})) "
                   f"localStorage.setItem({json.dumps(KEY)}, {json.dumps(json.dumps({'old': session}))})")
    b(page,"再開").click()
    expect(page.locator("input:checked")).to_have_count(1)
    expect(b(page,"見直し")).to_have_attribute("aria-pressed","true")
    b(page,"次へ").click()
    page.reload()
    expect(page.locator("#question-heading")).to_have_text("問2")
    page.clock.fast_forward(180001)
    expect(page.locator(".result-score")).to_have_text("5 / 25点")
    expect(page.get_by_text("選択枠 2欄は無得点",exact=False)).to_be_visible()
    page.reload()
    expect(page.locator(".result-score")).to_have_text("5 / 25点")
    assert len(page.evaluate("(key) => Object.keys(JSON.parse(localStorage.getItem(key)))", KEY)) == 1


def test_corrupt_history_is_never_overwritten(open_ui):
    page = open_ui(storage=f'localStorage.setItem("{KEY}", "{{broken")')
    expect(page.locator("#message")).to_contain_text("履歴を読み込めません")
    start(page)
    answer(page)
    expect(page.locator("#save-status")).to_have_text("未保存")
    b(page,"メニュー").click()
    b(page,"保存して中断").click()
    b(page,"保存して一覧へ").click()
    expect(page.locator("article")).to_have_count(1)
    assert page.evaluate("(key) => localStorage.getItem(key)", KEY) == "{broken"


def test_zoom_and_landscape_do_not_duplicate_svg_or_overflow(open_ui):
    page = open_ui(width=740,height=360)
    page.locator("html").evaluate("(e)=>{e.style.fontSize='20px'}")
    start(page)
    b(page,"問題図を拡大").click()
    dialog = page.get_by_role("dialog",name="問題図の拡大表示")
    expect(dialog.locator("svg")).to_be_visible()
    assert page.locator("svg").count() == 1
    for _ in range(5):
        b(page,"拡大").click()
    assert dialog.locator(".zoom-pan").evaluate("p => p.scrollWidth > p.clientWidth")
    dialog.locator(".zoom-pan").evaluate("p => p.scrollLeft=90")
    assert dialog.locator(".zoom-pan").evaluate("p => p.scrollLeft>0")
    page.keyboard.press("Escape")
    expect(b(page,"問題図を拡大")).to_be_focused()
    expect(page.locator("article svg")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert b(page,"次へ").bounding_box()["y"] + b(page,"次へ").bounding_box()["height"] <= 360.5
    b(page,"組合せ表を拡大").click()
    expect(page.get_by_role("dialog").locator("tbody tr")).to_have_count(5)


def test_quota_failure_retry_and_browser_back_restore(open_ui):
    page = open_ui()
    start(page)
    page.evaluate("""() => {
      window.originalWrite = Storage.prototype.setItem;
      Storage.prototype.setItem = function(key, value) {
        if (key.startsWith('denken3.personal.')) throw new DOMException('full','QuotaExceededError');
        return window.originalWrite.call(this,key,value);
      };
    }""")
    answer(page)
    expect(page.locator("#save-status")).to_have_text("未保存")
    page.go_back()
    expect(page.locator("article")).to_have_count(1)
    expect(page.locator("input:checked")).to_have_count(1)
    page.evaluate("() => {Storage.prototype.setItem=window.originalWrite;}")
    b(page,"保存を再試行").click()
    expect(page.locator("#save-status")).to_have_text("保存済")
    page.go_back()
    expect(b(page,"再開")).to_be_visible()
    b(page,"再開").click()
    expect(page.locator("input:checked")).to_have_count(1)


def test_question_figure_shortcut_and_modal_returns_focus(open_ui):
    page = open_ui(width=320, height=580)
    start(page)
    tools = page.locator(".question-figure-tools")
    shortcut = tools.get_by_role("button", name="回答欄へ", exact=True)
    zoom = tools.get_by_role("button", name="問題図を拡大", exact=True)
    expect(shortcut).to_be_visible()
    answer(page, value=2)
    shortcut.click()
    expect(page.locator("fieldset legend").first).to_be_focused()
    expect(page.locator('fieldset input[value="2"]').first).to_be_checked()
    zoom.click()
    expect(page.get_by_role("dialog", name="問題図の拡大表示")).to_be_visible()
    page.keyboard.press("Escape")
    expect(zoom).to_be_focused()
    expect(page.locator('fieldset input[value="2"]').first).to_be_checked()


# Synthetic layout probes only: the browser must typeset the visible row, not
# just render a nonempty math box. No question bank or scoring oracle needed.
_MATH_PROBES = {
    "long": "<mi>x</mi><mo>=</mo><mn>17</mn>" + "<mo>+</mo><mi>y</mi>" * 24,
    "fraction": "<mfrac><mn>137</mn><mn>5</mn></mfrac>",
    "radical": "<msqrt><mi>x</mi><mo>+</mo><mn>3</mn></msqrt>",
    "complex": "<mn>8</mn><mo>−</mo><mi>j</mi><mn>3</mn><mo>+</mo><mn>9</mn><mo>∠</mo><mn>25</mn><mo>°</mo>",
    "scripts": ("<msub><mi>a</mi><mn>1</mn></msub><mo>+</mo><msup><mi>b</mi><mn>2</mn></msup>"
                "<mo>+</mo><msubsup><mi>c</mi><mn>1</mn><mn>2</mn></msubsup>"),
    "units": "<mi>ψ</mi><mo>=</mo><mn>23</mn><mtext> μΩ</mtext>",
    "matrix": ("<mtable><mtr><mtd><mn>1</mn></mtd><mtd><mn>2</mn></mtd></mtr>"
               "<mtr><mtd><mn>3</mn></mtd><mtd><mn>4</mn></mtd></mtr></mtable>"),
}

_MATH_GEOMETRY = r"""scope => {
  const rect = e => e.getBoundingClientRect(), errors = new Set();
  const check = (pass, name) => { if (!pass) errors.add(name); };
  function row(element, name) {
    const children = [...element.children].filter(e => e.localName !== "mspace");
    if (getComputedStyle(element).direction === "rtl") children.reverse();
    for (let i = 1; i < children.length; i++) {
      const a = rect(children[i - 1]), b = rect(children[i]);
      const overlap = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      // Adjacent glyphs can overhang slightly. Compare line bands, not exact y.
      check(b.left >= a.right - 2 && overlap > .12 * Math.min(a.height, b.height), name);
    }
  }
  for (const m of scope.querySelectorAll("math")) {
    const kind = m.closest("[data-probe]")?.dataset.probe || "root";
    check(getComputedStyle(m).display.split(/\s+/).includes("math"), "display");
    check(m.childElementCount > 0, "empty");
    for (const n of [m, ...m.querySelectorAll("*")]) {
      check(n.namespaceURI === "http://www.w3.org/1998/Math/MathML", "namespace");
      const expected = {mfrac:2, msub:2, msup:2, msubsup:3}[n.localName];
      if (expected) check(n.childElementCount === expected, "arity");
      if (/^(mi|mn|mo|mtext)$/.test(n.localName)) {
        const b = rect(n);
        check(b.height > 0 && b.width > 0 && n.checkVisibility({checkVisibilityCSS:true,checkOpacity:true}), kind);
        check(b.top >= rect(m).top - 2 && b.bottom <= rect(m).bottom + 2, "clip");
      }
      if (["math","mrow","msqrt"].includes(n.localName)) row(n, kind);
    }
    for (const f of m.querySelectorAll("mfrac")) {
      const [a,b] = [...f.children].map(rect);
      check(a.bottom <= b.top + 1 && Math.abs(a.left + a.width / 2 - b.left - b.width / 2) <= 2, "fraction");
    }
    for (const s of m.querySelectorAll("msqrt")) {
      const b = rect(s);
      check(s.childElementCount > 0 && [...s.children].every(c => rect(c).left >= b.left - 1 &&
        rect(c).right <= b.right + 1 && rect(c).top >= b.top - 1 && rect(c).bottom <= b.bottom + 1), "radical");
    }
    for (const s of m.querySelectorAll("msub,msup,msubsup")) {
      const [base,index,upper] = [...s.children].map(rect);
      const mid = r => (r.top + r.bottom) / 2;
      check(index.left >= base.right - 2 && (s.localName === "msup" ? mid(index) < mid(base) :
        mid(index) > mid(base)) && (!upper || (upper.left >= base.right - 2 && mid(upper) < mid(base))), "scripts");
    }
    const cell = m.closest("td");
    if (cell) {
      const c = rect(cell), b = rect(m);
      check(c.left <= b.left + 1 && c.right >= b.right - 1 && c.top <= b.top + 1 && c.bottom >= b.bottom - 1, "cell");
      if (cell.nextElementSibling) check(c.right <= rect(cell.nextElementSibling).left + 1, "cell");
    }
    const matrix = m.querySelector("mtable");
    if (matrix) {
      const [a,b,c,d] = [...matrix.querySelectorAll("mtd")].map(rect);
      check(a.right <= b.left + 1 && c.right <= d.left + 1 && a.bottom <= c.top + 1, "matrix");
    }
  }
  return [...errors];
}"""


@pytest.mark.parametrize("width", [320, 360, 390, 412])
def test_mathml_row_layout_zoom_and_negative_control(open_ui, width):
    page = open_ui(width=width)
    start(page)
    # Pass synthetic input to the real figure / choice and dialog renderers.
    page.evaluate("""probes => {
      const article = document.querySelector("article");
      const wrap = content => '<math xmlns="http://www.w3.org/1998/Math/MathML">' + content + '</math>';
      const grid = element("section", undefined, article);
      grid.id = "math-probes";
      for (const [key, content] of Object.entries(probes)) {
        const place = element("div", undefined, grid);
        place.dataset.probe = key;
        safeMarkup(wrap(content), place, key);
      }
      const box = element("div");
      box.className = "table";
      box.tabIndex = 0;
      const tr = element("tr", undefined, element("tbody", undefined, element("table", undefined, box)));
      for (const key of ["complex", "units", "complex", "units"]) {
        // DOM stress only: production table cells still accept plain text.
        const cell = element("td", undefined, tr);
        cell.innerHTML = wrap(probes[key]);
        cell.dataset.probe = "cell";
      }
      wrapMedia(box, grid, "行内式の表");
      reviewMath(wrap(probes.complex), grid, 0);
      reviewMath(wrap('<mi onclick="return false">x</mi>'), grid, 1);
    }""", _MATH_PROBES)
    probes = page.locator("#math-probes")
    article = page.locator("article")
    expect(probes.locator(".review-formula-error")).to_have_count(1)
    expect(probes.locator("math")).to_have_count(len(_MATH_PROBES) + 5)
    assert article.evaluate(_MATH_GEOMETRY) == []
    expect(probes.locator("figure > math > mrow")).to_have_count(5)
    for name, markup in _MATH_PROBES.items():
        # Text and operand order must survive row normalisation.
        expect(probes.locator(f"div[data-probe={name}] math")).to_have_text(re.sub("<[^>]+>", "", markup))
    expect(probes.locator("math[onclick],math [onclick]")).to_have_count(0)
    assert probes.locator("td math").first.evaluate("e => !getComputedStyle(e).display.includes('block')")
    for scale in ("100%", "150%"):
        page.evaluate("s => document.documentElement.style.fontSize=s", scale)
        assert article.evaluate(_MATH_GEOMETRY) == []
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        for key, name in [("[data-probe=long] figure", "long"), (".table", "行内式の表")]:
            scroll = probes.locator(key)
            assert scroll.evaluate("n => n.scrollWidth > n.clientWidth")
            scroll.evaluate("n => n.scrollLeft = n.scrollWidth")
            assert scroll.evaluate("n => n.scrollLeft + n.clientWidth >= n.scrollWidth - 1")
            control = b(page, name + "を拡大")
            control.click()
            d = page.get_by_role("dialog")
            expect(d.locator("math").first).to_be_visible()
            assert d.evaluate(_MATH_GEOMETRY) == []
            b(page, "拡大").click()
            assert d.locator(".zoom-pan").evaluate("n => n.scrollWidth > n.clientWidth")
            page.keyboard.press("Escape")
            expect(control).to_be_focused()
            assert scroll.evaluate("n => n.scrollLeft + n.clientWidth >= n.scrollWidth - 1")
    # Reproduce both ingredients of the observed regression: CSS block and
    # ungrouped siblings. This should fail display *and* the actual line test.
    probes.locator("[data-probe=complex] math").evaluate("""m => {
      m.firstElementChild.replaceWith(...m.firstElementChild.childNodes);
      m.style.display = 'block';
    }""")
    assert {"display", "complex"} <= set(probes.evaluate(_MATH_GEOMETRY))
    b(page, "次へ").click()
    expect(article.locator(".choice-text math").first).to_be_visible()
    assert article.evaluate(_MATH_GEOMETRY) == []
