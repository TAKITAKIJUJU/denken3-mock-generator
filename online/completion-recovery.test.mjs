import {createHash} from "node:crypto";
import {pastPresentationPrefix} from "./past-presentation.mjs";
import {test} from "node:test";
import assert from "node:assert/strict";
import {runtime} from "./test-runtime.mjs";
import {signedTestBank,multiFixture} from "./completion-multi-fixture.mjs";
import {importSignedEdition} from "./completion-import.mjs";
import {fingerprint} from "./contracts.mjs";
import {sealIsolatedPair,verifyIsolatedRestore} from "./completion-recovery.mjs";

// Only synthetic fixtures between independent temporary runtimes. Never an
// operator restore command. Preserve implicit rowid and recreate schema using
// the migration files, not SQL extracted from a backup.
async function copySynthetic(from,to) {
  for (const name of ["plans","attempts","exposures","generation_jobs","generation_work",
    "generation_leases","question_exposures","study_intervals","admission_head","private_study_head",
    "past_discard_receipts","past_discard_exposures","past_discard_intervals"]) {
    const rows=(await from.db.prepare("SELECT rowid AS rowid,* FROM "+name+" ORDER BY rowid").all()).results;
    if (!rows.length) continue;
    const cols=Object.keys(rows[0]).filter(k=>!["admission_head","private_study_head"].includes(name) || k!=="rowid");
    assert(cols.every(k=>/^[a-z_][a-z0-9_]*$/.test(k)));
    const sql="INSERT INTO "+name+"("+cols.join(",")+") VALUES("+cols.map(()=>"?").join(",")+")";
    await to.db.batch(rows.map(row=>to.db.prepare(sql).bind(...cols.map(k=>row[k]))));
  }
  const page=await from.bucket.list();
  assert(!page.truncated);
  for (const {key} of page.objects)
    await to.bucket.put(key,await (await from.bucket.get(key)).arrayBuffer());
}

test("quiesced D1 + R2 isolated restore checks the external checkpoint, content and owners; never releases",async t=>{
  const start=async()=>{
    const r=await runtime("","",false,{completion:true});
    t.after(()=>r.dispose());
    return r;
  };
  const r=await start();
  const input=await signedTestBank();
  const course=input.bank.courses[0];
  const fixture=await multiFixture({...input.bank,courses:[course],pools:[],enemies:[],
    members:Object.fromEntries(course.keys.map(k=>[k,input.bank.members[k]]))},input);
  const {trustPem,registry,checkpoint,receipt:{statement:s}}=fixture;
  await importSignedEdition({...fixture,db:await r.db(),bucket:await r.bucket()});
  const config={releaseTrust:trustPem,admissionCheckpoint:checkpoint};
  await r.replace(s.catalog,config);
  const options=async env=>({isolated:true,writersPaused:true,db:await env.db(),
    bucket:await env.bucket(),trustPem,registry,checkpoint});
  const fresh=async env=>(await env.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  let cookie=await fresh(r),serial=0;
  const nonce=()=>"restore-example-"+String(++serial).padStart(6,"0");
  async function call(env,path,body,status=200) {
    const res=await env.request("/api/"+path,body,{cookie,ip:"192.0.2."+(30+ ++serial)});
    assert.equal(res.status,status,path);
    return res.json();
  }
  async function open() {
    const {planId}=await call(r,"plans",{index:0,request:nonce()});
    return call(r,"start",{planId,request:nonce()});
  }
  const a=await open();
  const values={selected:"17",answers:{},flags:["1"],write_version:0};
  const graded=await call(r,"submit",{...values,id:a.id});
  const b=await open();
  const saved=await call(r,"save",{...values,id:b.id});
  const {code}=await call(r,"recovery-code",{});
  const source=await options(r);
  const {db}=source;
  await db.prepare("INSERT INTO study_intervals SELECT owner,?,id,started,started+1,started+1 FROM attempts WHERE id=?")
    .bind(nonce(),a.id).run();
  await db.prepare("INSERT INTO private_study_head VALUES(1,?,?,1,?)")
    .bind(s.catalog,"0".repeat(64),JSON.stringify(["a".repeat(64)])).run();
  // Synthetic 0010 state only. Copy and hash actual rows, not just table names.
  const prefix=pastPresentationPrefix, overlay='{"fixture":"restore"}';
  const key=prefix+createHash("sha256").update(overlay).digest("hex");
  await source.bucket.put(key,overlay);
  await db.batch([
    db.prepare("INSERT INTO past_discard_receipts VALUES('synthetic-owner','d-a','d-p','d-n',0,'d-op',7)"),
    db.prepare("INSERT INTO past_discard_exposures VALUES('synthetic-owner','d-a',1,'m','f',null,0,0,null,6,null)"),
    db.prepare("INSERT INTO past_discard_intervals VALUES('synthetic-owner','d-t','d-a',3,4,5)"),
  ]);
  const seal=await sealIsolatedPair(source);
  assert.equal(seal.delivery,"HOLD");
  assert.equal(seal.rows.attempts,2);
  assert.equal(seal.rows.study_intervals,1);
  assert.equal(seal.rows.private_study_head,1);
  for(const t of ["past_discard_receipts","past_discard_exposures","past_discard_intervals"])
    assert.equal(seal.rows[t],1);
  assert(seal.rows.question_exposures>32); // cross the keyset page boundary
  assert.deepEqual(Object.keys(seal).sort(),["bytes","delivery","digest","generation","objects","rows","schema"]);
  const restored=await start();
  const target=await options(restored);
  await copySynthetic(source,target);
  const verify=(changes={})=>verifyIsolatedRestore({...target,...changes},seal);
  const hold={name:"RangeError",message:"isolated recovery unavailable"};
  assert.deepEqual(await verify(),{matched:true,delivery:"HOLD"});
  // Equal counts and an unchanged receipt cannot mask an edited exposure row.
  await target.db.prepare("UPDATE past_discard_exposures SET prior_family=1").run();
  await assert.rejects(verify(),hold);
  await target.db.prepare("UPDATE past_discard_exposures SET prior_family=0").run();
  await target.bucket.put(key,overlay.replace("restore","changed"));
  await assert.rejects(sealIsolatedPair(target),hold); // wrong exact CAS key even without external seal
  await target.bucket.delete(key);
  await assert.rejects(verify(),hold); // missing object, regardless of current exam selection
  await target.bucket.put(key,overlay);
  await assert.rejects(verify({isolated:false}),hold);
  await assert.rejects(verify({writersPaused:false}),hold);
  await assert.rejects(verify({registry:{}}),hold);
  await assert.rejects(verify({trustPem:""}),hold);
  // Equal counts and still-valid head, but interrupted state no longer matches.
  await target.db.prepare("UPDATE attempts SET version=version+1 WHERE id=?").bind(b.id).run();
  await assert.rejects(verify(),hold);
  await target.db.prepare("UPDATE attempts SET version=version-1 WHERE id=?").bind(b.id).run();
  const object="cbt/v1/"+s.catalog;
  const original=await (await target.bucket.get(object)).arrayBuffer();
  await target.bucket.delete(object);
  await assert.rejects(verify(),hold);
  await target.bucket.put(object,original);
  await restored.replace(s.catalog,config);
  cookie=await fresh(restored);
  await call(restored,"session",{id:b.id},404);
  assert.equal((await call(restored,"history")).history.length,0);
  const response=await restored.request("/api/recover",{code},{cookie,ip:"192.0.2.110"});
  assert.equal(response.status,200);
  cookie=response.headers.get("set-cookie").split(";")[0];
  const resumed=await call(restored,"session",{id:b.id});
  assert.equal(resumed.write_version,saved.write_version);
  assert.deepEqual(resumed.flags,values.flags);
  assert.equal(resumed.result,null);
  const history=(await call(restored,"history")).history;
  assert.equal(history.length,2);
  assert.equal(history.find(row=>row.id===a.id).result.score,graded.result.score);
  const changed = await options(restored);
  await changed.db.prepare("UPDATE private_study_head SET generation=generation+1,withdrawals=json_insert(withdrawals,'$[#]',?) WHERE id=1")
    .bind("b".repeat(64)).run();
  await assert.rejects(verifyIsolatedRestore(changed,seal),hold);
  // A later withdrawal is an external rollback fence, even for an intact pair.
  const withdrawn=await fixture.issuer.seal({...s,state:"revoked",withdrawn:[s.edition,s.registry],
    generation:2,previous:checkpoint.digest});
  await importSignedEdition({...source,receipt:withdrawn});
  const newer={generation:2,digest:await fingerprint(withdrawn)};
  await assert.rejects(verifyIsolatedRestore({...await options(restored),checkpoint:newer},seal),hold);
  await assert.rejects(sealIsolatedPair({...source,checkpoint:newer}),hold);
  await assert.rejects(sealIsolatedPair(source),hold);
  await changed.db.prepare("DROP TABLE past_discard_intervals").run(); // synthetic copy only
  await assert.rejects(sealIsolatedPair(changed),hold); // partial 0010, not legacy schema
});
