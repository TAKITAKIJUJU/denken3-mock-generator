// Isolated worker, synthetic owner/history/catalog, real D1 compare-and-set.
import test from "node:test";
import assert from "node:assert/strict";
import {createHash,randomUUID,randomBytes} from "node:crypto";
import {mkdtemp,readFile,readdir,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fingerprint} from "./contracts.mjs";
import {paper} from "./phase1-fixture.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {pastAttemptFields,isPastAttempt} from "./past-history.mjs";

test("only real past mode can be discarded; flags, selected B and mere opening are not answers",()=>{
  const plan={edition:{mode:"A"}},row={answers:"{}",flags:'["1"]',selected:"17",version:0,result:null};
  assert.deepEqual(pastAttemptFields(row,plan),{pastAttempt:true,answeredCount:0,canDiscard:true,write_version:0});
  assert.equal(pastAttemptFields({...row,answers:'{"1.1":"1"}'},plan).answeredCount,1);
  assert.equal(pastAttemptFields({...row,answers:"not-json"},plan).canDiscard,false);
  for(const p of [{edition:{mode:"D"},ownerNatural:{form:1}},{edition:{mode:"D"},ownerNatural:{version:"v26"}},
      {...plan,ownerNatural:{}},{...plan,ownerPractice:"practice"},{...plan,generated:{}},{...plan,assembly:{}}]){
    assert.equal(isPastAttempt(p),false);assert.deepEqual(pastAttemptFields(row,p),{});
  }
});
test("worker pin login: unattended open, failed/foreign discard, confirmed discard/replay, grading race and immutable scores",async()=>{
  const dir=await mkdtemp(join(tmpdir(),"discard-synthetic-"));let rt;
  try{
    const cat=await paper(dir,1,"A");cat.personal={purpose:"denken3-owner-only-v1"};cat.pools=[];
    // Emulate owner source admission using synthetic fixtures, never real exam content.
    const members={};
    for(const [i,key] of cat.courses[0].keys.entries()){
      const m=cat.members[key];m.state="owner-personal";m.scope="official-written-educational";
      m.binding.meta.origin.status="official-written";
      const k=await fingerprint(m.binding);members[k]=m;cat.courses[0].keys[i]=k;
    }
    cat.members=members;
    const blob=JSON.stringify(cat),pin=createHash("sha256").update(blob).digest("hex");
    const objects=await Promise.all((await readdir(join(dir,"objects"))).map(async k=>[k,await readFile(join(dir,"objects",k))]));
    rt=await privateRuntime({pin,objects:[[pin,blob],...objects]});
    const api=async(path,data,opts,status=200)=>{const r=await rt.request("/api/"+path,data,opts);assert.equal(r.status,status,path);return r.json();};
    const start=async()=>{const {planId}=await api("plans",{index:0,request:randomUUID()});
      const nonce={planId,request:randomUUID()};return {s:await api("start",nonce),nonce};};
    const find=async id=>(await api("history")).history.find(x=>x.id===id);
    const confirm=(s)=>({id:s.id,confirm:true,write_version:s.write_version});
    const other={cookie:"__Host-cbt_private="+rt.sessionToken+"; __Host-cbt_session="+randomBytes(32).toString("hex")};
    const {s,nonce}=await start();assert.equal((await find(s.id)).answeredCount,0);
    const edit={id:s.id,selected:null,answers:{"1.1":"1"},flags:[],write_version:s.write_version};
    await api("discard",{...confirm(s),confirm:false},undefined,409);
    await api("discard",confirm(s),other,404);
    await api("discard",confirm(s),{cookie:""},401);
    await api("discard",confirm(s),{site:"https://other.invalid"},403);
    const saved=await api("save",edit);assert.equal((await find(s.id)).answeredCount,1);
    assert.equal((await api("session",{id:s.id})).answers["1.1"],"1");
    await api("discard",confirm(s),undefined,409); // stale: another device answered
    const beforeExpos=(await rt.db.prepare("SELECT * FROM question_exposures WHERE attempt=? ORDER BY position").bind(s.id).all()).results;
    const owner=beforeExpos[0].owner,when=Math.floor(Date.now()/1000);
    await rt.db.prepare("INSERT INTO study_intervals VALUES(?,?,?,?,?,?)").bind(owner,"synthetic-proof-interval",s.id,when-1,when,when).run();
    const beforeInterval=(await rt.db.prepare("SELECT * FROM study_intervals WHERE attempt=?").bind(s.id).all()).results;
    const leg=(await rt.db.prepare("SELECT * FROM exposures ORDER BY owner,member").all()).results;
    const cmd={...confirm(s),write_version:saved.write_version};
    await api("discard",cmd);await api("discard",cmd);assert.equal(await find(s.id),undefined);
    await api("session",{id:s.id},undefined,404);await api("save",edit,undefined,404);
    await api("submit",edit,undefined,404);
    assert.notEqual((await rt.request("/api/start",nonce)).status,200);
    assert.equal(await rt.db.prepare("SELECT * FROM attempts WHERE id=?").bind(s.id).first(),null);
    assert.deepEqual((await rt.db.prepare("SELECT * FROM past_discard_exposures WHERE attempt=? ORDER BY position").bind(s.id).all()).results,beforeExpos);
    assert.deepEqual((await rt.db.prepare("SELECT * FROM past_discard_intervals WHERE attempt=?").bind(s.id).all()).results,beforeInterval);
    assert.deepEqual((await rt.db.prepare("SELECT * FROM exposures ORDER BY owner,member").all()).results,leg);
    assert.equal((await rt.db.prepare("SELECT count(*) n FROM past_all_exposures WHERE attempt=?").bind(s.id).first()).n,beforeExpos.length);
    // A source-generation job retains its immutable plan. The ORIGINAL
    // Worker's INSERT OR IGNORE cannot resurrect the session even after rollback.
    assert(await rt.db.prepare("SELECT id FROM plans WHERE id=?").bind(nonce.planId).first());
    await assert.rejects(rt.db.prepare(`INSERT OR IGNORE INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,plan_id)
      SELECT ?,owner,?,'{}',frozen,'old-worker-test',0,1,id FROM plans WHERE id=?`).bind(randomUUID(),randomUUID(),nonce.planId).run());
    await api("discard",{...cmd,write_version:saved.write_version-1},undefined,409);
    assert.equal((await rt.db.prepare("PRAGMA foreign_key_check").all()).results.length,0);
    const {s:graded}=await start();
    const grade=await api("submit",{id:graded.id,selected:"17",answers:{"1.1":"2"},flags:[],write_version:0});
    const immutable=await rt.db.prepare("SELECT * FROM attempts WHERE id=?").bind(graded.id).first();
    await api("discard",{id:graded.id,confirm:true,write_version:grade.write_version},undefined,409);
    assert.deepEqual(await rt.db.prepare("SELECT * FROM attempts WHERE id=?").bind(graded.id).first(),immutable);
    assert.deepEqual((await api("session",{id:graded.id})).result,grade.result);
    assert.equal((await find(graded.id)).canDiscard,false);
    // Both possible serializations: only one terminal state, never a lost score.
    const {s:racing}=await start();const responses=await Promise.all([
      rt.request("/api/submit",{id:racing.id,selected:"17",answers:{"1.1":"4"},flags:[],write_version:0}),
      rt.request("/api/discard",confirm(racing))]);
    assert.equal(responses.filter(r=>r.status===200).length,1);
    const final=await rt.db.prepare("SELECT version,result,snapshot FROM attempts WHERE id=?").bind(racing.id).first();
    if(responses[0].status===200){assert.equal(responses[1].status,409);assert(final.result&&final.snapshot);assert(final.version>0);}
    else {assert([404,409,410].includes(responses[0].status));assert.equal(final,null);assert(await rt.db.prepare("SELECT 1 FROM past_discard_receipts WHERE attempt=?").bind(racing.id).first());}
    const {s:zero,nonce:orphan}=await start();assert.equal((await find(zero.id)).answeredCount,0);
    // Synthetic old/orphan source plan with no generation job or material references.
    await rt.db.prepare("DELETE FROM generation_jobs WHERE owner=? AND plan_id=?").bind(owner,orphan.planId).run();
    await api("discard",confirm(zero));assert.equal(await find(zero.id),undefined);
    assert.equal(await rt.db.prepare("SELECT id FROM plans WHERE id=?").bind(orphan.planId).first(),null);
    assert(await rt.db.prepare("SELECT 1 FROM past_discard_receipts WHERE owner=? AND attempt=? AND plan_id=?")
      .bind(owner,zero.id,orphan.planId).first());
  } finally {if(rt)await rt.close();await rm(dir,{recursive:true,force:true});}
});

test("additive migration on existing rows; explicit discard isolates one session across predecessor rollback",{
  timeout:60000,
},async()=>{
  const dir=await mkdtemp(join(tmpdir(),"discard-rollback-local-"));let rt;
  try{
    const cat=await paper(dir,1,"A");cat.personal={purpose:"denken3-owner-only-v1"};cat.pools=[];
    const members={};for(const [i,key] of cat.courses[0].keys.entries()){
      const m=cat.members[key];m.state="owner-personal";m.scope="official-written-educational";
      m.binding.meta.origin.status="official-written";const k=await fingerprint(m.binding);
      members[k]=m;cat.courses[0].keys[i]=k;
    }cat.members=members;
    const blob=JSON.stringify(cat),pin=createHash("sha256").update(blob).digest("hex");
    const objects=await Promise.all((await readdir(join(dir,"objects"))).map(async k=>[k,await readFile(join(dir,"objects",k))]));
    rt=await privateRuntime({pin,objects:[[pin,blob],...objects],deferPastDiscardMigration:true,enableTestModuleRollback:true});
    const api=async(path,doc,expect=200)=>{const r=await rt.request("/api/"+path,doc);assert.equal(r.status,expect,path);return r.json();};
    const start=async()=>{const {planId}=await api("plans",{index:0,request:randomUUID()});
      const cmd={planId,request:randomUUID()};return {start:await api("start",cmd),cmd};};
    const keep=await start(),discard=await start(),unrelated=await start();
    const finished=await api("submit",{id:keep.start.id,answers:{"1.1":"1"},flags:[],selected:"17",write_version:0});
    const cmd={id:discard.start.id,write_version:0,confirm:true};
    const before=async()=>Object.fromEntries(await Promise.all(["attempts","plans","generation_jobs","question_exposures","study_intervals","exposures"].map(async n=>[n,(await rt.db.prepare("SELECT * FROM "+n+" ORDER BY rowid").all()).results])));
    const stored=await before();
    assert(!(await api("history")).history.find(x=>x.id===discard.start.id).canDiscard);
    await api("discard",cmd,503);assert.deepEqual(await before(),stored);
    const sql=await readFile(new URL("migrations/0010_past_discard_audit.sql",import.meta.url),"utf8");
    await rt.db.batch(sql.split(/;(?!\s*END;)/).map(s=>s.trim()).filter(Boolean).map(s=>rt.db.prepare(s)));
    assert.deepEqual(await before(),stored); // exact existing bytes unchanged on migration
    assert.equal((await api("history")).history.find(x=>x.id===discard.start.id).canDiscard,true);
    await api("discard",cmd);
    const state=await before();
    assert.deepEqual(state.attempts,stored.attempts.filter(a=>a.id!==discard.start.id));
    assert.deepEqual(state.generation_jobs,stored.generation_jobs);
    assert.deepEqual(state.plans,stored.plans); // referenced source plans retained
    assert.deepEqual(state.exposures,stored.exposures);
    assert.deepEqual(state.question_exposures,stored.question_exposures.filter(x=>x.attempt!==discard.start.id));
    const auditCount=(await rt.db.prepare("SELECT COUNT(*) AS n FROM past_discard_exposures WHERE attempt=?").bind(discard.start.id).first()).n;
    assert(auditCount>0);
    // The exact pre-feature bundle is an optional PRIVATE fixture. If installed,
    // hash-verify and switch Miniflare code while retaining the same D1 and R2.
    // No release source or bytes are copied into the repository or test output.
    const file=process.env.DENKEN_PAST_ROLLBACK_MODULES;
    if(file){
      const expected=process.env.DENKEN_PAST_ROLLBACK_SHA256;
      assert.match(expected??"",/^[a-f0-9]{64}$/);
      const raw=await readFile(file);assert.equal(createHash("sha256").update(raw).digest("hex"),expected);
      const modules=JSON.parse(raw);
      assert(!modules["worker.mjs"].includes("discardPastAttempt"));
      await rt.replaceTestModules(modules);
      rt.db=await rt.instance.getD1Database("DB"); // Miniflare invalidates old JS stubs, not DB contents.
      const hist=await api("history");
      assert(hist.history.some(x=>x.id===keep.start.id&&x.result.score===finished.result.score));
      assert(hist.history.some(x=>x.id===unrelated.start.id));assert(!hist.history.some(x=>x.id===discard.start.id));
      await api("session",{id:discard.start.id},404);
      assert.notEqual((await rt.request("/api/start",discard.cmd)).status,200);
    }
    // Old data path has no row to auto-grade, and even an old module with a
    // still-admitted real course cannot insert a new session for the old plan.
    assert.equal((await rt.db.prepare("UPDATE attempts SET version=version+1,result=? WHERE id=? AND result IS NULL")
      .bind(JSON.stringify({score:0}),discard.start.id).run()).meta.changes,0);
    assert.deepEqual(await before(),state);
    assert.equal((await rt.db.prepare("PRAGMA foreign_key_check").all()).results.length,0);
  }finally{if(rt)await rt.close();await rm(dir,{recursive:true,force:true});}
});
