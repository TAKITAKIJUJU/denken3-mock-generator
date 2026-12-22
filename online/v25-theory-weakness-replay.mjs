// Native owner study/analysis in a disposable, offline Miniflare instance. The
// production cutover entry does not offer this candidate route. No SQL history seeds.
import assert from "node:assert/strict";
import {randomUUID,createHash} from "node:crypto";
import {readFile,writeFile,mkdir} from "node:fs/promises";
import {resolve,join,relative} from "node:path";
import {fileURLToPath} from "node:url";
import {setupIntegratedC} from "./v25-integrated-c-local.mjs";
import {reviewWhite} from "./v25-white-review.mjs";
const e=process.env;
const root=e.V25_INTEGRATED_C_INPUTS, folder=resolve(e.V25_WEAKNESS_PRIVATE_OUT||".");
assert(root&&e.V25_WEAKNESS_PRIVATE_OUT&&relative(fileURLToPath(new URL("../",import.meta.url)),folder).startsWith("../"));
await mkdir(folder,{mode:0o700,recursive:true});
const [secondBytes,mixedBytes,bytes,mockBytes,practiceBytes,ownerBytes,modules]=await Promise.all([
  readFile(e.V25_THEORY_SECOND_B),readFile(e.V25_THEORY_MIXED_EXAM),readFile(e.V25_THEORY_EXPANSION),readFile(e.V25_THEORY_C_EXAM||join(root,"theory-exam.json")),
  readFile(e.V25_THEORY_C_PRACTICE||join(root,"theory.json")),readFile(join(root,"base.json")),readFile(join(root,"modules.json"),"utf8").then(JSON.parse)]);
const inputs={docs:[JSON.parse(practiceBytes)],exam:JSON.parse(mockBytes),ownerBytes,modules,
  theoryExpansion:{bytes,sha256:e.V25_THEORY_EXPANSION_SHA256,mockBytes,practiceBytes},
  weaknessLab:{mixedBytes,mixedSha256:e.V25_THEORY_MIXED_SHA256,secondBytes,secondSha256:e.V25_THEORY_SECOND_B_SHA256}};
const expected=new Map([["静電気",5],["電磁気",5],["三相交流",5],["電気計測",5],["直流回路",3],["過渡現象",2],["電子回路",0],["単相交流",0]]);
const extensions=e.V25_REMEDIAL_BUNDLE||e.V25_REMEDIAL_A||e.V25_REMEDIAL_BLIND||e.V25_REMEDIAL_LEARNER;
if(extensions){
  for(const [key,env] of Object.entries({additional:"V25_REMEDIAL_BUNDLE",secondA:"V25_REMEDIAL_A",learnerPacket:"V25_REMEDIAL_LEARNER",independent:"V25_REMEDIAL_BLIND"})){
    inputs.weaknessLab[key]={bytes:await readFile(e[env]),pin:e[env+"_SHA256"]};
  }
  expected.set("電子回路",3);expected.set("単相交流",3);
}
const nonce=()=>({request:randomUUID()}), v2={"X-CBT-Mode-Version":"2"};
const noKeys=v=>assert(!/"(?:correct|lines|rationales|answer_id|answer_index)"\s*:/u.test(JSON.stringify(v)),"pregrading disclosure");
const hash=b=>createHash("sha256").update(b).digest("hex");
const summary={status:"FAIL",scope:"isolated standalone owner Worker; not enabled on integrated cutover Worker",
  mounted:extensions?41:35,production:false,device:false,topics:[],screens:[],networkOutside:0};
const {chromium}=await import(e.PLAYWRIGHT_MODULE||"playwright");
const browser=await chromium.launch({executablePath:e.CHROMIUM,headless:true,args:["--disable-dev-shm-usage","--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
summary.browser=browser.version();
try{
  // The default cutover worker must not gain a new route by setting up this lab.
  {const app=await setupIntegratedC({...inputs,weaknessLab:null});try{
    const r=await app.request("/api/instant",{mode:"D",variant:"bank-practice",subject:"theory",count:5,...nonce()},{extra:v2});
    const d=await r.json();assert.equal(d.reasonCode,"supply_retired");assert.equal(d.planId,null);
    summary.integratedDefault="HOLD";
  }finally{await app.close();}}
  for(const [label,supply] of expected){
    const topic="theory:"+label,app=await setupIntegratedC(inputs);
    const send=async (name,doc)=>{const r=await app.request("/api/"+name,doc,{extra:v2});assert.equal(r.status,200,name);return r.json();};
    const remedial=n=>({subject:"theory",mode:"D",variant:"bank-practice",...(n>1?{count:n}:{}),...nonce()});
    const source=q=>{const item=app.expected.get(q.stem);assert(item&&item.meta.topic===topic);return item;};
    const metrics={topic,stock:supply,refused:[],supplied:[]};
    let ctx;
    try{
      const byTopic=Array.from(app.expected.values()).filter(x=>x.meta.topic===topic&&app.eligibleIds.has(x.meta.id));
      assert.equal(byTopic.length,supply);assert.equal(app.expected.size,summary.mounted);
      assert.equal(new Set(byTopic.map(x=>x.meta.family)).size,supply);
      assert.equal(app.eligibility.qualified,extensions?31:25);summary.eligibility=app.eligibility;
      assert.equal((await send("instant",remedial(5))).reasonCode,"insufficient_data");
      // Generate legitimate weak evidence. Ten independent single-item sittings; actual
      // owner selectors and answer keys, including disclosed repeat encounters, not fabricated SQL.
      for(let i=0;i<10;i++){
        const plan=await send("instant",{subject:"theory",mode:"C",variant:"bank-practice",topic,...nonce()});
        assert.equal(plan.stage,"ready");
        const opened=await send("start",{planId:plan.planId,...nonce()});noKeys(opened);
        const [q]=opened.view.questions,src=source(q),[part]=q.parts;
        if(extensions)assert(!JSON.parse(inputs.weaknessLab.additional.bytes).items.some(x=>x.id===src.meta.id),"remedial-only grant leaked into field practice");
        const wrong=String(src.row.parts[0].correct%5+1);
        const graded=await send("submit",{id:opened.id,flags:[],selected:null,answers:{[part.slot]:wrong},write_version:opened.write_version});
        assert.equal(graded.result.score,0);assert.equal(graded.result.unanswered,0);assert.equal(graded.result.maximum,5);
        if(i===8)assert.equal((await send("instant",remedial(5))).reasonCode,"insufficient_data");
      }
      const evidence=await send("analysis?subject=theory");
      const weak=evidence.weaknesses.filter(w=>w.state==="weak");assert(evidence.weaknessComplete);
      assert.deepEqual(weak.map(x=>[x.topic,x.attempts,x.gradedParts,x.lostPoints]),[[topic,10,10,50]]);
      for(const n of [5,4,3,1].filter(n=>n>supply)){
        const fail=await send("instant",remedial(n));assert.equal(fail.reasonCode,"supply_insufficient");
        assert.equal(fail.planId,null);metrics.refused.push(n);
      }
      // Some topics have 2 available but no 2-item set contract: 3-5 must refuse.
      // A learner can explicitly request a smaller *supported* size.
      const count=supply>=5?(label==="電磁気"?4:5):supply>=3?3:supply>0?1:0;
      const host="https://owner-study-lab.test",errors=[];
      ctx=await browser.newContext({viewport:{width:360,height:780},isMobile:true,hasTouch:true,colorScheme:"light",serviceWorkers:"block",reducedMotion:"reduce"});
      await ctx.addCookies([{name:"__Host-cbt_private",value:app.sessionToken,url:host,secure:true,sameSite:"Strict"}]);
      const p=await ctx.newPage();p.setDefaultTimeout(9000);p.on("pageerror",err=>errors.push(err.name));
      const observed={};await p.route("**/*",async rt=>{
        try{
          const request=rt.request(),u=new URL(request.url());if(u.origin!==host){summary.networkOutside++;return rt.abort();}
          const h=await request.allHeaders(),res=await app.request(u.pathname+u.search,request.method()==="POST"?request.postDataJSON():undefined,
            {cookie:h.cookie||"",extra:Object.fromEntries(Object.entries(h).filter(([k])=>k.startsWith("x-cbt-")))});
          const head=Object.fromEntries(res.headers);for(const k of ["content-length","content-encoding","transfer-encoding","connection"])delete head[k];
          const body=Buffer.from(await res.arrayBuffer());
          if(u.pathname.startsWith("/api/")){assert(res.ok,"local API "+u.pathname+" "+res.status);const service=u.pathname.substring(5);
            observed[service]=JSON.parse(body);if(["instant","start","save"].includes(service))noKeys(observed[service]);}
          await rt.fulfill({status:res.status,headers:head,body});
        }catch(err){errors.push(err.message.slice(0,120));await rt.abort().catch(()=>{});}
      });
      const shot=async tag=>{assert.deepEqual(await p.evaluate(()=>[innerWidth,innerHeight,document.documentElement.scrollWidth]),[360,780,360]);
        const b=await p.screenshot();const name=String(summary.topics.length+1)+"-"+tag+".png";await writeFile(join(folder,name),b,{mode:0o600});
        summary.screens.push({name,sha256:hash(b)});};
      await p.goto(host+"/analysis?subject=theory");await reviewWhite(p);
      await p.locator("#weakness a").filter({hasText:"自動編成"}).tap();
      const f=p.locator("#bank-reinforce"), selector=f.getByLabel("バンクの希望大問数",{exact:true});
      await selector.waitFor();
      const choose=async n=>{await selector.selectOption(String(n));await f.getByRole("button",{name:"承認済みの大問を選ぶ",exact:true}).tap();};
      const dialog=p.getByRole("dialog");
      if(supply<5){await choose(5);
        await f.getByRole("status").filter({hasText:"不足"}).waitFor();
        assert.equal(observed.instant.reasonCode,"supply_insufficient");assert.equal(observed.instant.planId,null);
        assert.equal(await dialog.isVisible(),false);await shot("shortage");}
      if(count){
        await choose(count);await dialog.waitFor();assert.equal(observed.instant.topic,topic);
        assert.equal(observed.instant.count,count);await dialog.getByRole("button",{name:"開始する",exact:true}).tap();
        await p.locator("#question-heading").waitFor();await shot("item");
        const opened=observed.start;assert.equal(opened.mode,"D");const qs=opened.view.questions;
        assert.equal(qs.length,count);const sources=qs.map(source);
        assert(sources.every(x=>app.eligibleIds.has(x.meta.id)));
        assert.equal(new Set(sources.map(x=>x.meta.family)).size,count);
        for(let n=0;n<count;n++){
          if(n)await p.getByRole("button",{name:"次へ",exact:true}).tap();
          const choices=p.locator("article label.choice");assert.equal(await choices.count(),5);
          await choices.nth(n===0?sources[n].row.parts[0].correct%5:sources[n].row.parts[0].correct-1).tap();
        }
        await p.getByRole("button",{name:"メニュー",exact:true}).tap();
        await dialog.getByRole("button",{name:"終了確認へ",exact:true}).tap();
        await dialog.getByRole("button",{name:"提出して採点",exact:true}).tap();
        await p.getByRole("heading",{name:"採点結果",exact:true}).waitFor();
        assert.equal(observed.submit.result.score,(count-1)*5);assert.equal(observed.submit.result.maximum,count*5);
        for(const [i,q] of qs.entries())assert.deepEqual(observed.submit.review[q.parts[0].slot].lines,sources[i].row.parts[0].lines);
        await p.getByRole("button",{name:"問題別に復習",exact:true}).tap();await p.locator(".review-details[open]").first().waitFor();await shot("review");
        const after=await send("analysis?subject=theory&mode=D");assert.equal(after.totals.gradedParts,count);
        assert.equal(after.trend.length,1);assert.equal(after.trend[0].format,"weakness_drill");
        metrics.supplied.push(count);metrics.maximum=count*5;metrics.review=true;
      }
      assert.deepEqual(errors,[]);summary.topics.push(metrics);
      console.log(label,"supply",supply,"requested successfully",count,"refused",metrics.refused.join("/"));
    }finally{await ctx?.close();await app.close();}
  }
  assert.equal(summary.networkOutside,0);summary.status="PASS";
}finally{await browser.close();await writeFile(join(folder,"summary.json"),JSON.stringify(summary,null,2),{mode:0o600});}
