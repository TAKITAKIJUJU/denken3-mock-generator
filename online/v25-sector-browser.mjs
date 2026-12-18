// Offline Playwright / Miniflare. No real Cloudflare account, external host or persistent learner data.
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {reviewWhite} from "./v25-white-review.mjs";
import {localOrigin,setup,subjectLabel,validateFrame} from "./v25-sector-local.mjs";
const env=process.env;
if(!env.PRIVATE_EXAM||!env.REPORT||!env.PRIVATE_SCREEN_DIR)throw Error("Require private exam, report and screenshot paths");
const raw=await readFile(env.PRIVATE_EXAM),doc=JSON.parse(raw),orig=doc.mode==="original",name=doc.subject+"-"+doc.mode;
validateFrame(doc);
const sha=x=>createHash("sha256").update(x).digest("hex");
const log={artifactSha256:sha(raw),isolated:true,subject:doc.subject,channel:orig?"test-fixed-course":"topic-drill",hasFormalAdmission:false,mode:orig?"B":"C",
  viewport:[360,780],androidRealDevice:false,externalRequests:0,browserErrors:[],screenshots:[],geometry:{labels:0,svg:0,minTapHeight:null,bodyBackground:null},keysBeforeSubmission:false};
await mkdir(env.PRIVATE_SCREEN_DIR,{recursive:true,mode:0o700});
const {chromium}=await import(env.PLAYWRIGHT_MODULE||"playwright");
const app=await setup(doc);let browser,p,stage="init";
try{
  browser=await chromium.launch({headless:true,executablePath:env.CHROMIUM,args:["--disable-dev-shm-usage","--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
  log.browser=browser.version();
  const ctx=await browser.newContext({viewport:{width:360,height:780},isMobile:true,hasTouch:true,serviceWorkers:"block",colorScheme:"light"});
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
  const shot=async s=>{const file="cbt-"+name+"-"+s+".png",bytes=await p.screenshot({path:join(env.PRIVATE_SCREEN_DIR,file)});
    log.screenshots.push({file,sha256:sha(bytes)});};
  stage="offer";const dlg=p.getByRole("dialog");
  if(orig){
    await p.goto(localOrigin+"/mock");if(env.WHITE_REVIEW==="1")log.reviewTheme=await reviewWhite(p);const li=p.locator("li.course-row").first();await li.waitFor();
    assert.equal(seen.courses.courses.length,1);const offer=seen.courses.courses[0];assert.equal(offer.mode,"B");assert.equal(offer.format,"fixed");assert(offer.available);
    assert((await li.innerText()).includes(subjectLabel[doc.subject]+"・完全オリジナル模試"));
    await li.getByRole("button").tap();
  }else{
    await p.goto(localOrigin+"/practice");if(env.WHITE_REVIEW==="1")log.reviewTheme=await reviewWhite(p);const panel=p.locator("section").filter({has:p.getByText(subjectLabel[doc.subject]+"・隔離分野別演習",{exact:true})});
    await panel.waitFor(); assert.match(await panel.locator("h2,h3").first().innerText(),/C 分野別演習/);
    const topics=[...new Set(doc.items.map(q=>q.domain))]; log.selectedTopic=topics.length===1?topics[0]:"all";
    await panel.getByLabel("主分野",{exact:true}).selectOption(log.selectedTopic);
    await panel.getByLabel("希望大問数",{exact:true}).selectOption("5");await tap("編成を確認",panel);
  }
  stage="start";await tap("開始する",dlg);await p.locator("#question-heading").waitFor();const qs=seen.start.view.questions;
  const total=doc.items.flatMap(x=>x.parts).length;assert.equal(qs.length,doc.items.length);assert.equal(seen.start.view.maximum,doc.max_points);
  assert.equal(seen.start.view.seconds,orig?doc.duration_minutes*60:750);
  const ordered=qs.map((q,i)=>orig?doc.items[i]:doc.items.find(x=>x.parts[0].stem===q.stem));
  assert(ordered.every(Boolean)&&new Set(ordered.map(x=>x.id)).size===doc.items.length);
  let pointsLost=0;
  await shot("start");let answers=0,wrong=0,pageOverflow=0,figs=0,steps=0,positions=[],captured=new Set();
  for(const [i,q] of qs.entries()){
    const item=ordered[i];assert.equal(q.stem,item.section==="B"?item.shared_stem:item.parts[0].stem);stage="answer-"+i;
    if(i)await tap("次へ");
    assert.equal(q.parts.length,item.parts.length);
    const art=p.locator("article");assert.equal(await art.locator("fieldset").count(),item.parts.length);
    const geometry=await art.evaluate(el=>{
      const rect=e=>e.getBoundingClientRect(),labels=[...el.querySelectorAll("label.choice")],figures=[...el.querySelectorAll("svg")];
      const valid=e=>{const r=rect(e);return r.width>0&&r.height>0&&r.left>=-1&&r.right<=innerWidth+1;};
      return {labels:labels.length,svg:figures.length,min:Math.min(...labels.map(e=>rect(e).height)),
        widthOK:[...labels,...figures].every(valid),
        noOverlap:labels.every((e,i)=>i===0||rect(e).top>=rect(labels[i-1]).bottom-1),
        bodyBackground:getComputedStyle(document.body).backgroundColor,rootBackground:getComputedStyle(document.documentElement).backgroundColor};
    });
    assert(geometry.widthOK&&geometry.noOverlap,"choices or figures overflow/overlap");
    log.geometry.labels+=geometry.labels;log.geometry.svg+=geometry.svg;
    log.geometry.minTapHeight=Math.min(log.geometry.minTapHeight??Infinity,geometry.min);
    log.geometry.bodyBackground=geometry.bodyBackground;log.geometry.rootBackground=geometry.rootBackground;
    assert.equal(await art.locator("svg [data-quantity],svg [data-topology]").count(),0);
    if(item.parts[0].svg){const fig=art.locator("svg").first();await fig.waitFor();figs++;
      await fig.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));await shot("diagram-"+(i+1));}

    if(orig&&!captured.has(item.domain)){await shot("field-"+(i+1));captured.add(item.domain);}
    for(const [j,part] of q.parts.entries()){
      const src=item.parts[j], opts=art.locator("fieldset").nth(j).locator("label.choice");
      assert.equal(await opts.count(),5);assert.deepEqual(part.choices.map(c=>c.text),src.choices.map(c=>c.text));
      let ix=src.choices.findIndex(c=>c.id===src.answer_id);assert.equal(ix,src.answer_index);positions.push(ix+1);
      // Wrong at first A and second part of first B; remaining slots right.
      if((i===0&&j===0)||(orig&&i===(doc.subject==="law"?10:14)&&j===1)){ix=(ix+1)%5;wrong++;pointsLost+=src.points;}
      await opts.nth(ix).tap();answers++;
    }
    pageOverflow=Math.max(pageOverflow,await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth));
  }
  stage="submit";await tap("メニュー");await tap("終了確認へ",dlg);await tap("提出して採点",dlg);
  await p.getByRole("heading",{name:"採点結果",exact:true}).waitFor();await shot("score");
  assert.equal(seen.submit.result.maximum,doc.max_points);assert.equal(seen.submit.result.score,doc.max_points-pointsLost);
  assert.equal(seen.submit.result.unanswered,0);
  let reviewKindSeen=false;
  stage="review";await tap("問題別に復習");await p.locator("#question-heading").waitFor();
  await tap("復習一覧");await p.locator(".jump-grid button").first().tap();
  for(const [i,q] of qs.entries()){
    if(i)await tap("次へ");
    for(const [j,part] of q.parts.entries()){
      const src=ordered[i].parts[j],rev=seen.submit.review[part.slot],details=p.locator("fieldset").nth(j).locator(".review-details").first();
      assert.deepEqual(rev.lines,src.steps);assert.equal(rev.correct,src.answer_index+1);
      if(!await details.evaluate(el=>el.open))await details.locator("summary").tap();
      const body=(await details.innerText()).replace(/\s+/gu," ");
      for(const line of src.steps){assert(body.includes(line.replace(/\s+/gu," ")));steps++;}
      if(env.REVIEW_KIND && ordered[i].kind===env.REVIEW_KIND && !reviewKindSeen){
        if(env.EXPECT_REVIEW_LINE)assert(src.steps.includes(env.EXPECT_REVIEW_LINE),"target practical-unit step absent");
        await details.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));await shot("practical-units");reviewKindSeen=true;
      }
      if(i===0&&j===0){await details.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));await shot("review");}
    }
  }
  if(env.REVIEW_KIND)assert(reviewKindSeen,"target review was not reached");
  assert.equal(pageOverflow,0);assert.deepEqual(log.browserErrors,[]);assert.equal(log.externalRequests,0);
  const histogram=Array.from({length:5},(_,k)=>positions.filter(x=>x===k+1).length);
  const longest=positions.reduce((a,b)=>({last:b,n:a.last===b?a.n+1:1,max:Math.max(a.max,a.last===b?a.n+1:1)}),{last:0,n:0,max:0}).max;
  if(orig){assert(Math.max(...histogram)-Math.min(...histogram)<=(doc.evidence?1:2),"visible answer-position imbalance");assert(longest<=2,"visible answer run");}
  Object.assign(log,{questions:qs.length,fields:answers,seconds:seen.start.view.seconds,choiceCount:total*5,score:seen.submit.result.score,
    maximum:doc.max_points,pointsLost,intentionalErrors:wrong,validatedExplanationSteps:steps,figures:figs,answerHistogram:histogram,maxConsecutivePosition:longest,
    capturedDomains:[...captured],gradePath:orig?"fixed legacy D, not calibrated formal admission":"native topic drill",pageOverflow,status:"PASS"});
}catch(e){
  log.stage=stage;log.status="FAIL";log.reason=e.message;
  if(p)await writeFile(join(env.PRIVATE_SCREEN_DIR,"failed-"+name+"-debug.txt"),await p.locator("body").innerText().catch(()=>"about:blank"),{mode:0o600});
  throw e;
}finally{
  if(browser)await browser.close();await app.dispose();await writeFile(env.REPORT,JSON.stringify(log,null,2),{mode:0o600});
}
