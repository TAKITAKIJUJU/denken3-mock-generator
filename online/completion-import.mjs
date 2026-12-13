// Trusted operator only, on a local Miniflare bucket. No signing function,
// upload command, production binding, public route or automatic job promotion.
import {inspectSignedEdition} from "./completion-admin.mjs";
import {readHead,matches,verifies} from "./completion-admission.mjs";
import {fingerprint} from "./contracts.mjs";

import {bootstrapAuthority,immutableReceipt,readAuthority,switchAuthority} from "./completion-authority.mjs";

const requireOk = ok=>{ if (!ok) throw new RangeError("isolated admission unavailable"); };
const keyFor=key=>"cbt/v1/"+key;
async function stored(bucket,key) {
  const object=await bucket.get(keyFor(key));
  requireOk(object && object.size<=524288);
  return new Uint8Array(await object.arrayBuffer());
}

async function checkPackage(load,s,pem) {
  const objects=new Map();
  const inspected=await inspectSignedEdition(async key=>{
    const raw=await load(key);
    requireOk(raw instanceof Uint8Array && raw.length<=524288);
    const bytes=new Uint8Array(raw);
    objects.set(key,bytes);
    return bytes;
  },s.catalog,pem,0);
  const catalog=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(objects.get(s.catalog)));
  requireOk(inspected.edition===s.edition && await matches(s,catalog,s.catalog));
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
          requireOk(prior.registry===registry);
          await checkPackage(key=>stored(bucket,key),prior,previousTrustPem);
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
        requireOk(prior?.state==="prepared" && ["catalog","edition","registry"].every(k=>s[k]===prior[k]));
        withdrawn.push(s.edition,s.registry);
      } else {
        requireOk(withdrawn.length<32);
      }
      requireOk(JSON.stringify(s.withdrawn)===JSON.stringify(withdrawn));
    }
    if (s.state==="prepared") {
      requireOk(s.registry===registry);
      if (!repeated) {
        // Never overwrite an existing content-addressed object. A partial
        // copy can leave unreferenced bytes, not a new active admission.
        const objects=await checkPackage(loadBytes,s,trustPem);
        for (const [key,bytes] of objects)
          await bucket.put(keyFor(key),bytes,{onlyIf:{etagDoesNotMatch:"*"}});
      }
      await checkPackage(key=>stored(bucket,key),s,trustPem);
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
