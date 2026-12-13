import {test} from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {existsSync} from "node:fs";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {assemblePoolPlan} from "./assembly.mjs";
import {poolFixture} from "./phase2-fixture.mjs";
import {runtime} from "./test-runtime.mjs";
import {authorizeCatalog,canonicalBytes,releaseStatement} from "./contracts.mjs";

async function setup(t, options) {
  const r=await runtime("","",true);
  t.after(()=>r.dispose());
  const cat=await r.phase2(options);
  await r.replace(cat);
  const getCookie=async()=> (await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const cookie=await getCookie();
  const req=async (path, data, status=200,who=cookie)=>{
    const res=await r.request("/api/"+path,data,{cookie:who});
    const json=await res.json();
    assert.equal(res.status,status,path+" "+(json.error??""));
    return json;
  };
  const query=async(sql,...args)=>(await r.db()).prepare(sql).bind(...args).first();
  const counter=async table=>(await query("SELECT count(*) n FROM "+table)).n;
  return {r,cat,req,query,counter,getCookie,cookie};
}
const nonce=()=>crypto.randomUUID();
const intent=(poolId,fields={})=>({poolId,request:nonce(),seed:123,...fields});
const submit=id=>({id,selected:null,write_version:0,flags:[],answers:{}});

test("Phase 2 variable D: deterministic seed, optional groups, and isolated exposure",async t=>{
  const {r,req,query,counter,getCookie}=await setup(t);
  const courses=await req("courses");
  assert.deepEqual(courses.variableMocks.map(x=>x.mode),["D","B"]);
  assert.equal(courses.topicDrills[0].mode,"E");
  const input=intent("pool-D");
  const p=await req("plans",input);
  assert.deepEqual(await req("plans",input),p);
  assert.equal(await counter("attempts"),0);
  assert.deepEqual([p.count,p.maximum,p.optional,p.seconds],[18,100,2,5400]);
  const same=await req("plans",intent("pool-D"));
  const diff=await req("plans",intent("pool-D",{seed:932}));
  const row=id=>query("SELECT frozen FROM plans WHERE id=?",id).then(x=>JSON.parse(x.frozen));
  assert.deepEqual((await row(p.planId)).keys,(await row(same.planId)).keys);
  assert.notDeepEqual((await row(p.planId)).keys,(await row(diff.planId)).keys);
  await req("plans",{...input,seed:4},409);
  await req("plans",intent("pool-D",{maximum:1000}),409);
  const attempt={planId:p.planId,request:nonce()};
  await req("start",attempt,409,await getCookie());
  const results=await Promise.all([req("start",attempt),req("start",attempt)]);
  assert.equal(results[0].id,results[1].id);
  assert.equal(await counter("attempts"),1);
  assert.equal(await counter("question_exposures"),18);
  assert(!/correct|rationales|objects/.test(JSON.stringify(results[0])));
  await r.expire(results[0].id);
  const scored=await req("submit",submit(results[0].id));
  assert.equal(scored.result.maximum,100);
  assert.equal(scored.result.unselected,2);
  const after=await req("plans",intent("pool-D",{policy:"unseen_strict"}));
  assert.equal(after.reasonCode,"supply_insufficient");
});

test("Phase 2 cross-sitting B keeps source locations; E keeps sibling parts, honest shortage, and snapshots",async t=>{
  const {req,query}=await setup(t);
  const b=await req("plans",intent("pool-B",{policy:"random"}));
  const bank=JSON.parse((await query("SELECT frozen FROM plans WHERE id=?",b.planId)).frozen);
  assert.equal(bank.edition.mode,"B");
  assert.equal(new Set(bank.entries.map(e=>e.source)).size,18);
  assert.equal(new Set(bank.entries.map(e=>e.binding.meta.origin.sitting)).size,2);
  const e=await req("plans",intent("pool-E",{topic:"ac",size:8,policy:"unseen"}));
  assert.equal(e.mode,"E");
  assert.equal(e.optional,0);
  assert.equal(e.seconds,e.count*150);
  assert.notEqual(e.maximum,100);
  const ex=await req("start",{planId:e.planId,request:nonce()});
  assert.equal(ex.view.questions.reduce((n,q)=>n+q.parts.length,0),e.graded);
  assert(ex.view.questions.some(q=>q.parts.length===2) && ex.view.questions.every(q=>!q.optional));
  await req("submit",submit(ex.id));
  const snap=JSON.parse((await query("SELECT snapshot FROM attempts WHERE id=?",ex.id)).snapshot);
  assert.equal(snap.subject,"theory"); assert.equal(snap.mode,"E");
  assert.equal(snap.sitting,null); assert.equal(snap.maximum,e.maximum);
  const fallback=await req("plans",intent("pool-D"));
  assert.equal(fallback.stage,"ready");
  assert(fallback.novelty.seen > 0);
  const after=await req("plans",intent("pool-E",{topic:"ac",size:8,policy:"unseen"}));
  assert.equal(after.stage,"ready"); assert.equal(after.shortage,5);
  const again=await req("plans",intent("pool-E",{topic:"ac",size:8,policy:"random"}));
  assert.equal(again.shortage,0);
});

test("Phase 2 classifies shortage, approval hold, impossibility and search cutoff",async t=>{
  const {r,cat,req,counter}=await setup(t);
  const d=cat.pools[0];
  d.constraints.searchBudget=1;
  await r.replace(cat);
  assert.equal((await req("plans",intent("pool-D"))).reasonCode,"search_exhausted");
  delete d.constraints.searchBudget;
  d.constraints.requiredSkills=["impossible-skill"];
  await r.replace(cat);
  assert.equal((await req("plans",intent("pool-D"))).reasonCode,"constraint_unsatisfiable");
  d.constraints.requiredSkills=["example"];
  const original=[...d.keys];
  d.keys=d.keys.filter(k=>cat.members[k].binding.slot.startsWith("A:"));
  await r.replace(cat);
  assert.equal((await req("plans",intent("pool-D"))).reasonCode,"supply_insufficient");
  d.keys=original;
  for (const k of d.keys.filter(k=>cat.members[k].binding.slot.startsWith("B:"))) cat.members[k].state="HOLD";
  await r.replace(cat);
  const i=intent("pool-D");
  const o=await req("plans",i);
  assert.equal(o.stage,"hold");assert.equal(o.reasonCode,"approval_insufficient");
  assert.deepEqual(await req("plans",i),o);
  assert.equal(await counter("attempts"),0); assert.equal(await counter("plans"),0);
});

test("Phase 2 pool membership withdrawal and R2 damage fail before starting",async t=>{
  const {r,cat,req,query,counter}=await setup(t);
  const p=await req("plans",intent("pool-D"));
  const frozen=JSON.parse((await query("SELECT frozen FROM plans WHERE id=?",p.planId)).frozen);
  const item=frozen.keys[0], object=frozen.objects[0];
  const s={planId:p.planId,request:nonce()};
  cat.members[item].state="HOLD";
  await r.replace(cat);
  await req("start",s,409);
  cat.members[item].state="synthetic-ready";
  await r.replace(cat);
  await (await r.bucket()).put("cbt/v1/"+object, '{"invalid":true}');
  await req("start",s,503);
  assert.equal(await counter("attempts"),0); assert.equal(await counter("question_exposures"),0);
});

test("Python and JS use the same pool statement; signature changes when bound pool changes",async()=>{
  const c={schema:2,members:{},courses:[],retained:[],drills:{},enemies:[],
    pools:[{id:"起点-池",contractVersion:1,constraints:{maxTotalStages:40}}]};
  const js=Buffer.from(canonicalBytes(releaseStatement(c)));
  const root=fileURLToPath(new URL("../",import.meta.url));
  const venv=root+".venv/bin/python";
  const py=execFileSync(process.env.DENKEN3_TEST_PYTHON || (existsSync(venv)?venv:"python3"),["-c",
    "import json,sys;from denken3.schema2_release import release_statement,canonical;sys.stdout.buffer.write(canonical(release_statement(json.load(sys.stdin))))"],
    {input:JSON.stringify(c),cwd:root});
  assert.deepEqual(js,py);
  const keys=await crypto.subtle.generateKey("Ed25519",true,["sign","verify"]);
  const pem="-----BEGIN PUBLIC KEY-----\n"+Buffer.from(await crypto.subtle.exportKey("spki",keys.publicKey)).toString("base64")+"\n-----END PUBLIC KEY-----";
  c.release={purpose:"denken3-schema2-release-v1",signature:Buffer.from(await crypto.subtle.sign("Ed25519",keys.privateKey,js)).toString("hex")};
  assert((await authorizeCatalog(c,pem)).ok);
  c.pools[0].constraints.maxTotalStages++;
  assert(!(await authorizeCatalog(c,pem)).ok);
});

test("Unstarted plans cannot use a superseded pool contract, but a frozen attempt can resume",async t=>{
  const {r,cat,req,counter}=await setup(t,{includeB:false});
  const p=await req("plans",intent("pool-D"));
  const start={planId:p.planId,request:nonce()};
  const active=await req("start",start);
  const pending=await req("plans",intent("pool-D"));
  cat.pools[0].constraints.requiredSkills=["new-policy"];
  await r.replace(cat);
  await req("start",{planId:pending.planId,request:nonce()},409);
  assert.equal(await counter("attempts"),1);
  assert.equal(await counter("question_exposures"),18);
  assert.equal((await req("session",{id:active.id})).id,active.id);
  assert.equal((await req("start",start)).id,active.id);
});

test("E distinguishes a bounded search from a proven shortfall",async t=>{
  const {r,cat,req,counter}=await setup(t,{includeB:false});
  const e=cat.pools.find(p=>p.mode==="E");
  for (let i=0;i<e.keys.length;i++) {
    for (let j=0;j<i;j++) {
      if (i%4===j%4) cat.enemies.push([e.keys[i],e.keys[j]]);
    }
  }
  await r.replace(cat);
  const response=await req("plans",intent(e.id,{topic:"all",size:8,policy:"random"}));
  assert.equal(response.reasonCode,"search_exhausted");
  assert.equal(await counter("plans"),0);
  assert.equal(await counter("attempts"),0);
  assert.equal(await counter("generation_jobs"),1);
});

test("Pool job quota bounds mixed outcomes and permits exact replays",async t=>{
  const {r,req,query,counter,cookie}=await setup(t,{includeB:false});
  const original=intent("pool-D");
  const first=await req("plans",original);
  const {owner}=await query("SELECT owner FROM plans WHERE id=?",first.planId);
  const db=await r.db();
  await db.batch(Array.from({length:46},(_,i)=>db.prepare(
    `INSERT INTO generation_jobs(id,owner,dedupe,kind,stage,reason,updated)
     VALUES(?,?,?,'assembly','insufficient','fixture',unixepoch())`).bind(nonce(),owner,"quota-fixture-"+i)));
  const results=await Promise.all(Array.from({length:3},async()=>{
    const response=await r.request("/api/plans",intent("pool-D"),{cookie});
    return response.status;
  }));
  assert.deepEqual(results.sort(),[200,409,409]);
  assert.equal(await counter("generation_jobs"),48);
  assert.equal(await counter("plans"),2);
  assert.deepEqual(await req("plans",original),first);
});

test("Small D and B pools agree with a Cartesian-product oracle for novelty and hard constraints",async t=>{
  const root=await mkdtemp(join(tmpdir(),"denken3-assembly-audit-"));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const catalog=await poolFixture(root);
  const load=async key=>JSON.parse(await readFile(join(root,"objects",key),"utf8"));
  for (const pool of catalog.pools.filter(p=>p.mode!=="E")) {
    const keys=pool.keys.slice(0,8);
    pool.keys=keys;
    pool.rules=structuredClone(pool.rules);
    pool.rules.slots=pool.rules.slots.slice(0,3);
    Object.assign(pool.rules.profile,{a:[5,5,5],required_b:[],optional_b:[],maximum:15});
    const meta=key=>catalog.members[key].binding.meta;
    const dc=keys.filter(key=>meta(key).topic==="dc");
    const ac=keys.filter(key=>meta(key).topic==="ac");
    catalog.enemies=[[dc[0],dc[2]],[ac[0],dc[1]]];
    pool.constraints.slotTopics=[["dc"],["ac"],["dc"]];
    pool.constraints.topicBounds={ac:{min:1,max:1},dc:{min:2,max:2}};
    const legal=[];
    for (const a of dc) for (const b of ac) for (const c of dc) {
      const triplet=[a,b,c];
      if (meta(a).family===meta(c).family) continue;
      if (catalog.enemies.some(pair=>pair.every(key=>triplet.includes(key)))) continue;
      legal.push(triplet);
    }
    assert(legal.length > 0);
    for (const seen of [[],[meta(keys[0]).id],[...dc.map(key=>meta(key).id)]]) {
      for (const hasLegacy of [false,true]) {
        const exposure={members:new Set(seen),families:new Set(),sources:new Set(),hasLegacy};
        const tier=triplet=>Math.max(...triplet.map(key=>seen.includes(meta(key).id) ? 2 :
          hasLegacy && pool.mode==="B" ? 1 : 0));
        const best=Math.min(...legal.map(tier));
        for (const seed of [0,1,0xffffffff]) {
          const run=policy=>assemblePoolPlan(catalog,pool,"fixture",{seed,policy},exposure,load);
          const result=await run("unseen");
          assert.equal(result.stage,"ready");
          assert(legal.some(triplet=>triplet.every((key,i)=>key===result.plan.keys[i])));
          assert.equal(tier(result.plan.keys),best);
          const strict=await run("unseen_strict");
          if (best===0) assert.equal(tier(strict.plan.keys),0);
          else assert.equal(strict.reasonCode,"supply_insufficient");
        }
      }
    }
  }
});
