"""360 px offline Chromium checks on real Schemdraw output (not device tests)."""
import json
import os
from pathlib import Path
import shutil

import pytest
from playwright.sync_api import sync_playwright

from denken3.engine_foundation.theory_diagrams import DIAGRAMS, render_theory_preview


@pytest.fixture(scope="module")
def chromium():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"))
        try:
            yield browser
        finally:
            browser.close()


def _metrics(page):
    return page.locator('svg').evaluate("""svg=>{
      const r=svg.getBoundingClientRect(), raw=[...svg.querySelectorAll('text')];
      const body=document.body, root=document.documentElement, names=raw.map(x=>x.textContent);
      const rects=raw.map(x=>x.getBoundingClientRect());
      const overlap=[], clipped=[], crossings=[], small=[];
      const shapes=[...svg.querySelectorAll('path,circle,polygon,polyline,ellipse,line')];
      function out(q){return q.left<r.left-.5||q.right>r.right+.5||q.top<r.top-.5||q.bottom>r.bottom+.5}
      function scale(el){let m=el.getScreenCTM();return Math.min(Math.hypot(m.a,m.b),Math.hypot(m.c,m.d))}
      const sizes=raw.map(el=>parseFloat(getComputedStyle(el).fontSize)*scale(el));
      const stroke=shapes.filter(el=>getComputedStyle(el).stroke!='none')
        .map(el=>parseFloat(getComputedStyle(el).strokeWidth)*scale(el));
      for (let i=0;i<rects.length;i++){
        const a=rects[i]; if(out(a)||a.width<=0||a.height<=0) clipped.push(names[i]);
        if(sizes[i]<11.99)small.push(names[i]);
        for(let j=0;j<i;j++){const b=rects[j];if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>.6 &&
          Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>.6)overlap.push([names[j],names[i]]);}
      }
      for (const [idx,el] of shapes.entries()){
        if(out(el.getBoundingClientRect()))clipped.push('shape:'+idx);
        if(typeof el.getTotalLength!=='function') continue;
        const len=el.getTotalLength(), cx=el.getScreenCTM(), count=Math.max(1,Math.ceil(len*scale(el)/1.5));
        const hits=new Set();
        for(let j=0;j<=count;j++){
          const p=el.getPointAtLength(len*j/count).matrixTransform(cx);
          rects.forEach((a,i)=>{if(p.x>a.left+1&&p.x<a.right-1&&p.y>a.top+1&&p.y<a.bottom-1)hits.add(names[i]);});
        }
        for(const name of hits)crossings.push([idx,name]);
      }
      return {width:innerWidth,height:innerHeight,scrollWidth:Math.max(root.scrollWidth,body.scrollWidth),
        background:getComputedStyle(body).backgroundColor,portrait:matchMedia('(orientation:portrait)').matches,
        svgWidth:r.width,svgHeight:r.height,fontMin:Math.min(...sizes),strokeMin:Math.min(...stroke),
        labels:names,overlap,clipped,crossings,small};
    }""")


def _open(chromium, kind):
    ctx = chromium.new_context(viewport={"width":360,"height":780}, device_scale_factor=1,
                               is_mobile=True, has_touch=True, service_workers="block",color_scheme="light")
    requests, errors = [], []
    def block(route):
        requests.append(route.request.url)
        route.abort()
    ctx.route("**/*", block)
    page=ctx.new_page()
    page.on("pageerror", lambda e:errors.append(str(e)))
    page.set_content(render_theory_preview(kind))
    return ctx,page,requests,errors


@pytest.mark.parametrize("kind",tuple(DIAGRAMS))
def test_schemdraw_portrait(chromium,kind):
    ctx,page,requests,errors=_open(chromium,kind)
    try:
        m=_metrics(page)
        assert (m["width"],m["height"],m["scrollWidth"])==(360,780,360),m
        assert m["portrait"] and m["background"]=="rgb(255, 255, 255)"
        assert m["labels"] and 300<=m["svgWidth"]<=360 and m["strokeMin"]>=1.0,m
        assert not (m["overlap"] or m["clipped"] or m["crossings"] or m["small"]),m
        assert not errors and not requests,(errors,requests)
        if out:=os.environ.get("V25_THEORY_RENDER_DIR"):
            out=Path(out)
            out.mkdir(parents=True,exist_ok=True)
            m.update(external_requests=len(requests),page_errors=len(errors),browser=chromium.version)
            (out/f"{kind}.json").write_text(json.dumps(m,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
            page.screenshot(path=out/f"{kind}.png",animations="disabled")
    finally:
        ctx.close()


def test_diagram_audit_rejects_injected_defects(chromium):
    ctx,page,_,_=_open(chromium,"parallel_rlc")
    try:
        page.locator('svg').evaluate("""svg=>{
          const orig=svg.querySelector('text'), clone=orig.cloneNode(true);
          svg.appendChild(clone); const x=orig.getBBox();
          const line=document.createElementNS(svg.namespaceURI,'line');
          for (const [key,val] of Object.entries({x1:x.x-2,x2:x.x+x.width+2,y1:x.y+x.height/2,
              y2:x.y+x.height/2,stroke:'#123'})) line.setAttribute(key,val);
          svg.appendChild(line);
          svg.querySelectorAll('text')[1].setAttribute('transform','translate(0 -1500)');
          svg.querySelectorAll('text')[2].setAttribute('font-size','3');
        }""")
        m=_metrics(page)
        assert m["overlap"] and m["clipped"] and m["crossings"] and m["small"],m
        page.locator("svg").evaluate("s=>s.style.width='720px'")
        assert _metrics(page)["scrollWidth"]>360
    finally:
        ctx.close()
