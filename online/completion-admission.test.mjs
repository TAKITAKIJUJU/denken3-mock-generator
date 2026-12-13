import test from "node:test";
import assert from "node:assert/strict";
import {runtime} from "./test-runtime.mjs";
import {claim,transition} from "./completion-admin.mjs";

const id=()=>crypto.randomUUID();
const code="1".repeat(64);
test("an accepted or leased job from an old catalog can be explicitly superseded once",async t=>{
  const r=await runtime("","",true,{completion:true});
  t.after(()=>r.dispose());
  const cookie=(await r.request("/api/jobs")).headers.get("set-cookie").split(";")[0];
  const api=async (doc,expected=200)=>{
    const res=await r.request("/api/jobs",doc,{cookie});
    assert.equal(res.status,expected);return res.json();
  };
  const doc={kind:"variant",subject:"law",request:id()};
  const a=await api(doc);
  const b=await api({...doc,subject:"power",request:id()});
  const db=await r.db();
  const {owner,catalog}=await db.prepare("SELECT * FROM generation_work WHERE job=?").bind(a.jobId).first();
  const ticket=await claim(db,owner,a.jobId,catalog,code);
  await r.replace(await r.paper(2));
  const reopened=await r.db();
  const stale=(await api()).jobs;
  assert(stale.every(j=>j.stage==="hold" && j.reasonCode==="input_changed" && j.retryable && !j.startable));
  await api(doc,409);
  assert.equal((await reopened.prepare("SELECT stage FROM generation_jobs WHERE id=?").bind(a.jobId).first()).stage,"running");
  const retry={...doc,request:id(),retryOf:a.jobId};
  const [c,d]=await Promise.all([api(retry),api(retry)]);
  assert.deepEqual(c,d);
  assert.equal(c.stage,"accepted");
  assert.equal((await api({...doc,subject:"power",request:id()})).stage,"accepted");
  await assert.rejects(transition(reopened,ticket,"failed","generation_failed"));
  const prior=(await api()).jobs.filter(j=>[a.jobId,b.jobId].includes(j.jobId));
  assert(prior.every(j=>j.stage==="hold" && j.reasonCode==="input_changed"));
  const {catalog:next}=await reopened.prepare("SELECT * FROM generation_work WHERE job=?").bind(c.jobId).first();
  assert.equal(await claim(reopened,owner,c.jobId,next,code),null);
  await reopened.prepare("UPDATE generation_leases SET claimed=claimed-180,expires=expires-180 WHERE lease=?").bind(ticket.lease).run();
  assert(await claim(reopened,owner,c.jobId,next,code));
});

import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {paper} from "./phase1-fixture.mjs";
import {canonicalBytes,components,fingerprint,releaseStatement} from "./contracts.mjs";
import {importSignedEdition} from "./completion-import.mjs";
import {headKey} from "./completion-admission.mjs";
import {immutableReceipt,readAuthority} from "./completion-authority.mjs";
import {completionHandler} from "./completion-entry.mjs";

test("synthetic signed import: immutable staging, live Registry pins, generation, revoke and score retention",async t=>{
  const r=await runtime("","",true,{completion:true});
  const dir=await mkdtemp(join(tmpdir(),"isolated-admission-"));
  t.after(async()=>{await r.dispose();await rm(dir,{recursive:true,force:true});});
  // Only this test issuer has a private key. These decisions have no effect
  // outside the synthetic fixture or on the separately tested real Registry.
  const keys=await crypto.subtle.generateKey("Ed25519",true,["sign","verify"]);
  const spki=Buffer.from(await crypto.subtle.exportKey("spki",keys.publicKey)).toString("base64");
  const trustPem="-----BEGIN PUBLIC KEY-----\n"+spki+"\n-----END PUBLIC KEY-----";
  const sign=async obj=>Buffer.from(await crypto.subtle.sign("Ed25519",keys.privateKey,canonicalBytes(obj))).toString("hex");
  const seal=async statement=>({statement,signature:await sign(statement)});
  const now=Math.floor(Date.now()/1000);
  const fixture=async (revision,alter=()=>{},review="fixture")=>{
    const b=await paper(dir,revision);
    const independent=[];
    for (const key of b.courses[0].keys) {
      const m=b.members[key],h=m.versions;
      m.state="approved";
      m.audit={checkerVersion:"3",candidateRef:{id:m.binding.meta.id,revision},
        candidateSha256:await fingerprint([key,"test"]),dependencySha256:await fingerprint([key,"deps"]),
        localHashes:h,auditInputHash:await fingerprint(["3",h.body,h.figures])};
      for (const c of components) {
        Object.assign(m.rights[c],{decision:"approved",sourceHash:h[c]});
        Object.assign(m.specialist[c],{decision:"approved",sourceHash:h[c],reviewSha256:await fingerprint([key,review])});
      }
      independent.push([key,structuredClone(m.audit),m.specialist.body.reviewSha256]);
    }
    const registry=await fingerprint(independent);
    alter(b.members[b.courses[0].keys[0]]);
    b.release={purpose:"denken3-schema2-release-v1",signature:await sign(releaseStatement(b))};
    const catalog=await fingerprint(b),edition=await fingerprint(b.courses[0]);
    const loadBytes=key=>key===catalog ? canonicalBytes(b) : readFile(join(dir,"objects",key));
    const receipt=await seal({purpose:"denken3-isolated-fixed-d-v1",generation:1,previous:null,
      state:"prepared",expires:now+3600,registry,catalog,edition,withdrawn:[]});
    return {isolated:true,receipt,loadBytes,registry,trustPem};
  };
  const initial=await fixture(1), s1=initial.receipt.statement;
  const checkpoint={generation:1,digest:await fingerprint(initial.receipt)};
  const prepare=async source=>importSignedEdition({bucket:await r.bucket(),db:await r.db(),checkpoint,...source});
  const valid=await prepare(initial);
  assert.deepEqual(valid,{catalog:s1.catalog,generation:1,state:"prepared",delivery:"HOLD"});
  assert.deepEqual(await prepare(initial),valid);
  await r.replace(valid.catalog,{releaseTrust:trustPem,admissionCheckpoint:checkpoint});
  const cookie=(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const api=async(path,doc,status=200)=>{
    const res=await r.request("/api/"+path,doc,{cookie});
    assert.equal(res.status,status,path); return res.json();
  };
  const plan=await api("plans",{index:0,request:id()});
  const waiting=await api("plans",{index:0,request:id()});
  const start=await api("start",{planId:plan.planId,request:id()});
  assert(!/correct|rationales|registry|reviewSha256/.test(JSON.stringify(start)));
  const result=await api("submit",{id:start.id,answers:{"1.1":"1"},selected:"17",flags:[],write_version:0});
  assert.equal(result.result.score,5);
  const next=async input=>({...input,receipt:await seal({...input.receipt.statement,generation:2,
    previous:await fingerprint(initial.receipt)})});
  const candidate=await next(await fixture(2)), s2=candidate.receipt.statement;
  for (const options of [{isolated:false},{registry:code},{trustPem:"wrong"},
      {receipt:await seal({...s2,expires:now-1})},{receipt:await seal({...s2,previous:null})},
      {receipt:await seal({...s2,generation:3})},{receipt:await seal({...s2,edition:s1.edition})},
      {receipt:{...candidate.receipt,signature:"0".repeat(128)}},
      {loadBytes:async()=>new Uint8Array()}]) await assert.rejects(prepare({...candidate,...options}));
  for (const alter of [m=>m.audit.dependencySha256=code,m=>m.audit.auditInputHash=code,
      m=>m.audit.candidateRef.revision++,m=>m.specialist.scoring.decision="pending",
      m=>m.rights.figures.decision="revoked",m=>m.versions.explanation=code])
    await assert.rejects(prepare(await next(await fixture(2,alter))));
  const bucket=await r.bucket();
  let writes=0;
  const failing={get:key=>bucket.get(key),put:(...args)=>{
    if (++writes===3) throw new Error("fixture interruption");
    return bucket.put(...args);
  }};
  await assert.rejects(prepare({...candidate,bucket:failing}),/isolated admission unavailable/);
  assert.equal(writes,3);
  assert.equal((await api("session",{id:start.id})).result.score,5);
  assert.equal((await api("jobs")).jobs.find(j=>j.jobId===waiting.jobId).startable,true);
  const revoke=await next(initial);
  revoke.receipt=await seal({...revoke.receipt.statement,state:"revoked",withdrawn:[s1.edition,s1.registry]});
  // Both operators observed generation 1. The revocation wins after the
  // other operator already staged and re-read every immutable byte.
  let raced=false;
  const late={get:key=>bucket.get(key),put:async (key,...args)=>{
    if (key.startsWith("isolated/admission/receipts/")) {
      assert.equal((await prepare(revoke)).state,"revoked");
      raced=true;
    }
    return bucket.put(key,...args);
  }};
  await assert.rejects(prepare({...candidate,bucket:late}));
  assert(raced);
  assert.deepEqual(await prepare(revoke),await prepare(revoke));
  await assert.rejects(prepare(initial));
  await assert.rejects(prepare(candidate));
  assert.equal((await api("jobs")).jobs.find(j=>j.jobId===waiting.jobId).stage,"hold");
  await api("start",{planId:waiting.planId,request:id()},409);
  await api("session",{id:start.id},409);
  const history=await api("history");
  assert.equal(history.history[0].available,false);
  assert.equal(history.history[0].result.score,5);
  const gen3=await seal({...s2,generation:3,withdrawn:[s1.edition,s1.registry],previous:await fingerprint(revoke.receipt)});
  await assert.rejects(prepare({...initial,receipt:await seal({...s1,generation:3,previous:gen3.statement.previous})}));
  await prepare({...candidate,receipt:gen3});
  const previous=await fingerprint(gen3);
  for (const withdrawn of [[],[s1.edition,s1.registry]]) {
    const rollback=await seal({...s1,generation:4,previous,withdrawn});
    await assert.rejects(prepare({...initial,receipt:rollback}));
  }
  const reissued=await fixture(1,()=>{},"second-review");
  assert.equal(reissued.receipt.statement.edition,s1.edition);
  assert.notEqual(reissued.registry,s1.registry);
  await assert.rejects(prepare({...reissued,receipt:await seal({...reissued.receipt.statement,
    generation:4,previous,withdrawn:gen3.statement.withdrawn})}));
  await r.replace(s2.catalog,{releaseTrust:trustPem,admissionCheckpoint:checkpoint});
  const last=await api("plans",{index:0,request:id()});
  const bucket3=await r.bucket();
  const expired=await seal({...gen3.statement,expires:now-1});
  const db = await r.db();
  const baseCounts = async () => (await db.batch(["attempts","question_exposures"].map(table =>
    db.prepare("SELECT count(*) AS n FROM "+table)))).map(({results})=>results[0].n);
  const before = await baseCounts();
  const lateWithdrawal = await seal({...gen3.statement,generation:4,state:"revoked",
    previous:await fingerprint(gen3),withdrawn:[...gen3.statement.withdrawn,s2.edition,s2.registry]});
  const withdraw = () => prepare({...candidate,receipt:lateWithdrawal,bucket:bucket3});
  // Workerd implements toHex; Node 24 may keep it behind a flag.
  if (!Uint8Array.prototype.toHex) {
    Object.defineProperty(Uint8Array.prototype,"toHex",{
      configurable:true,value() { return Buffer.from(this).toString("hex"); },
    });
    t.after(()=>delete Uint8Array.prototype.toHex);
  }
  const database = {withSession:()=>db};
  const handler = completionHandler("","");
  const fetch = (bank, database, doc, operation="start") => handler.fetch(new Request(
    "https://fixture.invalid/api/"+operation,{method:"POST",headers:{cookie,
      origin:"https://fixture.invalid","content-type":"application/json"},body:JSON.stringify(doc)}),{
    HOST:"fixture.invalid",ISOLATED:"yes",CATALOG:s2.catalog,RELEASE_TRUST:trustPem,
    ADMISSION_CHECKPOINT:JSON.stringify(checkpoint),
    BANK:bank,DB:database,API_LIMIT:{limit:()=>({success:true})},START_LIMIT:{limit:()=>({success:true})},
  });
  let withdrawal;
  const startDoc = {planId:last.planId,request:id()};
  const afterRead = {get:async key=>{
    const object = await bucket3.get(key);
    if (key.startsWith("cbt/v1/") && key !== "cbt/v1/"+s2.catalog) await (withdrawal ??= withdraw());
    return object;
  }};
  const denied = await fetch(afterRead,database,startDoc);
  assert.equal((await withdrawal).state,"revoked");
  assert.equal(denied.status,409);
  assert.deepEqual(await baseCounts(),before);

  // Isolated fixture reset for a second ordering; not a recovery procedure.
  const publishFixtureHead=async receipt=>{
    const digest=await fingerprint(receipt);
    await immutableReceipt(bucket3,receipt,digest,trustPem);
    const {generation,catalog,state,expires}=receipt.statement;
    await db.prepare("UPDATE admission_head SET generation=?,digest=?,catalog=?,state=?,expires=? WHERE singleton=1")
      .bind(generation,digest,catalog,state,expires).run();
  };
  await publishFixtureHead(gen3);
  const atWrite = {withSession:()=>({prepare:sql=>db.prepare(sql),batch:async statements=>{
      assert.equal((await withdraw()).state,"revoked");
      return db.batch(statements);
    }})};
  const noDelivery = await fetch(bucket3,atWrite,startDoc);
  assert.equal(noDelivery.status,409);
  assert.deepEqual(Object.keys(await noDelivery.json()),["error"]);
  assert.deepEqual(await baseCounts(),before);
  assert.equal(await db.prepare("SELECT id FROM attempts WHERE nonce=?").bind(startDoc.request).first(),null);

  // A legitimate start linearized first is retained, but its material and
  // subsequent resume are withheld once the withdrawal has committed.
  await publishFixtureHead(gen3);
  const atCommit={withSession:()=>({prepare:sql=>db.prepare(sql),batch:async statements=>{
    const result=await db.batch(statements);
    assert.equal((await withdraw()).state,"revoked");
    return result;
  }})};
  const committed = await fetch(bucket3,atCommit,startDoc);
  assert.equal(committed.status,409);
  assert.deepEqual(Object.keys(await committed.json()),["error"]);
  const [attempts,exposures] = await baseCounts();
  assert.equal(attempts,before[0]+1);
  assert(exposures>before[1]);
  const recorded=await db.prepare("SELECT id FROM attempts WHERE nonce=?").bind(startDoc.request).first();
  await api("session",{id:recorded.id},409);

  await publishFixtureHead(expired);
  await api("start",{planId:last.planId,request:id()},409);
  assert.equal((await api("history")).history.find(row=>row.id===start.id).result.score,5);
  assert.equal((await db.prepare("SELECT count(*) n FROM attempts").first()).n,2);

  // Seed a signed synthetic history with 15 withdrawals to test the limit
  // through the importer without replaying unrelated package copies.
  const older = await Promise.all(Array.from({length:28},(_,i)=>fingerprint(["withdrawn-fixture",i])));
  const almostFull = await seal({...gen3.statement,generation:31,withdrawn:[...older,...gen3.statement.withdrawn]});
  await publishFixtureHead(almostFull);
  const full = await seal({...lateWithdrawal.statement,generation:32,
    previous:await fingerprint(almostFull),withdrawn:[...older,...lateWithdrawal.statement.withdrawn]});
  assert.equal((await prepare({...candidate,receipt:full})).state,"revoked");
  const other = await fixture(3);
  const overflow = await seal({...other.receipt.statement,generation:33,
    previous:await fingerprint(full),withdrawn:full.statement.withdrawn});
  await assert.rejects(prepare({...other,receipt:overflow}),/isolated admission unavailable/);
  assert.deepEqual((await readAuthority(db,bucket3,trustPem,checkpoint)).receipt,full);
  assert.equal(await bucket3.get(headKey),null);

  // A signed but old D1 snapshot is rejected against an independent checkpoint.
  await assert.rejects(readAuthority(db,bucket3,trustPem,{generation:33,digest:code}));
  await assert.rejects(readAuthority(db,bucket3,trustPem,{generation:32,digest:code}));
  const evidence="isolated/admission/receipts/"+await fingerprint(full);
  const saved=await (await bucket3.get(evidence)).arrayBuffer();
  await bucket3.delete(evidence);
  await assert.rejects(readAuthority(db,bucket3,trustPem,checkpoint));
  await bucket3.put(evidence,saved);

  // A clean D1 migrates exactly the explicitly pinned legacy snapshot.
  // Seed only the fixture's original, valid objects; migrate via the actual importer.
  const migration=await runtime("","",true,{completion:true});
  t.after(()=>migration.dispose());
  const migrationDb=await migration.db(), migrationBucket=await migration.bucket();
  const originalCatalog=JSON.parse(new TextDecoder().decode(await initial.loadBytes(s1.catalog)));
  for (const key of [s1.catalog,...Object.values(originalCatalog.members).map(m=>m.binding.object)]) {
    const object=await (await r.bucket()).get("cbt/v1/"+key);
    assert(object);
    await migrationBucket.put("cbt/v1/"+key,await object.arrayBuffer());
  }
  await migrationBucket.put(headKey,canonicalBytes(initial.receipt));
  const migrating={...initial,db:migrationDb,bucket:migrationBucket,checkpoint};
  await assert.rejects(importSignedEdition(migrating));
  await assert.rejects(importSignedEdition({...migrating,migrateLegacy:true,checkpoint:{...checkpoint,digest:code}}));
  assert.equal(await readAuthority(migrationDb,migrationBucket,trustPem,checkpoint),null);
  assert.deepEqual(await importSignedEdition({...migrating,migrateLegacy:true}),valid);
  assert.deepEqual(await importSignedEdition(migrating),valid);
});
