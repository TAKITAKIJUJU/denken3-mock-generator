// Run against a compiled local C28 Worker and private, content-addressed copies.
// No real credentials, history, Worker deployments, external PDF loads or egress.
import assert from "node:assert/strict";
import {createHash, randomBytes} from "node:crypto";
import {readFile, readdir} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {Miniflare} from "miniflare";

const [candidate,materials,guestObjects,ownerObjects] = process.argv.slice(2);
const root=fileURLToPath(new URL("./",import.meta.url));
const hash=b=>createHash("sha256").update(b).digest("hex");
const json=async p=>JSON.parse(await readFile(p,"utf8"));
const origin="https://cbt.tshr-admin.com";
const key=randomBytes(32).toString("hex"),historyKey=randomBytes(32).toString("hex");
const check=(v,label)=>assert(v,label);
const info={production:false,androidRealDevice:false,mode:"Chromium touchscreen emulation + page-scale zoom",
  source:"existing keyless theory E (public official-reference objects), approved C theory/power/law and E owned copies",
  cases:[],externalPdfOpened:false,blockedSaveRequests:0,gateway503Retries:0,workerRequests:0,layouts:0};
let m,browser,phase="input";
async function bootstrap(){
  check(candidate&&materials&&guestObjects&&ownerObjects,"arguments");
  const [modules,pins,metadata,owner,guest]=await Promise.all([
    json(join(candidate,"modules.json")),json(join(candidate,"sha256.json")),json(join(candidate,"metadata.json")),
    readFile(join(materials,"owner-catalog.json")),readFile(join(materials,"guest-catalog.json"))]);
  check(Object.keys(modules).length===Object.keys(pins).length&&Object.entries(modules).every(([n,b])=>hash(b)===pins[n]),"candidate-pins");
  const bindings=Object.fromEntries(metadata.bindings.filter(x=>x.type==="plain_text").map(x=>[x.name,x.text]));
  const pin=(await readFile(join(materials,"overlay","overlay.sha256"),"utf8")).trim();
  check(/^[0-9a-f]{64}$/.test(pin)&&hash(await readFile(join(materials,"overlay","objects",pin)))===pin,"overlay-pin");
  m=new Miniflare({
    compatibilityDate:metadata.compatibility_date,modulesRoot:root,
    modules:[metadata.main_module,...Object.keys(modules).filter(n=>n!==metadata.main_module)]
      .map(n=>({type:"ESModule",path:join(root,n),contents:modules[n]})),
    bindings:{HOST:new URL(origin).host,CATALOG:hash(owner),GUEST_CATALOG:hash(guest),GUEST_READY:"yes",PERSONAL_OWNER:"yes",
      PERSONAL_KEY:key,PERSONAL_HISTORY_KEY:historyKey,PERSONAL_STUDY_MODE:"owner-v1",PERSONAL_STUDY_PIN:pin,...bindings},
    d1Databases:{DB:"mobile-personal",GUEST_DB:"mobile-guest"},r2Buckets:{BANK:"mobile-personal",GUEST_BANK:"mobile-guest"},
    ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"].map((n,i)=>
      [n,{simple:{limit:600,period:60},namespace_id:String(28792001+i)}])),
    outboundService:()=>{throw Error("egress denied");}
  });
  const migrations=(await readdir(join(root,"migrations"))).filter(n=>/^000[1-9]_/.test(n)).map(n=>"migrations/"+n).sort();
  for(const [dbName,bucket,base,dirs] of [["DB","BANK",owner,[ownerObjects,join(materials,"overlay","objects")]],["GUEST_DB","GUEST_BANK",guest,[guestObjects]]]){
    const db=await m.getD1Database(dbName);
    for(const f of [...migrations,...(dbName==="GUEST_DB"?["guest-scope.sql"]:[])]){
      const stmts=(await readFile(join(root,f),"utf8")).split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean);
      await db.batch(stmts.map(x=>db.prepare(x)));
    }
    const r=await m.getR2Bucket(bucket);
    await r.put("cbt/v1/"+hash(base),base);
    for(const dir of dirs){
      const names=(await readdir(dir)).filter(n=>/^[0-9a-f]{64}$/.test(n));
      for(let i=0;i<names.length;i+=8)await Promise.all(names.slice(i,i+8).map(async n=>{
        const b=await readFile(join(dir,n));check(hash(b)===n,"object-pin");await r.put("cbt/v1/"+n,b);
      }));
    }
    if(dbName==="DB")await db.prepare("INSERT INTO private_study_head VALUES(1,?,?,1,'[]')").bind(hash(base),pin).run();
  }
}

async function flow(width,subject,loggedIn){
  const kind=loggedIn?"authenticated":"keyless";
  phase=`${kind}-${width}-${subject}:context`;
  const context=await browser.newContext({viewport:{width,height:820},hasTouch:true,isMobile:true,deviceScaleFactor:2,serviceWorkers:"block"});
  const p=await context.newPage();p.setDefaultTimeout(12000);
  const errors=[];let offline=false,proxyFailure=false,courseReply,analysisReply;
  const wait=async locator=>locator.waitFor({state:"visible"});
  const heading=t=>p.getByRole("heading",{name:t,exact:true});
  const btn=t=>p.getByRole("button",{name:t,exact:true});
  const link=t=>p.getByRole("link",{name:t,exact:true});
  const go=path=>p.goto(origin+path);
  const assertPage=async (label,w)=>{
    phase=`${kind}-${width}-${subject}:${label}`;
    const d=await p.evaluate(()=>({width:innerWidth,viewport:document.documentElement.clientWidth,
       page:document.documentElement.scrollWidth,main:document.querySelector("main")?.scrollWidth,
       foot:document.querySelector(".cbt-footer:not([hidden])")?.scrollWidth??0}));
    check(Math.abs(d.width-w)<=1&&d.page<=w+1&&d.main<=w+1&&d.foot<=w+1, "layout-"+JSON.stringify(d));
    info.layouts++;
  };
  p.on("pageerror",e=>errors.push(e.name));
  await context.route("**/*",async route=>{
    try{
      const req=route.request(),u=new URL(req.url());
      check(u.origin===origin,"foreign-request");
      if(offline){
        if(u.pathname==="/api/save")info.blockedSaveRequests++;
        return await route.abort("internetdisconnected");
      }
      if(proxyFailure && u.pathname==="/api/save"){
        proxyFailure=false;
        info.gateway503Retries++;
        return await route.fulfill({status:503,contentType:"text/plain",body:"Temporary gateway error"});
      }
      const headers=new Headers(await req.allHeaders());
      for(const h of ["host","connection","content-length","accept-encoding"])headers.delete(h);
      const response=await m.dispatchFetch(u.href,{method:req.method(),headers,redirect:"manual",body:req.postDataBuffer()??undefined});
      const content=Buffer.from(await response.arrayBuffer()),rh=Object.fromEntries(response.headers);
      info.workerRequests++;
      check(!content.includes(key)&&!content.includes(historyKey),"secret-in-body");
      if(u.pathname==="/api/courses"&&response.ok)courseReply=JSON.parse(content);
      if(u.pathname==="/api/analysis"&&response.ok)analysisReply=JSON.parse(content);
      if(/^\/api\/(courses|plans|instant|start)$/.test(u.pathname)&&/"(?:correct|rationales|lines)"\s*:/.test(content))
        errors.push("pre-grade leak");
      for(const h of ["content-encoding","content-length","connection","transfer-encoding"])delete rh[h];
      // Playwright route bridge must preserve the login Cookie on a 303.
      // Validate the location before manually following it in the caller.
      if(u.pathname==="/private-login"&&req.method()==="POST"){
        check(response.status===303&&rh.location==="/"&&rh["set-cookie"],"isolated-login-response");
        delete rh.location;return await route.fulfill({status:200,headers:{...rh,"content-type":"text/html"},body:"<title>Redirect</title>"});
      }
      await route.fulfill({status:response.status,headers:rh,body:content});
    }catch(e){errors.push(e.message);await route.abort().catch(()=>{});}
  });
  try{
    if(loggedIn){
      await go("/private-login");await p.locator("#private").fill(key);
      await btn("学習を始める").tap();await p.waitForFunction(()=>document.title==="Redirect");
    }
    await go("/");await wait(heading("次の学習"));await assertPage("home",width);
    check(await p.locator("#private").count()===0,"home-key-not-required");
    check(Boolean(courseReply?.guest)===!loggedIn,"scope");
    await link("模試を選ぶ").tap();await wait(heading("模試の選び方"));await assertPage("mock",width);
    if(process.env.STUDY_UI_EVIDENCE_DIR)await p.screenshot({path:join(process.env.STUDY_UI_EVIDENCE_DIR,`${kind}-${width}-mock.png`),scale:"css"});
    await p.goBack();await wait(heading("次の学習"));await p.goForward();await wait(heading("模試の選び方"));
    if(loggedIn){
      await go("/practice?subject="+subject);
      if(subject==="law"){
        await wait(p.getByText("指定の科目で弱点補強に利用できる承認済みバンクの大問はありません。",{exact:true}));
        check(await p.locator("#bank-reinforce").count()===0,"no-law-approved-bank");
      }else{
        await wait(heading("E 分野別 · 承認済みバンク"));
        await wait(heading("F 弱点補強 · 承認済みバンク"));
      }
      await assertPage("practice-inventory",width);
      await go("/mock");
      const panel=p.locator("section").filter({has:heading("C 年度別の改変模試")});
      await panel.getByLabel("科目",{exact:true}).selectOption(subject);
      const option=courseReply.instant.find(x=>x.subject===subject);
      check(option.cSittings.length===1,"sitting-available");
      await panel.getByLabel("年度・試験回",{exact:true}).selectOption("sitting:"+option.cSittings[0].sitting);
      await panel.getByRole("button",{name:"改変模試を準備する",exact:true}).tap();
    }else{
      await go("/practice");
      const panel=p.locator("section").filter({has:heading("E 分野別演習 · 部分演習")}).first();
      await panel.getByLabel("科目",{exact:true}).selectOption("theory");
      await panel.getByLabel("希望大問数",{exact:true}).selectOption("1");
      await panel.getByRole("button",{name:"編成を確認",exact:true}).tap();
    }
    let dialog=p.getByRole("dialog");
    await dialog.getByRole("button",{name:"開始する",exact:true}).tap();
    const q=p.locator("#question-heading");
    await wait(q);await assertPage("prompt",width);
    const choice=p.locator(".choice input");
    if(!loggedIn){
      const pdf=p.locator('a[href^="https://www.shiken.or.jp/"][target="_blank"]').first();
      check(await pdf.count()===1,"official-pdf-page-link");
    }
    if(loggedIn){
      await btn("次へ").tap();
      await btn("前へ").tap();
      await btn("問題一覧").tap();
      dialog=p.getByRole("dialog");
      const optional=dialog.locator(".jump-grid button").filter({hasText:"選択B未選択"}).first();
      if(subject==="theory"){
        await optional.tap();
        await btn("このB問題を選ぶ").tap();
        await wait(p.getByText("選択B・採点対象",{exact:true}));
        await wait(p.locator("#save-status").getByText("保存済",{exact:true}));
        await btn("問題一覧").tap();
        await dialog.locator(".jump-grid button").first().tap();
      }else{
        check(await optional.count()===0,"no-optional-b");
        await btn("全問").press("Escape");
        await dialog.waitFor({state:"hidden"});
      }
    }
    await assertPage("pre-save",width);
    offline=true;
    const chosen=choice.first();
    await chosen.check();
    await wait(p.locator("#save-status").getByText("未保存",{exact:true}));
    await wait(btn("保存を再試行"));
    offline=false;
    await btn("保存を再試行").tap();
    await wait(p.locator("#save-status").getByText("保存済",{exact:true}));
    const beforeReload=p.url();
    await p.reload();await wait(q);
    check(p.url()===beforeReload&&await chosen.isChecked(),"preserved-after-reload");
    await assertPage("reloaded",width);
    if(loggedIn && subject==="power"){
      proxyFailure=true;
      await btn("見直し").tap();
      await wait(p.locator("#save-status").getByText("未保存",{exact:true}));
      await wait(q);
      check(await chosen.isChecked()&&!await p.locator("#view-scope-changed").isVisible(),"gateway-not-scope-change");
      await btn("保存を再試行").tap();
      await wait(p.locator("#save-status").getByText("保存済",{exact:true}));
    }
    const expiredSession=loggedIn&&subject==="theory";
    if(expiredSession){
      phase=`${kind}-${width}-${subject}:scope-switch`;
      const rightful=(await context.cookies()).find(c=>c.name==="__Host-cbt_private");
      check(rightful?.httpOnly,"secure-auth-cookie");
      await context.clearCookies({name:"__Host-cbt_private"});
      await btn("見直し").tap();
      await wait(p.locator("#view-scope-changed"));
      check(await q.count()===0,"cleared-stale-exam-dom");
      await context.addCookies([rightful]);
      await p.reload();await wait(q);
      check(await chosen.isChecked()&&await btn("見直し").getAttribute("aria-pressed")==="false","scope-write-rejected-original-resumed");
    }
    const landscapeWidth=820;
    await p.setViewportSize({width:landscapeWidth,height:width});
    await assertPage("landscape",landscapeWidth);
    await p.setViewportSize({width,height:820});
    const cdp=await context.newCDPSession(p);
    await cdp.send("Emulation.setPageScaleFactor",{pageScaleFactor:2});
    await p.waitForFunction(()=>Math.abs(visualViewport.scale-2)<.01&&visualViewport.width<innerWidth*.51);
    await wait(q);
    const icons=await p.evaluate(()=>[...document.querySelectorAll(".cbt-footer button")].filter(b=>b.getBoundingClientRect().height>=32).length);
    check(icons===3,"zoom-controls-present");
    await btn("メニュー").tap();
    await wait(p.getByRole("dialog"));
    await p.keyboard.press("Escape");
    await p.getByRole("dialog").waitFor({state:"hidden"});
    await cdp.send("Emulation.setPageScaleFactor",{pageScaleFactor:1});
    await assertPage("pinch-reset",width);
    await btn("メニュー").tap();
    await btn("終了確認へ").tap();
    await btn("提出して採点").tap();
    await wait(btn("問題別に復習"));
    await assertPage("graded",width);
    await btn("問題別に復習").tap();
    await wait(q);
    const explanation=p.getByText("解説",{exact:true}).first();
    await wait(p.locator(".review-summary").first());
    await explanation.tap();
    await p.locator(".review-summary").first().waitFor({state:"hidden"});
    await explanation.tap();
    await wait(p.locator(".review-summary").first());
    await assertPage("review",width);
    await btn("採点結果へ").tap();
    await btn("成績分析へ").tap();
    await wait(heading("得点推移"));await wait(heading("弱点候補"));
    check(analysisReply.trend.length===1,"scope-trend");
    await assertPage("analysis",width);
    await go("/history");await assertPage("history",width);
    check(!errors.length,"browser-errors-"+errors.join(","));
    info.cases.push({kind,width,subject,saveRetry:true,reloadResume:true,landscapeWidth,androidPinchPageScale:2,
      browserBackAndForward:true,expiredSessionIsolation:expiredSession,graded:true,reopenedExplanation:true,analysisTrendCount:1});
  }finally{
    await context.close();
  }
}
try{
  await bootstrap();
  const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||"playwright");
  browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM,args:["--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
  info.browser=browser.version();
  for(const [i,width] of [320,390,412].entries()){
    await flow(width,"theory",false);
    await flow(width,["theory","power","law"][i],true);
  }
  console.log(JSON.stringify(info,null,2));
}catch(e){
  console.error(JSON.stringify({phase,error:e.message.split("\n")[0],line:e.stack?.split("\n").find(x=>x.includes("c28-mobile-check"))?.trim(),info}));
  process.exitCode=1;
}finally{
  await browser?.close();
  await m?.dispose();
}
