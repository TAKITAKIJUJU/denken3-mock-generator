// Operator-side, offline comparison only. Never mounted by a Worker. Inputs are
// quiesced local Miniflare copies. The current issuer key, Registry, checkpoint
// and source seal MUST be supplied independently, outside the restored pair.
// A matching seal proves equality, not authenticity or permission to activate.
import {createHash} from "node:crypto";
import {canonicalBytes, fingerprint} from "./contracts.mjs";
import {pastPresentationPrefix} from "./past-presentation.mjs";
import {readAuthority} from "./completion-authority.mjs";
import {importSignedEdition} from "./completion-import.mjs";

const tables=["plans","attempts","exposures","generation_jobs","generation_work",
  "generation_leases","question_exposures","study_intervals","admission_head"];
const discardTables=["past_discard_receipts","past_discard_exposures","past_discard_intervals"];
const discardShape=new Map([...discardTables.map(key=>[key,"table"]),
  ["past_discard_member","index"],["past_discard_family","index"],["past_discard_source","index"],
  ["past_all_exposures","view"],["past_discard_no_restart","trigger"]]);
const schema="denken3-isolated-recovery-v1";
const unavailable=()=>new RangeError("isolated recovery unavailable");
const check=condition=>{ if (!condition) throw unavailable(); };
const record=(hash,value)=>hash.update(canonicalBytes(value)).update("\n");

async function databaseSeal(db) {
  const connection=db.withSession ? db.withSession("first-primary") : db;
  const rows=async sql=>(await connection.prepare(sql).all()).results;
  const integrity=await rows("PRAGMA quick_check");
  check(integrity.length===1 && integrity[0].quick_check==="ok");
  check(!(await rows("PRAGMA foreign_key_check")).length);
  const structure=await rows(`SELECT type,name,tbl_name,sql FROM sqlite_master
    WHERE tbl_name NOT GLOB 'sqlite_*' AND tbl_name NOT GLOB '_cf_*'
      AND tbl_name <> 'd1_migrations' ORDER BY type,name`);
  const present=structure.filter(r=>r.type==="table");
  // Old sealed pairs predate 0010. A partial migration is not a valid source.
  const seen=structure.filter(r=>discardShape.has(r.name));
  check(!seen.length || (seen.length===discardShape.size && seen.every(r=>discardShape.get(r.name)===r.type)));
  const required=[...tables,...["material_life","instant_members","private_study_head"]
    .filter(key=>present.some(r=>r.name===key)),...(seen.length?discardTables:[])];
  check(present.length===required.length && present.every(r=>required.includes(r.name)));
  const hash=createHash("sha256");
  record(hash,structure);
  const counts={};
  // rowid is intentional: equal-second history uses it as a tiebreaker.
  for (const name of required) {
    let last=null;
    counts[name]=0;
    do {
      const query=connection.prepare(`SELECT rowid AS __position,* FROM ${name}
        ${last===null ? "" : "WHERE rowid>?"} ORDER BY rowid LIMIT 32`);
      const {results}=await (last===null ? query : query.bind(last)).all();
      for (const row of results) {
        check(Number.isSafeInteger(row.__position) && (last===null || row.__position>last));
        record(hash,[name,row]);
        last=row.__position;
        counts[name]++;
      }
      if (results.length<32) break;
    } while (true);
  }
  return {digest:hash.digest("hex"),counts};
}

async function inventory(bucket,readBytes) {
  const contents=createHash("sha256"), version=createHash("sha256");
  let objects=0,bytes=0;
  // Include retained history, scope sidecars and immutable receipts. Do not
  // enumerate unrelated keys. ETags detect local drift, NOT content equality.
  for (const prefix of ["cbt/v1/","isolated/admission/","isolated/fixed-d/","generated/v1/",pastPresentationPrefix]) {
    let cursor,previous="";
    do {
      const page=await bucket.list({prefix,limit:128,...(cursor ? {cursor} : {})});
      for (const {key,size,etag} of page.objects) {
        check(key.startsWith(prefix) && key>previous && etag &&
          Number.isSafeInteger(size) && size>=0 && size<=2*1024*1024);
        previous=key;
        record(version,[key,size,etag]);
        if (readBytes) {
          const object=await bucket.get(key);
          check(object && object.size===size && object.etag===etag);
          const raw=new Uint8Array(await object.arrayBuffer());
          check(raw.length===size);
          const digest=createHash("sha256").update(raw).digest("hex");
          if (prefix==="cbt/v1/" || prefix===pastPresentationPrefix) check(key===prefix+digest);
          if (prefix==="generated/v1/") check(key.endsWith("/"+digest));
          record(contents,[key,size,digest]);
        }
        bytes+=size;
        objects++;
      }
      if (!page.truncated) break;
      check(page.objects.length && page.cursor && cursor!==page.cursor);
      cursor=page.cursor;
    } while (true);
  }
  check(objects>0 && Number.isSafeInteger(bytes));
  return {objects,bytes,version:version.digest("hex"),digest:contents.digest("hex")};
}

async function pinned(db,bucket,trustPem,checkpoint) {
  const current=await readAuthority(db,bucket,trustPem,checkpoint);
  const s=current?.receipt.statement;
  check(s?.state==="prepared" && s.expires>Math.floor(Date.now()/1000) &&
    current.digest===checkpoint.digest && s.generation===checkpoint.generation);
  return current.receipt;
}

export async function sealIsolatedPair(options) {
  try {
    const {isolated,writersPaused,db,bucket,trustPem}=options;
    check(isolated===true && writersPaused===true);
    const {checkpoint,registry}=structuredClone({checkpoint:options.checkpoint,registry:options.registry});
    const receipt=await pinned(db,bucket,trustPem,checkpoint);
    check(receipt.statement.registry===(typeof registry==="string" ? registry : await fingerprint(registry)));
    const before=await databaseSeal(db);
    const bank=await inventory(bucket,true);
    // Reuse the repeated-import validation path for complete package closure
    // and Registry checks. Narrow handles: no put, batch, run or head switch.
    const primary=db.withSession ? db.withSession("first-primary") : db;
    const readonly={prepare(sql) {
      check(/^SELECT [a-z_,]+ FROM admission_head WHERE singleton=1$/i.test(sql));
      return {first:()=>primary.prepare(sql).first()};
    }};
    const result=await importSignedEdition({isolated:true,db:readonly,
      bucket:{get:key=>bucket.get(key)},receipt,trustPem,registry,checkpoint});
    check(result.state==="prepared" && result.delivery==="HOLD");
    check((await inventory(bucket,false)).version===bank.version);
    check((await databaseSeal(db)).digest===before.digest);
    await pinned(db,bucket,trustPem,checkpoint);
    const summary={schema,generation:checkpoint.generation,rows:before.counts,
      objects:bank.objects,bytes:bank.bytes,delivery:"HOLD"};
    return {...summary,digest:await fingerprint([summary,checkpoint,before.digest,bank.digest])};
  } catch { throw unavailable(); }
}

export async function verifyIsolatedRestore(options,externalSeal) {
  try {
    const expected=await fingerprint(externalSeal);
    const actual=await sealIsolatedPair(options);
    check(await fingerprint(actual)===expected);
    return {matched:true,delivery:"HOLD"};
  } catch { throw unavailable(); }
}
