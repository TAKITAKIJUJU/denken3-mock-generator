"""Actual private Worker via loopback, synthetic histories; no live browser data."""
from pathlib import Path
import json,csv,re,io,os,subprocess,atexit
from playwright.sync_api import sync_playwright, expect
W=Path(__file__).resolve().parents[4]
P=W/"cp38";E=P/"evidence";S=E/"screens"
proc=subprocess.Popen(["node",str(Path(__file__).with_name("cp38-actual-server.mjs"))],stdout=subprocess.PIPE,stderr=open(E/"actual-fixture-errors.log","w"),text=True)
def cleanup():
 proc.terminate()
 try:proc.wait(timeout=5)
 except:proc.kill()
atexit.register(cleanup)
info=json.loads(proc.stdout.readline());base="https://127.0.0.1:"+str(info["port"])
checks=[]; errors=[]
with sync_playwright() as p:
 browser=p.chromium.launch(executable_path=os.environ.get("CHROMIUM","/tmp/chromium"),headless=True,args=["--no-sandbox","--ignore-certificate-errors","--disable-dev-shm-usage","--disable-gpu"])
 for width in [360,393,412]:
  ctx=browser.new_context(viewport={"width":width,"height":780},device_scale_factor=1,color_scheme="light",is_mobile=True,has_touch=True,accept_downloads=True,ignore_https_errors=True)
  page=ctx.new_page();page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(base+"/private-login");page.fill("#private",info["loginPin"]);page.click("button[type='submit']")
  page.wait_for_selector(".cp38-overview");packet=page.evaluate("async()=>await api('past-history?dashboard=1')")
  assert len(packet["entries"])==17
  assert page.locator(".cp38-segment").count()==1 and page.locator(".cp38-overview").is_visible()
  assert page.locator(".cp38-sitting").count()==35
  assert page.locator(".cp38-detail").is_hidden()
  assert page.locator(".cp38-detail").get_attribute("data-drawn") is None
  for key,subject in [("theory","理論"),("power","電力"),("law","法規")]:
   page.locator(f"button[data-subject='{key}']").click()
   page.wait_for_selector(".cp38-overview")
   assert page.locator(".cp38-sitting").count()==35
   assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
   assert page.evaluate("getComputedStyle(document.body).backgroundColor")== "rgb(255, 255, 255)"
   assert page.evaluate("getComputedStyle(document.querySelector('.cp38')).color")=="rgb(0, 0, 0)"
   assert page.locator(".cp38-detail").is_hidden()
   assert page.locator(".cp38-detail").get_attribute("data-drawn") is None
   assert page.locator(".cp38-overview").bounding_box()["height"]<=256
   # Verify actual CSS viewport, not 720 physical pixels.
   assert page.evaluate("innerWidth")==width
   assert page.evaluate("Math.min(...[...document.querySelectorAll('.cp38-nav button,.cp38-disclosure')].map(x=>x.getBoundingClientRect().height))")>=44
   page.evaluate("scrollTo(0,0)")
   if width==360 or key=="theory":page.screenshot(path=str(S/f"{key}-{width}-compact.png"))
   page.locator(".cp38-disclosure").click()
   expect(page.locator(".cp38-detail")).to_be_visible()
   assert page.locator(".cp38-detail").get_attribute("data-drawn")=="true"
   assert page.evaluate("document.documentElement.scrollWidth<=innerWidth+1")
   expect(page.get_by_role("heading",name="A問題・B問題")).to_be_visible()
   expect(page.get_by_role("heading",name="分野別正答率")).to_be_visible()
   expect(page.get_by_role("heading",name="AI共有用CSV")).to_be_visible()
   page.get_by_role("button",name="直近10回",exact=True).click()
   assert page.get_by_role("button",name="直近10回").get_attribute("aria-pressed")=="true"
   if width==360 or key=="theory":
    page.evaluate("scrollTo(0,0)")
    page.locator(".cp38-detail").screenshot(path=str(S/f"{key}-{width}-detail.png"),animations="disabled")
   page.locator(".cp38-disclosure").click();assert page.locator(".cp38-detail").is_hidden()
   checks.append(f"{key}-{width}: 35 cards / compact / details / chart / no horizontal overflow")
  # Mode-exclusive history and compact card expansion; no score dashboard in mock.
  page.get_by_role("button",name="オリジナル模試",exact=True).click()
  assert page.locator(".cp38-overview").count()==0 and page.locator(".cp38-detail").count()==0
  assert page.locator(".cp38-sitting").count()==0
  page.get_by_role("button",name="過去問そのまま",exact=True).click()
  page.get_by_role("button",name="理論",exact=True).click()
  card=page.locator("[data-sitting='theory:2025:first']")
  assert not card.evaluate("e=>e.open");card.locator("summary").click();assert card.evaluate("e=>e.open")
  expect(card.get_by_role("button",name="結果・解説")).to_have_count(6,timeout=7000)
  expect(card.get_by_role("button",name="理論 2025年度上期 開始")).to_have_count(1)
  if width==360:card.screenshot(path=str(S/"theory-360-expanded-card.png"))
  card.locator("summary").click();assert not card.evaluate("e=>e.open")
  page.locator(".cp38-list-head select").select_option("2025")
  assert page.locator(".cp38-sitting").count()==2
  page.locator(".cp38-list-head select").select_option("")
  assert page.locator(".cp38-sitting").count()==35
  checks.append(f"{width}: mode isolation / year filter / result history / start button")
  if width==360:
   # Browser downloads are actual file captures, compared against the owner API projection.
   page.locator(".cp38-disclosure").click()
   export=page.locator(".cp38-card",has=page.get_by_role("heading",name="AI共有用CSV"))
   for scope in ["theory","all"]:
    export.locator("select").select_option(scope)
    for kind,button in [("attempt","受験単位CSV"),("question","設問単位CSV")]:
     with page.expect_download() as dl:export.get_by_role("button",name=button,exact=True).click()
     download=dl.value
     filename=P/f"isolated-{kind}-{scope}.csv";download.save_as(filename)
     raw=filename.read_bytes();assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw
     rows=list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
     es=[e for e in packet["entries"] if scope=="all" or e["subject"]==scope]
     if kind=="attempt":
      assert len(rows)==len(es)
      for row,e in zip(rows,es):
       assert (row["受験ID"],int(row["得点"]),int(row["満点"]))==(e["id"],e["score"],e["maximum"])
       assert row["A取得点"]==str(e["sections"]["A"]["earned"])
     else:
      ps=[(e,q) for e in es for q in e["parts"]]
      assert len(rows)==len(ps)
      for row,(e,q) in zip(rows,ps):
       assert row["受験ID"]==e["id"] and row["問題ID"]==q["questionId"]
       assert row["配点"]==str(q["points"]) and row["取得点"]==(str(q["earned"]) if q["earned"] is not None else "")
       assert row["正答"]==" / ".join(map(str,q["correct"] or []))
     assert "認証情報" not in raw.decode("utf-8-sig").splitlines()[0] and "選択肢全文" not in raw.decode("utf-8-sig").splitlines()[0]
     filename.unlink()
   assert page.evaluate("s=>cp38CSVField(s)","=2+2")==chr(34)+"'=2+2"+chr(34)
   assert page.evaluate("s=>cp38CSVField(s)", "a,"+chr(34)+"b"+chr(34))==chr(34)+"a,"+chr(34)*2+"b"+chr(34)*3
   checks.append("actual four CSV downloads / BOM / CRLF / rows / score and question parity / formula protection")
   # Verify CP35/CP34 actual review still accessible using the same card.
   page.locator(".cp38-disclosure").click()
   card=page.locator("[data-sitting='theory:2025:first']");card.locator("summary").click()
   card.get_by_role("button",name="結果・解説").first.click()
   page.get_by_text("答え合わせを見る",exact=True).click()
   page.locator(".review-outcome-answers").first.wait_for()
   assert page.locator(".review-outcome-score").first.count()==1
   page.evaluate("moveTo(1)")
   page.get_by_role("button",name="詳細解説を表示",exact=True).first.click()
   page.wait_for_selector(".past-imported-review",timeout=15000)
   checks.append("existing result / CP35 card / CP34 additional explanation via card")
  ctx.close()
 # Zero and one record metrics (pure UI calculation uses actual functions).
 ctx=browser.new_context(viewport={"width":360,"height":780},ignore_https_errors=True)
 page=ctx.new_page()
 ctx.add_cookies([{"name":"__Host-cbt_private","value":info["sessionToken"],"url":base,"secure":True,"httpOnly":True},{"name":"__Host-cbt_session","value":"1"*64,"url":base,"secure":True,"httpOnly":True}])
 page.goto(base+"/");page.wait_for_selector(".cp38-overview")
 assert page.locator(".cp38-big strong").inner_text()=="—"
 assert page.locator(".cp38-sitting").count()==35
 page.locator(".cp38-disclosure").click();assert page.get_by_text("対象の採点済み記録はまだありません。",exact=True).count()==1
 assert page.evaluate("""()=>{const z=cp38Metrics([]),o=cp38Metrics([{scope:"full",maximum:100,score:73}]);return z.mean===null&&o.mean===73&&o.minimum===73&&o.delta===null&&o.goal===1}""")
 checks.append("zero record / one record / no invented zero")
 browser.close()
assert not errors,errors
(E/"dashboard-browser.json").write_text(json.dumps({"passed":len(checks),"checks":checks,"screens":sorted(x.name for x in S.glob("*.png")),"pageErrors":errors,"syntheticOnly":True},ensure_ascii=False,indent=2))
print(json.dumps({"passed":len(checks),"screens":len(list(S.glob("*.png")))},ensure_ascii=False))
