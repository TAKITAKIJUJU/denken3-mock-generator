import {migrateLocalPinLimit,pinFixture} from "./owner-auth-fixture.mjs";
// Offline production bundle and fully synthetic catalogs, exam rows, and identities.
// Run: CLOUDFLARE_CF_FETCH_ENABLED=false PYTHON=python CHROMIUM=... node online/owner-natural-v26-browser.mjs
// Uses the exact tools.production_cbt entry with a synthetic archive index.
import {createHash,randomBytes} from "node:crypto";
import {readFile,readdir,realpath,mkdtemp,rm,writeFile} from "node:fs/promises";
import {execFileSync} from "node:child_process";
import {tmpdir} from "node:os";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {Miniflare} from "miniflare";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {makeV26Fixture} from "./owner-natural-v26-fixture.mjs";

import * as coexist from "./calculation-coexistence.mjs";
const combined=process.env.CALCULATION_COEXISTENCE==="yes";
const here=fileURLToPath(new URL(".",import.meta.url));
const host="cbt.tshr-admin.com",origin="https://"+host,env=process.env;
const sha=b=>createHash("sha256").update(b).digest("hex");
let stage="arguments";
const check=(ok,id)=>{if(!ok){const err=new Error("assertion");err.check=id;throw err;}};
const route1Prefix="cbt/route1-owner/v1/";
const hidden=new Set(["correct","answer_id","answer_index","steps","rationales","explanation2way","exact_answer","audit_stem"]);
const noAnswer=value=>!value||typeof value!=="object"||Object.entries(value).every(([k,x])=>!hidden.has(k)&&noAnswer(x));

async function legacyFixture(catalog,shapes,fixture) {
  // Index is enough to exercise unchanged offer discovery; no private Route 1 item
  // is needed. Actual previous releases' attempt/review use owner-natural-browser.mjs.
  const purpose="denken3-route1-personal-release-v1",zipSha256=sha("existing synthetic pack");
  const until=Math.floor(Date.now()/1000)+1800;
  const releases={},objects=new Map();
  const put=doc=>{const b=canonicalBytes(doc),id=sha(b);objects.set(route1Prefix+id,b);return id;};
  for(const subject of ["theory","power"]){
    const shape=shapes[subject],rules=await fingerprint(shape);
    const base={purpose,catalog,subject,rules,zipSha256};
    const manifest=put({...base,forms:Array.from({length:3},(_,i)=>({
      id:subject+"-original-form-"+(i+1),digests:shape.slots.map((_,j)=>i===0&&fixture?
        put([...fixture.docs.values()].find(x=>x.meta?.id===subject+"-v26-1-"+(j+1))):sha(subject+":"+i+":"+j)),
    }))});
    const admission=put({...base,scope:"owner-personal-only",independentEditorialApproval:false,manifest,until});
    releases[subject]={manifest,admission,until,forms:3};
  }
  return {envelope:{schema:purpose,catalog,zipSha256,releases},objects};
}

async function main(){
  check(env.CLOUDFLARE_CF_FETCH_ENABLED==="false","offline_required");
  process.umask(0o077);
  check(process.argv.length===2,"no_bundle_override");
  const theory=JSON.parse(await readFile(join(here,"theory-shape.json")));
  const rest=JSON.parse(await readFile(join(here,"completion-shapes.json"))),shapes={theory,...rest};
  const owner={schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},pools:[],enemies:[],retained:[],
    courses:["theory","power"].map(s=>({mode:"D",rules:shapes[s],keys:[]}))};
  if(combined)coexist.addLegacyCourses(owner);
  const ownerBytes=canonicalBytes(owner),catalog=sha(ownerBytes);
  const directory=await mkdtemp(join(await realpath(tmpdir()),"v26-browser-fixture-"));
  const manifest=join(directory,"manifest.json"),bundle=join(directory,"modules.json");
  let modules,extra;
  try{
    // Production start is intentionally closed unless at least one past-paper
    // publication exists. Supply an archive descriptor, not any real questions.
    await writeFile(manifest,JSON.stringify([{catalog,archive:sha("synthetic archive index"),index:10000,kind:"past",
      title:"合成過去問",subject:"theory",year:2025,term:"上期",count:1,listed:1,graded:1,numbers:["1"],
      partCounts:[1],seconds:5400,maximum:5,optional:0,choices:[]}]),{flag:"wx",mode:0o600});
    if(combined)extra=await coexist.prepare(owner,catalog,directory,manifest);
    execFileSync(env.PYTHON||"python",["-m","tools.production_cbt","--manifest",manifest,"--output",bundle,...(extra?.args??[])],
      {cwd:resolve(here,".."),stdio:"pipe"});
    modules=JSON.parse(await readFile(bundle));
  } finally {await rm(directory,{recursive:true,force:true});}
  check(modules["entry.mjs"]&&modules["owner-natural.mjs"]&&modules["passkey.mjs"],"production_bundle");
  const v26=await makeV26Fixture({catalog,owner,counts:combined?{law:1,theory:1,power:1}:{law:1},replace:combined?["theory","power"]:[]});
  const legacy=await legacyFixture(catalog,shapes,combined?v26:null);
  const guestBank={schema:2,personal:{purpose:"denken3-guest-reference-v1"},members:{},enemies:[],retained:[],
    pools:Array.from({length:7},()=>({mode:"E"})),courses:Array.from({length:7},()=>({mode:"A",rules:theory,keys:[]}))};
  for(let i=1;i<=218;i++)guestBank.members[String(i).padStart(64,"0")]={state:"owner-personal",scope:"public-official-reference",
    versions:Object.fromEntries(["body","figures","explanation","scoring"].map(k=>[k,"1".repeat(64)])),
    binding:{meta:{origin:{kind:"source",status:"official-written"}}}};
  const guestBytes=canonicalBytes(guestBank),guestPin=sha(guestBytes);
  const key=randomBytes(32).toString("hex"),stable=randomBytes(32).toString("hex");
  const recoveryCookie="__Host-cbt_session="+randomBytes(32).toString("hex");
  const pinAuth=pinFixture();
  let egress=0,browser;
  const options={cf:false,compatibilityDate:"2026-07-30",modulesRoot:here,
    modules:Object.entries(modules).map(([name,contents])=>({type:"ESModule",path:resolve(here,name),contents})),
    bindings:{HOST:host,CATALOG:catalog,PERSONAL_KEY:key,...pinAuth.bindings,PERSONAL_HISTORY_KEY:stable,PERSONAL_OWNER:"yes",
      GUEST_READY:"yes",GUEST_CATALOG:guestPin,OWNER_NATURAL_MOCK_RELEASES:JSON.stringify(legacy.envelope),
      OWNER_NATURAL_V26_RELEASES:JSON.stringify(v26.envelope)},
    d1Databases:{DB:"v26-browser-owner",GUEST_DB:"v26-browser-guest",PASSKEY_DB:"v26-browser-passkeys"},
    r2Buckets:{BANK:"v26-browser-bank",GUEST_BANK:"v26-browser-guest-bank"},
    ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_TOTAL_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT"]
      .map((k,i)=>[k,{simple:{limit:2000,period:60},namespace_id:String(97310900+i)}])),
    outboundService:()=>{egress++;throw Error("denied egress");}};
  if(combined){
    Object.assign(options.bindings,{PERSONAL_STUDY_MODE:"owner-v1",PERSONAL_STUDY_PIN:sha("inactive overlay")});
    check(["bindings","d1Databases","r2Buckets","ratelimits"].reduce((n,k)=>n+Object.keys(options[k]).length,0)===23,"binding_count");
  }
  const mf=new Miniflare(options);
  try {
    await migrateLocalPinLimit(mf);
    stage="seed_local";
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
    const bank=await mf.getR2Bucket("BANK");
    await bank.put("cbt/v1/"+catalog,ownerBytes);
    await (await mf.getR2Bucket("GUEST_BANK")).put("cbt/v1/"+guestPin,guestBytes);
    for(const [path,bytes] of [...v26.objects,...legacy.objects,...(extra?.objects??[])]){
      check(path.endsWith("/"+sha(bytes)),"sha_bound_packet");
      await bank.put(path,bytes);
    }
    stage="anonymous_and_login";
    const direct=(path,init)=>mf.dispatchFetch(origin+path,init);
    const unauthed=await direct("/api/past-history",{headers:{Cookie:recoveryCookie}});
    check(unauthed.status===401,"old_code_alone_is_not_auth");
    const denied=await direct("/api/instant",{method:"POST",
      headers:{Origin:origin,Cookie:recoveryCookie,"Content-Type":"application/json"},
      body:JSON.stringify({mode:"D",subject:"law",variant:"natural-mock-v26",form:1,request:randomBytes(16).toString("hex")})});
    check([400,401,403,404,409].includes(denied.status),"guest_v26_denied");
    if(combined){
      const guestAttempt=await direct("/api/instant",{method:"POST",
        headers:{Origin:origin,"Content-Type":"application/json"},
        body:JSON.stringify({mode:"E",subject:"theory",variant:"owner-calculation-v1",form:1,request:randomBytes(16).toString("hex")})});
      check([400,401,403,404,409].includes(guestAttempt.status),"guest_practice_denied");
    }
    const login=await direct("/private-login",{method:"POST",redirect:"manual",
      headers:{Origin:origin,Cookie:recoveryCookie,"Content-Type":"application/x-www-form-urlencoded"},
      body:new URLSearchParams({pin:pinAuth.pin}).toString()});
    const session=login.headers.get("set-cookie")?.split(";")[0];
    check(login.status===303&&session?.startsWith("__Host-cbt_private="),"owner_login");
    const ownerCookie=session+"; "+recoveryCookie;
    const ownerRes=await direct("/api/courses",{headers:{Cookie:ownerCookie}});
    check(ownerRes.ok&&/no-store/i.test(ownerRes.headers.get("cache-control")??"")&&
      (!ownerRes.headers.get("set-cookie")?.includes("__Host-cbt_session=")||
        ownerRes.headers.get("set-cookie").includes(recoveryCookie)),"owner_history_preserved");
    const ownerStock=await ownerRes.json(),available=ownerStock.ownerNaturalForms||[];
    if(combined){
      stage="legacy_recovery";
      await coexist.legacyResume(mf,owner,catalog,legacy,recoveryCookie,(op,body)=>direct("/api/"+op,{
        method:"POST",headers:{Cookie:ownerCookie,Origin:origin,"Content-Type":"application/json"},body:JSON.stringify(body)}));
    }else{
    check(ownerStock.courses?.some(x=>x.kind==="past"&&x.label==="合成過去問"),"past_offer_unchanged");
    check(available.length===7&&available.filter(x=>x.subject==="theory").length===3&&
      available.filter(x=>x.subject==="power").length===3&&available.filter(x=>x.subject==="law").length===1,"coexistence_3_3_1");
    }
    const law=available.find(x=>x.subject==="law");

    stage="chromium";
    const {chromium}=await import(env.PLAYWRIGHT_MODULE||"playwright");
    browser=await chromium.launch({executablePath:env.CHROMIUM,args:[
      "--host-resolver-rules=MAP * ~NOTFOUND","--disable-dev-shm-usage","--disable-background-networking"]});
    const phone=await browser.newContext({viewport:{width:360,height:780},colorScheme:"light",isMobile:true,
      hasTouch:true,serviceWorkers:"block",reducedMotion:"reduce"});
    try{
      let ownerView=false;
      const seen={},errors=[];
      await phone.route("**/*",async route=>{
        const req=route.request(),u=new URL(req.url());
        if(u.origin!==origin){egress++;return route.abort();}
        try{
          const headers=new Headers(await req.allHeaders());
          headers.set("cookie",ownerView?ownerCookie:recoveryCookie);
          const res=await mf.dispatchFetch(req.url(),{method:req.method(),headers,
            body:req.postDataBuffer()||undefined,redirect:"manual"});
          const body=Buffer.from(await res.arrayBuffer()),output=Object.fromEntries(res.headers);
          for(const k of ["content-length","transfer-encoding","content-encoding","connection","set-cookie"])delete output[k];
          if(u.pathname.startsWith("/api/")){
            const op=u.pathname.slice(5);
            if(!res.ok)errors.push(op+":"+res.status);
            else{
              seen[op]=JSON.parse(body);
              if(["courses","plans","instant","start","save","viewed","session"].includes(op)&&!seen[op].result&&!noAnswer(seen[op]))
                errors.push("premature_answers");
              if(!combined&&op==="instant"){
                const p=req.postDataJSON();
                if(p.subject!=="law"||p.form!==law.form||p.variant!=="natural-mock-v26")errors.push("wrong_intent");
              }
            }
          }
          await route.fulfill({status:res.status,headers:output,body});
        } catch {errors.push("routing");await route.abort().catch(()=>{});}
      });
      const page=await phone.newPage();page.setDefaultTimeout(combined?25000:11000);
      page.on("pageerror",()=>errors.push("page_error"));
      const onCourses=res=>new URL(res.url()).pathname==="/api/courses";
      const tap=(s,p=page)=>p.getByRole("button",{name:s,exact:true}).tap();
      const picker=page.locator(".picker");
      const noDesignRegression=()=>page.evaluate(()=>document.documentElement.scrollWidth===360&&innerHeight===780&&
        [...document.querySelectorAll("button")].every(b=>!b.getClientRects().length||b.offsetHeight>=44)&&
        getComputedStyle(document.body).backgroundColor==="rgb(255, 255, 255)"&&!/[★☆🏆🎯🔥]/u.test(document.body.innerText));
      stage="browser_stock";
      const [guest]=await Promise.all([page.waitForResponse(onCourses),page.goto(origin+"/")]);
      const guestDoc=await guest.json();
      check(guest.status()===200&&guestDoc.guest===true&&!guestDoc.ownerNaturalForms?.length,"guest_stock_zero");
      ownerView=true;
      const [own]=await Promise.all([page.waitForResponse(onCourses),page.reload()]);
      if(combined){
        check(!guestDoc.ownerPracticeSets?.length&&!guestDoc.courses.length,"guest_empty");
        await coexist.exercise({page,picker,tap,seen,stock:await own.json(),errors,correct:extra.correct,design:noDesignRegression,stage:s=>stage=s});
        const again=await direct("/api/courses",{headers:{Cookie:ownerCookie}});
        const refreshed=await again.json();
        check(refreshed.courses.length===105&&refreshed.ownerNaturalForms.length===3&&
          refreshed.ownerPracticeSets.length===9,"stock_after_grading");
        const drills=refreshed.history.filter(h=>h.mode==="E"||h.mode==="D"&&h.result);
        check(refreshed.history.length===14&&drills.length===12&&drills.every(h=>h.available&&h.result.score===h.maximum),
          "retained_history");
        for(const drill of drills){
          const replay=await direct("/api/session",{method:"POST",headers:{Origin:origin,Cookie:ownerCookie,
            "Content-Type":"application/json"},body:JSON.stringify({id:drill.id})});
          const saved=await replay.json(),reviews=Object.values(saved.review);
          check(replay.ok&&(drill.mode==="E"?reviews.length===5:reviews.length>=16)&&
            reviews.some(r=>r.explanation2way?.fast&&r.explanation2way?.detailed),"review_from_history");
        }
        check(egress===0,"no_egress");
        console.log("PASS 360x780 past 105/1428, legacy resume, v26 x3, practice x9, review x45, history x12");
        return;
      }
      check((await own.json()).ownerNaturalForms?.length===7,"refetched_signed_in_stock");
      for(const [subject,number] of [["theory",3],["power",3],["law",1]]){
        await picker.locator('[data-subject="'+subject+'"]').tap();
        check((await picker.locator('[data-kind="original"] .mode-stock').innerText()).includes("配信中 "+number+"回"),"badge");
      }
      await picker.locator('[data-kind="original"]').tap();
      check((await picker.locator(".supply").innerText()).includes("理論 3回 / 電力 3回 / 法規 1回"),"three_subject_breakdown");
      await picker.evaluate(node=>Promise.allSettled(node.getAnimations({subtree:true}).map(a=>a.finished)));
      check(await picker.locator("button:visible").evaluateAll(nodes=>nodes.length>0&&nodes.every(b=>b.getBoundingClientRect().height>=44))&&
        await noDesignRegression(),"mobile_picker");

      stage="browser_law_start";
      const dlg=page.getByRole("dialog"),art=page.locator("article.practice-question");
      await tap(law.label+" 開始",picker);
      stage="browser_law_confirm";
      await tap("開始する",dlg);
      stage="browser_law_wait";
      await page.waitForLoadState("domcontentloaded");
      await page.locator("#question-heading").waitFor();
      const view=seen.start?.view;
      check(view&&view.questions.length===13&&view.maximum===100&&view.seconds===3900,"law_65_minutes_and_100_points");
      check(view.questions.slice(0,10).every(q=>q.parts.length===1)&&view.questions.slice(10).every(q=>q.parts.length===2),"law_A10_B3");
      let count=0,svg=0;
      const correctByPosition=[...v26.objects.values()].map(bytes=>JSON.parse(Buffer.from(bytes))).filter(x=>x.row)
        .sort((a,b)=>Number(a.row.number)-Number(b.row.number)).map(x=>x.row);
      check(correctByPosition.length===13,"synthetic_keys_count");
      for(const [i, question] of view.questions.entries()){
        stage="browser_answer_"+(i+1);
        if(i)await tap("次へ");
        check(await art.locator("[data-explanation-2way]").count()===0,"hidden_before_submit");
        const image=art.locator("figure svg");
        if(await image.count()){const box=await image.first().boundingBox();check(box&&box.width>0&&box.width<=360&&box.height>0,"svg_drawn");svg++;}
        for(const [j,part] of question.parts.entries()){
          const source=correctByPosition[i].parts[j],text=source.choices[source.correct-1].text;
          const pos=part.choices.findIndex(c=>c.text===text);
          const opts=art.locator("fieldset").nth(j).locator("label.choice");
          check(pos>=0&&await opts.count()===5,"choice_alignment");
          await opts.nth(i===0?(pos+1)%5:pos).tap();
          count++;
        }
      }
      stage="browser_submit";
      check(count===16&&svg>=1,"law_sixteen_slots_with_figures");
      await tap("メニュー");
      await tap("終了確認へ",dlg);
      await tap("提出して採点",dlg);
      await page.getByRole("heading",{name:"採点結果",exact:true}).waitFor();
      check(seen.submit.result.score===94&&seen.submit.result.maximum===100&&seen.submit.result.unanswered===0&&
        Object.keys(seen.submit.review).length===16,"scoring_and_review_slots");
      await tap("問題別に復習");
      await tap("復習一覧");
      await page.locator(".jump-grid button").first().tap();
      let reviewed=0;
      for(const [i, question] of view.questions.entries()){
        stage="browser_review_"+(i+1);
        if(i)await tap("次へ");
        for(const [j,part] of question.parts.entries()){
          const expected=seen.submit.review[part.slot]?.explanation2way;
          const panel=art.locator("fieldset").nth(j).locator("[data-explanation-2way]");
          const tabs=panel.getByRole("tab"),text=panel.getByRole("tabpanel");
          check(expected&&await tabs.count()===2&&await tabs.evaluateAll(nodes=>nodes.every(n=>n.getBoundingClientRect().height>=44))&&
            await tabs.nth(0).getAttribute("aria-selected")==="true"&&
            (await text.innerText()).includes(expected.fast.look),"fast_tab");
          await tabs.nth(1).tap();
          check(await tabs.nth(1).getAttribute("aria-selected")==="true"&&(await text.innerText()).includes(expected.detailed.intuition),"detailed_tab");
          reviewed++;
        }
        check(await noDesignRegression(),"mobile_review");
      }
      stage="complete";
      check(reviewed===16&&errors.length===0&&egress===0,"offline_coverage");
      console.log(JSON.stringify({status:"PASS",viewport:"360x780",stock:{theory:3,power:3,law:1},
        anonymousStock:0,lawMinutes:65,lawMaximum:100,gradedSlots:16,twoWayReviewed:reviewed,externalRequests:egress}));
    }finally{await phone.close();}
  }finally{await browser?.close();await mf.dispose();}
}
main().catch(e=>{console.error("HOLD",stage,e.check||e.name,e.stack?.match(/\.mjs:\d+:\d+/g));process.exitCode=1;});
