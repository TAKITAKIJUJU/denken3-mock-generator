// Local-only Chromium, actual Worker/UI formal-mode route. No live origin or learner history.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {join} from "node:path";
import {setupLocalB} from "./v25-formal-b-local.mjs";
import {reviewWhite} from "./v25-white-review.mjs";
import {checkSecondForm} from "./v25-second-form-fixture-gate.mjs";
const env=process.env,sha=x=>createHash("sha256").update(x).digest("hex");
if(!env.PRIVATE_EXAM||!env.REPORT||!env.PRIVATE_SCREEN_DIR)throw Error("Set private input/report/screenshot paths");
const raw=await readFile(env.PRIVATE_EXAM),doc=JSON.parse(raw);
const integrated=Boolean(env.V25_INTEGRATED_MODULES||env.V25_INTEGRATED_OWNER_BASE);
if(integrated&&!(env.V25_INTEGRATED_MODULES&&env.V25_INTEGRATED_OWNER_BASE))throw Error("Both owner bundle and immutable owner catalog are required");
let fixedFirstCheck=null;
const finalPairs=["V25_FIRST_EXAM","V25_FIRST_PIN","V25_SECOND_PIN","V25_PAIR_PROOF","V25_PAIR_PROOF_PIN"];
if(finalPairs.some(key=>env[key])){
  assert(integrated&&finalPairs.every(key=>env[key]),"Final pair replay requires fully pinned isolated Worker inputs");
  fixedFirstCheck=checkSecondForm({firstBytes:await readFile(env.V25_FIRST_EXAM),secondBytes:raw,
    proofBytes:await readFile(env.V25_PAIR_PROOF),firstPin:env.V25_FIRST_PIN,secondPin:env.V25_SECOND_PIN,
    proofPin:env.V25_PAIR_PROOF_PIN});
}
const app=await setupLocalB(doc,integrated?{integrated:true,
  integratedModules:JSON.parse(await readFile(env.V25_INTEGRATED_MODULES)),
  ownerBytes:await readFile(env.V25_INTEGRATED_OWNER_BASE)}:undefined),s=app.subject;
// The app is driven exclusively by intercepted Miniflare requests. Do not
// navigate any Chromium instance to the production-shaped fixture hostname.
const origin=integrated?"https://v25-unified-owner.test":app.origin;

const elect=s==="theory"?String(env.B_ROUTE||"17"):null;
// Optional reviewer capture: select a genuinely new qualitative A item, not
// a fixed slot (assembly can move it). No extra files or logs unless requested.
const photographKnowledge=env.V25_PHOTO_KNOWLEDGE==="1";
const isQualitative=(g)=>
  g.section==="A" && (g.source_type==="knowledge" || g.knowledge===true ||
    g.parts.some(p=>p.source_type==="knowledge" || p.knowledge || p.target==="judgment"));
let knowledgeIndex=-1;
if(photographKnowledge){
  if(env.V25_PHOTO_FAMILY!==undefined){
    if(!/^[a-z][a-z0-9_]{1,63}$/u.test(env.V25_PHOTO_FAMILY))throw Error("Invalid capture family");
    knowledgeIndex=doc.items.findIndex(g=>g.kind===env.V25_PHOTO_FAMILY&&g.section==="A"&&isQualitative(g));
  }else knowledgeIndex=doc.items.findIndex(isQualitative);
  assert(knowledgeIndex>=0,"expected an independently verified qualitative A item");

}
const log={subject:s,route:elect,mode:"B",variant:"original-mock-v1",viewport:[360,780],formalAdmission:false,
  fixtureReader:"isolated in-memory only; native production admission rejects fixture",integratedFixture:integrated,artifactSha256:sha(raw),screenshots:[],
  androidRealDevice:false,preSubmitKeys:false,externalRequests:0,errors:[],screenStyle:"light with white canvas review override"};
if(fixedFirstCheck)log.fixedFirstCheck=fixedFirstCheck;
let browser,page,stage="startup";
try{
  const {chromium}=await import(env.PLAYWRIGHT_MODULE||"playwright");await mkdir(env.PRIVATE_SCREEN_DIR,{recursive:true,mode:0o700});
  browser=await chromium.launch({headless:true,executablePath:env.CHROMIUM,args:["--disable-dev-shm-usage","--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
  log.chromium=browser.version();
  const ctx=await browser.newContext({viewport:{width:360,height:780},hasTouch:true,isMobile:true,colorScheme:"light",serviceWorkers:"block"});
  await ctx.addCookies([{name:"__Host-cbt_private",value:app.sessionToken,url:origin,secure:true,sameSite:"Strict"}]);
  page=await ctx.newPage();page.setDefaultTimeout(10000);
  const seen={};let send;
  page.on("pageerror",e=>log.errors.push(e.message));
  await page.route("**/*",async route=>{
    const req=route.request(),u=new URL(req.url());
    if(u.origin!==origin){log.externalRequests++;await route.abort();return;}
    try{
      const h=await req.allHeaders(),payload=req.method()==="POST"?req.postDataJSON():undefined,
        r=await app.request(u.pathname+u.search,payload,{cookie:h.cookie||"",extra:Object.fromEntries(Object.entries(h).filter(([k])=>k.startsWith("x-cbt-")))});
      const bytes=Buffer.from(await r.arrayBuffer()),headers=Object.fromEntries(r.headers);
      for(const k of ["content-length","content-encoding","transfer-encoding","connection"])delete headers[k];
      if(u.pathname.startsWith("/api/")){
        const k=u.pathname.slice(5);assert(r.ok,k+" HTTP "+r.status+" "+bytes.toString().slice(0,160));const data=JSON.parse(bytes);
        if(["courses","instant","start","save","viewed","session"].includes(k)&&!data.result)
          assert(!/"(?:correct|answer_id|answer_index|steps|rationales|lines|exact_answer|params|audit_stem|explanation2way)"\s*:/.test(bytes),"pre-submit leakage");
        if(k==="instant"){assert.equal(payload.mode,"B");assert.equal(payload.variant,"original-mock-v1");}
        if(k==="submit")send=payload;seen[k]=data;
      }
      await route.fulfill({status:r.status,body:bytes,headers});
    }catch(e){log.errors.push(stage+": "+e.message);await route.abort().catch(()=>{});}
  });
  const tap=(label,where=page)=>where.getByRole("button",{name:label,exact:true}).tap();
  const shot=async(id,el)=>{
    if(el)await el.evaluate(e=>e.scrollIntoView({block:"center",behavior:"instant"}));
    assert.deepEqual(await page.evaluate(()=>[innerWidth,innerHeight]),[360,780]);
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
    const file=[s,elect||"fixed",id].join("-")+".png";
    const png=await page.screenshot({path:join(env.PRIVATE_SCREEN_DIR,file)});log.screenshots.push({file,sha256:sha(png)});
  };
  stage="pick";await page.goto(origin+"/mock?subject="+s);
  const prepare=page.getByRole("button",{name:"模試を生成する",exact:true});await prepare.waitFor();
  const panel=page.locator("section").filter({has:prepare}).last();await panel.getByLabel("科目",{exact:true}).selectOption(s);
  assert(seen.courses.instant.find(x=>x.subject===s)?.B===true);
  if(integrated){
    assert.equal(seen.courses.courses.length,105);
    await tap("点数履歴");
    const history=page.locator("dialog.past-history-dialog");
    await history.getByRole("button",{name:"時系列",exact:true}).waitFor();
    await history.locator(".past-history-empty, .past-history-card").first().waitFor();
    assert(Array.isArray(seen["past-history"].entries));
    assert.equal(await history.evaluate(el=>getComputedStyle(el).backgroundColor),"rgb(255, 255, 255)");
    await tap("閉じる",history);
    await history.waitFor({state:"detached"});
    log.pastHistory=true;
  }
assert((await panel.innerText()).includes("完全オリジナル"));
  log.white=await reviewWhite(page);await shot("offer",prepare);
  await prepare.tap();const dlg=page.getByRole("dialog");await dlg.getByRole("button",{name:"開始する",exact:true}).waitFor();
  assert.match(await dlg.innerText(),/未承認の候補/);assert.equal(seen.instant.mode,"B");assert.equal(seen.instant.kind,"empirical");
  await tap("開始する",dlg);await page.locator("#question-heading").waitFor();assert.equal(seen.start.mode,"B");assert(!seen.start.historicalMode);
  const qs=seen.start.view.questions;assert.deepEqual(qs.filter(q=>q.optional).map(q=>q.number),s==="theory"?["17","18"]:[]);
  assert.equal(qs.length,doc.items.length);assert.equal(seen.start.view.maximum,100);assert.equal(seen.start.view.seconds,doc.duration_minutes*60);
  let pointsLost=0,attempted=0,checkedSteps=0;
  stage="answer";
  if(elect){
    await tap("メニュー");await tap("終了確認へ",dlg);await dlg.getByText(/選択Bが未選択/).waitFor();
    assert.equal(await dlg.getByRole("button",{name:"提出して採点"}).count(),0);await tap("受験を続ける",dlg);log.unselectedBlockedInUI=true;
  }
  for(const [i,q] of qs.entries()){
    const item=doc.items[i],art=page.locator("article");if(i)await tap("次へ");
    assert.equal(q.stem,item.section==="B"?item.shared_stem:item.parts[0].stem);
    if(q.optional){
      assert.equal(await art.locator("input[type=radio]:enabled").count(),0);
      if(q.number==="18"&&elect==="17")continue;
      await tap("このB問題を選ぶ",art);
      if(q.number==="18"){await dlg.getByText(/これまでの選択Bの回答が消えます/).waitFor();await shot("switch-confirm");await tap("回答を消して変更",dlg);log.switchConfirmed=true;}
      if(q.number===elect)await shot("selected-"+q.number,art.locator(".route-panel"));
    }
    if(fixedFirstCheck){
      const src=item.parts.find(x=>x.svg)?.svg;
      const figures=art.locator("figure svg");
      assert.equal(await figures.count(),src?1:0,"visible figure count differs from the mounted major");
      if(src){
        const fig=figures.first();await fig.waitFor({state:"visible"});
        const metrics=await fig.evaluate((svg,raw)=>{
          const source=new DOMParser().parseFromString(raw,"image/svg+xml");
          const labels=[...svg.querySelectorAll("text")],rect=svg.getBoundingClientRect();
          const clipping=labels.some(el=>{
            const r=el.getBoundingClientRect();
            return r.width<1||r.height<8||r.left<rect.left-1||r.right>rect.right+1||
              r.top<rect.top-1||r.bottom>rect.bottom+1;
          });
          return {sameLabels:JSON.stringify(labels.map(x=>x.textContent))===
            JSON.stringify([...source.querySelectorAll("text")].map(x=>x.textContent)),
            n:labels.length,clipping,width:rect.width,overflows:rect.left<-.5||rect.right>innerWidth+.5};
        },src);
        assert(metrics.sameLabels&&!metrics.clipping&&!metrics.overflows&&metrics.width>40,
          "unreadable rendered figure in slot "+q.number+": "+JSON.stringify(metrics));
        (log.fixedFirstFigures??=[]).push({slot:q.number,...metrics});
        if(i<14&&!log.fixedFirstFigureSample){await shot("new-a-figure-"+q.number,fig);log.fixedFirstFigureSample=true;}
      }
    }
    // Optional private preparation figures: do not expose their content in logs.
    if(env.V25_LAB_CHECK_FIGURES==="1" && item.id?.startsWith("tb2-")){
      const fig=art.locator("figure svg").first();await fig.waitFor({state:"visible"});
      const metrics=await fig.evaluate(root=>{
        const box=root.getBoundingClientRect(), labels=[...root.querySelectorAll("text")].map(n=>n.getBoundingClientRect());
        const clip=labels.some(r=>r.width<=0||r.height<12||r.left<box.left-1||r.right>box.right+1||r.top<box.top-1||r.bottom>box.bottom+1);
        const collide=labels.some((a,i)=>labels.slice(i+1).some(b=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1));
        return {labels:labels.length,clip,collide};
      });
      assert(metrics.labels>=5&&!metrics.clip&&!metrics.collide,JSON.stringify(metrics));
      log.newFigureChecks=(log.newFigureChecks||0)+1;await shot("b-figure-"+q.number,fig);
    }
    if(env.V25_VERIFY_POWER_B_TABLES==="1" && s==="power" && item.section==="B"){
      // Verify meaningful, learner-visible labels/values survived both SVG
      // projection and the actual small-screen DOM. Only numeric receipts leave the UI.
      const fig=art.locator('figure svg[aria-label="運転条件表"]');assert.equal(await fig.count(),1);
      const table=await fig.evaluate((svg,src)=>{
        const want=[...new DOMParser().parseFromString(src,"image/svg+xml").querySelectorAll("text")].map(x=>x.textContent);
        const els=[...svg.querySelectorAll("text")],outer=svg.getBoundingClientRect(),box=els.map(e=>e.getBoundingClientRect());
        return {same:JSON.stringify(want)===JSON.stringify(els.map(x=>x.textContent)),rows:(els.length-1)/2,
          clipped:box.some(r=>r.left<outer.left-.5||r.right>outer.right+.5||r.top<outer.top-.5||r.bottom>outer.bottom+.5),
          overlaps:box.some((r,k)=>box.slice(k+1).some(v=>Math.min(r.right,v.right)>Math.max(r.left,v.left)+.5&&Math.min(r.bottom,v.bottom)>Math.max(r.top,v.top)+.5)),
          minHeight:Math.min(...box.map(x=>x.height)),width:outer.width};
      },item.parts[0].svg);
      assert(table.same&&!table.clipped&&!table.overlaps&&table.rows>=5&&table.width>240&&table.minHeight>10,"unreadable Power B table");
      (log.verifiedPowerBTables??=[]).push({slot:q.number,...table});
      await shot("b-table-"+q.number,fig);
    }
    if(i===knowledgeIndex){
      await shot("knowledge-question",page.locator("#question-heading"));
      await shot("knowledge-options",art.locator("fieldset label.choice").first());
    }
    for(const [j,p] of q.parts.entries()){
      const src=item.parts[j],opts=art.locator("fieldset").nth(j).locator("label.choice");
      assert.equal(await opts.count(),5);assert.deepEqual(p.choices.map(c=>c.text),src.choices.map(c=>c.text));
      assert.equal(await art.locator("fieldset").nth(j).locator("input[type=radio]:enabled").count(),5);
      const ix=(src.answer_index+(i===0&&j===0?1:0))%5;
      if(ix!==src.answer_index)pointsLost+=p.points;
      await opts.nth(ix).tap();attempted++;
    }
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
  }
  stage="submit";await tap("メニュー");await tap("終了確認へ",dlg);await tap("提出して採点",dlg);
  await page.getByRole("heading",{name:"採点結果",exact:true}).waitFor();await shot("score");
  assert.equal(seen.submit.mode,"B");assert(!seen.submit.historicalMode);
  assert.equal(seen.submit.result.score,100-pointsLost);assert.equal(seen.submit.result.maximum,100);assert.equal(seen.submit.result.unanswered,0);
  assert.equal(seen.submit.selected,elect);assert.equal(send.selected,elect);
  if(elect){
    const other=elect==="17"?"18":"17";assert(!Object.keys(send.answers).some(k=>k.startsWith(other+".")));
    assert(!Object.keys(seen.submit.review).some(k=>k.startsWith(other+".")));assert.equal(Object.keys(send.answers).length,20);
  }
  stage="review";await tap("問題別に復習");await page.locator("#question-heading").waitFor();
  await tap("復習一覧");await page.locator(".jump-grid button").first().tap();
  for(const [i,q] of qs.entries()){
    if(i)await tap("次へ");
    if(q.optional&&q.number!==elect)continue;
    for(const [j,p] of q.parts.entries()){
      const src=doc.items[i].parts[j],rev=seen.submit.review[p.slot],details=page.locator("fieldset").nth(j).locator(".review-details").first();
      assert.deepEqual(rev.lines,src.steps);assert.equal(rev.correct,src.answer_index+1);
      if(!await details.evaluate(el=>el.open))await details.locator("summary").tap();
      if(src.explanation2way){
        assert.deepEqual(rev.explanation2way,src.explanation2way);
        const host=details.locator("[data-explanation-2way]");
        const tabs=host.getByRole("tab");
        assert.equal(await tabs.count(),2);
        for(const [index,track] of [src.explanation2way.fast,src.explanation2way.detailed].entries()){
          const tab=tabs.nth(index);
          await tab.tap();
          assert.equal(await tab.getAttribute("aria-selected"),"true");
          assert((await tab.boundingBox()).height>=44);
          const panel=host.getByRole("tabpanel");
          assert.equal(await panel.count(),1);
          const lines=panel.locator("ol").first().locator("li");
          assert.deepEqual(await lines.allTextContents(),track.steps.map(step=>
            typeof step==="string"?step:step.text+(step.math??"")));
          checkedSteps+=track.steps.length;
          if(i===0&&j===0)await shot("review-"+index,tab);
        }
        continue;
      }
      const body=(await details.innerText()).replace(/\s+/gu," ");
      for(const line of src.steps){assert(body.includes(line.replace(/\s+/gu," ")));checkedSteps++;}
      if((i===0||i===knowledgeIndex)&&j===0){
        const line=details.getByText(src.steps[1]??src.steps[0],{exact:true}).first();
        // Wait for post-render focus/animation, then position the actual equation,
        // not the review <details> which can be taller than the full viewport.
        await line.waitFor();await line.evaluate(async e=>{
          await new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)));
          e.scrollIntoView({block:"center",behavior:"instant"});
        });
        await page.waitForFunction(e=>{const a=e.getBoundingClientRect();return a.top>=75&&a.bottom<innerHeight-75;},await line.elementHandle(),{timeout:2000});
        await shot(i===knowledgeIndex ? "knowledge-review" : "review");
      }
    }
  }
  assert.equal(log.externalRequests,0);assert.deepEqual(log.errors,[]);
  Object.assign(log,{status:"PASS",offered:qs.length,listed:qs.flatMap(x=>x.parts).length,scoredFields:Object.keys(seen.submit.review).length,
    score:seen.submit.result.score,maximum:100,intentionalWrong:1,checkedSteps,confirmedTaps:attempted});
}catch(e){log.stage=stage;log.status="FAIL";log.reason=e.message;if(page)await writeFile(join(env.PRIVATE_SCREEN_DIR,s+"-"+elect+"-fail.txt"),await page.locator("body").innerText().catch(()=>"blank"),{mode:0o600});throw e;}
finally{if(browser)await browser.close();await app.close();await writeFile(env.REPORT,JSON.stringify(log,null,2),{mode:0o600});}
