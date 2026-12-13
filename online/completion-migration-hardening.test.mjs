import assert from "node:assert/strict";
import {test} from "node:test";
import {runtime} from "./test-runtime.mjs";

test("isolated Miniflare 0003 → 0006 preserves old attempts; interrupted migration and missing/revoked object leave scores intact",async t=>{
  const r=await runtime("","",true,{completion:true,migrations:[
    "0001_attempts.sql","0002_plans.sql","0003_phase2_analysis.sql",
  ]});
  t.after(()=>r.dispose());
  let cookie=(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  let serial=0;
  const request=()=> "h08-upgrade-"+String(++serial).padStart(6,"0");
  async function call(path,values,status=200) {
    const res=await r.request("/api/"+path,values,{cookie,ip:"192.0.2."+(20+ ++serial)});
    const out=await res.json();
    assert.equal(res.status,status,path+":"+JSON.stringify(out));
    return [out,res.headers.get("set-cookie")];
  }
  const plan=(await call("plans",{index:0,request:request()}))[0];
  const stable=(await call("start",{planId:plan.planId,request:request()}))[0];
  const payload={id:stable.id,selected:"17",answers:{"1.1":"1"},flags:["1"],write_version:0};
  const graded=(await call("submit",payload))[0];
  assert.equal(graded.result.score,5);
  assert.equal(graded.result.maximum,100);
  const pending=(await call("plans",{index:0,request:request()}))[0];
  const recovery=(await call("recovery-code",{}))[0].code;
  const counts=async db=>(await db.prepare(`SELECT
    (SELECT count(*) FROM attempts) attempts,
    (SELECT count(*) FROM question_exposures) exposures,
    (SELECT count(*) FROM plans) plans,
    (SELECT count(*) FROM generation_jobs) jobs`).first());
  const db=await r.db();
  const before=await counts(db);
  const stored=await db.prepare("SELECT snapshot,result FROM attempts WHERE id=?").bind(stable.id).first();
  await assert.rejects(db.batch([
    db.prepare("CREATE TABLE synthetic_partial_migration_marker(id INTEGER)"),
    db.prepare("CREATE INDEX synthetic_broken_index ON synthetic_partial_migration_marker(absent_column)"),
  ]));
  assert.equal(await db.prepare("SELECT name FROM sqlite_master WHERE name='synthetic_partial_migration_marker'").first(),null);
  assert.deepEqual(await counts(db),before);
  for (const file of ["0004_generation.sql","0005_study.sql","0006_admission.sql"]) {
    const state=await r.migrate(file);
    assert.deepEqual(state.integrity,[{quick_check:"ok"}]);
    assert.deepEqual(state.foreignKeys,[]);
  }
  assert.deepEqual(await counts(db),before);
  assert.deepEqual(await db.prepare("SELECT snapshot,result FROM attempts WHERE id=?").bind(stable.id).first(),stored);
  assert.equal((await db.prepare("SELECT count(*) n FROM study_intervals").first()).n,0);
  assert.equal((await db.prepare("SELECT count(*) n FROM generation_work").first()).n,0);
  assert.equal((await db.prepare("SELECT count(*) n FROM generation_leases").first()).n,0);
  await assert.rejects(r.migrate("0005_study.sql"));
  await assert.rejects(r.migrate("0006_admission.sql"));
  assert.equal((await db.prepare("SELECT count(*) n FROM admission_head").first()).n,0);
  const [,newCookie]=await call("recover",{code:recovery});
  cookie=newCookie.split(";")[0];
  const bank=r.bank;
  const first=bank.members[bank.courses[0].keys[0]].binding.object;
  const bucket=await r.bucket();
  const r2key="cbt/v1/"+first;
  const original=await (await bucket.get(r2key)).arrayBuffer();
  await bucket.delete(r2key);
  const start={planId:pending.planId,request:request()};
  await call("start",start,503);
  assert.deepEqual(await counts(db),before);
  assert.equal((await call("history"))[0].history[0].result.score,5);
  await bucket.put(r2key,new TextEncoder().encode("{}")); // valid JSON, wrong content address
  await call("start",start,503);
  await call("session",{id:stable.id},503);
  assert.deepEqual(await counts(db),before);
  await bucket.put(r2key,original);
  const restored=(await call("start",start))[0];
  assert.equal(restored.view.maximum,100);
  assert.equal((await call("start",start))[0].id,restored.id);
  assert.equal((await counts(db)).attempts,before.attempts+1);
  const removed=structuredClone(bank);
  removed.courses=[];
  await r.replace(removed);
  const history=(await call("history"))[0].history;
  const retained=history.find(h=>h.id===stable.id);
  assert.equal(retained.result.score,5);
  assert.equal(retained.available,false);
  await call("session",{id:stable.id},409);
  await call("start",start,409);
});
