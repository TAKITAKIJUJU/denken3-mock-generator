// Isolated, separately sequenced releases. Schema 2 still signs the whole
// release; that signature on its own does NOT grant the extended modes.
import {authorizeCatalog,components,fingerprint,permitted,prepare} from "./contracts.mjs";
import {inspectCandidate,validatePoolStructure} from "./assembly.mjs";

export const multiPurpose="denken3-isolated-multi-v1";
const valid=ok=>{ if (!ok) throw new RangeError("multi admission unavailable"); };
const digest=s=>typeof s==="string" && /^[0-9a-f]{64}$/.test(s) && s!=="0".repeat(64);
const unique=xs=>new Set(xs).size===xs.length;
const scopes=bank=>[["courses",bank.courses],["retained",bank.retained],["pools",bank.pools??[]]];

// The trusted operator must supply a current snapshot from the independent
// Registry. The issuer signs its hash, NOT an "approved" bit. These projections
// are compared at import, including component decisions, provenance, works,
// rules, dependency versions, legal date and the precise allowed memberships.
export async function multiIdentity(bank) {
  const coverage=[];
  for (const [role,entries] of scopes(bank)) {
    for (const entry of entries) coverage.push([role,entry.mode,await fingerprint(entry)]);
  }
  const edition=await fingerprint([multiPurpose,coverage,bank.enemies]);
  const records=await Promise.all(Object.keys(bank.members).sort().map(async k=>{
    const m=bank.members[k], o=m.binding.meta.origin;
    const claim=({source:"source-join",modified:"modified-join",original:"original-structure"})[o.kind];
    valid(claim && typeof claim==="string");
    return [k,claim,await fingerprint(m)];
  }));
  return {edition,registry:{purpose:"denken3-isolated-registry-v1",edition,records}};
}

// Only call for a signature-verified receipt and the content-addressed
// catalog already admitted by inspectMulti and the authoritative head.
// Re-hashing the complete Registry on each response is unnecessary: pin
// binds the release bytes / shard root, and the receipt binds both hashes.
export function matchesMulti(s,catalog,pin) {
  return s.purpose===multiPurpose && s.state==="prepared" && s.catalog===pin &&
    s.expires>Math.floor(Date.now()/1000) && digest(s.registry) && digest(s.edition) &&
    catalog.schema===2 && catalog.release?.purpose==="denken3-schema2-release-v1" &&
    (catalog.courses.length>0 || catalog.pools?.some(p=>p.active)) &&
    // History is verified before the D1 authority switch, not on the
    // learner's request path. No new release at the 16-withdrawal limit.
    Array.isArray(s.withdrawn) && s.withdrawn.length%2===0 &&
    s.withdrawn.length<32 && s.withdrawn.length<s.generation;
}

export async function inspectMulti(bank,pin,s,registry,load,trustPem) {
  valid(matchesMulti(s,bank,pin));
  const auth=await authorizeCatalog(bank,trustPem);
  valid(auth.ok && auth.mode==="signed");
  const expected=await multiIdentity(bank);
  valid(expected.edition===s.edition && await fingerprint(expected.registry)===s.registry &&
    await fingerprint(registry)===s.registry);
  auth.multi=true;
  const keys=Object.keys(bank.members);
  valid(keys.length && keys.every(digest));
  const used=new Set(), identifiers=new Set(), enemies=new Set(), identities=new Set();
  for (const key of keys) {
    const m=bank.members[key], meta=m.binding.meta;
    // A revision must not identify two different immutable members.
    const id=JSON.stringify([meta.id,meta.revision]);
    valid(!identifiers.has(id));
    identifiers.add(id);
    valid(digest(m.binding.object) && components.every(c=>digest(m.versions[c]) &&
      digest(m.audit.localHashes[c])));
  }
  for (const pair of bank.enemies) {
    valid(Array.isArray(pair) && pair.length===2 && pair[0]!==pair[1] &&
      pair.every(k=>digest(k) && Object.hasOwn(bank.members,k)));
    const id=[...pair].sort().join(":");
    valid(!enemies.has(id));
    enemies.add(id);
  }
  for (const [role,entries] of scopes(bank)) {
    for (const entry of entries) {
      valid(entry.keys.length>0 && unique(entry.keys));
      for (const k of entry.keys) {
        valid(digest(k) && Object.hasOwn(bank.members,k));
        used.add(k);
      }
      if (role!=="pools") {
        valid(["A","C","D"].includes(entry.mode));
        // Retained editions must pass all gates too, but are never listed
        // or planned as active courses.
        const editionKey=await fingerprint([entry.mode,entry.rules,entry.keys]);
        valid(!identities.has(editionKey));
        identities.add(editionKey);
        const view=role==="retained" ? {...bank,courses:[entry]} : bank;
        const plan=await prepare(view,entry,pin,load,auth);
        valid(permitted(bank,plan,auth));
      } else {
        validatePoolStructure(entry,auth);
        const hash=await fingerprint(entry.memberRules);
        // Inspect every candidate (not merely a lucky, feasible sample),
        // while preserving shortage vs search-exhaustion at planning time.
        for (const k of entry.keys) {
          const item=await inspectCandidate(bank,k,entry,hash,load,auth);
          valid(item.ok);
          if (entry.kind==="topic_drill") valid(entry.topics.some(t=>t.id===item.meta.topic));
          else valid(entry.rules.slots.some(slot=>slot.section===item.section &&
            JSON.stringify(slot.points)===JSON.stringify(item.points)));
        }
      }
    }
  }
  valid(used.size===keys.length);
  return {catalog:pin,edition:s.edition,delivery:"HOLD"};
}
