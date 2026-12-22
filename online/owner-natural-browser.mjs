import {migrateLocalPinLimit,pinFixture} from "./owner-auth-fixture.mjs";
// Read-only final production bundle + verified private artifacts; disposable in-memory D1/R2.
// No screenshots, HTML dumps, real credentials, external HTTP, or private failure messages.
import assert from "node:assert/strict";
import {isDeepStrictEqual} from "node:util";
import {createHash,randomBytes} from "node:crypto";
import {readFile,readdir,realpath} from "node:fs/promises";
import {tmpdir} from "node:os";
import {resolve,relative,isAbsolute,join} from "node:path";
import {fileURLToPath} from "node:url";
import {Miniflare} from "miniflare";

const here=fileURLToPath(new URL(".",import.meta.url));
const host="cbt.tshr-admin.com",origin="https://"+host,env=process.env;
const sha=b=>createHash("sha256").update(b).digest("hex");
let stage="arguments",routePath="",httpStatus=0;
const check=(v,id)=>{ if(!v){let e=new Error("test assertion");e.check=id;throw e;} };
async function artifact(path){
  const target=await realpath(path),allowed=await realpath(tmpdir()),repo=await realpath(resolve(here,".."));
  const inside=(d,p)=>{const r=relative(d,p);return Boolean(r)&&r!==".."&&!r.startsWith("../")&&!isAbsolute(r);};
  check(inside(allowed,target)&&!inside(repo,target),"private_path"); return target;
}
async function main(){
  assert(env.CLOUDFLARE_CF_FETCH_ENABLED==="false");
  process.umask(0o077);
  // Tests must supply the exact tools.production_cbt output, not a patched test entry.
  const [file,ownerFile,packDir,batchFile]=await Promise.all(process.argv.slice(2).map(artifact));
  const modules=JSON.parse(await readFile(file)),owner=await readFile(ownerFile),catalog=sha(owner),
    pack=JSON.parse(await readFile(join(packDir,"OWNER_NATURAL_MOCK_RELEASES.json"))),
    batch=JSON.parse(await readFile(batchFile)),prefix="cbt/route1-owner/v1/";
  check(modules["entry.mjs"]&&modules["passkey.mjs"]&&batch.approval===false,"source");
  const key=randomBytes(32).toString("hex"),history=randomBytes(32).toString("hex");
  // Representative authorized public catalog (entirely synthetic, separated from the owner's bucket).
  const rules=JSON.parse(await readFile(join(here,"theory-shape.json")));
  const gp={schema:2,personal:{purpose:"denken3-guest-reference-v1"},members:{},pools:Array.from({length:7},()=>({mode:"E"})),
    enemies:[],retained:[],courses:Array.from({length:7},()=>({mode:"A",rules,keys:[]}))};
  for(let i=1;i<=218;i++)gp.members[String(i).padStart(64,"0")]={state:"owner-personal",scope:"public-official-reference",
    versions:Object.fromEntries(["body","figures","explanation","scoring"].map(k=>[k,"1".repeat(64)])),
    binding:{meta:{origin:{kind:"source",status:"official-written"}}}};
  const guestBytes=Buffer.from(JSON.stringify(gp)),guestPin=sha(guestBytes);
  const pinAuth=pinFixture();
  let egress=0,browser;
  const mf=new Miniflare({cf:false,compatibilityDate:"2026-07-30",modulesRoot:here,
    modules:Object.entries(modules).map(([name,contents])=>({type:"ESModule",path:resolve(here,name),contents})),
    bindings:{HOST:host,CATALOG:catalog,PERSONAL_KEY:key,...pinAuth.bindings,PERSONAL_HISTORY_KEY:history,PERSONAL_OWNER:"yes",
      GUEST_READY:"yes",GUEST_CATALOG:guestPin,OWNER_NATURAL_MOCK_RELEASES:JSON.stringify(pack)},
    d1Databases:{DB:"mock-test-db",GUEST_DB:"mock-test-guest",PASSKEY_DB:"mock-test-passkeys"},r2Buckets:{BANK:"mock-test-bank",GUEST_BANK:"mock-test-guest-bank"},
    ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_TOTAL_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT"].map((k,i)=>[k,{simple:{limit:2000,period:60},namespace_id:String(97310800+i)}])),
    outboundService:()=>{egress++; throw Error("rejected egress");}});
  try {
    await migrateLocalPinLimit(mf);
    stage="local_seed";
    const bucket=await mf.getR2Bucket("BANK");
    for(const name of ["DB","GUEST_DB"]){
    const db=await mf.getD1Database(name);
    for(const f of (await readdir(join(here,"migrations"))).filter(n=>n.endsWith(".sql")).sort()){
      const sql=await readFile(join(here,"migrations",f),"utf8");
      await db.batch(sql.split(/;(?!\s*END;)/).map(s=>s.trim()).filter(Boolean).map(s=>db.prepare(s)));
    }
    if(name==="GUEST_DB"){
      await db.prepare("CREATE TABLE guest_scope (name TEXT)").run();
      await db.prepare("INSERT INTO guest_scope VALUES ('denken3-guest-reference-v1')").run();
    }
    }
    await (await mf.getR2Bucket("GUEST_BANK")).put("cbt/v1/"+guestPin,guestBytes);
    await bucket.put("cbt/v1/"+catalog,owner);
    for(const hash of await readdir(join(packDir,prefix))){
      const bytes=await readFile(join(packDir,prefix,hash));check(hash===sha(bytes),"cas_digest");
      await bucket.put(prefix+hash,bytes);
    }
    stage="guest_boundary";
    const publicResponse=await mf.dispatchFetch(origin+"/api/courses"),publicOffers=await publicResponse.json();
    check(publicResponse.status===200&&publicOffers.guest===true&&!publicOffers.ownerNaturalForms?.length,"no_public_offers");
    const guestCookie=publicResponse.headers.get("set-cookie")?.split(";")[0];
    check(guestCookie?.startsWith("__Host-cbt_guest="),"normal_guest");
    const denied=await mf.dispatchFetch(origin+"/api/instant",{method:"POST",headers:{Origin:origin,"Content-Type":"application/json",Cookie:guestCookie},
      body:JSON.stringify({subject:"theory",mode:"D",variant:"original-mock-v1",form:1,request:randomBytes(16).toString("hex")})});
    const denial=await denied.json();
    check([400,401,403,404,409].includes(denied.status)&&!denial.planId&&!denial.view,"no_guest_start");
    console.log("guest boundary: PASS");
    // Existing production devices can have a valid recovery/history identity
    // different from the shared default. Recovery alone is not owner login.
    stage="legacy-recovery-before-login";
    const recoveryCookie="__Host-cbt_session="+randomBytes(32).toString("hex");
    const onlyRecovery={Cookie:recoveryCookie};
    const before=await mf.dispatchFetch(origin+"/api/courses",{headers:onlyRecovery});
    const beforeBody=await before.json();
    check(!beforeBody.ownerNaturalForms?.length,"legacy_cookie_alone_cannot_list");
    const privateHistory=await mf.dispatchFetch(origin+"/api/past-history",{headers:onlyRecovery});
    check(privateHistory.status===401,"legacy_cookie_alone_cannot_read_history");
    stage="legacy-recovery-after-login";
    const signIn=await mf.dispatchFetch(origin+"/private-login",{method:"POST",redirect:"manual",
      headers:{Origin:origin,Cookie:recoveryCookie,"Content-Type":"application/x-www-form-urlencoded"},
      body:new URLSearchParams({pin:pinAuth.pin}).toString()});
    const privateCookie=signIn.headers.get("set-cookie")?.split(";")[0];
    check(signIn.status===303&&privateCookie?.startsWith("__Host-cbt_private="),"pin_login");
    const ownerHeaders={Cookie:privateCookie+"; "+recoveryCookie};
    const after=await mf.dispatchFetch(origin+"/api/courses",{headers:ownerHeaders});
    const afterBody=await after.json(), offers=afterBody.ownerNaturalForms??[];
    check(after.status===200&&afterBody.personal===true&&offers.length===6&&
      ["theory","power"].every(s=>offers.filter(o=>o.subject===s).length===3),"legacy_owner_stock_3_plus_3");
    check(/no-store/i.test(after.headers.get("cache-control")??""),"owner_stock_not_cached");
    const afterCookie=after.headers.get("set-cookie")??"";
    check(!afterCookie.includes("__Host-cbt_session=")||afterCookie.includes(recoveryCookie),"legacy_recovery_identity_preserved");
    console.log("legacy browser stock transition: 0 -> 3+3, existing history identity retained");
    stage="launch";
    const {chromium}=await import(env.PLAYWRIGHT_MODULE||"playwright");
    browser=await chromium.launch({executablePath:env.CHROMIUM,args:["--host-resolver-rules=MAP * ~NOTFOUND","--disable-dev-shm-usage"]});
    // Revisit the same phone tab after owner login and check the refreshed API.
    // Guest UI intentionally omits the entire owner-only mode, rather than listing it.
    stage="browser-legacy-login-transition";
    const phone=await browser.newContext({viewport:{width:360,height:780},colorScheme:"light",
      isMobile:true,hasTouch:true,serviceWorkers:"block"});
    try {
      let logged=false;
      await phone.route("**/*",async route=>{
        const req=route.request(),u=new URL(req.url());
        if(u.origin!==origin){egress++;return route.abort();}
        const headers=new Headers(await req.allHeaders());
        headers.set("cookie",logged?ownerHeaders.Cookie:onlyRecovery.Cookie);
        const res=await mf.dispatchFetch(req.url(),{method:req.method(),headers,
          body:req.postDataBuffer()||undefined,redirect:"manual"});
        const body=Buffer.from(await res.arrayBuffer()),out=Object.fromEntries(res.headers);
        for(const k of ["content-length","transfer-encoding","content-encoding","connection","set-cookie"])delete out[k];
        await route.fulfill({status:res.status,headers:out,body});
      });
      const page=await phone.newPage();
      const courses=res=>new URL(res.url()).pathname==="/api/courses";
      const [guest]=await Promise.all([page.waitForResponse(courses),page.goto(origin+"/")]);
      check(!(await guest.json()).ownerNaturalForms?.length,"guest_zero_browser");
      logged=true;
      const [owner]=await Promise.all([page.waitForResponse(courses),page.reload()]);
      check((await owner.json()).ownerNaturalForms?.length===6,"legacy_owner_refetch");
      for(const subject of ["theory","power"]){
        await page.locator('.picker [data-subject="'+subject+'"]').tap();
        check((await page.locator('.picker [data-kind="original"] .mode-stock').innerText()).includes("配信中 3回"),
          "legacy_browser_badges_show_three");
      }
    } finally { await phone.close(); }
    const visited=new Set(),distinct=new Set();let attempts=0;
    for(const subject of ["theory","power"])for(const form of [1,2,3])for(const elective of subject==="theory"?["17","18"]:[null]){
      const mark=s=>stage=subject+"-"+form+"-"+(elective||"fixed")+"-"+s;
      mark("open");
      const observed={},disabled=new Set(["correct","answer_id","answer_index","steps","rationales","explanation2way","exact_answer","audit_stem"]),
        errs=[],src=batch.subjects[subject].forms[form-1];
      const ctx=await browser.newContext({viewport:{width:360,height:780},colorScheme:"light",isMobile:true,hasTouch:true,serviceWorkers:"block"});
      const inspect=v=>!v||typeof v!=="object"||Object.entries(v).every(([k,x])=>!disabled.has(k)&&inspect(x));
      try {
        const page=await ctx.newPage();page.setDefaultTimeout(11000);page.on("pageerror",()=>errs.push("page"));
        await ctx.route("**/*",async route=>{
          const req=route.request(),u=new URL(req.url());if(u.origin!==origin){egress++;return route.abort();}
          try{
            const headers=new Headers(await req.allHeaders());headers.set("cookie",ownerHeaders.Cookie);
            const res=await mf.dispatchFetch(req.url(),{method:req.method(),headers,body:req.postDataBuffer()||undefined,redirect:"manual"});
            const data=Buffer.from(await res.arrayBuffer()),out=Object.fromEntries(res.headers);
            for(const k of ["content-length","transfer-encoding","content-encoding","connection","set-cookie"])delete out[k];
            if(u.pathname.startsWith("/api/")){
              const api=u.pathname.slice(5);
              if(!res.ok){ routePath=api;httpStatus=res.status;errs.push("http"); }
              else {
                const json=JSON.parse(data);
                if(["courses","plans","instant","start","save","viewed","session"].includes(api)&&!json.result
                   &&!inspect(json))errs.push("premature_answers");
                if(api==="instant"){
                  const payload=req.postDataJSON();
                  if(payload.subject!==subject||payload.form!==form||payload.variant!=="original-mock-v1")errs.push("wrong_offer");
                }
                observed[api]=json;
              }
            }
            await route.fulfill({status:res.status,headers:out,body:data});
          }catch{errs.push("routing");await route.abort().catch(()=>{});}
        });
        const tap=(name,el=page)=>el.getByRole("button",{name,exact:true}).tap();
        await page.goto(origin+"/");
        const picker=page.locator(".picker");await picker.locator('[data-subject="'+subject+'"]').tap();
        await picker.locator('[data-kind="original"]').tap();
        check((await picker.locator('[data-kind="original"] .mode-stock').innerText()).includes("配信中 3回"),"available");
        check((await picker.locator(".supply").innerText()).includes("理論 3回 / 電力 3回"),"breakdown");
        const offers=observed.courses.ownerNaturalForms.filter(r=>r.subject===subject&&r.form===form);
        check(offers.length===1&&await picker.locator(".course-row").count()===3,"three_choices");
        mark("start");
        await tap(offers[0].label+" 開始",picker);const dlg=page.getByRole("dialog");await tap("開始する",dlg);
        await page.locator("#question-heading").waitFor();
        const qs=observed.start.view.questions,art=page.locator("article.practice-question");
        check(qs.length===src.majors.length&&observed.start.view.maximum===100&&observed.start.view.seconds===5400,"paper_shape");
        distinct.add(sha(JSON.stringify(qs.map(q=>q.stem))));
        let score=0;
        for(const [i,q] of qs.entries()){
          mark("answer-"+(i+1));if(i)await tap("次へ");
          check(await page.locator("[data-explanation-2way]").count()===0,"hidden_until_submit");
          const m=src.majors[i];check(q.stem===(m.section==="B"?m.shared_stem:m.parts[0].stem),"pinned_form_order");
          if(q.optional&&q.number!==elective)continue;
          if(q.optional)await tap("このB問題を選ぶ",art);
          for(const [j,p] of q.parts.entries()){
            const original=m.parts[j],target=original.choices[original.answer_index].text;
            const pos=p.choices.findIndex(c=>c.text===target);
            check(pos>=0&&p.choices.length===5,"choice_alignment");
            const wrong=i===0&&j===0,opts=art.locator("fieldset").nth(j).locator("label.choice");
            check(await opts.count()===5,"five_choices");await opts.nth(wrong?(pos+1)%5:pos).tap();if(!wrong)score+=p.points;
          }
        }
        mark("submit");await tap("メニュー");await tap("終了確認へ",dlg);await tap("提出して採点",dlg);
        await page.getByRole("heading",{name:"採点結果",exact:true}).waitFor();
        check(score===95&&observed.submit.result.score===score&&observed.submit.result.maximum===100
          &&observed.submit.result.unanswered===0&&Object.keys(observed.submit.review).length===20,"grading");
        mark("review");await tap("問題別に復習");await tap("復習一覧");await page.locator(".jump-grid button").first().tap();
        for(const [i,q] of qs.entries()){
          mark("review-"+(i+1));if(i)await tap("次へ");if(q.optional&&q.number!==elective)continue;
          for(const [j,p] of q.parts.entries()){
            const expected=src.majors[i].parts[j].explanation2way,review=observed.submit.review[p.slot];
            check(expected&&isDeepStrictEqual(expected,review.explanation2way),"two_way_source");
            const host=art.locator("fieldset").nth(j).locator("[data-explanation-2way]"),tabs=host.getByRole("tab");
            check(await tabs.count()===2&&await tabs.nth(0).getAttribute("aria-selected")==="true","two_tabs");
            const first=host.getByRole("tabpanel");check((await first.innerText()).includes(expected.fast.look),"fast_visible");
            await tabs.nth(1).tap();
            check(await tabs.nth(1).getAttribute("aria-selected")==="true"&&(await first.innerText()).includes(expected.detailed.intuition),"detailed_visible");
            visited.add([subject,form,i,j].join("/"));
          }
          check(await page.evaluate(()=>document.documentElement.scrollWidth===360&&innerHeight===780&&getComputedStyle(document.body).backgroundColor==="rgb(255, 255, 255)"),"layout");
        }
        check(!errs.length,"local_api_or_ui");attempts++;console.log("local 360x780 passed:",subject,form,elective||"fixed");
      }finally{await ctx.close();}
    }
    stage="complete";check(distinct.size===6&&visited.size===126&&attempts===9&&egress===0,"coverage");
    console.log(JSON.stringify({status:"PASS",forms:6,theory:3,power:3,gradedAttempts:attempts,unique2wayParts:visited.size,viewport:"360x780",externalRequests:egress}));
  }finally{await browser?.close();await mf.dispose();}
}
main().catch(e=>{console.error("HOLD",stage,e.check||e.name,routePath,httpStatus);process.exitCode=1;});
