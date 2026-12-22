import assert from "node:assert/strict";
import {test} from "node:test";
import {randomUUID,createHash} from "node:crypto";
import {readFile,mkdir,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {setupIntegratedC} from "./v25-integrated-c-local.mjs";
import {reviewWhite} from "./v25-white-review.mjs";
const env=process.env, root=env.V25_INTEGRATED_C_INPUTS;
const formal={"X-CBT-Mode-Version":"2"}, host="https://cutover-v25-owner.test";
const sha=b=>createHash("sha256").update(b).digest("hex"), nonce=()=>({request:randomUUID()});
const noKeys = v=>assert(!/"(?:correct|lines|rationales|answer_id)"\s*:/.test(JSON.stringify(v)));
const topic={theory:["theory:電子回路","theory:単相交流"],power:["power:配電"],law:["law:電気施設管理"]};

async function inputs(subject) {
  const [doc,modules,ownerBytes,exam]=await Promise.all([readFile(join(root,subject+".json")).then(JSON.parse),
    readFile(join(root,"modules.json")).then(JSON.parse),readFile(join(root,"base.json")),
    readFile(join(root,subject+"-exam.json")).then(JSON.parse)]);
  return {docs:[doc],modules,ownerBytes,exam};
}
const sender=(app)=>async(name,doc,{status=200,...o}={})=>{
  const r=await app.request("/api/"+name,doc,{...o,extra:{...formal,...o.extra}});
  assert.equal(r.status,status,name);
  return r.json();
};

test("native integrated bundle rejects real but unregistered C candidates", {skip:!root,timeout:60000},async t=>{
  const app=await setupIntegratedC({...await inputs("theory"),allowFixture:false});
  t.after(app.close);
  const send=sender(app);
  const c=await send("courses");assert.equal(c.courses.length,105);
  assert(!c.instant.some(x=>x.bankTopics?.length));
  const result=await send("instant",{subject:"theory",mode:"C",variant:"bank-practice",topic:topic.theory[0],...nonce()});
  assert.equal(result.stage,"hold");assert.equal(result.planId,null);
});

async function uiPicture(app,subject){
  const folder=join(env.V25_INTEGRATED_C_SCREENS,subject);
  await mkdir(folder,{recursive:true,mode:0o700});
  const {chromium}=await import(env.PLAYWRIGHT_MODULE||"playwright");
  const browser=await chromium.launch({headless:true,executablePath:env.CHROMIUM,args:["--disable-dev-shm-usage","--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
  const pictures=[],errors=[];let external=0,opened=null;
  try {
    const ctx=await browser.newContext({viewport:{width:360,height:780},hasTouch:true,isMobile:true,colorScheme:"light",serviceWorkers:"block"});
    await ctx.addCookies([{name:"__Host-cbt_private",value:app.sessionToken,url:host,secure:true,sameSite:"Strict"}]);
    const p=await ctx.newPage();p.on("pageerror",e=>errors.push(e.message));
    await p.route("**/*",async r=>{
      const req=r.request(),u=new URL(req.url());
      if(u.origin!==host){external++;return r.abort();}
      try {
        const h=await req.allHeaders(),post=req.method()==="POST";
        const response=await app.request(u.pathname+u.search,post?req.postDataJSON():undefined,{cookie:h.cookie||"",
          extra:Object.fromEntries(Object.entries(h).filter(([k])=>k.startsWith("x-cbt-")))});
        const headers=Object.fromEntries(response.headers);
        for(const k of ["content-length","content-encoding","connection","transfer-encoding"])delete headers[k];
        const body=Buffer.from(await response.arrayBuffer());if(u.pathname==="/api/start"&&response.ok)opened=JSON.parse(body);
        return r.fulfill({status:response.status,headers,body});
      }catch(e){errors.push(e.message);return r.abort();}
    });
    const shot=async(name)=>{
      assert.deepEqual(await p.evaluate(()=>[innerWidth,innerHeight,document.documentElement.scrollWidth]),[360,780,360]);
      const bytes=await p.screenshot();const filename=join(folder,name+".png");
      await writeFile(filename,bytes,{mode:0o600});pictures.push({filename,sha256:sha(bytes)});
    };
    await p.goto(host+"/practice?subject="+subject);
    await reviewWhite(p);
    await p.getByRole("button",{name:"承認済みの大問を選ぶ",exact:true}).tap();
    const dlg=p.getByRole("dialog");
    await dlg.getByRole("button",{name:"開始する",exact:true}).tap();
    await p.locator("#question-heading").waitFor();
    assert.equal(opened.mode,"C");noKeys(opened);
    await shot("integrated-c-question");
    // Return the started attempt to share the exact first item with the API
    // audit; do not contaminate a five-item diversity test with an extra draw.
    assert.equal(external,0);assert.deepEqual(errors,[]);
    return {opened,pictures};
  }finally{await browser.close();}
}

for(const subject of ["theory","power","law"])test("integrated C native handling and review with private "+subject+" candidates",{
  skip:!root,timeout:120000,
},async t=>{
  const app=await setupIntegratedC(await inputs(subject));t.after(app.close);
  const send=sender(app),c=await send("courses");assert.equal(c.courses.length,105);
  const offer=c.instant.find(x=>x.subject===subject);assert(offer.C&&offer.B,"both owner modes offered in the same running bundle");
  assert.deepEqual([...offer.bankTopics].sort(),[...topic[subject]].sort());
  const guest=await app.request("/api/instant",{subject,mode:"C",variant:"bank-practice",topic:topic[subject][0],...nonce()},{cookie:"",extra:formal});
  assert([403,404,409].includes(guest.status));
  const results=[],seen=new Set(),images=[];
  let ui=env.V25_INTEGRATED_C_SCREENS?await uiPicture(app,subject):null;
  if(ui)images.push(...ui.pictures);
  for(const field of topic[subject])for(let i=0;i<5;i++){
    let start,pending;
    if(ui) {start=ui.opened;ui=null;}
    else{
      const offer=await send("instant",{subject,mode:"C",variant:"bank-practice",topic:field,...nonce()});
      assert.equal(offer.stage,"ready");
      start=await send("start",{planId:offer.planId,...nonce()});
    }
    assert.equal(start.mode,"C");noKeys(start);
    const [q]=start.view.questions,[part]=q.parts, src=app.expected.get(q.stem);
    assert(src&&src.meta.topic===field&&!seen.has(src.meta.id));seen.add(src.meta.id);
    assert.deepEqual(part.choices.map(c=>c.text),src.row.parts[0].choices.map(c=>c.text));
    assert.equal(part.points,subject==="law"?6:5);
    const correct=src.row.parts[0].correct,answer=String(i===0?(correct%5+1):correct);
    let session=start;
    // Stop authorizes neither queued nor new B/C, yet history uses exact pins.
    if(i===4&&field===topic[subject].at(-1)){
      pending=await send("instant",{subject,mode:"C",variant:"bank-practice",topic:field,...nonce()});
      await app.setIntegratedSupply("off");
      const off=await send("courses");assert.equal(off.courses.length,105);assert(!off.instant.some(x=>x.C||x.B));
      await send("start",{planId:pending.planId,...nonce()},{status:409});
      session=await send("session",{id:start.id});assert.deepEqual(session.view,start.view);noKeys(session);
    }
    const scored=await send("submit",{id:session.id,flags:[],selected:null,answers:{[part.slot]:answer},write_version:session.write_version});
    assert.equal(scored.result.score,i===0?0:part.points);assert.equal(scored.result.maximum,part.points);
    assert.equal(scored.review[part.slot].correct,correct);assert.deepEqual(scored.review[part.slot].lines,src.row.parts[0].lines);
    assert.equal((await send("session",{id:session.id})).result.score,scored.result.score);
    results.push({field,score:scored.result.score,maximum:part.points});
  }
  assert.equal(seen.size,topic[subject].length*5);
  assert.equal((await send("instant",{subject,mode:"B",variant:"original-mock-v1",...nonce()})).stage,"hold");
  if(env.V25_INTEGRATED_C_SCREENS)await writeFile(join(env.V25_INTEGRATED_C_SCREENS,subject,"evidence.json"),
    JSON.stringify({subject,results,images,productionEligible:false},null,2),{mode:0o600});
});
