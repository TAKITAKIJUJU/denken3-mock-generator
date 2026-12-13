import assert from "node:assert/strict";
import {test} from "node:test";
import {assemblePoolPlan} from "./assembly.mjs";
import {authorizeCatalog} from "./contracts.mjs";
import {inspectMulti} from "./completion-multi.mjs";
import {installSignedFixture,multiFixture,signedTestBank} from "./completion-multi-fixture.mjs";
import {runtime} from "./test-runtime.mjs";

const empty=()=>({members:new Set(),families:new Set(),sources:new Set(),hasLegacy:false});
const read=async (pack,key)=>JSON.parse(new TextDecoder().decode(await pack.loadBytes(key)));

test("signed B/D/E: admitted and eager selections agree on all policies; import still checks all bodies",async()=>{
  const input=await signedTestBank();
  const source=input.bank.pools.find(p=>p.mode==="B");
  input.bank.enemies.push([source.keys[0],source.keys[2]]);
  const bounded=structuredClone(source);
  bounded.id+="-bounded";
  bounded.constraints.searchBudget=1;
  const impossible=structuredClone(source);
  impossible.id+="-unsatisfiable";
  impossible.constraints.requiredSkills=["absent"];
  input.bank.pools.push(bounded,impossible);
  const pack=await multiFixture(input.bank,input);
  const {bank,receipt:{statement:s}}=pack;
  const eager={...await authorizeCatalog(bank,pack.trustPem),multi:true};
  assert(eager.ok);
  const imported=new Set();
  await inspectMulti(bank,s.catalog,s,pack.registry,k=>{
    imported.add(k);
    return read(pack,k);
  },pack.trustPem);
  assert.deepEqual(imported,new Set(Object.values(bank.members).map(m=>m.binding.object)));
  const admitted={...eager,admission:pack.checkpoint.digest,admittedPin:s.catalog};
  const failures=new Set();
  for (const p of bank.pools) {
    const drill=p.mode==="E";
    for (const policy of (drill ? ["random","unseen"] : ["random","unseen","unseen_strict"])) {
      const req={seed:48,policy,...(drill?{topic:"dc",size:8}:{})};
      const exposure=empty();
      exposure.families.add(bank.members[p.keys[0]].binding.meta.family);
      const full=[], selected=[];
      const run=(auth,seen)=>assemblePoolPlan(bank,p,s.catalog,req,exposure,k=>{
        seen.push(k);
        return read(pack,k);
      },auth);
      const a=await run(eager,full);
      const b=await run(admitted,selected);
      assert.equal(full.length,p.keys.length);
      assert.deepEqual(b,a);
      assert.deepEqual(selected,b.ok ? b.plan.objects : []);
      if (!b.ok) failures.add(b.reasonCode);
    }
  }
  assert.deepEqual(failures,new Set(["search_exhausted","constraint_unsatisfiable","supply_insufficient"]));

  const p=bank.pools[0];
  const req={seed:15,policy:"random"};
  const run=(auth,load)=>assemblePoolPlan(bank,p,s.catalog,req,empty(),load,auth);
  const {plan}=await run(admitted,k=>read(pack,k));
  const key=p.keys.find(k=>!plan.keys.includes(k));
  const missing=bank.members[key].binding.object;
  const fault=k=>{
    if (k===missing) throw new Error("unavailable");
    return read(pack,k);
  };
  await assert.rejects(inspectMulti(bank,s.catalog,s,pack.registry,fault,pack.trustPem),/unavailable/);
  await assert.rejects(run({...admitted,admittedPin:"0".repeat(64)},fault),/unavailable/);
  assert.deepEqual((await run(admitted,fault)).plan,plan);
  for (const edit of [
    q=>q.stem+="!",
    q=>q.figure+="!",
    q=>q.parts[0].lines.push("!"),
    q=>q.parts[0].correct=q.parts[0].correct%5+1,
  ]) {
    await assert.rejects(run(admitted,async k=>{
      const q=await read(pack,k);
      if (k===plan.objects[0]) edit(q);
      return q;
    }),/component/);
  }
  // A bad metadata gate on an unselected candidate is not an invitation
  // to drop that candidate and choose from an accidentally smaller pool.
  bank.members[key].specialist.scoring.decision="pending";
  await assert.rejects(run(admitted,fault),/HOLD/);
});

test("warm release: selected object faults abort without plans, jobs, attempts or exposure; no alternate draw",async t=>{
  const r=await runtime("","",true,{completion:true});
  t.after(()=>r.dispose());
  const pack=await installSignedFixture(r);
  const db=await r.db(), bucket=await r.bucket();
  const cookie=(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const request=(path,doc)=>r.request("/api/"+path,doc,{cookie});
  const count=async()=>Promise.all(["plans","generation_jobs","attempts","question_exposures"]
    .map(async table=>(await db.prepare("SELECT count(*) n FROM "+table).first()).n));
  const pool=pack.bank.pools.find(p=>p.mode==="B");
  const req={seed:71,policy:"random"};
  const full=await assemblePoolPlan(pack.bank,pool,pack.receipt.statement.catalog,req,empty(),
    k=>read(pack,k),{mode:"signed",ok:true,multi:true});
  const object=full.plan.objects[0], path="cbt/v1/"+object;
  const doc={...req,poolId:pool.id,request:crypto.randomUUID()};
  const before=await count();
  await bucket.delete(path);
  assert.equal((await request("plans",doc)).status,503);
  assert.deepEqual(await count(),before);
  await bucket.put(path,new Uint8Array([1]));
  assert.equal((await request("plans",doc)).status,503);
  assert.deepEqual(await count(),before);
  await bucket.put(path,await pack.loadBytes(object));
  const plan=await (await request("plans",doc)).json();
  assert.equal(plan.stage,"ready");
  const frozen=(await db.prepare("SELECT frozen FROM plans WHERE id=?").bind(plan.planId).first()).frozen;
  assert.deepEqual(JSON.parse(frozen).keys,full.plan.keys);
  const ready=await count();
  const start={planId:plan.planId,request:crypto.randomUUID()};
  await bucket.delete(path);
  assert.equal((await request("start",start)).status,503);
  assert.deepEqual(await count(),ready);
  await bucket.put(path,await pack.loadBytes(object));
  assert.equal((await request("start",start)).status,200);
  const pin=pack.receipt.statement.catalog;
  await bucket.delete("cbt/v1/"+pin);
  assert.equal((await request("courses")).status,503);
  const history=await (await request("history")).json();
  assert.equal(history.history[0].available,false);
});
