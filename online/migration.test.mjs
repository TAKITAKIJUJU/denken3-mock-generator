import {test} from "node:test";
import assert from "node:assert/strict";
import {fingerprint} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";

test("non-destructive 0001 -> 0002 D1 migration preserves history, paused attempts, recovery and prior exposures",async t=>{
  const r = await runtime("","",false,{migrations:["0001_attempts.sql"]});
  t.after(()=>r.dispose());
  const cookie = async ()=>(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const ownerA = await cookie(), ownerB = await cookie();
  const call = async (path,doc,status=200,who=ownerA)=>{
    const res = await r.request("/api/"+path,doc,{cookie:who});
    const body = await res.json();
    assert.equal(res.status,status,path+" "+(body.error||""));
    return body;
  };
  const recoveryA = (await call("recovery-code",{})).code;
  const finished = await call("start",{index:0,request:"legacy-finished-0001"});
  const paused = await call("start",{index:0,request:"legacy-paused-0001"});
  const other = await call("start",{index:0,request:"legacy-other-0001"},200,ownerB);
  assert.notEqual(finished.id,paused.id);
  assert.notEqual(other.id,finished.id);

  // Simulate rows written on the 0001 schema before 0002 migration.
  const db = await r.db();
  await db.batch([
    db.prepare("UPDATE attempts SET selected=?,answers=?,flags=?,version=?,result=? WHERE id=?")
      .bind("2",'{"1.1":"3","2.1":"3"}','["1"]',2,'{"score":10,"maximum":15,"unanswered":0}',finished.id),
    db.prepare("UPDATE attempts SET selected=?,answers=?,flags=?,version=? WHERE id=?")
      .bind("2",'{"1.1":"3"}','["1"]',1,paused.id),
  ]);
  const beforeAttempts = (await db.prepare("SELECT * FROM attempts ORDER BY id").all()).results;
  const beforeExposures = (await db.prepare("SELECT * FROM exposures ORDER BY owner,member").all()).results;
  assert.equal(beforeAttempts.length,3);
  assert.equal(beforeExposures.length,6);

  const migrated = await r.migrate("0002_plans.sql");
  assert(migrated.columns.includes("plan_id") && migrated.columns.includes("snapshot"));
  assert.deepEqual(migrated.integrity,[{quick_check:"ok"}]);
  assert.deepEqual(migrated.foreignKeys,[]);

  const afterAttempts = (await db.prepare("SELECT * FROM attempts ORDER BY id").all()).results;
  const afterExposures = (await db.prepare("SELECT * FROM exposures ORDER BY owner,member").all()).results;
  assert.deepEqual(afterExposures,beforeExposures);
  assert.equal(afterAttempts.length,beforeAttempts.length);
  for (const [i,row] of afterAttempts.entries()) {
    assert.equal(row.plan_id,null);
    assert.equal(row.snapshot,null);
    const {plan_id:_,snapshot:__,...legacy} = row;
    assert.deepEqual(legacy,beforeAttempts[i]);
  }

  // Legacy history scores remain intact and isolated per browser owner.
  const histA = (await call("history",undefined)).history;
  const histB = (await call("history",undefined,200,ownerB)).history;
  assert.equal(histA.find(h=>h.id===finished.id).result.score,10);
  assert(!histB.some(h=>h.id===finished.id || h.id===paused.id));
  for (const op of ["session","save","submit"])
    await call(op,{id:paused.id},404,ownerB);

  // Recovery code restores ownerA's pre-migration history and paused attempt into a new browser.
  await call("recover",{code:"f".repeat(64)},404,ownerB);
  const recoverRes = await r.request("/api/recover",{code:recoveryA});
  assert.equal(recoverRes.status,200);
  const recoveredA = recoverRes.headers.get("set-cookie").split(";")[0];

  const resumed = await call("session",{id:paused.id},200,recoveredA);
  assert.equal(resumed.versioned,false);
  assert.deepEqual(resumed.answers,{"1.1":"3"});
  assert.deepEqual(resumed.flags,["1"]);
  assert.equal(resumed.selected,"2");
  assert.equal(resumed.write_version,1);

  const savePayload = {id:paused.id,selected:"2",answers:{"1.1":"3","2.1":"3"},flags:["1"],write_version:1};
  const [s1,s2] = await Promise.all([
    call("save",savePayload,200,recoveredA),
    call("save",savePayload,200,recoveredA),
  ]);
  assert.equal(s1.write_version,2);
  assert.equal(s2.write_version,2);
  assert.equal((await call("save",savePayload,200,recoveredA)).write_version,2);

  const submitPayload = {...savePayload,write_version:2};
  const [g1,g2] = await Promise.all([
    call("submit",submitPayload,200,recoveredA),
    call("submit",submitPayload,200,recoveredA),
  ]);
  assert.equal(g1.result.score,10);
  assert.equal(g2.result.score,10);
  assert.equal((await call("submit",submitPayload,200,recoveredA)).result.score,10);
  await call("submit",{...submitPayload,write_version:3},409,recoveredA);
  assert.equal((await db.prepare("SELECT count(*) n FROM attempts").first()).n,3);

  // Legacy attempts completed after migration keep plan_id/snapshot NULL instead of fabricating metrics.
  const pausedAfter = await db.prepare("SELECT plan_id,snapshot,result FROM attempts WHERE id=?").bind(paused.id).first();
  assert.equal(pausedAfter.plan_id,null);
  assert.equal(pausedAfter.snapshot,null);
  assert.equal(JSON.parse(pausedAfter.result).score,10);

  // Schema 2 plans/start inherit prior member & family exposures from the legacy exposures table.
  const bank = await r.paper(1,"A");
  const oldKey = bank.courses[0].keys[0];
  const member = bank.members[oldKey];
  member.binding.meta.id = "sample1";
  member.binding.meta.family = "sample1";
  const newKey = await fingerprint(member.binding);
  for (const gate of ["rights","specialist"])
    for (const c of Object.keys(member[gate])) member[gate][c].target = newKey;
  delete bank.members[oldKey];
  bank.members[newKey] = member;
  bank.courses[0].keys[0] = newKey;
  await r.replace(bank);

  const {planId} = await call("plans",{index:0,request:"phase1-after-migration-01"},200,recoveredA);
  const started = await call("start",{planId,request:"phase1-start-after-migration-01"},200,recoveredA);
  const exps = (await (await r.db()).prepare("SELECT position,member,family,prior_member,prior_family FROM question_exposures WHERE attempt=? ORDER BY position")
    .bind(started.id).all()).results;
  assert.equal(exps.length,18);
  assert.deepEqual(exps[0],{position:1,member:"sample1",family:"sample1",prior_member:1,prior_family:1});
  assert(exps.slice(1).every(e=>e.prior_member===0 && e.prior_family===0));

  await call("submit",{id:started.id,selected:"17",answers:{},flags:[],write_version:0},200,recoveredA);
  const metrics = JSON.parse((await (await r.db()).prepare("SELECT snapshot FROM attempts WHERE id=?").bind(started.id).first()).snapshot);
  assert.equal(metrics.parts[0].first,false);
  assert.equal(metrics.parts[1].prior.source,null);
  assert.equal(metrics.parts[1].first,null);

  // Plan-only owners (before any attempt exists) can also recover into a new browser and start their plan.
  const ownerC = await cookie();
  const recoveryC = (await call("recovery-code",{},200,ownerC)).code;
  const planC = await call("plans",{index:0,request:"plan-only-owner-recovery-01"},200,ownerC);
  await call("start",{planId:planC.planId,request:"outsider-blocked-01"},409,ownerB);
  const recoverC = await r.request("/api/recover",{code:recoveryC});
  assert.equal(recoverC.status,200);
  const recoveredC = recoverC.headers.get("set-cookie").split(";")[0];
  const startedC = await call("start",{planId:planC.planId,request:"recovered-plan-owner-01"},200,recoveredC);
  assert.equal(startedC.versioned,true);
  await call("recover",{code:"e".repeat(64)},404,ownerB);
});
