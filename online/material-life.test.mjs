import {test} from "node:test";
import assert from "node:assert/strict";
import {runtime} from "./test-runtime.mjs";
import {createHash} from "node:crypto";
import {prepare} from "./contracts.mjs";
import {analysis} from "./analysis.mjs";
import {ownerHash} from "./browser-owner.mjs";
import {backupPersonal,restorePersonal,inspectGeneratedOrphans,removeConfirmedOrphan} from "./personal-backup.mjs";
import {handler} from "./worker.mjs";
import * as study from "./completion-study.mjs";
import * as life from "./material-life.mjs";

test("personal CBT: pin, expire only unstarted, verified retirement, uncertain R2 retry, preserve scores/skills/weaknesses",async t=>{
  // The app uses workerd's Uint8Array.toHex, absent in Node 24.
  if(!Uint8Array.prototype.toHex){
    Object.defineProperty(Uint8Array.prototype,"toHex",{configurable:true,value(){return Buffer.from(this).toString("hex");}});
    t.after(()=>{delete Uint8Array.prototype.toHex;});
  }
  const r=await runtime("","",true);
  t.after(()=>r.dispose());
  const db=await r.db(),bucket=await r.bucket(),catalog=r.bank,pin=createHash("sha256").update(JSON.stringify(catalog)).digest("hex");
  const uid=()=>crypto.randomUUID(), code="4".repeat(64),owner=await ownerHash(code);
  const ok={limit:async()=>({success:true})};
  const app=handler("","",{personal:async()=>({mode:"owner-personal",ok:true}),life,study});
  const env={HOST:"owner.example",ISOLATED:"yes",API_LIMIT:ok,START_LIMIT:ok,DB:db,BANK:bucket,CATALOG:pin};
  const url="https://"+env.HOST;
  const path="material-life";
  async function call(route,payload,status=200,who=code) {
    const data={headers:{origin:url,"content-type":"application/json",cookie:"__Host-cbt_session="+who},
      ...(payload===undefined?{}:{method:"POST",body:JSON.stringify(payload)})};
    const out=await app.fetch(new Request(url+"/api/"+route,data),env);
    const packet=await out.json();
    assert.equal(out.status,status,route+": "+(packet.error??"status"));
    return packet;
  }
  const source=key=>bucket.get("cbt/v1/"+key).then(obj=>obj.json());
  const base=await prepare(catalog,catalog.courses[0],pin,source,{mode:"synthetic",ok:true});
  const rows=await Promise.all(base.objects.map(source));
  const issue=async(expired=false)=>{
    const id=uid(),generated=await life.putBody(bucket,id,rows);
    const plan={...structuredClone(base),authorization:"owner-personal",generated:{...generated,catalog:pin}};
    for(const e of plan.entries) e.binding.meta.demand={skills:["回路の読解"],level:"standard",stages:2};
    const created=Math.floor(Date.now()/1000)-(expired?86500:0);
    await db.batch([
      db.prepare("INSERT INTO plans VALUES(?,?,?,?,?,?)").bind(id,owner,uid(),-900,created,JSON.stringify(plan)),
      life.registerLife(db,owner,plan)
    ]);
    return plan;
  };
  const a=await issue(), b=await issue(), timeout=await issue(true);
  const get=p=>bucket.head(life.bodyKey(p.generated));
  assert(await get(a));
  assert(await get(timeout));
  await assert.rejects(life.loadBody(db,bucket,"another",a));
  await assert.rejects(life.loadBody(db,bucket,owner,timeout));
  await assert.rejects(life.dropUnused(db,bucket,owner,a.generated));
  await assert.rejects(db.prepare(`INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,plan_id)
    SELECT ?,owner,?,'{}',frozen,'expired',0,1,id FROM plans WHERE id=?`).bind(uid(),uid(),timeout.generated.id).run());
  const open=p=>call("start",{planId:p.generated.id,request:uid()});
  const attempt=await open(a),id=attempt.id;
  assert.equal(attempt.result,null);
  await call(path,{id,action:"finish",revision:0},409);
  const form={id,flags:["1"],answers:{"1.1":"2"},selected:"17",write_version:0};
  const paused=await call("save",form);
  assert.deepEqual(await life.reapExpired(db,bucket,owner,true),{removed:0,pending:0});
  assert(await get(timeout));
  assert.deepEqual(await life.reapExpired(db,bucket,owner),{removed:1,pending:0});
  assert.equal(await get(timeout),null);
  assert(await get(a));
  assert(await get(b));
  const resumed=await call("session",{id});
  assert.deepEqual(resumed.answers,form.answers);
  const scored=await call("submit",{...form,write_version:paused.write_version});
  assert.deepEqual(scored.retention,{state:"active",revision:0});
  assert.equal(scored.result.score,0);
  const startB=await open(b);
  await call("submit",{...form,id:startB.id,selected:"18"});
  const analyze=()=>analysis(db,owner,new URLSearchParams({subject:"theory"}),Math.floor(Date.now()/1000),{activity:true});
  const before=await analyze();
  assert.equal(before.skills[0].state,"weak");
  assert(before.weaknesses.some(w=>w.state==="weak"));
  const count=async()=> (await db.prepare("SELECT count(*) n FROM question_exposures WHERE owner=?").bind(owner).first()).n;
  assert.equal(await count(),36);
  const finish={id,action:"finish",revision:0};
  await call(path,finish,409,"5".repeat(64));
  assert.deepEqual(await call(path,{...finish,action:"keep"}),{state:"pinned",revision:1});
  await call(path,finish,409);
  await call(path,{...finish,revision:1},409);
  assert.deepEqual(await call(path,{id,action:"unpin",revision:1}),{state:"active",revision:2});
  await call(path,finish,409); // stale finish after pin cycle
  const saved=await db.prepare("SELECT snapshot FROM attempts WHERE id=?").bind(id).first();
  await db.prepare("UPDATE attempts SET snapshot=json_set(snapshot,'$.parts[0].topic','lost') WHERE id=?").bind(id).run();
  const intended={...finish,revision:2};
  await call(path,intended,409);
  assert(await get(a));
  await db.prepare("UPDATE attempts SET snapshot=? WHERE id=?").bind(saved.snapshot,id).run();
  let rejected=false;
  const failOnce={get:key=>bucket.get(key),delete:()=>{rejected=true;throw Error("retry");}};
  await assert.rejects(life.change(db,failOnce,owner,intended));
  assert(rejected && await get(a));
  const pending=await life.states(db,owner,[a]);
  assert.equal(pending.get(a.generated.id).state,"retiring");
  await assert.rejects(life.loadBody(db,bucket,owner,a));
  assert.deepEqual(await call(path,intended),{state:"removed",revision:4});
  assert.deepEqual(await call(path,intended),{state:"removed",revision:4});
  assert.equal(await get(a),null);
  await call("session",{id},409);
  assert(await get(b));
  assert(await bucket.head("cbt/v1/"+base.objects[0]));
  assert.equal(await count(),36);
  assert.deepEqual(await analyze(),before);
  const history=(await call("history")).history.find(r=>r.id===id);
  assert.equal(history.available,false);
  assert.equal(history.retention.state,"removed");
  assert.deepEqual(history.result,scored.result);
  const errors=(await call("mistakes?subject=theory")).rows;
  assert(errors.some(r=>r.archived && !r.available && r.id===null));
  assert(errors.some(r=>!r.archived && r.available && r.id===startB.id));
  const c=await issue(), interrupted=await open(c);
  await call("save",{...form,id:interrupted.id});
  await db.prepare("INSERT INTO instant_members(owner,member,plan_id) VALUES(?,?,?)")
    .bind(owner,"reserved-recipe",a.generated.id).run();
  const backup=await backupPersonal({db,bucket,owner,writersPaused:true});
  assert.equal(backup.bodies,2);
  assert.equal(backup.attempts,3);
  const scratch=await runtime("","",false,{migrations:["0001_attempts.sql","0002_plans.sql",
    "0003_phase2_analysis.sql","0004_generation.sql","0005_study.sql","0006_admission.sql"]});
  t.after(()=>scratch.dispose());
  const restore={db:await scratch.db(),bucket:await scratch.bucket(),owner,writersPaused:true,
    target:"fresh-offline",bytes:backup.bytes,externalSeal:backup.seal};
  await assert.rejects(restorePersonal({...restore,externalSeal:"0".repeat(64)}));
  await assert.rejects(restorePersonal({...restore,owner:"a".repeat(64)}));
  await assert.rejects(restorePersonal({...restore,db}));
  const checked=await restorePersonal(restore);
  assert(checked.verified);
  assert.equal(checked.seal,backup.seal);
  await assert.rejects(restorePersonal(restore));
  assert.equal(await restore.bucket.head(life.bodyKey(a.generated)),null);
  assert.equal((await restore.db.prepare("SELECT plan_id FROM instant_members WHERE owner=? AND member=?")
    .bind(owner,"reserved-recipe").first()).plan_id,a.generated.id);
  assert.deepEqual(await life.loadBody(restore.db,restore.bucket,owner,c),rows);
  const hist=await analysis(restore.db,owner,new URLSearchParams({subject:"theory"}),Math.floor(Date.now()/1000),{activity:true});
  assert.deepEqual(hist,before);
  assert.deepEqual(JSON.parse((await restore.db.prepare("SELECT answers FROM attempts WHERE id=?")
    .bind(interrupted.id).first()).answers),form.answers);
  const orphan=await life.putBody(bucket,uid(),rows);
  const old=new Date(Date.now()-49*3600*1000);
  const opts={db,bucket,writersPaused:true,currentDedicatedPair:true};
  assert.equal((await inspectGeneratedOrphans(opts)).candidates.length,0);
  const aged={...opts,bucket:{
    list:async options=>{const page=await bucket.list(options);
      return {...page,objects:page.objects.map(o=>({key:o.key,etag:o.etag,uploaded:old}))};},
    get:async key=>{const o=await bucket.get(key);
      return {etag:o.etag,size:o.size,uploaded:old,arrayBuffer:()=>o.arrayBuffer()};},
    head:key=>bucket.head(key),delete:key=>bucket.delete(key),
  }};
  const preview=await inspectGeneratedOrphans(aged);
  assert.deepEqual(preview.candidates.map(x=>x.id),[orphan.id]);
  const confirm={...preview.candidates[0],knownAbandoned:true};
  await assert.rejects(removeConfirmedOrphan({...aged,writersPaused:false},confirm));
  await assert.rejects(removeConfirmedOrphan(aged,{...confirm,...b.generated,etag:(await get(b)).etag}));
  await assert.rejects(removeConfirmedOrphan(opts,confirm));
  await assert.rejects(removeConfirmedOrphan(aged,{...confirm,knownAbandoned:false}));
  assert.deepEqual(await removeConfirmedOrphan(aged,confirm),{removed:true});
  assert(await get(b));
  assert.equal((await db.prepare("PRAGMA quick_check").first()).quick_check,"ok");
  assert.equal((await db.prepare("PRAGMA foreign_key_check").all()).results.length,0);
});
