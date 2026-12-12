import {test} from "node:test";
import assert from "node:assert/strict";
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
