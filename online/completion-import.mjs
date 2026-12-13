// Trusted operator only, on a local Miniflare bucket. No signing function,
// upload command, production binding, public route or automatic job promotion.
import {inspectSignedEdition} from "./completion-admin.mjs";
import {readHead,matches,verifies} from "./completion-admission.mjs";
import {createHash} from "node:crypto";
import {inspectMulti,multiIdentity,multiPurpose} from "./completion-multi.mjs";
import {readShards} from "./completion-shards.mjs";
import {fingerprint} from "./contracts.mjs";

import {bootstrapAuthority,immutableReceipt,readAuthority,switchAuthority} from "./completion-authority.mjs";

const requireOk = ok=>{ if (!ok) throw new RangeError("isolated admission unavailable"); };
const keyFor=key=>"cbt/v1/"+key;
const maxObject=524288, maxIsolated=2*1024*1024;
async function stored(bucket,key,limit=maxObject) {
  const object=await bucket.get(keyFor(key));
  requireOk(object && object.size<=limit);
  return new Uint8Array(await object.arrayBuffer());
}
const decode=raw=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));
const sha=k=>typeof k==="string" && /^[a-f0-9]{64}$/.test(k);

// A withdrawal commits TWO hashes, not one bit on the current release.
// Stage an immutable locator *before* CAS. It carries no authority: every
// use re-derives both commitments from the original metadata bytes. This
// avoids duplicating the large bank or signing with the operator's own key.
const scopeKey=(edition,registry)=>"isolated/admission/scopes/"+edition+"/"+registry;
async function locator(bucket,edition,registry) {
  const row=await bucket.get(scopeKey(edition,registry));
  requireOk(row && row.size===64);
  const key=new TextDecoder().decode(await row.arrayBuffer());
  requireOk(sha(key));
  return key;
}
async function archiveScope(bucket,s,readOnly) {
  if (!readOnly) await bucket.put(scopeKey(s.edition,s.registry),s.catalog,{onlyIf:{etagDoesNotMatch:"*"}});
  const key=await locator(bucket,s.edition,s.registry);
  // A renewed/re-sharded release may have precisely the same commitments
  // and a different root hash. Never overwrite its first, immutable locator.
  if (key!==s.catalog) await historicalScope(bucket,s.edition,s.registry);
}

// Only the operator consumes these DENY identities. This reader does not
// issue, activate or load question objects. Expired packages still deny.
// Missing locators, indexes or metadata, and mismatched edition or Registry
// commitments all stop preparation. Revocation itself never needs this I/O.
async function historicalScope(bucket,edition,registry) {
  const read=async (key,limit=maxObject)=>{
    requireOk(sha(key));
    const bytes=await stored(bucket,key,limit);
    requireOk(bytes.length<=limit && createHash("sha256").update(bytes).digest("hex")===key);
    return decode(bytes);
  };
  const root=await read(await locator(bucket,edition,registry),maxIsolated);
  let bank=root;
  if (root.schema===3) {
    requireOk(root.purpose==="denken3-isolated-shards-v1" && root.edition===edition &&
      root.registry===registry && Array.isArray(root.shards) && root.shards.length>0 &&
      root.shards.length<=48);
    const members=Object.create(null);
    for (const shard of root.shards) {
      const rows=await read(shard.sha256);
      requireOk(Array.isArray(rows) && rows.length===shard.count);
      for (const [k,m] of rows) {
        requireOk(sha(k) && !Object.hasOwn(members,k));
        members[k]=m;
      }
    }
    bank={...await read(root.index.sha256),members};
  }
  requireOk(bank.schema===2);
  const expected=await multiIdentity(bank);
  if (expected.edition===edition) {
    requireOk(await fingerprint(expected.registry)===registry);
  } else {
    // Legacy single-D receipts sign the ordered review tuples. Recover
    // member objects through the separately committed binding keys.
    const [course]=bank.courses;
    requireOk(bank.courses.length===1 && course.mode==="D" && !bank.retained.length &&
      !bank.pools?.length && Object.keys(bank.members).length===course.keys.length &&
      await fingerprint(course)===edition);
    const review=[];
    for (const k of course.keys) {
      const m=bank.members[k];
      requireOk(sha(k) && await fingerprint(m.binding)===k);
      review.push([k,m.audit,m.specialist.body.reviewSha256]);
    }
    requireOk(await fingerprint(review)===registry);
  }
  return scopeFacts(bank);
}

// Distinguish versions from immutable content and audit evidence. A change
// in presentation, mode, pool order, or active/retained status is insufficient
// to lift a withdrawal. Shared dependency versions are not item identities.
async function scopeFacts(bank) {
  const facts=new Set();
  for (const item of [...bank.courses,...bank.retained,...bank.pools??[]])
    facts.add("entry:"+await fingerprint(item));
  for (const [k,m] of Object.entries(bank.members)) {
    for (const {id,revision} of [m.binding.meta,m.audit.candidateRef])
      facts.add("version:"+JSON.stringify([id,revision]));
    facts.add("member:"+k);
    facts.add("object:"+m.binding.object);
    facts.add("candidate:"+m.audit.candidateSha256);
    facts.add("review:"+m.specialist.body.reviewSha256);
    facts.add("input:"+m.audit.auditInputHash);
  }
  return facts;
}
async function withdrawalCheck(bucket,s,bank) {
  if (!s.withdrawn.length) return;
  requireOk(s.withdrawn.length<32 && s.withdrawn.length<s.generation);
  const incoming=await scopeFacts(bank);
  // Read sequentially; keep no concatenated copy of retired catalogs.
  for (let i=0;i<s.withdrawn.length;i+=2) {
    const retired=await historicalScope(bucket,s.withdrawn[i],s.withdrawn[i+1]);
    for (const fact of retired) requireOk(!incoming.has(fact));
  }
}

async function checkPackage(load,s,pem,registry) {
  const objects=new Map();
  const multi=s.purpose===multiPurpose;
  const bytes=async key=>{
    requireOk(sha(key));
    if (objects.has(key)) return objects.get(key);
    const limit=key===s.catalog && multi ? maxIsolated : maxObject;
    const raw=await load(key,limit);
    requireOk(raw instanceof Uint8Array && raw.length<=limit);
    const copy=new Uint8Array(raw);
    requireOk(createHash("sha256").update(copy).digest("hex")===key);
    objects.set(key,copy);
    return copy;
  };
  let catalog=decode(await bytes(s.catalog));
  if (multi) {
    if (catalog.schema===3) catalog=await readShards(catalog,bytes,s);
    await inspectMulti(catalog,s.catalog,s,registry,async key=>decode(await bytes(key)),pem);
  } else {
    const inspected=await inspectSignedEdition(bytes,s.catalog,pem,0);
    requireOk(inspected.edition===s.edition && await matches(s,catalog,s.catalog));
  }
  return {objects,catalog};
}

async function inspectStored(bucket,s,pem,registry,readOnly=false) {
  const {catalog}=await checkPackage((key,limit)=>stored(bucket,key,limit),s,pem,registry);
  await withdrawalCheck(bucket,s,catalog);
  await archiveScope(bucket,s,readOnly);
}

// registry is the independently supplied live Registry snapshot (single-D
// digest or multi-course records), never an approval or a digest
// supplied by a learner. The operator supplies current and rotation trust.
export async function importSignedEdition({isolated,bucket,receipt,trustPem,previousTrustPem=trustPem,
                                          registry,loadBytes,db,checkpoint,migrateLegacy=false,archiveCurrent=false}) {
  try {
    requireOk(isolated===true && db && checkpoint);
    const copy=structuredClone(receipt);
    requireOk(await verifies(copy,trustPem));
    const s=copy.statement, token=await fingerprint(copy);
    let current=await readAuthority(db,bucket,previousTrustPem,checkpoint);
    // Explicit one-time preparation for an existing pre-locator activation.
    // Never bootstrap or move the D1 head during this operation. Approval,
    // live Registry, bytes and history are still checked by inspectStored.
    requireOk(archiveCurrent===false || (archiveCurrent===true && !migrateLegacy &&
      current?.digest===token && s.state==="prepared"));
    if (!current && migrateLegacy) current=await bootstrapAuthority({
      db,bucket,trustPem:previousTrustPem,checkpoint,legacy:true,validate:async prior=>{
        if (prior.state==="prepared") {
          requireOk(prior.purpose===multiPurpose || prior.registry===registry);
          await inspectStored(bucket,prior,previousTrustPem,registry);
        }
      }});
    if (!current) {
      requireOk(!await readHead(bucket,previousTrustPem));
      requireOk(checkpoint.generation===s.generation && checkpoint.digest===token);
    }
    const prior=current?.receipt.statement;
    const repeated=current?.digest===token;
    if (!repeated) {
      requireOk(s.generation===(prior?.generation??0)+1 && s.previous===(current?.digest??null));
      // Never forget an earlier withdrawal merely because another catalog
      // intervened. An identical edition OR review snapshot stays blocked even if its
      // catalog is repackaged or re-signed. No eviction at the size limit.
      const withdrawn=[...(prior?.withdrawn??[])];
      if (s.state==="revoked") {
        requireOk(prior?.state==="prepared" && ["purpose","catalog","edition","registry"].every(k=>s[k]===prior[k]));
        withdrawn.push(s.edition,s.registry);
      } else {
        requireOk(withdrawn.length<32 && !(prior?.purpose===multiPurpose && s.purpose!==multiPurpose));
      }
      requireOk(JSON.stringify(s.withdrawn)===JSON.stringify(withdrawn));
    }
    if (s.state==="prepared") {
      requireOk(s.purpose===multiPurpose || s.registry===registry);
      if (!repeated) {
        // Never overwrite an existing content-addressed object. A partial
        // copy can leave unreferenced bytes, not a new active admission.
        const {objects,catalog}=await checkPackage(loadBytes,s,trustPem,registry);
        await withdrawalCheck(bucket,s,catalog);
        for (const [key,bytes] of objects)
          await bucket.put(keyFor(key),bytes,{sha256:key,onlyIf:{etagDoesNotMatch:"*"}});
      }
      await inspectStored(bucket,s,trustPem,registry,repeated && !archiveCurrent);
    }
    if (!repeated) {
      await immutableReceipt(bucket,copy,token,trustPem);
      // CAS and learner starts are serialized by the same D1 primary.
      await switchAuthority(db,s,token,current);
    }
    requireOk((await readAuthority(db,bucket,trustPem,checkpoint))?.digest===token);
    return {generation:s.generation,catalog:s.catalog,state:s.state,delivery:"HOLD"};
  } catch {
    // No operator path, object content or signer detail in outward errors.
    throw new RangeError("isolated admission unavailable");
  }
}
