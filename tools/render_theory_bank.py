"""Offline review driver. INPUT is a private array of six or more public-face cases.

python tools/render_theory_bank.py <six-projections.json> <private-output-directory>
No answers or explanations are used. This script does not upload anything.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from playwright.sync_api import sync_playwright
from denken3.engine_foundation.bank_svg import (render_preview, render_svg, render_learner_preview,
                                               render_learner_svg)

# Reuse the previously exercised real SVG stroke/text crossing and glyph checks.
_spec=importlib.util.spec_from_file_location("_v25_render",ROOT/"tests/test_v25_theory_render.py")
_baseline=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_baseline)


def check_page(page, *, learner=False):
    m=_baseline._metrics(page)
    m.update(page.evaluate("""()=>{
      const sel=s=>[...document.querySelectorAll(s)], b=e=>e.getBoundingClientRect();
      const btn=sel('button,.option'), labels=sel('.answer'), stem=document.querySelector('.stem'), math=document.querySelector('math');
      const fit=(c,p)=>c.left>=p.left-.55&&c.right<=p.right+.55&&c.top>=p.top-.55&&c.bottom<=p.bottom+.55;
      const parts=sel('header,h1,p,figure,legend,button,.option'), spacing=parts.slice(1).every((p,i)=>b(p).top>=b(parts[i]).bottom-.55);
      const tokens=[...math.querySelectorAll('mi')].map(e=>b(e));
      return {firstChoiceTop:b(btn[0]).top,lastChoiceBottom:b(btn.at(-1)).bottom,
        initiallyVisibleChoices:btn.filter(e=>b(e).bottom<=innerHeight+.5).length,
        stemHeight:b(stem).height,pageHeight:document.documentElement.scrollHeight,
        stemFits:stem.scrollWidth<=stem.clientWidth,controls:btn.length,
        textFits:labels.every((el,i)=>fit(b(el),b(btn[i]))&&el.scrollWidth<=el.clientWidth),
        minTapHeight:Math.min(...btn.map(e=>b(e).height)),ordered:spacing,
        mathVisible:b(math).width>3&&b(math).height>8&&tokens.every(t=>t.width>2&&t.height>5),
        legendBound:sel('svg [data-quantity]').length,choiceLabels:labels.length};
    }"""))
    reached=[]
    for button in page.locator("label.option" if learner else "button").all():
        button.scroll_into_view_if_needed()
        reached.append(button.evaluate("""b=>{const r=b.getBoundingClientRect(),x=(r.left+r.right)/2,
           y=(r.top+r.bottom)/2;return r.top>=-1&&r.bottom<=innerHeight+1&&b.contains(document.elementFromPoint(x,y))}"""))
    m["reachable"]=reached
    m["pass"]=bool(m["width"]==360 and m["height"]==780 and m["scrollWidth"]==360 and
        m["background"]=="rgb(255, 255, 255)" and m["portrait"] and len(reached)==5 and all(reached) and
        m["controls"]==m["choiceLabels"]==5 and m["svgWidth"]>=300 and m["fontMin"]>=11.99 and
        m["strokeMin"]>=1 and (m["legendBound"]==0 if learner else m["legendBound"]>0) and not any(m[k] for k in ("clipped","overlap","crossings","small")) and
        m["stemFits"] and m["textFits"] and m["minTapHeight"]>=44 and m["ordered"] and m["mathVisible"])
    page.evaluate("scrollTo(0,0)")
    return m


def capture(cases,out, *, learner=False):
    os.makedirs(out,mode=0o700,exist_ok=True)
    records=[]; ids=set()
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            for case in cases:
                id=case.get("id") or case.get("uid")
                if not isinstance(id,str) or not re.fullmatch(r"[0-9A-Za-z_-]{1,120}",id) or id in ids:
                    raise ValueError("absent, repeated or unsafe case id")
                ids.add(id)
                context=browser.new_context(viewport={"width":360,"height":780},device_scale_factor=1,
                    is_mobile=True,has_touch=True,service_workers="block",color_scheme="light")
                try:
                    calls=[]; errors=[]
                    def block(route):
                        calls.append(route.request.url);route.abort()
                    context.route("**/*",block)
                    page=context.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
                    page.set_content(render_learner_preview(case, render_learner_svg(case)) if learner else render_preview(case,render_svg(case)))
                    page.evaluate("document.fonts.ready")
                    m=check_page(page,learner=learner)
                    m.update(id=id,kind=case["kind"],target=case["target"],browser=browser.version,
                             externalRequests=len(calls),pageErrors=len(errors))
                    m["pass"] &= not calls and not errors
                    page.screenshot(path=str(Path(out)/(id+".png")),animations="disabled")
                    # Second actual 360×780 viewport for all five choices where a tall figure requires scrolling.
                    page.locator("label.option" if learner else "button").last.scroll_into_view_if_needed()
                    page.screenshot(path=str(Path(out)/(id+"-choices.png")),animations="disabled")
                    if learner:
                        # Confirm touch actions really select one radio and keep the stem free of metadata.
                        for i,label in enumerate(page.locator("label.option").all()):
                            label.tap()
                            checked=page.locator('input:checked')
                            if checked.count()!=1 or checked.first.get_attribute("value")!=str(i+1):
                                m["pass"]=False
                        m["mathMLCount"]=page.locator("math").count()
                    records.append(m)
                finally:context.close()
        finally:browser.close()
    (Path(out)/"metrics.json").write_text(json.dumps(records,indent=2,ensure_ascii=False)+"\n",encoding="utf8")
    return records


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",type=Path);ap.add_argument("output",type=Path)
    ap.add_argument("--learner",action="store_true",help="Render the concise, three-significant-digit learner face")
    args=ap.parse_args()
    checks=capture(json.loads(args.input.read_text(encoding="utf8")),args.output,learner=args.learner)
    print(f"360x780 Chromium: {sum(i['pass'] for i in checks)}/{len(checks)}")
    raise SystemExit(0 if checks and all(i["pass"] for i in checks) else 1)
