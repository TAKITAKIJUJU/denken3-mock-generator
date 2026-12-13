// Trusted operator only, on a local Miniflare bucket. No signing function,
// upload command, production binding, public route or automatic job promotion.
import {inspectSignedEdition} from "./completion-admin.mjs";
import {readHead,matches,verifies} from "./completion-admission.mjs";
import {createHash} from "node:crypto";
import {inspectMulti,multiPurpose} from "./completion-multi.mjs";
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
async function checkPackage(load,s,pem,registry) {
  const objects=new Map();
  const multi=s.purpose===multiPurpose;
  const bytes=async key=>{
    requireOk(typeof key==="string" && /^[a-f0-9]{64}$/.test(key));
    if (objects.has(key)) return objects.get(key);
    const limit=key===s.catalog && multi ? maxIsolated : maxObject;
    const raw=await load(key,limit);
    requireOk(raw instanceof Uint8Array && raw.length<=limit);
    const copy=new Uint8Array(raw);
    requireOk(createHash("sha256").update(copy).digest("hex")===key);
    objects.set(key,copy);
    return copy;
  };
  const decode=raw=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));
  let catalog=decode(await bytes(s.catalog));
  if (multi) {
    if (catalog.schema===3) catalog=await readShards(catalog,bytes,s);
    await inspectMulti(catalog,s.catalog,s,registry,async key=>decode(await bytes(key)),pem);
  } else {
    const inspected=await inspectSignedEdition(bytes,s.catalog,pem,0);
    requireOk(inspected.edition===s.edition && await matches(s,catalog,s.catalog));
  }
  return objects;
}

// registry is the independently supplied live Registry summary digest
// (ordered [memberKey,audit,specialistReviewSha256] tuples), not a digest
// supplied by a learner. The operator supplies current and rotation trust.
export async function importSignedEdition({isolated,bucket,receipt,trustPem,previousTrustPem=trustPem,
                                          registry,loadBytes,db,checkpoint,migrateLegacy=false}) {
  try {
    requireOk(isolated===true && db && checkpoint);
    const copy=structuredClone(receipt);
    requireOk(await verifies(copy,trustPem));
    const s=copy.statement, token=await fingerprint(copy);
    let current=await readAuthority(db,bucket,previousTrustPem,checkpoint);
    if (!current && migrateLegacy) current=await bootstrapAuthority({
      db,bucket,trustPem:previousTrustPem,checkpoint,legacy:true,validate:async prior=>{
        if (prior.state==="prepared") {
          requireOk(prior.purpose===multiPurpose || prior.registry===registry);
          await checkPackage((key,limit)=>stored(bucket,key,limit),prior,previousTrustPem,registry);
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
        const objects=await checkPackage(loadBytes,s,trustPem,registry);
        for (const [key,bytes] of objects)
          await bucket.put(keyFor(key),bytes,{onlyIf:{etagDoesNotMatch:"*"}});
      }
      await checkPackage((key,limit)=>stored(bucket,key,limit),s,trustPem,registry);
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
