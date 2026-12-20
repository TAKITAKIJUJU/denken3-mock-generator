// Offline Miniflare smoke. No remote HTTP calls or keys. Run against private
// materials without copying them into source control.
import {Miniflare} from "miniflare";
import assert from "node:assert/strict";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
import {readFile,readdir} from "node:fs/promises";
import {randomBytes} from "node:crypto";
import {primaryKey} from "./analysis.mjs";
import {ownerPack} from "./owner-prepare.mjs";
import {target,keyFor} from "./owner-hold-entry.mjs";
import {verifies} from "./completion-admission.mjs";

const [flag,input,...other]=process.argv.slice(2);
assert(flag==="--owner-hold" && input && !other.length,"Expected --owner-hold PRIVATE_D_ROOT");
const pack=await ownerPack(resolve(input));
const root=fileURLToPath(new URL(".",import.meta.url)),token=randomBytes(32).toString("hex");
const modules=["worker","browser-owner","contracts","plans","assembly","analysis","past-history","completion-admission",
  "completion-authority","completion-multi","completion-shards","completion-jobs","completion-study","owner-hold-entry"];
const mf=new Miniflare({
  compatibilityDate:"2026-07-30",modulesRoot:root,
  modules:[{type:"ESModule",path:join(root,"audit.mjs"),
    contents:'import {ownerHoldHandler} from "./owner-hold-entry.mjs"; export default ownerHoldHandler("test","");'},
    ...modules.map(x=>({type:"ESModule",path:join(root,x+".mjs")}))],
  bindings:{...pack.bindings,HOST:target,ISOLATED:"yes",DRILL_TOKEN:token},
  d1Databases:{DB:"temporary-owner"},r2Buckets:{BANK:"temporary-owner"},
  ratelimits:{API_LIMIT:{simple:{limit:100,period:60},namespace_id:"861219910"},
              START_LIMIT:{simple:{limit:20,period:60},namespace_id:"861219911"}},
});
const report={scope:"local Miniflare only, 600s isolated private-D hold, test inputs not user grades",
  release:pack.release,checks:pack.checks,flip:[],calls:[],negative:[],routes:[]};
try{
  const db=await mf.getD1Database("DB"),bucket=await mf.getR2Bucket("BANK");
  for(const file of (await readdir(join(root,"migrations"))).sort()){
    const stmts=(await readFile(join(root,"migrations",file),"utf8")).split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean);
    await db.batch(stmts.map(s=>db.prepare(s)));
  }
  const first=pack.rows[0],last=pack.revoke.rows[0];
  const upload=async obj=>{for(const [key,value] of Object.entries(obj))await bucket.put(key,Buffer.from(value,"base64"));};
  await upload(pack.objects);
  const receipt=JSON.parse(Buffer.from(pack.objects[keyFor(first.digest)],"base64"));
  assert(!await verifies(receipt,pack.bindings.OWNER_HOLD_TRUST));
  report.negative.push("not-a-production-signature");
  const insert=await db.prepare("INSERT INTO admission_head(singleton,generation,digest,catalog,state,expires) VALUES(1,?,?,?,?,?)")
    .bind(first.generation,first.digest,first.catalog,first.state,first.expires).run();
  assert.equal(insert.meta.changes,1);report.flip.push(first.state);
  let cookie;
  async function api(path,payload,expected=200,who=cookie,auth=token) {
    const post=payload!==undefined;
    const headers={Authorization:"Bearer "+auth};
    if(who)headers.Cookie=who;
    if(post)Object.assign(headers,{Origin:"https://"+target,"Content-Type":"application/json"});
    const r=await mf.dispatchFetch("https://"+target+"/api/"+path,
      {method:post?"POST":"GET",headers,body:post?JSON.stringify(payload):undefined});
    report.calls.push({path,status:r.status});
    assert.equal(r.status,expected,path);assert.match(r.headers.get("Cache-Control")||"",/no-store/);
    assert.match(r.headers.get("X-Robots-Tag")||"",/noindex/);
    const set=r.headers.get("Set-Cookie")?.split(";")[0];
    if(!cookie && set)cookie=set;
    const data=await r.text();
    return {data:r.headers.get("Content-Type")?.includes("application/json")?JSON.parse(data):null,set};
  }
  const call=async(...args)=>(await api(...args)).data;
  await api("courses",undefined,404,null,"");report.negative.push("requires-separate-credential");
  await api("courses",undefined,404,null,randomBytes(32).toString("hex"));report.negative.push("reject-unrelated-key");
  await api("jobs",{},404);report.negative.push("no-authoring");
  const home=await call("courses");
  assert.deepEqual(home.courses.map(c=>c.subject),["theory","power","law"]);
  assert(home.courses.every(c=>c.available&&c.mode==="D"));
  const otherCookie=(await api("courses",undefined,200,null)).set;
  assert(otherCookie&&otherCookie!==cookie);
  const nonce=()=>crypto.randomUUID();
  const stale=await call("plans",{index:0,request:nonce()});
  const bank=JSON.parse(Buffer.from(pack.objects["cbt/v1/"+first.catalog],"base64"));
  const subjects=new Map();
  for(const [index,selected] of [[0,"17"],[0,"18"],[1,null],[2,null]]){
    const subject=home.courses[index].subject;
    if(!subjects.has(subject))subjects.set(subject,{topics:new Map(),attempts:0,mistakes:0});
    const tally=subjects.get(subject);
    tally.attempts++;
    const plan=await call("plans",{index,request:nonce()});assert.equal(plan.stage,"ready");
    const intent={planId:plan.planId,request:nonce()};
    const a=await call("start",intent),id=a.id;
    assert.equal(a.view.maximum,100);
    assert.equal((await call("start",intent)).id,id);
    await call("session",{id},404,otherCookie);
    assert(!/teaching|rationales|<math|correct|referenceDay|solution_figure|basis|auditInputHash/.test(JSON.stringify(a)));
    const answers={},expected={};let score=0;
    for(const [i,q] of a.view.questions.entries()){
      const key=bank.courses[index].keys[i],obj=bank.members[key].binding.object;
      const topic=primaryKey(subject,bank.members[key].binding.meta.topic);
      if(!tally.topics.has(topic))tally.topics.set(topic,{gradedParts:0,maxPoints:0,earnedPoints:0,excludedParts:0});
      const fields=tally.topics.get(topic);
      if(q.optional && q.number!==selected){
        fields.excludedParts+=q.parts.length;
        continue;
      }
      const row=JSON.parse(Buffer.from(pack.objects["cbt/v1/"+obj],"base64"));
      for(const [j,part] of q.parts.entries()){
        const k=row.parts[j],slot=part.slot;
        assert.equal(k.prompt,part.prompt);
        expected[slot]=k.teaching;
        if(i%5!==0)answers[slot]=String(i%5===1?k.correct%5+1:k.correct);
        fields.gradedParts++;fields.maxPoints+=part.points;
        if(answers[slot]===String(k.correct)){score+=part.points;fields.earnedPoints+=part.points;}
        else tally.mistakes++;
      }
    }
    const state={id,selected,answers,flags:[],write_version:a.write_version};
    const saved=await call("save",state);
    const resumed=await call("session",{id});assert.deepEqual(resumed.answers,answers);
    assert(!resumed.review);
    const s=await call("submit",{...state,write_version:saved.write_version});assert.equal(s.result.score,score);
    const review=(await call("session",{id})).review;
    assert.deepEqual(Object.keys(review).sort(),Object.keys(expected).sort());
    for(const [k,v] of Object.entries(review))assert.deepEqual(v.teaching,expected[k]);
    const analysis=await call("analysis?subject="+subject);assert.equal(analysis.trend.length,tally.attempts);
    assert.equal(analysis.topics.length,tally.topics.size);
    for(const [topic,counters] of tally.topics){
      const measured=analysis.topics.find(t=>t.topic===topic);
      for(const [name,value] of Object.entries(counters))assert.equal(measured[name],value,name);
    }
    const mistakes=await call("mistakes?subject="+subject);assert.equal(mistakes.rows.length,tally.mistakes);
    assert(mistakes.rows.every(r=>r.available && tally.topics.has(primaryKey(subject,r.topic))));
    report.routes.push({subject,selected,score,columns:Object.keys(review).length,
      mathematics:Object.values(review).reduce((s,v)=>s+v.teaching.mathml.length,0),
      bases:Object.values(review).filter(v=>v.teaching.basis).length,topicCount:analysis.topics.length,gradedParts:analysis.totals.gradedParts,priorAndCurrentMistakes:mistakes.rows.length});
  }
  const before=await call("history");assert.equal(before.history.length,4);
  assert.equal((await call("history",undefined,200,otherCookie)).history.length,0);
  const firstObject=keyFor(first.digest),raw=Buffer.from(pack.objects[firstObject],"base64");
  await bucket.put(firstObject,"{}");
  assert.equal((await call("courses")).courses.length,0);
  await bucket.put(firstObject,raw);
  assert.equal((await call("courses")).courses.length,3);report.negative.push("receipt-change-stops-access");
  await upload(pack.revoke.objects);
  assert.equal((await call("courses")).courses.length,0);report.negative.push("withdrawal-tombstone-beats-old-D1");
  const transition=await db.prepare("UPDATE admission_head SET generation=2,digest=?,state='revoked' WHERE singleton=1 AND generation=1 AND digest=?")
    .bind(last.digest,first.digest).run();
  assert.equal(transition.meta.changes,1);report.flip.push(last.state);
  await call("start",{planId:stale.planId,request:nonce()},409);
  await call("session",{id:before.history[0].id},409);
  const after=await call("history");
  assert(after.history.every(s=>!s.available));
  assert.deepEqual(after.history.map(x=>x.result),before.history.map(x=>x.result));
  report.negative.push("stale-start-and-review-refused","history-retained","other-owner-no-history");
  report.passed=true;console.log(JSON.stringify(report,null,2));
}finally{await mf.dispose();}
