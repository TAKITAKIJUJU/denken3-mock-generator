// Explicit non-production replay, not part of any deployable bundle. All input pins and
// generated screenshots belong outside Git. Native formal New C offers one item per sitting.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {resolve,relative,isAbsolute,join} from "node:path";
import {fileURLToPath} from "node:url";
import {setupIntegratedC} from "./v25-integrated-c-local.mjs";
import {reviewWhite} from "./v25-white-review.mjs";

const env=process.env,root=env.V25_INTEGRATED_C_INPUTS;
const folder=resolve(env.V25_THEORY_C_SCREEN_DIR||".");
const below=relative(fileURLToPath(new URL("../",import.meta.url)),folder);
assert(root&&env.V25_THEORY_C_SCREEN_DIR&&env.V25_THEORY_EXPANSION&&env.V25_THEORY_EXPANSION_SHA256);
assert(below.startsWith("../")||isAbsolute(below),"keep all private output outside Git");
await mkdir(folder,{recursive:true,mode:0o700});
const sha=b=>createHash("sha256").update(b).digest("hex");
const readjson=async p=>JSON.parse(await readFile(p,"utf8"));
const pick=(envname,defaultName)=>env[envname]||join(root,defaultName);
// The generator groups DC and transient exercises together, but the formal 22-field taxonomy separates them.
const expectedCounts={"電子回路":5,"単相交流":5,"静電気":5,"電磁気":5,"直流回路":3,"過渡現象":2,"三相交流":5,"電気計測":5};
const expectedFields=Object.keys(expectedCounts);
const fields=expectedFields.map(x=>"theory:"+x);
const opts={docs:[await readjson(pick("V25_THEORY_C_PRACTICE","theory.json"))],
  modules:await readjson(pick("V25_THEORY_C_MODULES","modules.json")),ownerBytes:await readFile(join(root,"base.json")),
  exam:await readjson(pick("V25_THEORY_C_EXAM","theory-exam.json")),
  theoryExpansion:{bytes:await readFile(env.V25_THEORY_EXPANSION),sha256:env.V25_THEORY_EXPANSION_SHA256,
    mockBytes:await readFile(pick("V25_THEORY_C_EXAM","theory-exam.json")),
    practiceBytes:await readFile(pick("V25_THEORY_C_PRACTICE","theory.json"))}};
assert.equal(sha(opts.theoryExpansion.bytes),opts.theoryExpansion.sha256);
const log={scope:"candidate-only / local integrated Worker fixture",status:"FAIL",realDevice:false,width:360,height:780,
  chromium:null,external:0,localCohorts:1,errors:[],screenshots:[],fields:[]};
const host="https://cutover-v25-owner.test";
const unsafeResponse=/"(?:correct|explanation|steps|rationales|audit_stem|exact_answer|answer_id|answer_index)"\s*:/u;
const norm=x=>String(x).replace(/\s+/gu," ").trim();
let app,browser,phase="setup";
try{
  app=await setupIntegratedC(opts);
  const {chromium}=await import(env.PLAYWRIGHT_MODULE||"playwright");
  browser=await chromium.launch({executablePath:env.CHROMIUM,headless:true,args:["--disable-dev-shm-usage","--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
  log.chromium=browser.version();
  const ctx=await browser.newContext({viewport:{width:360,height:780},hasTouch:true,isMobile:true,colorScheme:"light",serviceWorkers:"block",reducedMotion:"reduce"});
  await ctx.addCookies([{name:"__Host-cbt_private",value:app.sessionToken,url:host,secure:true,sameSite:"Strict"}]);
  const p=await ctx.newPage();p.setDefaultTimeout(12000);
  p.on("pageerror",err=>log.errors.push(phase+":"+err.name));
  const events={};
  await p.route("**/*",async r=>{
    const req=r.request(),u=new URL(req.url());
    if(u.origin!==host){log.external++;return r.abort();}
    try {
      const h=await req.allHeaders();
      const res=await app.request(u.pathname+u.search,req.method()==="POST"?req.postDataJSON():undefined,{cookie:h.cookie||"",extra:Object.fromEntries(Object.entries(h).filter(([k])=>k.startsWith("x-cbt-")))});
      const headers=Object.fromEntries(res.headers);for(const k of ["content-length","content-encoding","connection","transfer-encoding"])delete headers[k];
      const body=Buffer.from(await res.arrayBuffer());
      if(u.pathname.startsWith("/api/")){
        const k=u.pathname.substring(5);
        assert(res.ok,`${k} ${res.status}`);
        const doc=JSON.parse(body);
        if(["start","instant","save"].includes(k))assert(!unsafeResponse.test(body.toString("utf8")),"pre-submit key/solution leak");
        events[k]=doc;
      }
      await r.fulfill({status:res.status,headers,body});
    }catch(e){log.errors.push(phase+":"+e.message.substring(0,160));await r.abort().catch(()=>{});}
  });
  const seen=new Set();
  const press=(name,inPage=p)=>inPage.getByRole("button",{name,exact:true}).tap();
  const viewport=async()=>assert.deepEqual(await p.evaluate(()=>[innerWidth,innerHeight,document.documentElement.scrollWidth]),[360,780,360],"phone viewport overflow");
  const shot=async name=>{const bytes=await p.screenshot();const filename=name+".png";await writeFile(join(folder,filename),bytes,{mode:0o600});log.screenshots.push({filename,sha256:sha(bytes)});};
  for(const [index,field] of fields.entries()){
    // The real generator rate-limits at 12 local-new plans per person per hour.
    // Independent test cohorts never disable the gate or modify a running store.
    if(index>0 && index%2===0){
      // The history route requests its fresh catalog after replacing the URL.
      // Wait for the last route's Worker requests before disposing this fixture.
      await p.waitForLoadState("networkidle");await app.close();app=null;
      app=await setupIntegratedC(opts);log.localCohorts++;
      await ctx.addCookies([{name:"__Host-cbt_private",value:app.sessionToken,url:host,secure:true,sameSite:"Strict"}]);
    }
    const result={field,starts:0,choices:0,submissions:0,correct:0,wrong:0,score:0,maximum:0,reviewSteps:0,svgChecked:0};log.fields.push(result);
    const count=expectedCounts[expectedFields[index]];
    for(let n=0;n<count;n++){
      const prefix=`field-${index+1}-`;phase=prefix+(n+1)+":open";
      delete events.start;delete events.submit;
      await p.goto(host+"/practice?subject=theory");await reviewWhite(p);
      const selector=p.getByLabel("科目と分野",{exact:true});await selector.waitFor();
      const catalog=events.courses;assert.equal(catalog.courses.length,105);const offer=catalog.instant.find(o=>o.subject==="theory");
      assert(offer.B&&offer.C);assert.deepEqual([...offer.bankTopics].sort(),[...fields].sort());
      const values=await selector.locator("option").evaluateAll(os=>os.map(o=>({value:o.value,label:o.label})));
      const option=values.find(o=>o.label.endsWith(" · "+field));assert(option,"expected named field in real picker");
      await selector.selectOption(option.value);await press("承認済みの大問を選ぶ");await press("開始する",p.getByRole("dialog"));
      await p.locator("#question-heading").waitFor();await viewport();
      assert.equal(events.start.mode,"C");assert.equal(events.start.view.questions.length,1);
      const [q]=events.start.view.questions,[part]=q.parts,source=app.expected.get(q.stem);
      assert(source&&source.meta.topic===field&&!seen.has(source.meta.id),"wrong topic or repeat before exhaustion");seen.add(source.meta.id);result.starts++;
      assert.equal(q.parts.length,1);assert.equal(part.points,5);
      const art=p.locator("article");const choices=art.locator("label.choice");assert.equal(await choices.count(),5);
      assert.deepEqual(part.choices.map(c=>c.text),source.row.parts[0].choices.map(c=>c.text));
      for(let j=0;j<5;j++){assert(norm(await choices.nth(j).innerText()).includes(norm(part.choices[j].text)),"choice text not rendered");result.choices++;}
      if(source.row.figure?.includes("<svg")){const svg=art.locator("svg").first();await svg.waitFor();const rect=await svg.boundingBox();assert(rect?.width>0&&rect.height>0,"missing diagram");result.svgChecked++;}
      if(!n)await shot(prefix+"question");
      phase=prefix+(n+1)+":answer";
      const correct=source.row.parts[0].correct;assert(correct>=1&&correct<=5);
      await choices.nth(n===0?correct%5:correct-1).tap();
      await press("メニュー");await press("終了確認へ",p.getByRole("dialog"));await press("提出して採点",p.getByRole("dialog"));
      await p.getByRole("heading",{name:"採点結果",exact:true}).waitFor();await viewport();if(!n)await shot(prefix+"score");
      const submitted=events.submit;
      assert.equal(submitted.result.maximum,5);assert.equal(submitted.result.score,n===0?0:5);
      assert.deepEqual(submitted.review[part.slot].lines,source.row.parts[0].lines);
      result.submissions++;result.score+=submitted.result.score;result.maximum+=5;if(n===0)result.wrong++;else result.correct++;
      phase=prefix+(n+1)+":review";
      await press("問題別に復習");await p.locator("#question-heading").waitFor();
      const review=p.locator(".review-details[open]").first();await review.waitFor();await viewport();
      const text=norm(await review.innerText());for(const line of source.row.parts[0].lines){assert(text.includes(norm(line)),"review step missing");result.reviewSteps++;}
      assert.equal(await review.locator(".review-summary").getAttribute("data-correct"),String(n!==0));
      if(!n){await review.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));await shot(prefix+"review");}
      // A bare reload intentionally reopens history.state.practice. Exit via the
      // real review UI first rather than clearing the session or touching storage.
      await press("受験一覧・履歴へ");await p.waitForURL(u=>u.pathname==="/history");
    }
    assert.equal(result.score,(count-1)*5);assert.equal(result.maximum,count*5);assert(result.reviewSteps>=count);
    console.log(field,count,"individual starts, score and review PASS");
  }
  await p.waitForLoadState("networkidle");assert.equal(seen.size,35);assert.equal(log.external,0);assert.deepEqual(log.errors,[]);log.status="PASS";
}catch(e){
  log.failurePhase=phase;log.exception=e.name;throw e;
}finally{
  if(browser)await browser.close();
  if(app)await app.close();
  await writeFile(join(folder,"evidence.json"),JSON.stringify(log,null,2),{mode:0o600});
}
