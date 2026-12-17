"""Render five adopted A/B problem faces from a private full-exam artifact.

Usage: python tools/render_theory_full_preview.py exam.json private_output/
The five PNGs are student projections. The optional HTML fragment below them
is an owner-only answer review. Never place the output in the repository.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
import os
import shutil
import sys
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from v25_theory_cbt_svg import project
from denken3.engine_foundation.bank_svg import _learner_stem_html

DOMAINS = {"electrostatics": "静電気", "magnetism": "電磁気", "dc": "直流回路",
           "three_phase": "三相交流", "measurement": "電気計測"}
STYLE = """
*{box-sizing:border-box}html{color-scheme:light}body{margin:0;background:#fff;color:#192c3b;
font:16px/1.55 system-ui,sans-serif}main{max-width:37rem;margin:auto;padding:14px 16px}
header{font-size:13px;color:#455675}h1{font-size:23px;margin:6px 0 8px;line-height:1.3}
p{margin:4px 0 8px;white-space:pre-line;overflow-wrap:anywhere}figure{margin:3px 0 10px}
svg{display:block;width:100%;height:auto}math{font-size:1.05em}.quantity{white-space:nowrap}
fieldset{min-width:0;border:0;padding:0;margin:0}legend{font-size:13px;color:#435471;padding:0 0 3px}
label{display:flex;align-items:center;gap:9px;min-height:44px;border-top:1px solid #d9dfe7;padding:5px 4px;cursor:pointer}
label:last-child{border-bottom:1px solid #d9dfe7}input{flex:none;width:17px;height:17px;margin:0;accent-color:#2849b9}
label:has(:checked){background:#edf2ff}.num{color:#475774}.answer{min-width:0;overflow-wrap:anywhere;font-variant-numeric:tabular-nums}
"""

def select(exam):
    """Select *assembled* instances only; prefer an illustrated slot if present."""
    found = {}
    for major in exam["items"]:
        for idx, part in enumerate(major["parts"]):
            d = part.get("domain", major["domain"])
            if d not in DOMAINS or (d in found and (found[d][2].get("svg") or not part.get("svg"))):
                continue
            found[d] = (major, idx, part)
    missing = DOMAINS.keys() - found.keys()
    if missing:
        raise ValueError("Missing coverage: " + ", ".join(sorted(missing)))
    return [found[d] for d in DOMAINS]


def parts(major, i, p):
    dom = p.get("domain", major["domain"])
    title = f"問{int(major['number'])}" + (f"（{'ab'[i]}）" if len(major["parts"]) == 2 else "")
    question = str(p["stem"])
    shared = str(major.get("shared_stem") or "")
    if shared and shared not in question: question = shared + "\n" + question
    labels = [c["text"] for c in p["choices"]]
    if len(labels) != 5 or len(set(labels)) != 5 or not all(isinstance(c, str) and c.strip() for c in labels):
        raise ValueError("Expected five distinct displayed choices")
    # No answer, givens from metadata, solution or other private fields cross this projection.
    svg = project(p["svg"]) if p.get("svg") else ""
    return dom, title, question, labels, svg


def student_html(major, i, p):
    d, title, question, labels, svg = parts(major, i, p)
    opts = "".join(
        f'<label><input type="radio" name="q" value="{n}"><span class="num">({n})</span>'
        f'<span class="answer">{escape(c)}</span></label>' for n,c in enumerate(labels, 1))
    return ('<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; form-action \'none\'; base-uri \'none\'">'
            '<title>理論・オリジナル模試｜表示検証</title><style>' + STYLE + '</style><main>'
            f'<header>理論 ／ オリジナル模試 ／ {DOMAINS[d]}</header><h1>{title}</h1>'
            f'<p class="stem">{_learner_stem_html(question)}</p>' +
            ('<figure>' + svg + '</figure>' if svg else '') +
            '<fieldset><legend>解答を一つ選択</legend>' + opts + '</fieldset></main></html>')


def _metrics(page):
    if page.locator("svg").count():
        # Same stroke-vs-glyph/overlap/viewport checks as the 9b9b7da regression.
        spec=importlib.util.spec_from_file_location("_v25_render", ROOT / "tests/test_v25_theory_render.py")
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        geom = mod._metrics(page)
    else:
        geom = {}
    return dict(geom, **page.evaluate("""() => {
        const box=e=>e.getBoundingClientRect(), els=[...document.querySelectorAll('label')];
        const contained=els.every(e=>{const p=box(e), t=box(e.querySelector('.answer'));return t.left>=p.left-0.5 && t.right<=p.right+0.5 && t.bottom<=p.bottom+0.5});
        return {viewport:[innerWidth,innerHeight],pageWidth:document.documentElement.scrollWidth,
          tapMin:Math.min(...els.map(e=>box(e).height)),choiceCount:els.length,
          visibleChoices:els.filter(e=>box(e).bottom<=innerHeight+.01).length,
          textContained:contained,stemFits:document.querySelector('.stem').scrollWidth<=document.querySelector('.stem').clientWidth,
          pageBg:getComputedStyle(document.body).backgroundColor};
    }"""))


def review_fragment(row, html, png):
    major, i, p = row
    d, title, question, labels, svg = parts(*row)
    reasons = p.get("distractor_reasons") or {}
    if not isinstance(reasons, dict): reasons = {}
    key = str(p["answer_id"])
    aid = list(map(lambda c: str(c["id"]), p["choices"]))
    if aid.count(key) != 1 or not p["steps"]: raise ValueError("Missing grading or explanation data")
    list_items = "".join("<li>" + escape(x) + "</li>" for x in labels)
    explanation = "".join("<li>" + escape(str(x)) + "</li>" for x in p["steps"])
    img = base64.b64encode(png).decode("ascii")
    return (f'<article class="v25-preview"><h3>{title}・{DOMAINS[d]}</h3>'
            f'<p>{_learner_stem_html(question)}</p>' +
            (f'<figure style="margin:0;max-width:340px">{svg}</figure>' if svg else '') +
            f'<ol>{list_items}</ol><details><summary>採点・解説を確認</summary>'
            f'<p>正答（{aid.index(key)+1}） {escape(labels[aid.index(key)])}</p><ol>{explanation}</ol></details>'
            f'<details><summary>360 × 780 px の表示</summary><img loading="lazy" width="360" height="780" '
            f'style="max-width:100%;height:auto" alt="{title} {DOMAINS[d]} のブラウザ表示" '
            f'src="data:image/png;base64,{img}"></details></article>')


def capture(exam, out):
    from playwright.sync_api import sync_playwright
    rows = select(exam); out = Path(out); out.mkdir(mode=0o700, parents=True, exist_ok=True)
    results, fragments = [], []
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or shutil.which("chromium"),
                               args=["--disable-dev-shm-usage"])
        try:
            for row in rows:
                major, idx, part = row; d, _, _, _, svg = parts(*row)
                doc=student_html(*row)
                ctx=b.new_context(viewport={"width":360,"height":780},device_scale_factor=1,
                         is_mobile=True,has_touch=True,service_workers="block",color_scheme="light")
                try:
                    net=[];errs=[]; ctx.route("**/*",lambda r:(net.append(r.request.url),r.abort()))
                    page=ctx.new_page(); page.on("pageerror",lambda e:errs.append(str(e)))
                    page.set_content(doc);page.evaluate("document.fonts.ready"); m=_metrics(page)
                    path=out/f"representative-{d}.png"
                    png=page.screenshot(path=str(path),animations="disabled")
                    select_ok=[]
                    for index,label in enumerate(page.locator('label').all(),1):
                        label.tap(); select_ok.append(page.locator("input:checked").input_value()==str(index))
                    passed=(m["viewport"]==[360,780] and m["pageWidth"]==360 and m["pageBg"]=="rgb(255, 255, 255)" and
                            m["tapMin"]>=44 and m["choiceCount"]==5 and m["textContained"] and m["stemFits"] and
                            all(select_ok) and not errs and not net and (not svg or
                               (not any(m.get(k) for k in ("clipped","overlap","crossings","small")) and m["strokeMin"]>=1)))
                    m.update(domain=d,number=major["number"],part=idx,caseId=part["id"],hasDiagram=bool(svg),
                             svgHash=hashlib.sha256(svg.encode()).hexdigest() if svg else None,passed=passed,
                             externalRequests=len(net),pageErrors=len(errs),tapOK=select_ok,browser=b.version,
                             filename=path.name,sha256=hashlib.sha256(png).hexdigest())
                    results.append(m); fragments.append(review_fragment(row,doc,png))
                finally: ctx.close()
        finally:b.close()
    (out/"metrics.json").write_text(json.dumps(results,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf8")
    (out/"review.fragment.html").write_text("\n".join(fragments),encoding="utf8")
    return results

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exam",type=Path);parser.add_argument("output",type=Path)
    a=parser.parse_args()
    if a.output.resolve().is_relative_to(ROOT):
        parser.error("private outputs must be outside the repository")
    checks=capture(json.loads(a.exam.read_text()),a.output)
    print(f"{sum(q['passed'] for q in checks)}/{len(checks)} representative 360x780 layouts pass")
    raise SystemExit(0 if all(q["passed"] for q in checks) else 1)
