import {test} from "node:test";
import assert from "node:assert/strict";
import {canonicalBytes,components,fingerprint,releaseStatement} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";

async function setup(t) {
  const r = await runtime("","",true);
  t.after(()=>r.dispose());
  const cookie = async ()=>(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const mine = await cookie(), other = await cookie();
  const call = async (path,doc,status=200,owner=mine)=>{
    const res = await r.request("/api/"+path,doc,{cookie:owner});
    const body = await res.json();
    assert.equal(res.status,status,path+" "+(body.error||""));
    return body;
  };
  const query = async sql=>(await r.db()).prepare(sql).first();
  return {r,call,other,query};
}
const twice = async fn=>{
  const [a,b] = await Promise.all([fn(),fn()]);
  assert.deepEqual(a,b);
  return a;
};
const form = (id,selected)=>({id,selected,write_version:0,flags:[],answers:{}});

test("full routes, deduplication, ownership, server timing, edition retention and withdrawal",async t=>{
  const {r,call,other,query} = await setup(t);
  const input = {index:0,request:crypto.randomUUID()};
  const plan = await twice(()=>call("plans",input));
  assert.deepEqual([plan.seconds,plan.count,plan.listed,plan.gradedQuestions,plan.graded,plan.maximum,
    plan.optional,plan.select],[5400,18,22,17,20,100,2,1]);
  assert(!/correct|rationales|objects|stem|lines/.test(JSON.stringify(plan)));
  assert.equal((await query("SELECT count(*) n FROM generation_jobs WHERE stage='ready'")).n,1);
  assert.equal((await query("SELECT count(*) n FROM attempts")).n,0);
  await (await r.db()).prepare("UPDATE plans SET created=created-3600").run();
  const start = {planId:plan.planId,request:crypto.randomUUID()};
  await call("start",start,409,other);
  await call("start",input,409);
  await call("start",{...start,maximum:999},409);
  const state = await twice(()=>call("start",start).then(({remaining,...s})=>s));
  const {id} = state;
  assert(!/correct|rationales|objects|lines/.test(JSON.stringify(state)));
  assert.equal((await query("SELECT started-created wait FROM attempts JOIN plans ON plan_id=plans.id")).wait>=3600,true);
  await call("start",{...start,request:crypto.randomUUID()},409);
  for (const op of ["session","viewed","submit","save"]) await call(op,{id},404,other);
  assert.deepEqual((await call("history",undefined,200,other)).history,[]);
  await twice(()=>call("viewed",{id,position:1}));
  assert.deepEqual(await query("SELECT count(*) n,count(viewed) v,sum(prior_member) m FROM question_exposures"),
    {n:18,v:1,m:0});
  const doc = form(id,"17");
  for (const [i,q] of state.view.questions.entries()) {
    if (q.optional && q.number!==doc.selected) continue;
    q.parts.forEach((p,j)=>doc.answers[p.slot]=String(1+(i+j)%5));
  }
  await call("save",{...doc,score:100},409);
  await call("save",{...doc,selected:"18"},409);
  await twice(()=>call("save",doc).then(x=>x.write_version));
  const pending = await call("plans",{index:0,request:crypto.randomUUID()});
  const next = await r.paper(2);
  Object.assign(next.members,r.bank.members);
  next.retained = r.bank.courses;
  await r.replace(next);
  const resumed = await call("session",{id});
  assert.deepEqual(resumed.view,state.view);
  assert.deepEqual(resumed.answers,doc.answers);
  doc.write_version = resumed.write_version;
  assert.equal(await twice(()=>call("submit",doc).then(x=>x.result.score)),100);
  assert.equal((await call("submit",doc)).result.score,100);
  const metrics = JSON.parse((await query("SELECT snapshot FROM attempts")).snapshot);
  assert.equal(metrics.parts.filter(p=>p.status==="correct").length,20);
  assert.equal(metrics.parts.filter(p=>p.status==="excluded").length,2);
  assert.equal(metrics.activity,null);
  assert(metrics.elapsed<3600 && metrics.parts.every(p=>p.first));
  const second = await call("plans",{index:0,request:crypto.randomUUID()});
  const b = await call("start",{planId:second.planId,request:crypto.randomUUID()});
  assert.notDeepEqual(b.view,state.view);
  const alternate = {...doc,id:b.id,write_version:0,selected:"18"};
  delete alternate.answers["17.1"];
  delete alternate.answers["17.2"];
  Object.assign(alternate.answers,{"18.1":"3","18.2":"4"});
  assert.equal((await call("submit",alternate)).result.score,100);
  assert.equal((await query("SELECT sum(prior_family) n FROM question_exposures")).n,18);
  next.members[r.bank.courses[0].keys[0]].rights.explanation.decision="revoked";
  await r.replace(next);
  await call("start",{planId:pending.planId,request:crypto.randomUUID()},409);
  await call("session",{id},409);
  const history = (await call("history")).history;
  assert.equal(history.length,2);
  assert.equal(history[1].available,false);
  assert.equal(history[1].result.score,100);
  assert.equal(history[0].available,true);
});

test("source then modified retains prior source, timeout and unselected status",async t=>{
  const {r,call,query} = await setup(t);
  for (const mode of ["A","C"]) {
    await r.replace(await r.paper(1,mode));
    const {planId} = await call("plans",{request:crypto.randomUUID(),index:0});
    const {id} = await call("start",{planId,request:crypto.randomUUID()});
    await call("submit",form(id,null),409);
    await r.expire(id);
    await call("viewed",{id,position:1});
    assert.equal((await query("SELECT count(viewed) n FROM question_exposures")).n,0);
    assert.equal((await call("session",{id})).result.unselected,2);
    const metrics = JSON.parse((await query("SELECT snapshot FROM attempts ORDER BY rowid DESC")).snapshot);
    assert.equal(metrics.parts.filter(p=>p.status==="unselected").length,4);
    assert.equal(metrics.parts.filter(p=>p.status==="unanswered").length,18);
    assert(metrics.parts.every(p=>p.prior.member===0 && p.prior.source===Number(mode==="C") && p.first===(mode==="A")));
  }
});

test("after planning, current approval takes priority over frozen material",async t=>{
  const {r,call,query} = await setup(t);
  const input = {index:0,request:crypto.randomUUID()};
  const {planId} = await call("plans",input);
  r.bank.members[r.bank.courses[0].keys[0]].specialist.body.decision="stale";
  await r.replace(r.bank);
  await call("plans",input,409);
  await call("plans",{...input,request:crypto.randomUUID()},409);
  await call("start",{planId,request:crypto.randomUUID()},409);
  assert.equal((await query("SELECT count(*) n FROM question_exposures")).n,0);
});

async function signForWorker(bank, privateKey) {
  const signed = structuredClone(bank);
  delete signed.release;
  for (const [key,m] of Object.entries(signed.members)) {
    if (m.state === "synthetic-ready") m.state = "approved";
    const localHashes = Object.fromEntries(components.map(c=>[c,m.versions[c]]));
    m.audit = {
      checkerVersion:"3",
      candidateRef:{id:m.binding.meta.id,revision:m.binding.meta.revision},
      candidateSha256:await fingerprint([key,"cand"]),
      dependencySha256:await fingerprint([key,"dep"]),
      localHashes,
      auditInputHash:await fingerprint(["3",localHashes.body,localHashes.figures]),
    };
    const reviewSha = await fingerprint([key,"rev"]);
    for (const c of components) {
      if (m.rights[c].decision === "synthetic-pass") m.rights[c].decision = "approved";
      m.rights[c].sourceHash = localHashes[c];
      if (m.specialist[c].decision === "synthetic-pass") m.specialist[c].decision = "approved";
      m.specialist[c].sourceHash = localHashes[c];
      m.specialist[c].reviewSha256 = reviewSha;
    }
  }
  const sig = Buffer.from(await crypto.subtle.sign("Ed25519",privateKey,canonicalBytes(releaseStatement(signed)))).toString("hex");
  signed.release = {purpose:"denken3-schema2-release-v1",signature:sig};
  return signed;
}

test("Workerd signed Schema 2 enforces RELEASE_TRUST, preserves history on revocation and retains valid courses",async t=>{
  const kp = await crypto.subtle.generateKey("Ed25519",true,["sign","verify"]);
  const spki = Buffer.from(await crypto.subtle.exportKey("spki",kp.publicKey)).toString("base64");
  const pubPem = `-----BEGIN PUBLIC KEY-----\n${spki.match(/.{1,64}/g).join("\n")}\n-----END PUBLIC KEY-----`;
  const r = await runtime("","",true,{releaseTrust:pubPem});
  t.after(()=>r.dispose());

  const signed1 = await signForWorker(r.bank,kp.privateKey);
  await r.replace(signed1);
  const cookie = (await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const call = async (path,doc,status=200)=>{
    const res = await r.request("/api/"+path,doc,{cookie});
    const body = await res.json();
    assert.equal(res.status,status,path+" "+(body.error||""));
    return body;
  };

  assert.equal((await call("courses")).courses.length,1);
  const p1 = await call("plans",{index:0,request:crypto.randomUUID()});
  const s1 = await call("start",{planId:p1.planId,request:crypto.randomUUID()});
  const answers = {};
  for (const [i,q] of s1.view.questions.entries()) {
    if (q.optional && q.number!=="17") continue;
    q.parts.forEach((p,j)=>answers[p.slot]=String(1+(i+j)%5));
  }
  assert.equal((await call("submit",{id:s1.id,selected:"17",answers,flags:[],write_version:0})).result.score,100);

  // Create a second signed edition retaining edition 1, then revoke edition 1's first member in edition 3.
  const pending1 = await call("plans",{index:0,request:crypto.randomUUID()});
  const base2 = await r.paper(2);
  const p2Plan = await (async ()=>{
    const combined = structuredClone(base2);
    Object.assign(combined.members,r.bank.members);
    combined.retained = [signed1.courses[0]];
    const signed2 = await signForWorker(combined,kp.privateKey);
    await r.replace(signed2);
    const p2 = await call("plans",{index:0,request:crypto.randomUUID()});
    const s2 = await call("start",{planId:p2.planId,request:crypto.randomUUID()});
    await call("submit",{id:s2.id,selected:"17",answers,flags:[],write_version:0});

    // Now revoke only signed1's first member while keeping base2 approved.
    const revoked = structuredClone(combined);
    revoked.members[signed1.courses[0].keys[0]].state = "stale";
    revoked.members[signed1.courses[0].keys[0]].specialist.body.decision = "stale";
    const signed3 = await signForWorker(revoked,kp.privateKey);
    await r.replace(signed3);
    return {p2,s2};
  })();

  await call("start",{planId:pending1.planId,request:crypto.randomUUID()},409);
  await call("session",{id:s1.id},409);
  assert.equal((await call("session",{id:p2Plan.s2.id})).result.score,100);
  const hist = (await call("history")).history;
  assert.equal(hist.length,2);
  assert.equal(hist[0].available,true);
  assert.equal(hist[1].available,false);
  assert.equal(hist[1].result.score,100);

  // Forged signature with RELEASE_TRUST active locks out courses/plans/start while preserving history.
  const forged = structuredClone(await signForWorker(base2,kp.privateKey));
  forged.release.signature = ("0"===forged.release.signature[0]?"1":"0")+forged.release.signature.slice(1);
  await r.replace(forged);
  assert.equal((await call("courses")).courses.length,0);
  await call("plans",{index:0,request:crypto.randomUUID()},409);
  const histForged = (await call("history")).history;
  assert.equal(histForged.length,2);
  assert(histForged.every(h=>h.available===false && h.result.score===100));
});


test("R2 integrity is a precondition for starting the clock and recording exposure", async t=>{
  const {r,call,query} = await setup(t);
  const {planId} = await call("plans",{index:0,request:crypto.randomUUID()});
  const path = "cbt/v1/"+Object.values(r.bank.members)[0].binding.object;
  const bucket = await r.bucket();
  const original = await (await bucket.get(path)).arrayBuffer();
  await bucket.put(path,"{}");
  const req = {planId,request:crypto.randomUUID()};
  await call("start",req,503);
  assert.equal((await query("SELECT count(*) n FROM attempts")).n,0);
  assert.equal((await query("SELECT count(*) n FROM question_exposures")).n,0);
  await bucket.put(path,original);
  const started = await call("start",req);
  assert.equal((await call("start",req)).started,started.started);
});

test("owner, ready plan, job retry, snapshot and exposure invariants", async t=>{
  const {r,call,query} = await setup(t);
  const {planId} = await call("plans",{index:0,request:crypto.randomUUID()});
  const db = await r.db();
  const run = (sql,...args)=>db.prepare(sql).bind(...args).run();
  await assert.rejects(run(`INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,plan_id)
    SELECT 'orphan','other','x','{}',frozen,'test',1,2,id FROM plans WHERE id=?`,planId));
  const job = (id,owner,stage,reason,retry=null,plan=null)=>run(
    "INSERT INTO generation_jobs VALUES(?,?,?,'authoring',?,?,?,?,1)",id,owner,id,stage,reason,retry,plan);
  await job("a","owner","insufficient","supply");
  await job("b","owner","accepted",null,"a");
  await assert.rejects(job("c","other","accepted",null,"a"));
  await assert.rejects(job("d","other","ready",null,null,planId));
  await assert.rejects(job("e","other","failed",null));
  const req = {planId,request:crypto.randomUUID()};
  const {id} = await call("start",req);
  const p2 = await call("plans",{index:0,request:crypto.randomUUID()});
  await call("start",{...req,planId:p2.planId},409);
  for (const position of [0,19,"1",1.5]) await call("viewed",{id,position},409);
  const form1 = {...form(id,"17"),answers:{"1.1":"1","2.1":"1"}};
  const res = await call("submit",form1);
  assert.deepEqual(res.result,{score:5,maximum:100,unanswered:18});
  const metrics = JSON.parse((await query("SELECT snapshot FROM attempts")).snapshot);
  assert.deepEqual(metrics.parts.slice(0,3).map(p=>[p.status,p.earned,p.choice]),
    [["correct",5,"c0"],["wrong",0,"c0"],["unanswered",0,null]]);
  assert.equal(metrics.parts.reduce((n,p)=>n+p.earned,0),5);
  await call("viewed",{id,position:1});
  assert.equal((await query("SELECT count(viewed) n FROM question_exposures")).n,0);
  assert.equal((await query(`SELECT count(*) n FROM attempts a JOIN plans p ON p.id=a.plan_id AND p.owner=a.owner
    JOIN generation_jobs j ON j.plan_id=p.id JOIN question_exposures e ON e.attempt=a.id`)).n,18);
  assert.deepEqual((await db.prepare("PRAGMA foreign_key_check").all()).results,[]);
});

test("concurrent different plans serialize first exposure and competing submissions settle once", async t=>{
  const {r,call,query} = await setup(t);
  const plans = await Promise.all([0,1].map(()=>call("plans",{index:0,request:crypto.randomUUID()})));
  const sessions = await Promise.all(plans.map(p=>call("start",{planId:p.planId,request:crypto.randomUUID()})));
  const db = await r.db();
  const counts = await db.prepare(`SELECT sum(prior_member) n FROM question_exposures GROUP BY attempt ORDER BY n`).all();
  assert.deepEqual(counts.results,[{n:0},{n:18}]);
  const {id} = sessions[0];
  const cookie = "__Host-cbt_session="+(await call("recovery-code",{})).code;
  const responses = await Promise.all(["1","2"].map(choice=>r.request("/api/submit",
    {...form(id,"17"),answers:{"1.1":choice}},{cookie})));
  assert.deepEqual(responses.map(r=>r.status).sort(),[200,409]);
  const winner = await query("SELECT result,snapshot,version FROM attempts WHERE result IS NOT NULL");
  assert.equal(winner.version,1);
  assert.equal(JSON.parse(winner.snapshot).score,JSON.parse(winner.result).score);
  const bank = structuredClone(r.bank);
  bank.members[bank.courses[0].keys[0]].state="revoked";
  await r.replace(bank);
  const paused = sessions[1].id;
  await call("session",{id:paused},409);
  await call("submit",form(paused,"17"),409);
  await call("save",form(paused,"17"),409);
  assert.equal((await query("SELECT count(snapshot) n FROM attempts")).n,1);
});
