"""Exercise candidate HTML at phone widths without sending it to a web service."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

from playwright.sync_api import sync_playwright

LAYOUTS = [(320,700,100),(390,844,100),(412,890,100),(320,700,200),(844,390,200)]
MEASURE = """() => ({
  pageOver:document.documentElement.scrollWidth-innerWidth,
  math:document.querySelectorAll('math').length,
  svg:document.querySelectorAll('svg').length,
  figures:document.querySelectorAll('figure').length,
  sections:document.querySelectorAll('article,section').length,
  images:[...document.images].length,
  broken:[...document.images].filter(x=>!x.complete || !x.naturalWidth).length
})"""


def run(browser, kind, path):
    states = []
    for width, height, zoom in LAYOUTS:
        context = browser.new_context(viewport={"width":width,"height":height},
                                      is_mobile=True,has_touch=True,offline=True,
                                      service_workers="block")
        page = context.new_page()
        exterior=[]
        errors=[]
        page.on("pageerror",lambda error:errors.append(str(error)))
        page.on("request",lambda r:exterior.append(r.url.split(":",1)[0]) if
                not r.url.startswith(("data:","file:","blob:")) else None)
        try:
            page.goto(path.as_uri(),wait_until="load")
            if zoom!=100:
                page.evaluate("zoom => {document.documentElement.style.fontSize=zoom+'%'}",zoom)
            # Force below-the-fold layout and decode on the same document.
            page.evaluate("""async () => {
                for (const img of document.images) { img.loading='eager'; await Promise.race([img.decode().catch(()=>{}),new Promise(r=>setTimeout(r,400))]); }
                scrollTo(0,document.body.scrollHeight);
                await new Promise(r=>setTimeout(r,80));
            }""")
            data=page.evaluate(MEASURE)
            if kind=="blind":
                # No answer scripts or embedded solution keys in the held paper.
                data["activeScripts"]=page.locator("script, iframe, object, embed").count()
                data["reviewAttributes"]=page.locator(
                    "[data-correct],[data-choice-id],[data-answer],[data-answer-key],[data-rationale]").count()
            states.append({"width":width,"height":height,"zoom":zoom,**data,
                           "externalRequestSchemes":exterior,"errors":errors})
        finally:
            context.close()
    return {"kind":kind,"file":path.name,"sha256":hashlib.sha256(path.read_bytes()).hexdigest(),
            "states":states}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--entry",action="append",nargs=2,required=True,metavar=("KIND","PRIVATE_HTML"))
    a=p.parse_args()
    with sync_playwright() as pw:
        browser=pw.chromium.launch(executable_path=shutil.which("chromium"))
        result={"engine":browser.version,"scope":"offline phone emulation; not physical Android or rendered correctness",
                "files":[run(browser,kind,Path(path).resolve(strict=True)) for kind,path in a.entry]}
        browser.close()
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if any(s["broken"] or s["pageOver"]>1 or s["errors"] or s["externalRequestSchemes"] or
           s.get("activeScripts") or s.get("reviewAttributes")
           for x in result["files"] for s in x["states"]):
        raise SystemExit(1)


if __name__=="__main__":
    main()
