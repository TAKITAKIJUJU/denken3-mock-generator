// Offline Playwright / Miniflare. No real Cloudflare account, external host or persistent learner data.
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {localOrigin,setup,assertFrame} from "./v25-theory-full-local.mjs";
const env=process.env;
if(!env.PRIVATE_EXAM||!env.REPORT||!env.PRIVATE_SCREEN_DIR)throw Error("Require private exam, report and screenshot paths");
const doc=JSON.parse(await readFile(env.PRIVATE_EXAM,"utf8")), orig=doc.mode==="original",name=orig?"original":"annual";
const options=orig?{}:{annualSample:true};
const log={isolated:true,channel:"test-fixed-course",hasFormalAdmission:false,formalInstantSupplied:false,mode:orig?"B":"A",sourceSlots:doc.source_slots??null,
  partial:!orig,viewport:[360,780],androidRealDevice:false,externalRequests:0,browserErrors:[],keysBeforeSubmission:false};
if(!orig)assert.throws(()=>assertFrame(doc),/HOLD_INCOMPLETE/);
await mkdir(env.PRIVATE_SCREEN_DIR,{recursive:true,mode:0o700});
const {chromium}=await import(env.PLAYWRIGHT_MODULE||"playwright");
const app=await setup(doc,options);let browser,p,stage="init";
try{
  browser=await chromium.launch({headless:true,executablePath:env.CHROMIUM,args:["--disable-dev-shm-usage","--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
  log.browser=browser.version();
  const ctx=await browser.newContext({viewport:{width:360,height:780},isMobile:true,hasTouch:true,serviceWorkers:"block"});
  p=await ctx.newPage();p.setDefaultTimeout(12000);const seen={};
  p.on("pageerror",e=>log.browserErrors.push(e.message));
  await p.route("**/*",async route=>{
    const req=route.request(),u=new URL(req.url());
    if(u.origin!==localOrigin){log.externalRequests++;await route.abort();return;}
    try{
      const h=await req.allHeaders(),r=await app.request(u.pathname+u.search,req.method()==="POST"?req.postDataJSON():undefined,
        {cookie:h.cookie,extra:Object.fromEntries(Object.entries(h).filter(([k])=>k.startsWith("x-cbt-")))});
      const bytes=Buffer.from(await r.arrayBuffer()),headers=Object.fromEntries(r.headers);
      for(const k of ["content-length","transfer-encoding","content-encoding","connection"])delete headers[k];
      if(u.pathname.startsWith("/api/")){
        const k=u.pathname.slice(5);assert(r.ok,k+":"+r.status+":"+bytes.toString().slice(0,180));
        if(["plans","start","save","courses","viewed"].includes(k))assert(!/"(?:correct|answer_id|answer_index|steps|rationales|params|audit_stem|exact_answer|lines)"\s*:/.test(bytes),"pre-submit leak");
        seen[k]=JSON.parse(bytes);
      }
      await route.fulfill({status:r.status,headers,body:bytes});
    }catch(e){log.browserErrors.push(stage+":"+e.message);await route.abort().catch(()=>{});}
  });
  const tap=(s,scope=p)=>scope.getByRole("button",{name:s,exact:true}).tap();
  const shot=s=>p.screenshot({path:join(env.PRIVATE_SCREEN_DIR,"cbt-"+name+"-"+s+".png")});
  stage="offer";await p.goto(localOrigin+"/mock");const li=p.locator("li.course-row").first();
  await li.waitFor();assert.equal(seen.courses.courses.length,1);const offer=seen.courses.courses[0];
  assert.equal(offer.mode,log.mode);assert.equal(offer.format,"fixed");assert(offer.available);
  assert((await li.innerText()).includes(orig?"完全オリジナル模試":"年度別過去問改変模試"));
  if(!orig)assert((await li.innerText()).includes("電気技術者試験センター"));
  stage="start";await li.getByRole("button").tap();const dlg=p.getByRole("dialog");await tap("開始する",dlg);
  await p.locator("#question-heading").waitFor();const qs=seen.start.view.questions;
  const total=doc.items.flatMap(x=>x.parts).length;assert.equal(qs.length,doc.items.length);assert.equal(seen.start.view.maximum,total*5);
  assert.equal(seen.start.view.seconds,orig?5400:Math.ceil(total*5*90/100)*60);
  await shot("start");let answers=0,wrong=0,pageOverflow=0,figs=0,steps=0,positions=[],captured=new Set();
  for(const [i,q] of qs.entries()){
    const item=doc.items[i];stage="answer-"+i;
    if(i)await tap("次へ");
    assert.equal(q.parts.length,item.parts.length);
    const art=p.locator("article");assert.equal(await art.locator("fieldset").count(),item.parts.length);
    assert.equal(await art.locator("svg [data-quantity],svg [data-topology]").count(),0);
    if(item.parts[0].svg){await art.locator("svg").first().waitFor();figs++;}
    if(!orig)assert(q.stem.includes("対象回の問"+item.number+"（部分試作）"));
    if(orig&&!captured.has(item.domain)&&/^[A-Za-z0-9_-]+$/.test(item.domain)){await shot("field-"+item.domain);captured.add(item.domain);}
    for(const [j,part] of q.parts.entries()){
      const src=item.parts[j], opts=art.locator("fieldset").nth(j).locator("label.choice");
      assert.equal(await opts.count(),5);assert.deepEqual(part.choices.map(c=>c.text),src.choices.map(c=>c.text));
      let ix=src.choices.findIndex(c=>c.id===src.answer_id);assert.equal(ix,src.answer_index);positions.push(ix+1);
      // Wrong at first A and second part of first B; remaining slots right.
      if((i===0&&j===0)||(i===14&&j===1)){ix=(ix+1)%5;wrong++;}
      await opts.nth(ix).tap();answers++;
    }
    pageOverflow=Math.max(pageOverflow,await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth));
  }
  stage="submit";await tap("メニュー");await tap("終了確認へ",dlg);await tap("提出して採点",dlg);
  await p.getByRole("heading",{name:"採点結果",exact:true}).waitFor();await shot("score");
  assert.equal(seen.submit.result.maximum,total*5);assert.equal(seen.submit.result.score,(total-wrong)*5);
  assert.equal(seen.submit.result.unanswered,0);
  stage="review";await tap("問題別に復習");await p.locator("#question-heading").waitFor();
  await tap("復習一覧");await p.locator(".jump-grid button").first().tap();
  for(const [i,q] of qs.entries()){
    if(i)await tap("次へ");
    for(const [j,part] of q.parts.entries()){
      const src=doc.items[i].parts[j],rev=seen.submit.review[part.slot],details=p.locator("fieldset").nth(j).locator(".review-details").first();
      assert.deepEqual(rev.lines,src.steps);assert.equal(rev.correct,src.answer_index+1);
      if(!await details.evaluate(el=>el.open))await details.locator("summary").tap();
      const body=(await details.innerText()).replace(/\s+/gu," ");
      for(const line of src.steps){assert(body.includes(line.replace(/\s+/gu," ")));steps++;}
      if(i===0&&j===0){await details.scrollIntoViewIfNeeded();await shot("review");}
    }
  }
  assert.equal(pageOverflow,0);assert.deepEqual(log.browserErrors,[]);assert.equal(log.externalRequests,0);
  const histogram=Array.from({length:5},(_,k)=>positions.filter(x=>x===k+1).length);
  const longest=positions.reduce((a,b)=>({last:b,n:a.last===b?a.n+1:1,max:Math.max(a.max,a.last===b?a.n+1:1)}),{last:0,n:0,max:0}).max;
  if(orig){assert(Math.max(...histogram)-Math.min(...histogram)<=2,"visible answer-position imbalance");assert(longest<=2,"visible answer run");}
  Object.assign(log,{questions:qs.length,fields:answers,seconds:seen.start.view.seconds,choiceCount:total*5,score:seen.submit.result.score,
    maximum:total*5,intentionalErrors:wrong,validatedExplanationSteps:steps,figures:figs,answerHistogram:histogram,maxConsecutivePosition:longest,
    capturedDomains:[...captured],pageOverflow,status:"PASS"});
}catch(e){
  log.stage=stage;log.status="FAIL";log.reason=e.message;
  if(p)await writeFile(join(env.PRIVATE_SCREEN_DIR,"failed-"+name+"-debug.txt"),await p.locator("body").innerText().catch(()=>"about:blank"),{mode:0o600});
  throw e;
}finally{
  if(browser)await browser.close();await app.dispose();await writeFile(env.REPORT,JSON.stringify(log,null,2),{mode:0o600});
}
