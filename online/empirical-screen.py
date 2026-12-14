"""Synthetic owner fixture only. Browser routes go to loopback Miniflare."""
import contextlib,json,subprocess,urllib.request,urllib.error,sys
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
if len(sys.argv) not in {4,5,6}:
 raise SystemExit("Usage: python empirical-screen.py GUEST_BANK PRIVATE_BANK SHELL [CHROMIUM [LAW_DIRECTORY]]")
js=Path(__file__).with_name("empirical-worker-check.mjs")
p=subprocess.Popen(["node",str(js),*sys.argv[1:4],*sys.argv[5:],"--serve"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
try:
 d=json.loads(p.stdout.readline());origin="https://cbt.tshr-admin.com"
 print(d["modeLabel"],flush=True)
 with sync_playwright() as pw:
  b=pw.chromium.launch(executable_path=sys.argv[4] if len(sys.argv)>=5 else None,args=["--no-sandbox"])
  for w in (320,390,412):
   for owner in (False,True):
    ctx=b.new_context(viewport={"width":w,"height":800},is_mobile=True,has_touch=True)
    if owner:ctx.add_cookies([{"name":"__Host-cbt_private","value":d["login"],"url":origin,"secure":True,"httpOnly":True}])
    def proxy(route):
     r=route.request
     if not r.url.startswith(origin+"/"):return route.abort()
     q=urllib.request.Request("http://127.0.0.1:"+str(d["port"])+r.url[len(origin):],data=r.post_data_buffer,method=r.method,
       headers={k:v for k,v in r.all_headers().items() if k in ("cookie","content-type","origin")})
     try:z=urllib.request.urlopen(q,timeout=20)
     except urllib.error.HTTPError as e:z=e
     with z:route.fulfill(status=z.status,headers={k:v for k,v in z.headers.items() if k.lower() not in ("content-length","connection","transfer-encoding")},body=z.read())
    ctx.route("**/*",proxy)
    page=ctx.new_page(); errors=[];page.on("pageerror",lambda err:errors.append(str(err)))
    page.goto(origin+"/mock")
    expect(page.get_by_role("heading",name="模試の選び方")).to_be_visible()
    expect(page.get_by_role("link",name="本人専用版",exact=False)).to_have_count(0)
    def button(name):return page.get_by_role('button',name=name,exact=True)
    def fits():
     assert not errors,errors
     assert page.evaluate("document.documentElement.scrollWidth <= innerWidth+1")
    fits()
    if owner:
     panel=page.locator("section").filter(has=page.get_by_role("heading",name="D 筆記試験再現型",exact=True))
     expect(panel).to_be_visible()
     panel.locator("select").select_option("law")
     button("再現型を生成する").click()
     expect(page.get_by_role("dialog")).to_be_visible(timeout=9000)
     page.locator("dialog").get_by_role("button",name="開始する",exact=True).click()
     expect(page.locator("#question-heading")).to_be_visible()
     expect(page.get_by_text("今回の構成",exact=False)).to_have_count(0)
     fits()
     page.locator("label.choice").first.click()
     button("メニュー").click()
     button("終了確認へ").click()
     button("提出して採点").click()
     expect(page.get_by_role("heading",name="今回の構成（表示全問）")).to_be_visible()
     fits()
     button("問題別に復習").click()
     expect(page.locator(".review-details")).to_have_count(1)
     expect(page.locator(".review-formula-error")).to_have_count(0)
     if len(sys.argv)<6:expect(page.get_by_text("試験用解説",exact=False)).to_have_count(1)
     fits()
    else:
     expect(button("再現型を生成する")).to_have_count(0)
    if len(sys.argv)<6:
     page.goto(origin+"/practice?subject=law")
     panel=page.get_by_role("button",name="承認済みの大問を選ぶ",exact=True)
     expect(panel).to_have_count(2 if owner else 0)
     fits()
     if owner:
      page.goto(origin+"/practice?subject=missing")
      expect(page.get_by_text("指定の科目で弱点補強に利用できる",exact=False)).to_be_visible()
      expect(panel).to_have_count(0)
      page.goto(origin+"/practice?subject=law&topic=missing")
      expect(page.get_by_text("指定の科目・分野で利用できる",exact=False)).to_be_visible()
      expect(panel).to_have_count(1)
      page.goto(origin+"/practice")
      count=page.get_by_label("バンクの希望大問数",exact=True)
      field=page.locator("section").filter(has=page.get_by_role("heading",name="F 弱点補強 · 承認済みバンク",exact=True))
      field.locator("select").first.select_option(index=0)
      for idx in range(3):
       field.locator("select").first.select_option(index=idx)
       expect(count).to_have_value("1")
      for i in range(3):
       page.goto(origin+"/practice?subject=law&topic="+"&view="+str(i))
       expect(panel).to_have_count(2)
       expect(count.locator("option")).to_have_count(2)
       if i==2:count.select_option("3")
       panel.nth(min(i,1)).click()
       expect(page.get_by_role("dialog")).to_be_visible(timeout=9000)
       if i==2:expect(page.locator("dialog")).to_contain_text("3大問")
       page.locator("dialog").get_by_role("button",name="開始する",exact=True).click()
       expect(page.locator("#question-heading")).to_be_visible()
       fits()
       page.locator("label.choice").first.click()
       button("メニュー").click()
       button("終了確認へ").click()
       button("提出して採点").click()
       button("問題別に復習").click()
       expect(page.get_by_text("試験用解説",exact=False).first).to_be_visible()
       fits()
      print(w,"scoped selectors + isolated synthetic E, F single & F set and review OK",flush=True)
    print(w,"local owner (course, generate, start, answer, submit, counts, review)" if owner else "guest gate","OK",flush=True);ctx.close()
finally:
 p.stdin.close()
 with contextlib.suppress(subprocess.TimeoutExpired):p.wait(timeout=5)
 if p.poll() is None:p.terminate()
