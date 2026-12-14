// Mount only inside the owner's authenticated application. R2 keys are
// computed from trusted IDs: NEVER accept a path from the browser, and
// NEVER delete an official/source, signed, fixed, recipe or shared object.
import {checkedSnapshot} from "./analysis.mjs";
import {fingerprint,versions,components} from "./contracts.mjs";
import {snapshot,studyMode} from "./plans.mjs";

const guard=ok=>{ if(!ok) throw new RangeError("material unavailable"); };
const idOK=x=>typeof x==="string" && /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/.test(x);
const digestOK=x=>typeof x==="string" && /^[0-9a-f]{64}$/.test(x);
const maxSize=2*1024*1024;
const live=s=>s==="active" || s==="pinned";
const hex=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),n=>n.toString(16).padStart(2,"0")).join("");
export function bodyKey({id,digest}) {
  guard(idOK(id) && digestOK(digest));
  return "generated/v1/"+id+"/"+digest;
}
export async function putBody(bucket,id,rows) {
  guard(Array.isArray(rows) && rows.length>0 && rows.length<=64);
  const bytes=new TextEncoder().encode(JSON.stringify({rows}));
  guard(bytes.byteLength<=maxSize);
  const descriptor={id,digest:await hex(bytes)};
  const saved=await bucket.put(bodyKey(descriptor),bytes,
    {sha256:descriptor.digest,onlyIf:{etagDoesNotMatch:"*"}});
  guard(saved && saved.size===bytes.byteLength);
  return descriptor;
}

// Same batch as INSERT OR IGNORE INTO plans. A losing nonce cannot cross-link
// the winner's material. Frozen plans contain versioned metadata, not bodies.
export function registerLife(db,owner,plan) {
  const {id,digest}=plan.generated;
  bodyKey({id,digest});
  return db.prepare(`INSERT INTO material_life(plan_id,owner,digest,unstarted_until,changed)
    SELECT id,owner,?,created+86400,created FROM plans WHERE owner=? AND id=?
      AND json_extract(frozen,'$.generated.id')=id AND json_extract(frozen,'$.generated.digest')=?`)
    .bind(digest,owner,id,digest);
}

// Only use after a known duplicate nonce with a different, server-issued ID.
// An ambiguous D1 commit must not be handled by an unconditional bucket delete.
export async function dropUnused(db,bucket,owner,descriptor) {
  const key=bodyKey(descriptor);
  guard(owner && !await db.prepare("SELECT 1 FROM plans WHERE id=?").bind(descriptor.id).first());
  await bucket.delete(key);
}
async function readRows(bucket,descriptor) {
  const obj=await bucket.get(bodyKey(descriptor));
  guard(obj && obj.size>0 && obj.size<=maxSize);
  const bytes=await obj.arrayBuffer();
  guard(await hex(bytes)===descriptor.digest);
  const {rows}=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
  guard(Array.isArray(rows) && rows.length>0 && rows.length<=64);
  return rows;
}
export async function loadBody(db,bucket,owner,plan) {
  const {id,digest}=plan.generated;
  bodyKey({id,digest});
  const ok=await db.prepare(`SELECT 1 FROM material_life m WHERE m.plan_id=? AND m.owner=?
    AND m.digest=? AND m.state IN ('active','pinned') AND
      (m.unstarted_until>unixepoch() OR EXISTS(SELECT 1 FROM attempts WHERE plan_id=m.plan_id AND owner=m.owner))`)
    .bind(id,owner,digest).first();
  guard(ok);
  const rows=await readRows(bucket,plan.generated);
  guard(plan.entries.length===rows.length);
  if(plan.generated.kind==="bank-practice"){
    // Retention operates on the generated pointer only. The separately
    // backed up, shared bank object cannot be removed through this path.
    const usage=plan.generated.empirical?.usage;
    const grants=Array.isArray(usage)?usage:[usage];
    guard(rows.length===grants.length&&(Array.isArray(usage)?
      plan.edition.mode==="F"&&[3,4,5].includes(rows.length)&&grants.every(g=>g?.setApproved===true):rows.length===1));
    const loaded=[];
    for(const [i,pointer] of rows.entries()){
      const g=grants[i],e=plan.entries[i];
      guard(digestOK(g?.digest)&&pointer?.bankPacket===g.digest);
      const obj=await bucket.get("cbt/v1/"+g.digest);
      guard(obj&&obj.size>0&&obj.size<=524288);
      const bytes=await obj.arrayBuffer();
      guard(await hex(bytes)===g.digest);
      const {row,meta}=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
      const expected=await versions(row,plan.edition.rules);
      guard(meta.id===g.id&&row.number===g.number&&
        await fingerprint(meta)===await fingerprint(e.binding.meta)&&
        components.every(k=>expected[k]===g.versions[k]&&expected[k]===e.versions[k])&&
        JSON.stringify(row.parts.map(p=>p.choices.map(c=>c.id)))===JSON.stringify(e.order));
      loaded.push(row);
    }
    return loaded;
  }
  guard(rows.every(r=>!r?.bankPacket));
  return rows;
}

// A single indexed read per visible page, not one D1 roundtrip per attempt.
export async function states(db,owner,plans) {
  const ids=plans.filter(p=>p?.generated).map(p=>p.generated.id);
  if(!ids.length)return new Map();
  const {results}=await db.prepare(`SELECT plan_id,state,revision FROM material_life WHERE owner=?
    AND plan_id IN (SELECT value FROM json_each(?))`).bind(owner,JSON.stringify(ids)).all();
  return new Map(results.map(({plan_id,state,revision})=>[plan_id,{state,revision}]));
}
export const readable=status=>Boolean(status && live(status.state));

async function readRecord(db,owner,planId) {
  const [a,e,i]=await db.batch([
    db.prepare(`SELECT a.id,a.owner,a.plan_id,a.started,a.deadline,a.version,a.selected,a.answers,a.flags,
      a.result,a.snapshot,a.plan FROM attempts a JOIN plans p ON p.id=a.plan_id AND p.owner=a.owner
      WHERE a.owner=? AND a.plan_id=? AND a.plan=p.frozen AND a.result IS NOT NULL AND a.snapshot IS NOT NULL`)
      .bind(owner,planId),
    db.prepare(`SELECT q.position,q.member,q.family,q.source,q.prior_member,q.prior_family,q.prior_source,q.exposed,q.viewed
      FROM question_exposures q JOIN attempts a ON a.owner=q.owner AND a.id=q.attempt
      WHERE a.owner=? AND a.plan_id=? ORDER BY q.position`).bind(owner,planId),
    db.prepare(`SELECT i.token,i.t0,i.t1,i.received FROM study_intervals i JOIN attempts a ON a.owner=i.owner AND a.id=i.attempt
      WHERE a.owner=? AND a.plan_id=? ORDER BY i.t0,i.t1,i.token`).bind(owner,planId)
  ]);
  guard(a.results.length===1);
  const row=a.results[0];
  return {row,events:e.results,receipt:await fingerprint([row,e.results,i.results])};
}

// Before advancing into deletion: re-read the committed grade, reconstruct
// it from the hash-pinned R2 material and re-project every immutable field.
async function verifyGrade(db,bucket,item) {
  const {row,events,receipt}=await readRecord(db,item.owner,item.plan_id);
  const plan=JSON.parse(row.plan);
  guard(row.id===item.attempt && row.version>0 && plan.generated?.id===item.plan_id &&
    plan.generated.digest===item.digest && ["C","D","E","F","B"].includes(studyMode(plan)));
  const subject=plan.edition.rules.profile?.subject ?? plan.edition.rules.subject;
  const s=checkedSnapshot(row,subject), answers=JSON.parse(row.answers);
  guard(Number.isSafeInteger(s.finished) && s.finished>=row.started && s.finished<=row.deadline &&
    s.planId===item.plan_id && s.mode===studyMode(plan) && s.selected===row.selected);
  const rows=await loadBody(db,bucket,item.owner,plan);
  guard(rows.length===events.length);
  const result={score:0,maximum:0,unanswered:0}, keys={}, slots=new Set();
  let alternative=null,chosen=false;
  const questions=rows.map((q,j)=>{
    const entry=plan.entries[j],event=events[j];
    guard(event.position===j+1 && entry.id===event.member && entry.family===event.family &&
      (entry.source??null)===event.source && entry.order.length===q.parts.length);
    const number=q.number || String(j+1), optional=plan.choices.includes(j);
    const use=!optional || row.selected===number;
    if(optional && row.selected===number)chosen=true;
    const parts=q.parts.map((p,k)=>{
      const slot=(j+1)+"."+(k+1), value=answers[slot];
      guard(Number.isInteger(p.correct) && p.correct>0 && p.correct<=5 &&
        JSON.stringify(p.choices.map(c=>c.id))===JSON.stringify(entry.order[k]));
      keys[slot]={correct:p.correct};
      if(use) {
        slots.add(slot);
        if(value==null)result.unanswered++;
        else guard(typeof value==="string" && /^[1-5]$/.test(value));
        if(value===String(p.correct)) result.score+=p.points;
        result.maximum+=p.points;
      }
      return {slot,points:p.points};
    });
    if(optional && !alternative)alternative=parts;
    return {number,optional,parts};
  });
  if(alternative && row.selected===null){
    result.unselected=alternative.length;
    result.maximum+=alternative.reduce((n,p)=>n+p.points,0);
  } else guard(row.selected===null || chosen);
  guard(Object.keys(answers).every(k=>slots.has(k)) && result.maximum===plan.maximum &&
    await fingerprint(result)===await fingerprint(JSON.parse(row.result)));
  const expected=await snapshot(db,row,plan,{questions},keys,answers,row.selected,result,s.finished);
  guard(await fingerprint(JSON.parse(expected))===await fingerprint(s));
  return {row,receipt};
}

export async function verifyRetired(db,item) {
  guard(item.state==="retiring" || item.state==="removed");
  // Recheck the durable evidence after committing the intent and on retry.
  // A restored or inconsistent history must not cause a fresh deletion.
  if(item.reason==="finished") {
    guard(digestOK(item.receipt) && (await readRecord(db,item.owner,item.plan_id)).receipt===item.receipt);
  } else {
    guard(item.reason==="expired" && !await db.prepare("SELECT 1 FROM attempts WHERE plan_id=?").bind(item.plan_id).first());
  }
}

async function retire(db,bucket,item) {
  guard(item.state==="retiring");
  const key=bodyKey({id:item.plan_id,digest:item.digest});
  await verifyRetired(db,item);
  await bucket.delete(key);
  guard(await bucket.head(key)===null);
  const out=await db.prepare(`UPDATE material_life SET state='removed',revision=revision+1,changed=unixepoch()
    WHERE owner=? AND plan_id=? AND state='retiring' AND revision=? AND digest=?`)
    .bind(item.owner,item.plan_id,item.revision,item.digest).run();
  if(!out.meta.changes)guard((await db.prepare(`SELECT state FROM material_life WHERE owner=? AND plan_id=?`)
    .bind(item.owner,item.plan_id).first())?.state==="removed");
  return {state:"removed",revision:item.revision+1};
}

// No scheduler or scans of the entire bank. Expire only UNSTARTED plans;
// retry interrupted tombstones. Every call is owner-scoped and bounded.
export async function reapExpired(db,bucket,owner,cOnly=false) {
  // After cutover, creating C must not garbage-collect pre-cutover D/E/F
  // material. A learner's explicit reviewed-copy operation is independent.
  const keepOld=cOnly?`AND EXISTS(SELECT 1 FROM plans p
    WHERE p.id=m.plan_id AND p.owner=m.owner AND json_extract(p.frozen,'$.edition.mode')='C')`:"";
  const [,pending]=await db.batch([
    db.prepare(`UPDATE material_life SET state='retiring',revision=revision+1,changed=unixepoch(),reason='expired'
      WHERE owner=? AND plan_id IN (SELECT plan_id FROM material_life m WHERE m.owner=?
        AND m.state='active' AND m.unstarted_until<=unixepoch()
        AND NOT EXISTS(SELECT 1 FROM attempts WHERE plan_id=m.plan_id)
        ${keepOld} ORDER BY m.unstarted_until LIMIT 8)`).bind(owner,owner),
    db.prepare(`SELECT m.* FROM material_life m WHERE m.owner=? AND m.state='retiring' ${keepOld} ORDER BY m.changed LIMIT 8`).bind(owner)
  ]);
  const batch=await Promise.allSettled(pending.results.map(row=>retire(db,bucket,row)));
  return {removed:batch.filter(x=>x.status==="fulfilled").length,pending:batch.filter(x=>x.status==="rejected").length};
}

export async function change(db,bucket,owner,doc) {
  guard(doc && Object.keys(doc).sort().join(",")==="action,id,revision" && idOK(doc.id) &&
    Number.isSafeInteger(doc.revision) && doc.revision>=0 && ["keep","unpin","finish"].includes(doc.action));
  const read=()=>db.prepare(`SELECT m.*,a.id AS attempt FROM material_life m JOIN attempts a
    ON a.plan_id=m.plan_id AND a.owner=m.owner WHERE m.owner=? AND a.id=? AND a.result IS NOT NULL
    AND a.snapshot IS NOT NULL`).bind(owner,doc.id).first();
  const item=await read();
  guard(item);
  if(doc.action==="finish" && item.reason==="finished") {
    if(item.state==="retiring" && [item.revision,item.revision-1].includes(doc.revision))
      return retire(db,bucket,item);
    guard(item.state==="removed" && [item.revision,item.revision-1,item.revision-2].includes(doc.revision));
    return {state:item.state,revision:item.revision};
  }
  guard(item.revision===doc.revision);
  if(doc.action!=="finish") {
    const keep=doc.action==="keep", target=keep?"pinned":"active";
    const written=await db.prepare(`UPDATE material_life SET state=?,revision=revision+1,changed=unixepoch()
      WHERE owner=? AND plan_id=? AND state=? AND revision=?`)
      .bind(target,owner,item.plan_id,keep?"active":"pinned",item.revision).run();
    guard(written.meta.changes===1);
    return {state:target,revision:item.revision+1};
  }
  guard(item.state==="active");
  const {row,receipt}=await verifyGrade(db,bucket,item);
  const written=await db.prepare(`UPDATE material_life SET state='retiring',reason='finished',
    revision=revision+1,changed=unixepoch(),receipt=? WHERE owner=? AND plan_id=? AND state='active'
    AND revision=? AND EXISTS(SELECT 1 FROM attempts WHERE owner=? AND id=? AND plan_id=?
      AND version=? AND result=? AND snapshot=? AND answers=? AND selected IS ?)`)
    .bind(receipt,owner,item.plan_id,item.revision,owner,doc.id,item.plan_id,row.version,
      row.result,row.snapshot,row.answers,row.selected).run();
  guard(written.meta.changes===1);
  const next=await read();
  if(next?.state==="removed")return {state:next.state,revision:next.revision};
  guard(next && next.receipt===receipt);
  return retire(db,bucket,next);
}
