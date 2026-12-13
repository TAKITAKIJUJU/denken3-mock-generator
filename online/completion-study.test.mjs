import {test} from "node:test";
import assert from "node:assert/strict";
import {runtime} from "./test-runtime.mjs";

const nonce = ()=>crypto.randomUUID();
const f = (options={})=>({poolId:"pool-E",request:nonce(),policy:"random",size:8,...options});
const latest = ()=>Math.floor(Date.now()/1000);
const blocked = /"(answers|owner|correct|rationales|solution_figure|choice|source|family|binding|audit|stem|lines|objects|keys|token|frozen)"/;
async function setup(t) {
  const r=await runtime("","",true,{completion:true});
  t.after(()=>r.dispose());
  const bank=await r.phase2({variants:1});
  await r.replace(bank);
  const cookie=async()=>(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const mine=await cookie(), other=await cookie();
  let count=0;
  const api=async(path,input,status=200,who=mine)=>{
    const res=await r.request("/api/"+path,input,{cookie:who,ip:"192.0.2."+(++count)});
    const out=await res.json();
    assert.equal(res.status,status,path+" "+(out.error||""));
    assert.match(res.headers.get("cache-control"),/no-store/);
    return out;
  };
  const start=async p=>api("start",{planId:p.planId,request:nonce()});
  const drill=async seed=>start(await api("plans",{...f(),topic:"ac",seed}));
  const submit=async (s,changes={})=>api("submit",
    {id:s.id,write_version:s.write_version,answers:{},flags:[],selected:null,...changes});
  return {api,r,db:await r.db(),start,submit,drill,bank,other};
}

test("F uses two current, owner-only primary grades, honors seen families and freezes B siblings and evidence",async t=>{
  const {api,drill,submit,other,start,r,bank}=await setup(t);
  const initial=f();
  const first=await api("reinforce",initial);
  assert.equal(first.reasonCode,"insufficient_data");
  const one=await submit(await drill(1));
  assert.equal((await api("reinforce",f())).reasonCode,"insufficient_data");
  const two=await submit(await drill(1));
  assert.deepEqual(await api("reinforce",initial),first); // immutable prior failure
  assert.equal((await api("reinforce",f(),200,other)).reasonCode,"insufficient_data");
  for (const patch of [{topic:"dc"},{seed:9},{poolId:"pool-B"},{size:0},{size:9},{policy:"unseen_strict"}])
    await api("reinforce",f(patch),409);

  const unseen=await api("reinforce",f({policy:"unseen"}));
  // 11 distinct AC families: seven A, four B. Eight already exposed.
  assert.deepEqual([unseen.count,unseen.shortage,unseen.novelty.unseen],[3,5,3]);
  const intent=f();
  const [p,replay]=await Promise.all([api("reinforce",intent),api("reinforce",intent)]);
  assert.deepEqual(replay,p);
  assert.equal(p.mode,"F");assert.equal(p.topic,"ac");assert.equal(p.seconds,1200);
  assert.equal(p.basis.attempts,2);
  assert.equal(p.basis.lostPoints,one.result.maximum + two.result.maximum);
  assert.equal(p.basis.pointRatePermille,0);
  const n=Object.keys(one.review).length;
  assert.deepEqual(p.basis.exposure,{firstSeen:n,repeat:n,unknown:0});
  assert.equal(p.basis.gradedParts,n*2);
  assert(!blocked.test(JSON.stringify(p)));
  await api("plans",{...intent,topic:"ac"},409); // F nonce cannot become E
  await api("reinforce",{...intent,size:2},409);
  const a=await start(p);
  assert(a.view.questions.some(q=>q.parts.length===2));
  assert(a.view.questions.every(q=>!q.optional));
  const score=await submit(a);
  assert.equal(Object.keys(score.review).length,p.graded);
  assert.equal(score.result.maximum,p.maximum);
  assert.deepEqual(await api("reinforce",intent),p);
  const metric=await api("analysis?subject=theory&mode=F");
  assert.equal(metric.benchmark.eligible,0);
  assert.equal(metric.trend[0].format,"weakness_drill");
  assert.equal(metric.totals.unansweredParts,p.graded);
  assert.equal(metric.totals.maxPoints,p.maximum);
  assert.equal((await api("analysis?mode=E")).trend.length,2);

  // Revoke a required family. Scores persist but it no longer qualifies
  // as evidence for F, its prior review and unstarted plans are blocked.
  for (const k of bank.pools.find(x=>x.mode==="E").keys) bank.members[k].state="HOLD";
  await r.replace(bank);
  await api("start",{planId:unseen.planId,request:nonce()},409);
  await api("session",{id:a.id},409);
  assert.equal((await api("reinforce",f())).reasonCode,"insufficient_data");
  assert.equal((await api("analysis?subject=theory&mode=F")).trend[0].maximum,p.maximum);
});

test("F never certifies a clipped 90-day window; missing stock, approval and elapsed cutoff stay distinct",async t=>{
  const {api,r,bank,start,submit}=await setup(t);
  for (const seed of [1,2]) {
    const exam=await start(await api("plans",{request:nonce(),poolId:"pool-B",policy:"random",seed}));
    await submit(exam,{selected:"17"});
  }
  const unavailable=await api("plans",{request:nonce(),poolId:"pool-B",policy:"unseen_strict"});
  assert.equal(unavailable.stage,"insufficient");
  const poolJobs=(await api("jobs")).jobs;
  assert.equal(poolJobs.length,3);
  assert(poolJobs.every(j=>j.kind==="assembly"));
  const drill=bank.pools.find(p=>p.mode==="E");
  const stock=drill.keys;
  drill.keys=[];
  await r.replace(bank);
  assert.equal((await api("reinforce",f())).reasonCode,"supply_insufficient");
  drill.keys=stock;
  for (const key of stock) bank.members[key].state="HOLD";
  await r.replace(bank);
  assert.equal((await api("reinforce",f())).reasonCode,"approval_insufficient");
  const storage=await r.db();
  await storage.prepare(`INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,result,snapshot)
    SELECT 'sample'||value,owner,'sample'||value,intent,'{}',label,started,deadline,result,snapshot
    FROM (SELECT * FROM attempts WHERE result IS NOT NULL LIMIT 1),json_each(?)`)
    .bind(JSON.stringify(Array.from({length:249},(_,i)=>i))).run();
  const cut=await api("reinforce",f());
  assert.deepEqual([cut.stage,cut.reasonCode],["hold","incomplete_window"]);
  const list=await api("mistakes?subject=theory");
  assert.equal(list.attemptTruncated,true);
  assert.equal(list.partTruncated,true);
  assert.equal(list.rows.length,250);
});

test("graded wrong and unanswered review filters never return keys, unselected B or another owner's data",async t=>{
  const {api,start,drill,submit,r,bank,other,db}=await setup(t);
  const exam=await start(await api("plans",{request:nonce(),index:0}));
  await submit(exam,{selected:"17",answers:{"1.1":"5","2.1":"2"}});
  const second=await submit(await drill(1));
  const third=await start(await api("plans",{request:nonce(),index:0}));
  await r.expire(third.id);
  await api("session",{id:third.id});
  for (const q of ["status=correct","owner=y","subject=machine","topic=%00","days=1","mode=A&mode=B"])
    await api("mistakes?"+q,undefined,409);
  assert.deepEqual((await api("mistakes",undefined,200,other)).rows,[]);
  const mistakes=await api("mistakes?mode=D&status=wrong&topic=test0");
  assert.deepEqual(mistakes.rows.map(x=>[x.slot,x.id,x.first,x.available,x.status]),[["1.1",exam.id,true,true,"wrong"]]);
  const bankRows=await api("mistakes?mode=E&topic=ac&status=unanswered");
  assert.equal(bankRows.rows.length,Object.keys(second.review).length);
  const all=await api("mistakes?days=all");
  assert(!blocked.test(JSON.stringify(all)));
  assert(!all.rows.some(x=>x.id===third.id && x.position>=17));
  assert(!all.rows.some(x=>x.id===exam.id && x.position===18));
  assert.equal(all.rows.filter(x=>x.id===exam.id).length,19);
  assert.equal(all.rows.filter(x=>x.id===third.id).length,18);
  await db.prepare("UPDATE attempts SET snapshot=json_set(snapshot,'$.finished',?) WHERE id=?")
    .bind(latest()-31*86400,exam.id).run();
  assert.equal((await api("mistakes?days=30&status=wrong")).rows.length,0);
  assert.equal((await api("mistakes?days=90&status=wrong")).rows.length,1);
  bank.members[bank.courses[0].keys[0]].state="HOLD";
  await r.replace(bank);
  const revoked=(await api("mistakes?status=wrong")).rows;
  assert.equal(revoked.length,1);
  assert.deepEqual([revoked[0].id,revoked[0].available,revoked[0].slot],[null,false,null]);
  await api("session",{id:exam.id},409);
});

test("foreground intervals: deduplicate overlapping tabs, devices and retries; reject skew, non-owner and closed writes",async t=>{
  const {api,drill,submit,db,other}=await setup(t);
  const a=await drill(1),b=await drill(2),c=await drill(3);
  const now=latest();
  await db.prepare("UPDATE attempts SET started=?").bind(now-120).run();
  const span=(state,x,y)=>({id:state.id,token:nonce(),seconds:y-x,end:now+y});
  const first=span(a,-75,-45);
  await Promise.all([api("activity",first),api("activity",first)]);
  await api("activity",first,409,other);
  await api("activity",{...first,seconds:19},409);
  await api("activity",{...first,id:b.id},409);
  for (const [x,y] of [[-91,-1],[-110,-101],[-1,100],[-20,-20],[-30,-31]])
    await api("activity",span(a,x,y),409);
  await api("activity",{...span(a,-10,-1),owner:"spoofed"},409);
  // Union [-75,-35) and [-20,-10) = 50, not their arithmetic sum.
  for (const event of [span(a,-70,-68),span(a,-60,-55),span(b,-50,-35),span(b,-20,-10)])
    await api("activity",event);
  assert.equal((await api("analysis")).activitySeconds,null); // still open
  await submit(a);
  assert.equal((await api("analysis")).activitySeconds,30);
  await api("activity",first); // lost response, stored exactly once
  await api("activity",span(a,-3,-1),409);
  await submit(b);await submit(c);
  const a1=await api("analysis");
  assert.equal(a1.activitySeconds,50);
  assert.equal(a1.activityAttempts,2);
  assert.equal(a1.activityCoverageIncomplete,true);
  assert(a1.elapsedSeconds>=360);
  assert.equal((await api("analysis?mode=B")).activitySeconds,null);
  assert.equal((await api("analysis",undefined,200,other)).activitySeconds,null);
  assert.equal((await db.prepare("SELECT count(*) n FROM study_intervals").first()).n,5);
  assert(!blocked.test(JSON.stringify(a1)));
  await assert.rejects(db.prepare(`INSERT INTO study_intervals SELECT 'other',token,attempt,t0,t1,received
    FROM study_intervals LIMIT 1`).run());
});

test("bounded all-subject activity union de-duplicates concurrent exams and enforces write ceilings",async t=>{
  const r=await runtime("","",true,{completion:true});
  t.after(()=>r.dispose());
  await r.replace(await r.completion());
  const cookie=(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const call=async(path,data,status=200)=>{
    const response=await r.request("/api/"+path,data,{cookie});
    assert.equal(response.status,status,path);
    return response.json();
  };
  const db=await r.db();
  const active=async subject=>{
    const plan=await call("plans",{request:nonce(),poolId:subject+"-pool-E",size:1,topic:"all",policy:"random"});
    return call("start",{request:nonce(),planId:plan.planId});
  };
  const a=await active("theory"),b=await active("power");
  const now=latest();
  await db.prepare("UPDATE attempts SET started=?").bind(now-100).run();
  const post=(attempt,key,end,seconds,status=200)=>
    call("activity",{id:attempt.id,token:key,end,seconds},status);
  await post(a,nonce(),now-82,25,409); // before start
  await post(a,nonce(),now-93,1,409); // stale
  await post(a,nonce(),now+60,5,409); // future
  await post(a,nonce(),now-25,25);
  await post(b,nonce(),now-15,20);
  const close=s=>call("submit",{id:s.id,write_version:0,answers:{},flags:[],selected:null});
  await close(a);await close(b);
  const all=await call("analysis?subject=theory");
  assert.equal(all.activitySeconds,25);
  assert.equal(all.activityAllSeconds,35);
  assert.equal(all.activityAllAttempts,2);
  assert.equal(all.activityAllMissing,0);
  assert.equal((await call("analysis?subject=law")).activitySeconds,null);
  assert.equal((await call("analysis?subject=law")).activityAllSeconds,35);
  const c=await active("law");
  await db.prepare("UPDATE attempts SET started=? WHERE id=?").bind(now-7200,c.id).run();
  const fill=(prefix,n,at)=>db.prepare(`INSERT INTO study_intervals
    SELECT owner,?||value,attempts.id,?,?,? FROM attempts,json_each(?) WHERE attempts.id=?`)
    .bind(prefix,at-1,at,at,JSON.stringify(Array.from({length:n},(_,i)=>i)),c.id).run();
  await fill("bounded-ingress-test-",718,now-2);
  await post(c,nonce(),now-1,1,409); // 720 recent owner events
  await fill("bounded-attempt-test-",242,now-4000);
  await db.prepare("UPDATE study_intervals SET t0=t0-4000,t1=t1-4000,received=received-4000 WHERE attempt=? AND received>?")
    .bind(c.id,now-3600).run();
  await post(c,nonce(),now-1,1,409); // 960 per attempt, even after the hour rolls
  assert.equal((await db.prepare("SELECT count(*) n FROM study_intervals WHERE attempt=?").bind(c.id).first()).n,960);
});

test("activity duration is clipped to the recorded submit boundary under an in-flight interval write",async t=>{
  const {api,drill,submit,db,other}=await setup(t);
  const a=await drill(1), b=await drill(2);
  const now=latest(), finished=now-20;
  await db.prepare("UPDATE attempts SET started=?").bind(now-120).run();
  // Model observable write ordering: the submit request can freeze its
  // boundary, then an activity request writes, then the grade commits.
  const post=(s,t0,t1)=>api("activity",{id:s.id,token:nonce(),seconds:t1-t0,end:t1});
  await post(a,now-55,now-35);
  await post(a,now-40,now-15); // touches both sides of the frozen boundary
  await post(b,finished,finished+5); // wholly outside the half-open span
  await submit(a);await submit(b);
  await db.prepare("UPDATE attempts SET snapshot=json_set(snapshot,'$.finished',?,'$.elapsed',100)")
    .bind(finished).run();
  assert.equal((await db.prepare("SELECT count(*) n FROM study_intervals").first()).n,3);
  const data=await api("analysis");
  // A: union [-55,-20) = 35, not 40. B contributes no observed seconds.
  assert.deepEqual([data.activitySeconds,data.activityAttempts,data.activityCoverageIncomplete,
    data.activityAllSeconds,data.activityAllAttempts,data.activityAllMissing],[35,1,true,35,1,1]);
  assert.equal((await api("analysis",undefined,200,other)).activityAllSeconds,null);
});
