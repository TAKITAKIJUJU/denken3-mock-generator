// The primary D1 row is authoritative; immutable R2 objects are evidence, not a live pointer.
import {readHead,verifies} from "./completion-admission.mjs";
import {canonicalBytes,fingerprint} from "./contracts.mjs";

const hash = s=>typeof s==="string" && /^[0-9a-f]{64}$/.test(s);
const requireOk = ok=>{if (!ok) throw new RangeError("isolated admission unavailable");};
const evidenceKey = digest=>"isolated/admission/receipts/"+digest;
const primary = db=>db.withSession ? db.withSession("first-primary") : db;
export async function immutableReceipt(bucket,receipt,digest,pem) {
  await bucket.put(evidenceKey(digest),canonicalBytes(receipt),{onlyIf:{etagDoesNotMatch:"*"}});
  return readReceipt(bucket,digest,pem);
}
async function readReceipt(bucket,digest,pem) {
  const object=await bucket.get(evidenceKey(digest));
  requireOk(object && object.size<=4096);
  const receipt=await object.json();
  requireOk(await fingerprint(receipt)===digest && await verifies(receipt,pem));
  return receipt;
}
export async function readAuthority(db,bucket,pem,checkpoint) {
  const row=await primary(db).prepare("SELECT generation,digest,catalog,state,expires FROM admission_head WHERE singleton=1").first();
  if (!row) return null;
  // The infrastructure-provided checkpoint is outside the DB/R2 restore domain.
  // It pins a minimum generation; keep it current to detect rollback to later, valid signed snapshots.
  requireOk(checkpoint && Number.isSafeInteger(checkpoint.generation) && checkpoint.generation>=1 &&
    hash(checkpoint.digest) && hash(row.digest) && row.generation>=checkpoint.generation &&
    (row.generation!==checkpoint.generation || row.digest===checkpoint.digest));
  const receipt=await readReceipt(bucket,row.digest,pem), s=receipt.statement;
  requireOk(["generation","catalog","state","expires"].every(k=>row[k]===s[k]));
  return {receipt,digest:row.digest};
}
export function checkpointFrom(raw) {
  try { return typeof raw==="string" ? JSON.parse(raw) : null; }
  catch { return null; }
}
export async function switchAuthority(db,s,digest,prior) {
  const d=primary(db);
  const result=prior ? await d.prepare(`UPDATE admission_head
    SET generation=?,digest=?,catalog=?,state=?,expires=?
    WHERE singleton=1 AND generation=? AND digest=? AND ?>generation
      AND (?='revoked' OR ?>unixepoch())`)
    .bind(s.generation,digest,s.catalog,s.state,s.expires,prior.receipt.statement.generation,prior.digest,s.generation,s.state,s.expires).run() :
    await d.prepare(`INSERT OR IGNORE INTO admission_head(singleton,generation,digest,catalog,state,expires)
    SELECT 1,?,?,?,?,? WHERE ?='revoked' OR ?>unixepoch()`).bind(s.generation,digest,s.catalog,s.state,s.expires,s.state,s.expires).run();
  return result.meta.changes===1;
}
export async function bootstrapAuthority({db,bucket,trustPem,checkpoint,legacy,validate}) {
  requireOk(db && checkpoint && typeof validate==="function");
  const connection=primary(db);
  const current=await readAuthority(connection,bucket,trustPem,checkpoint);
  const r2=await readHead(bucket,trustPem);
  if (current) {
    // Once activated the legacy pointer is never updated by this module.
    // A lingering pointer from the initial migration is not a second authority.
    return current;
  }
  if (!legacy) {requireOk(!r2);return null;}
  requireOk(r2 && r2.digest===checkpoint.digest &&
    r2.receipt.statement.generation===checkpoint.generation &&
    r2.receipt.statement.expires>Math.floor(Date.now()/1000));
  await validate(r2.receipt.statement);
  await immutableReceipt(bucket,r2.receipt,r2.digest,trustPem);
  // Legacy writers must have been retired before the explicit operator migration.
  requireOk((await readHead(bucket,trustPem))?.digest===r2.digest);
  await switchAuthority(connection,r2.receipt.statement,r2.digest,null);
  const activated=await readAuthority(connection,bucket,trustPem,checkpoint);
  requireOk(activated?.digest===r2.digest);
  return activated;
}

// Used inside the same primary batch as attempt and exposure writes. Evaluate
// expiration in the database, not only outside the write boundary.
export const activeAdmissionSQL=`EXISTS(SELECT 1 FROM admission_head
  WHERE singleton=1 AND digest=? AND catalog=? AND generation=?
    AND state='prepared' AND expires>unixepoch())`;
export function admissionBindings(head) {
  return [head.digest,head.receipt.statement.catalog,head.receipt.statement.generation];
}
