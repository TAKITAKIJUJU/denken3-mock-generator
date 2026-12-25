"""CP37: owner-only retirement of CP31's offline past exam, retain old pending data."""
import json,os,subprocess
from pathlib import Path
from playwright.sync_api import expect,sync_playwright
R=Path(__file__).resolve().parents[1]
proc=subprocess.Popen(["node",str(R/"online/cp31-sync-server.mjs")],cwd=R,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
try:
 info=json.loads(proc.stdout.readline())
 base=f"https://127.0.0.1:{info['port']}"
 checks=[]
 with sync_playwright() as p:
  browser=p.chromium.launch(executable_path=os.environ["CHROMIUM"],headless=True,args=["--no-sandbox","--ignore-certificate-errors"])
  ctx=browser.new_context(viewport={"width":360,"height":780},color_scheme="light",is_mobile=True,has_touch=True,ignore_https_errors=True)
  page=ctx.new_page();errors=[];page.on("pageerror",lambda e:errors.append(str(e)))
  page.goto(base+"/private-login");page.fill("#private",info["loginPin"]);page.click("button[type=submit]")
  page.wait_for_selector("[data-sitting='theory:2026:first'] summary")
  assert page.locator("[data-offline-bar], [data-offline-shelf]").count()==0
  assert page.get_by_text("オフライン管理",exact=True).count()==0
  assert page.evaluate("async()=> (await navigator.serviceWorker.getRegistrations()).length")==0
  assert page.evaluate("()=>getComputedStyle(document.body).backgroundColor")=="rgb(255, 255, 255)"
  assert page.evaluate("()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth")
  checks.append("online home / no offline entry or new SW / white 360 px")
  for suffix in ["manifest","pack?index=10001"]:
   assert ctx.request.get(base+"/api/offline-past/"+suffix).status==410
  assert ctx.request.get(base+"/").headers.get("x-cbt-offline-shell") is None
  guest=browser.new_context(ignore_https_errors=True)
  for suffix in ["manifest","pack?index=10001","sync"]:
   assert guest.request.get(base+"/api/offline-past/"+suffix).status in (401,404)
  assert guest.request.get(base+"/cp31-sw.js").status==404
  checks.append("authenticated downloads retired / unauthenticated private routes closed")
  # Simulated old cached pack, IDB-only conflicting pending result, unanswered draft,
  # unrelated cache and durable online queue must not be removed by retirement.
  page.evaluate("""async()=>{await idbOp("packs","readwrite",s=>s.put({index:10001,title:"old"}));
  await idbOp("pending","readwrite",s=>s.put({offlineAttemptId:"old-attempt-123",status:"conflict",ownerPrefix:"123456789abc"}));
  localStorage.setItem(OFFLINE_DRAFT_KEY,JSON.stringify({answers:{"1.1":"2"}}));
  await caches.open("denken3-cbt-shell-old");await caches.open("unrelated-cache");
  await navigator.serviceWorker.register("/cp31-sw.js",{scope:"/"}); }""")
  page.wait_for_function("async()=> (await navigator.serviceWorker.getRegistrations()).length===0")
  assert page.evaluate("async()=>!(await caches.keys()).some(n=>n.startsWith('denken3-cbt-shell-')) && (await caches.keys()).includes('unrelated-cache')")
  assert page.evaluate("async()=> (await idbOp('packs','readonly',s=>s.get(10001))).title==='old'")
  checks.append("retirement SW unregisters and only purges its shell cache")
  page.reload();page.wait_for_selector("[data-sync-banner='offline-pending']")
  assert page.locator("[data-sync-banner='offline-draft']").count()==1
  assert page.evaluate("async()=> (await getAllOfflinePending()).length===1")
  assert page.locator("[data-offline-bar], [data-offline-shelf]").count()==0
  assert not errors, errors
  checks.append("IDB-only pending and unfinished old draft survive reload and can be exported")
  browser.close()
 print(json.dumps({"checks":checks,"pass":len(checks),"fail":0},ensure_ascii=False))
finally:
 proc.terminate()
 try:proc.wait(timeout=5)
 except:proc.kill()
