// Offline operator bridge for an independently approved C candidate.
// No learner endpoint, signer, raw source export or self-approval.
import {authorizeCatalog,canonicalBytes,fingerprint,parseEd25519Spki,permitted,prepare} from "./contracts.mjs";
import {matches} from "./completion-admission.mjs";
import {admissionBindings,activeAdmissionSQL,readAuthority} from "./completion-authority.mjs";
import {multiPurpose} from "./completion-multi.mjs";
import {readShards} from "./completion-shards.mjs";

const purpose="denken3-isolated-job-registration-v1";
const sha=x=>typeof x==="string" && /^[0-9a-f]{64}$/.test(x);
const uuid=x=>typeof x==="string" && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(x);
const expect=x=>{if (!x) throw new RangeError("approved job unavailable");};
const now=()=>Math.floor(Date.now()/1000);
const hex=bytes=>Array.from(new Uint8Array(bytes),b=>b.toString(16).padStart(2,"0")).join("");
const shape=(x,keys)=>x && typeof x==="object" && Object.keys(x).sort().join(" ")===keys;

async function approval(receipt,releaseTrust,reviewTrust) {
  expect(shape(receipt,"signature statement") && typeof receipt.signature==="string" && /^[0-9a-f]{128}$/.test(receipt.signature));
  const s=receipt.statement;
  expect(shape(s,"catalog edition expires input job output owner purpose release") &&
    s.purpose===purpose && uuid(s.job) &&
    [s.catalog,s.edition,s.input,s.output,s.owner,s.release].every(sha) &&
    Number.isSafeInteger(s.expires) && s.expires>now());
  const review=parseEd25519Spki(reviewTrust), release=parseEd25519Spki(releaseTrust);
  expect(review && release && hex(review)!==hex(release));
  const key=await crypto.subtle.importKey("spki",review,{name:"Ed25519"},false,["verify"]);
  expect(await crypto.subtle.verify("Ed25519",key,
    Uint8Array.from(receipt.signature.match(/../g),b=>parseInt(b,16)),canonicalBytes(s)));
  return s;
}

async function reader(bucket,digest,limit=524288) {
  expect(sha(digest));
  const raw=await bucket.get("cbt/v1/"+digest);
  expect(raw && raw.size<=limit);
  const bytes=new Uint8Array(await raw.arrayBuffer());
  expect(bytes.length===raw.size && hex(await crypto.subtle.digest("SHA-256",bytes))===digest);
  return bytes;
}
const json=bytes=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));

// The activated catalog and independent reviewer are separate sources of
// evidence. Preparing a statement below neither signs nor registers anything.
async function resolveEdition({bucket,db,releaseTrust,checkpoint},s) {
  const head=await readAuthority(db,bucket,releaseTrust,checkpoint);
  const active=head?.receipt.statement;
  expect(head?.digest===s.release && active?.catalog===s.catalog &&
    active?.purpose===multiPurpose && active?.state==="prepared" && s.expires<=active.expires);
  let bank=json(await reader(bucket,s.catalog,2*1024*1024));
  if (bank.schema===3) bank=await readShards(bank,k=>reader(bucket,k),active);
  const auth=await authorizeCatalog(bank,releaseTrust);
  expect(auth.ok && auth.mode==="signed" && await matches(active,bank,s.catalog));
  auth.multi=true;
  const indexes=[];
  for (const [i,course] of bank.courses.entries())
    if (course.mode==="C" && await fingerprint(course)===s.edition) indexes.push(i);
  expect(indexes.length===1);
  const index=indexes[0], course=bank.courses[index];
  const plan=await prepare(bank,course,s.catalog,async key=>json(await reader(bucket,key)),auth);
  expect(permitted(bank,plan,auth));
  return {head,index,course,plan};
}

// Metadata-only preview for an offline operator. The operator must provide
// the job and owner explicitly; the original job contents stay in the
// separately reviewed private package. No signing, no write, no web route.
export async function previewVariantApproval(options) {
  try {
    const {isolated,bucket,db,releaseTrust,checkpoint,owner,job,edition,expires}=options;
    expect(isolated===true && bucket && db && sha(owner) && uuid(job) && sha(edition) &&
      Number.isSafeInteger(expires) && expires>now());
    const head=await readAuthority(db,bucket,releaseTrust,checkpoint);
    expect(head?.receipt.statement.state==="prepared");
    const sql=db.withSession ? db.withSession("first-primary") : db;
    const decision=admissionBindings(head);
    const {results}=await sql.prepare(`SELECT w.subject,l.input_sha AS input,l.output_sha AS output
      FROM generation_jobs j JOIN generation_work w ON w.owner=j.owner AND w.job=j.id
      JOIN generation_leases l ON l.owner=j.owner AND l.job=j.id
      WHERE j.owner=? AND j.id=? AND j.kind='variant' AND j.stage='awaiting_approval'
        AND j.reason='review_pending' AND j.plan_id IS NULL AND l.checked IS NOT NULL
        AND l.finished IS NOT NULL AND ? > unixepoch() AND ${activeAdmissionSQL}
      LIMIT 2`).bind(owner,job,expires,...decision).all();
    expect(results.length===1);
    const {subject,input,output}=results[0];
    expect(sha(input) && sha(output));
    const statement={purpose,owner,job,edition,expires,input,output,
      catalog:head.receipt.statement.catalog,release:head.digest};
    const {course}=await resolveEdition(options,statement);
    expect(course.rules.profile.subject===subject);
    return {statement,subject,delivery:"HOLD",signatureStatus:"unsigned"};
  } catch { throw new RangeError("approved job unavailable"); }
}

// Revalidate both exact version and checked job under current D1 authority
// at registration. No prior preview is required or trusted as authorization.
export async function registerApprovedVariant(options) {
  try {
    const {isolated,bucket,db,releaseTrust,reviewTrust,receipt}=options;
    expect(isolated===true && bucket && db);
    const copy=structuredClone(receipt), s=await approval(copy,releaseTrust,reviewTrust);
    const proof=await fingerprint(copy);
    const {head,index,course,plan}=await resolveEdition(options,s);
    plan.admission=head.digest;
    plan.jobApproval=proof;
    const sql=db.withSession ? db.withSession("first-primary") : db;
    const id=crypto.randomUUID(), decision=admissionBindings(head);
    const [_,__,seen]=await sql.batch([
      sql.prepare(`INSERT OR IGNORE INTO plans(id,owner,nonce,course_index,created,frozen)
        SELECT ?,j.owner,j.dedupe,?,unixepoch(),?
        FROM generation_jobs j JOIN generation_work w ON w.owner=j.owner AND w.job=j.id
        WHERE j.owner=? AND j.id=? AND j.kind='variant' AND j.stage='awaiting_approval'
          AND j.reason='review_pending' AND j.plan_id IS NULL AND w.subject=?
          AND EXISTS(SELECT 1 FROM generation_leases l WHERE l.owner=j.owner AND l.job=j.id
            AND l.input_sha=? AND l.output_sha=? AND l.checked IS NOT NULL AND l.finished IS NOT NULL)
          AND ? > unixepoch() AND ${activeAdmissionSQL}
          AND (SELECT count(*) FROM plans WHERE owner=j.owner AND created>unixepoch()-3600)<24`)
        .bind(id,index,JSON.stringify(plan),s.owner,s.job,course.rules.profile.subject,s.input,s.output,s.expires,...decision),
      sql.prepare(`UPDATE generation_jobs SET stage='ready',reason=NULL,plan_id=?,updated=unixepoch()
        WHERE owner=? AND id=? AND stage='awaiting_approval'
          AND EXISTS(SELECT 1 FROM plans WHERE id=? AND owner=?)`).bind(id,s.owner,s.job,id,s.owner),
      sql.prepare(`SELECT p.id,json_extract(p.frozen,'$.jobApproval') AS proof
        FROM generation_jobs j JOIN plans p ON p.owner=j.owner AND p.id=j.plan_id
        WHERE j.owner=? AND j.id=? AND j.stage='ready' AND ${activeAdmissionSQL}`).bind(s.owner,s.job,...decision),
    ]);
    expect(seen.results.length===1 && seen.results[0].proof===proof);
    return {stage:"ready",planId:seen.results[0].id,delivery:"HOLD"};
  } catch { throw new RangeError("approved job unavailable"); }
}
