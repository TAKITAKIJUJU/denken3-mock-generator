// Run explicitly with PRIVATE_BANK, REPORT, PYTHON, CHROMIUM and PLAYWRIGHT_MODULE.
// No live host/fetch and no data is written to a deployment artifact or Git.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {reviewWhite} from "./v25-white-review.mjs";
import {readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {localOrigin,setup} from "./v25-theory-practice-local.mjs";
const env=process.env;
if(!env.PRIVATE_BANK||!env.REPORT)throw Error("Provide isolated PRIVATE_BANK and private REPORT paths");
const raw=await readFile(env.PRIVATE_BANK);
const data=JSON.parse(raw);
const log={artifactSha256:createHash("sha256").update(raw).digest("hex"),screenshots:[],isolated:true,fixtureAuthorityOnly:true,usesExistingWorker:true,usesExistingShell:true,viewport:[360,780],androidRealDevice:false,domains:[],externalRequests:0};
const {chromium}=await import(env.PLAYWRIGHT_MODULE||"playwright");
const domains=env.ONLY_DOMAIN?[env.ONLY_DOMAIN]:["electronics","ac"];
assert(domains.every(x=>["electronics","ac"].includes(x)));
const app=await setup(data);let browser;
try{
  const errors=[];log.browserErrors=errors;
  for(const domain of domains){
  browser=await chromium.launch({headless:true,executablePath:env.CHROMIUM,args:["--disable-dev-shm-usage","--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});log.browser=browser.version();
  const ctx=await browser.newContext({viewport:{width:360,height:780},isMobile:true,hasTouch:true,serviceWorkers:"block",colorScheme:"light"});
  const p=await ctx.newPage();p.setDefaultTimeout(8000);
  let stage="init";const seen={};
  p.on("pageerror",err=>errors.push(err.name));
  await p.route("**/*",async route=>{
    const req=route.request(),u=new URL(req.url());
    if(u.origin!==localOrigin){log.externalRequests++;await route.abort();return;}
    try{
      const h=await req.allHeaders();
      const res=await app.request(u.pathname+u.search,req.method()==="POST"?req.postDataJSON():undefined,{cookie:h.cookie,extra:Object.fromEntries(Object.entries(h).filter(([k])=>k.startsWith("x-cbt-")))});
      const body=Buffer.from(await res.arrayBuffer());const headers=Object.fromEntries(res.headers);
      for(const k of ["content-length","transfer-encoding","content-encoding","connection"])delete headers[k];
      if(u.pathname.startsWith("/api/")){
        assert(res.ok,u.pathname+":"+res.status);const v=JSON.parse(body),k=u.pathname.slice(5);
        if(k==="courses")assert(!/"(?:choices|stem|params|audit_stem|exact_answer)"\s*:/.test(body.toString()),"courses content leak");
        if(["start","plans","save"].includes(k))assert(!/"(?:correct|answer_id|answer_index|steps|rationales|params|audit_stem|exact_answer|lines)"\s*:/.test(body.toString()),"pre-submit leak");
        seen[k]=v;
      }
      await route.fulfill({status:res.status,headers,body});
    }catch(e){errors.push(stage+":"+e.message);await route.abort().catch(()=>{});}
  });
  const tap=(name,where=p)=>where.getByRole("button",{name,exact:true}).tap();
    const shot=async name=>{
      if(!env.PRIVATE_SCREEN_DIR)return;
      const file="cbt-theory-"+domain+"-"+name+".png";
      const bytes=await p.screenshot({path:join(env.PRIVATE_SCREEN_DIR,file)});
      log.screenshots.push({file,sha256:createHash("sha256").update(bytes).digest("hex")});
    };
    stage=domain+":select";await p.goto(localOrigin+"/practice");
    if(env.WHITE_REVIEW==="1")log.reviewTheme=await reviewWhite(p);
    await shot("offer");
    const panel=p.locator("section").filter({has:p.getByText("理論・隔離分野別演習",{exact:true})});
    await panel.waitFor();assert.match(await panel.locator("h2,h3").first().innerText(),/C 分野別演習/);
    await panel.getByLabel("主分野",{exact:true}).selectOption(domain);
    await panel.getByLabel("希望大問数",{exact:true}).selectOption("5");
    await tap("編成を確認",panel);const dlg=p.getByRole("dialog");
    stage=domain+":start";await tap("開始する",dlg);await p.locator("#question-heading").waitFor();
    const items=data.compilation.sets[domain].map(id=>data.items.find(i=>i.id===id)), qs=seen.start.view.questions;
    assert.equal(qs.length,5);assert.deepEqual(new Set(qs.map(q=>q.stem)),new Set(items.map(i=>i.stem)));
    await shot("start");
    let pageOverflow=0,stepCount=0,answerCount=0,figures=0;
    const ordered=[];
    for(const [k,q] of qs.entries()){
      stage=domain+":answer"+k;
      if(k)await tap("次へ");
      const item=items.find(x=>x.stem===q.stem);ordered.push(item);
      const article=p.locator("article");await article.locator("svg").first().waitFor();figures++;
      assert.equal(await article.locator("label.choice").count(),5);
      assert.equal(await article.locator("svg [data-quantity],svg [data-si],svg [data-topology]").count(),0);
      assert(!/回路型[:：]|条件:|問い:|c_f=|vbe=/.test(await article.innerText()));
      const part=q.parts[0], correct=item.choices[item.answer_index].text;
      assert.deepEqual(new Set(part.choices.map(c=>c.text)),new Set(item.choices.map(c=>c.text)));
      let idx=part.choices.findIndex(c=>c.text===correct);assert(idx>=0);
      if(k===0)idx=(idx+1)%5; // known wrong + known correct verify both scoring paths
      await article.locator("label.choice").nth(idx).tap();answerCount++;
      pageOverflow=Math.max(pageOverflow,await p.evaluate(()=>document.documentElement.scrollWidth-innerWidth));
    }
    stage=domain+":submit";await tap("メニュー");await tap("終了確認へ",dlg);await tap("提出して採点",dlg);
    await p.getByRole("heading",{name:"採点結果",exact:true}).waitFor();
    await shot("score");
    assert.equal(seen.submit.result.maximum,25);assert.equal(seen.submit.result.score,20);
    for(const [k,q] of qs.entries())assert.deepEqual(seen.submit.review[q.parts[0].slot].lines,ordered[k].steps);
    await tap("問題別に復習");await p.locator("#question-heading").waitFor();
    await tap("復習一覧");await p.locator(".jump-grid button").first().tap();
    for(const [k,item] of ordered.entries()){
      stage=domain+":review"+k;
      if(k)await tap("次へ");
      const review=p.locator(".review-details[open]").first();await review.waitFor();
      if(k===0){await review.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));await shot("review");}
      const reviewText=(await review.innerText()).replace(/\s+/gu," ");
      for(const line of item.steps){assert(reviewText.includes(line.replace(/\s+/gu," ")),"step absent from learner review");stepCount++;}
    }
    assert.equal(pageOverflow,0);assert.deepEqual(errors,[]);
    log.domains.push({domain,selectedSetMatched:true,questions:5,choices:25,answers:answerCount,svgVisible:figures,score:20,maximum:25,explanationStepsMatched:stepCount,pageOverflow,status:"PASS"});
    await ctx.close();await browser.close();browser=null;
  }
  assert.deepEqual(errors,[]);assert.equal(log.externalRequests,0);log.status="PASS";
}catch(e){log.status="FAIL";log.reason=e.message;throw e;}
finally{if(browser)await browser.close();await app.dispose();await writeFile(env.REPORT,JSON.stringify(log,null,2),{mode:0o600});}
