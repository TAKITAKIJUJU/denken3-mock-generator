// Offline operator library only. No HTTP route. Export a single stable
// history identity. Do not include access keys, admission state or official
// source materials. A backup is private and may contain unscored questions.
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {bodyKey,readable,verifyRetired} from "./material-life.mjs";
import {checkedSnapshot} from "./analysis.mjs";
import {fingerprint} from "./contracts.mjs";

const tables=["plans","attempts","exposures","generation_jobs","generation_work","generation_leases",
  "question_exposures","study_intervals","material_life"];
const discardTables=["past_discard_receipts","past_discard_exposures","past_discard_intervals"];
const tablesFor=data=>[...tables,...(Object.hasOwn(data,"instant_members")?["instant_members"]:[]),
  ...(Object.hasOwn(data,"past_discard_receipts")?discardTables:[])];
const schema="denken3-private-history-v1";
const valid=ok=>{if(!ok)throw new RangeError("history transfer stopped");};
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const hash=s=>typeof s==="string" && /^[0-9a-f]{64}$/.test(s);
const primary=db=>db.withSession?db.withSession("first-primary"):db;
async function integrity(db){
  valid((await db.prepare("PRAGMA quick_check").first()).quick_check==="ok");
  valid(!(await db.prepare("PRAGMA foreign_key_check").all()).results.length);
}
async function readTables(db,owner){
  const result={};
  const extra=await db.prepare("SELECT 1 FROM sqlite_master WHERE name='instant_members'").first();
  const found=(await db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name IN ('past_discard_receipts','past_discard_exposures','past_discard_intervals')").all()).results.length;
  valid(found===0||found===discardTables.length);
  for(const name of [...tables,...(extra?["instant_members"]:[]),...(found?discardTables:[])]){
    const rows=[];
    // Preserve history tie-breaks. Limit page size for large frozen plans.
    let last=0;
    for(;;){
      const q=await db.prepare("SELECT rowid AS pos,* FROM "+name+" WHERE owner=? AND rowid>? ORDER BY rowid LIMIT 16")
        .bind(owner,last).all();
      for(const row of q.results){
        valid(row.owner===owner && Number.isSafeInteger(row.pos) && row.pos>last);
        last=row.pos;
        rows.push(row);
      }
      if(q.results.length<16)break;
    }
    result[name]=rows;
  }
  return result;
}
async function validateRows(data){
  valid(data.schema===schema && hash(data.owner));
  const t=data.tables, owner=data.owner;
  for(const name of tablesFor(t))valid(Array.isArray(t[name]) && t[name].every(r=>r.owner===owner));
  valid(discardTables.every(k=>Object.hasOwn(t,k))||discardTables.every(k=>!Object.hasOwn(t,k)));
  const receipts=new Map((t.past_discard_receipts??[]).map(r=>[r.attempt,r]));
  const stoppedPlans=new Set([...receipts.values()].map(r=>r.plan_id));
  valid(receipts.size===(t.past_discard_receipts??[]).length&&
    t.attempts.every(a=>!receipts.has(a.id)&&!stoppedPlans.has(a.plan_id)));
  for(const k of discardTables.slice(1))valid((t[k]??[]).every(row=>receipts.has(row.attempt)));
  const plans=new Map(t.plans.map(p=>[p.id,p]));
  for(const r of t.instant_members??[])valid(plans.has(r.plan_id));
  const life=new Map(t.material_life.map(m=>[m.plan_id,m]));
  const attempts=new Map(t.attempts.filter(a=>a.plan_id).map(a=>[a.plan_id,a]));
  for(const plan of t.plans){
    const g=JSON.parse(plan.frozen).generated;
    const item=life.get(plan.id);
    valid(g ? (g.id===plan.id && item?.digest===g.digest) : !item);
  }
  for(const a of t.attempts) {
    if(a.plan_id)valid(plans.get(a.plan_id)?.frozen===a.plan);
    if(a.snapshot)valid(checkedSnapshot(a,JSON.parse(a.snapshot).subject).planId===a.plan_id);
  }
  let live=0;
  for(const item of life.values()){
    valid(plans.has(item.plan_id) && item.state!=="retiring");
    const key=bodyKey({id:item.plan_id,digest:item.digest});
    const a=attempts.get(item.plan_id);
    if(readable(item)){
      valid(typeof data.bodies[key]==="string" && sha(data.bodies[key])===item.digest);
      live++;
    } else {
      valid(item.state==="removed" && (item.reason==="finished" ? !!a?.snapshot && hash(item.receipt) :
        item.reason==="expired" && !a));
    }
  }
  valid(live===Object.keys(data.bodies).length);
}
export async function backupPersonal({db,bucket,owner,writersPaused}){
  valid(writersPaused===true && hash(owner));
  db=primary(db);
  await integrity(db);
  const data={schema,owner,tables:await readTables(db,owner),bodies:{}};
  for(const m of data.tables.material_life){
    const key=bodyKey({id:m.plan_id,digest:m.digest});
    if(readable(m)){
      const obj=await bucket.get(key);
      valid(obj && obj.size<=2*1024*1024);
      const bytes=Buffer.from(await obj.arrayBuffer());
      valid(sha(bytes)===m.digest);
      data.bodies[key]=bytes.toString("utf8");
    }else {
      valid(m.state==="removed" && !await bucket.head(key));
      await verifyRetired(db,m);
    }
  }
  await validateRows(data);
  valid(await fingerprint(data.tables)===await fingerprint(await readTables(db,owner)));
  const bytes=Buffer.from(JSON.stringify(data));
  return {bytes,seal:sha(bytes),attempts:data.tables.attempts.length,bodies:Object.keys(data.bodies).length};
}

// Restore only to a FRESH, offline DB with migrations 0001 through 0006.
// Load histories before installing 0007's live-start trigger; never disable
// an existing trigger. A failed scratch restore is disposable, not usable.
export async function restorePersonal({db,bucket,owner,writersPaused,target,bytes,externalSeal}){
  valid(target==="fresh-offline" && writersPaused===true && hash(owner) &&
    hash(externalSeal) && sha(bytes)===externalSeal);
  const data=JSON.parse(Buffer.from(bytes).toString("utf8"));
  valid(data.owner===owner);
  await validateRows(data);
  db=primary(db);
  await integrity(db);
  valid(!await db.prepare("SELECT 1 FROM sqlite_master WHERE name='material_life'").first());
  for(const name of [...tables.slice(0,-1),"admission_head"])
    valid(!await db.prepare("SELECT 1 FROM "+name+" LIMIT 1").first());
  valid(!(await bucket.list({prefix:"generated/v1/",limit:1})).objects.length);
  for(const [key,text] of Object.entries(data.bodies)) {
    valid(await bucket.put(key,Buffer.from(text),{onlyIf:{etagDoesNotMatch:"*"},sha256:sha(text)}));
  }
  for(const name of tablesFor(data.tables)){
    if(name==="material_life" || name==="instant_members" || name==="past_discard_receipts"){
      const file=name==="material_life" ? "0007_material_life.sql" : name==="instant_members" ? "0008_instant_members.sql" : "0010_past_discard_audit.sql";
      const migration=await readFile(new URL("./migrations/"+file,import.meta.url),"utf8");
      await db.batch(migration.split(/;(?!\s*END;)/).map(s=>s.trim()).filter(Boolean).map(sql=>db.prepare(sql)));
    }
    const cols=(await db.prepare("PRAGMA table_info("+name+")").all()).results.map(c=>c.name);
    valid(cols.length>0 && cols.every(k=>/^[a-z_][a-z0-9_]*$/.test(k)));
    const insert="INSERT INTO "+name+"(rowid,"+cols.join(",")+") VALUES(?"+",?".repeat(cols.length)+")";
    const rows=data.tables[name];
    for(let i=0;i<rows.length;i+=16){
      await db.batch(rows.slice(i,i+16).map(row=>{
        valid(Object.keys(row).length===cols.length+1 && cols.every(k=>Object.hasOwn(row,k)));
        return db.prepare(insert).bind(row.pos,...cols.map(k=>row[k]));
      }));
    }
  }
  const again=await backupPersonal({db,bucket,owner,writersPaused});
  valid(again.seal===externalSeal);
  return {verified:true,attempts:again.attempts,bodies:again.bodies,seal:again.seal};
}

// Interrupted PUT before a D1 commit: never run a bucket-global TTL. The
// operator must pause all writers, wait for in-flight work to settle and
// verify that the D1/bucket pair is complete and current (not a restore,
// not an account-wide or shared bucket). Report only; no catch-all deletes.
async function absent(db,id){
  const row=await db.prepare(`SELECT EXISTS(SELECT 1 FROM plans WHERE id=?) AS p,
    EXISTS(SELECT 1 FROM attempts WHERE plan_id=?) AS a,
    EXISTS(SELECT 1 FROM material_life WHERE plan_id=?) AS m`).bind(id,id,id).first();
  return row.p===0 && row.a===0 && row.m===0;
}
const oldEnough=obj=>obj?.uploaded instanceof Date && obj.uploaded.valueOf()<=Date.now()-48*3600*1000;
const quiet=options=>valid(options.writersPaused===true && options.currentDedicatedPair===true);
export async function inspectGeneratedOrphans(options){
  quiet(options);
  const db=primary(options.db), bucket=options.bucket;
  const page=await bucket.list({prefix:"generated/v1/",limit:32,...(options.cursor?{cursor:options.cursor}:{})});
  const candidates=[];
  for(const obj of page.objects){
    const match=/^generated\/v1\/([0-9a-f-]{36})\/([0-9a-f]{64})$/.exec(obj.key);
    if(!match || !oldEnough(obj))continue;
    const [,id,digest]=match;
    if(bodyKey({id,digest})!==obj.key || !await absent(db,id))continue;
    candidates.push({id,digest,etag:obj.etag});
  }
  return {candidates,next:page.truncated?page.cursor:null};
}
// Separate exact operator confirmation after reconciling writers' logs and
// backups. A second primary check and matching content are mandatory.
export async function removeConfirmedOrphan(options,confirmed){
  quiet(options);
  valid(confirmed?.knownAbandoned===true && confirmed.etag);
  const key=bodyKey(confirmed),db=primary(options.db),bucket=options.bucket;
  const obj=await bucket.get(key);
  valid(oldEnough(obj) && obj.etag===confirmed.etag && obj.size<=2*1024*1024 &&
    sha(Buffer.from(await obj.arrayBuffer()))===confirmed.digest && await absent(db,confirmed.id));
  await bucket.delete(key);
  valid(!await bucket.head(key));
  return {removed:true};
}
