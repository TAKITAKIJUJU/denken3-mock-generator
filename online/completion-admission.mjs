// Isolated only. A Schema 2 signature does not carry a release generation.
// The separately authorized sequencing receipt binds the exact signed
// package and the external, current Registry review/dependency snapshot.
// No issuer, private key or activation endpoint is present in the Worker.
import {canonicalBytes,fingerprint,parseEd25519Spki} from "./contracts.mjs";

export const headKey="isolated/fixed-d/admission-v1";
const digest=x=>typeof x==="string" && /^[a-f0-9]{64}$/.test(x);
const fields=(x,keys)=>x && typeof x==="object" && !Array.isArray(x) &&
  Object.keys(x).sort().join(" ")===keys;

export async function verifies(receipt,pem) {
  try {
    if (!fields(receipt,"signature statement") || typeof receipt.signature!=="string"
        || !/^[a-f0-9]{128}$/.test(receipt.signature)) return false;
    const s=receipt.statement;
    if (!fields(s,"catalog edition expires generation previous purpose registry state withdrawn")
        || s.purpose!=="denken3-isolated-fixed-d-v1" || !["prepared","revoked"].includes(s.state)
        || ![s.registry,s.catalog,s.edition].every(digest)
        || !Array.isArray(s.withdrawn) || s.withdrawn.length>32 || !s.withdrawn.every(digest)
        || new Set(s.withdrawn).size!==s.withdrawn.length
        || s.withdrawn.length%2!==0
        || [s.edition,s.registry].some(h=>s.withdrawn.includes(h)!==(s.state==="revoked"))
        || !Number.isSafeInteger(s.expires) || s.expires<=0
        || !Number.isSafeInteger(s.generation) || s.generation<1
        || !(s.generation===1 ? s.previous===null : digest(s.previous))) return false;
    const der=parseEd25519Spki(pem);
    if (!der) return false;
    const key=await crypto.subtle.importKey("spki",der,{name:"Ed25519"},false,["verify"]);
    const signature=Uint8Array.from(receipt.signature.match(/../g),s=>parseInt(s,16));
    return crypto.subtle.verify("Ed25519",key,signature,canonicalBytes(s));
  } catch { return false; }
}

export async function readHead(bucket,pem) {
  const row=await bucket.get(headKey);
  if (row===null) return null;
  if (!row || row.size>4096 || !row.etag) throw new RangeError("admission unavailable");
  const receipt=await row.json();
  if (!await verifies(receipt,pem)) throw new RangeError("admission unavailable");
  return {receipt,etag:row.etag,digest:await fingerprint(receipt)};
}

export async function matches(statement,catalog,pin) {
  if (statement.state!=="prepared" || statement.catalog!==pin ||
      statement.expires<=Math.floor(Date.now()/1000) ||
      catalog.courses.length!==1 || catalog.pools?.length || catalog.retained.length) return false;
  const [course]=catalog.courses;
  if (course.mode!=="D" || !course.keys.length || Object.keys(catalog.members).length!==course.keys.length
      || statement.edition!==await fingerprint(course)) return false;
  // Different candidate IDs and item IDs are valid (e.g. presentation
  // revisions). Pin the complete signed association, not the ID alone.
  const review=course.keys.map(key=>{
    const m=catalog.members[key];
    return [key,m.audit,m.specialist.body.reviewSha256];
  });
  return statement.registry===await fingerprint(review);
}

export async function admissionDigest(env,catalog) {
  try {
    const head=await readHead(env.BANK,env.RELEASE_TRUST);
    return head && await matches(head.receipt.statement,catalog,env.CATALOG) ? head.digest : null;
  } catch { return null; }
}
