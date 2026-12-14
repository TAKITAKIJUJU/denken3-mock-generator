// Isolated learner projection. No management route, raw reason or review data.
import {fingerprint, permitted} from "./contracts.mjs";

const ok = condition => { if (!condition) throw new RangeError("job unavailable"); };
const subjectNames = {theory:"理論",power:"電力",law:"法規"};
const uuid = value => typeof value==="string" && /^[0-9a-f-]{36}$/.test(value);
const known = new Set(["supply_insufficient","approval_insufficient","search_exhausted",
  "constraint_unsatisfiable","generation_failed","inspection_failed","verification_incomplete","authoring_unavailable",
  "lease_exhausted","input_changed","review_pending","editor_review","insufficient_data","incomplete_window","no_weakness"]);
const projection = `SELECT j.id,j.kind,j.stage,j.reason,j.updated,j.retry_of,j.plan_id,
    w.subject,w.catalog,p.frozen,a.id AS attempt,
    (j.stage IN ('running','verifying') AND NOT EXISTS(
      SELECT 1 FROM generation_leases l WHERE l.owner=j.owner AND l.job=j.id AND l.finished IS NULL
        AND l.claimed<=unixepoch() AND l.expires>unixepoch())) expired,
    EXISTS(SELECT 1 FROM generation_jobs r WHERE r.owner=j.owner AND r.retry_of=j.id) retried
    FROM generation_jobs j
    LEFT JOIN generation_work w ON w.owner=j.owner AND w.job=j.id
    LEFT JOIN plans p ON p.owner=j.owner AND p.id=j.plan_id
    LEFT JOIN attempts a ON a.owner=j.owner AND a.plan_id=j.plan_id WHERE j.owner=?`;

async function project(catalog,auth,row,hash) {
  const plan = row.frozen && JSON.parse(row.frozen);
  const mode = plan?.assembly?.kind==="weakness_drill" ? "F" :
    plan?.edition?.mode ?? (row.subject ? (row.kind==="variant"?"C":"D") : null);
  const rules = plan?.edition?.rules;
  const subject = row.subject ?? rules?.profile?.subject ?? rules?.subject ?? null;
  let stage = row.stage;
  let reasonCode = row.reason?.replace(/^\[[a-f0-9]{16}\] /,"").split(":")[0];
  if (!known.has(reasonCode)) reasonCode = null;
  if (row.catalog && ["accepted","running","verifying","awaiting_approval"].includes(stage)
      && (row.catalog!==hash || !auth?.ok)) {
    stage="hold";
    reasonCode=auth?.ok?"input_changed":"approval_insufficient";
  }
  if (stage==="ready") {
    let current = plan && permitted(catalog,plan,auth);
    if (current && auth?.admission && !row.attempt)
      current = plan.catalog===hash && plan.admission===auth.admission;
    if (current && plan.assembly && !row.attempt) {
      const pool = catalog.pools?.find(p=>p.active && p.id===plan.assembly.poolId);
      current = pool && await fingerprint(pool)===plan.assembly.poolDigest;
    }
    if (!current) { stage="hold"; reasonCode="approval_insufficient"; }
  }
  const startable = stage==="ready" && !row.attempt;
  const label = plan?.label ?? (row.subject ?
    subjectNames[subject]+(row.kind==="variant"?" C 改変依頼":" D 新規作問依頼") : "編成依頼");
  return {jobId:row.id,kind:row.kind,stage,subject,mode,label,updated:row.updated,
    planId:startable?row.plan_id:null,startable,attemptId:row.attempt??null,
    retryable:!!auth?.ok && !!row.subject && !row.retried && ["hold","failed","insufficient"].includes(stage),
    reasonCode,leaseExpired:stage!=="hold" && !!row.expired,retryOf:row.retry_of};
}

export async function listJobs(db,catalog,owner,auth,before,hash) {
  ok(catalog.schema===2 && (before===null || uuid(before)));
  const cursor = before===null ? "" :
    " AND j.rowid<(SELECT rowid FROM generation_jobs WHERE owner=? AND id=?)";
  const {results} = await db.prepare(projection+cursor+" ORDER BY j.rowid DESC LIMIT 25")
    .bind(owner,...(before===null ? [] : [owner,before])).all();
  const jobs = await Promise.all(results.slice(0,24).map(r=>project(catalog,auth,r,hash)));
  return {jobs,before:results.length>24 ? jobs.at(-1).jobId : null,runner:"offline"};
}

export async function requestJob(db,catalog,hash,owner,doc,auth) {
  ok(catalog.schema===2 && auth?.ok && /^[0-9a-f]{64}$/.test(hash));
  const {request,subject,kind,retryOf=null} = doc;
  ok(typeof request==="string" && /^[\w-]{16,100}$/.test(request)
    && typeof subject==="string" && Object.hasOwn(subjectNames,subject)
    && ["variant","authoring"].includes(kind)
    && (Object.hasOwn(doc,"retryOf") ? uuid(retryOf) && Object.keys(doc).length===4 : Object.keys(doc).length===3));
  const id=crypto.randomUUID(), now=Math.floor(Date.now()/1000);
  const seed=crypto.getRandomValues(new Uint32Array(1))[0] & 0x7fffffff;
  // D1 serializes these statements. No orphan detail on quota, duplicate
  // nonce or concurrent retry. Different nonces cannot duplicate active work.
  // Only a successfully inserted replacement may retire previous work.
  // A stale nonce, conflicting intent or rejected request makes no mutation.
  const superseded = `owner=? AND kind=? AND stage IN ('accepted','running','verifying','awaiting_approval')
    AND id IN (SELECT job FROM generation_work WHERE owner=? AND subject=? AND catalog<>?)
    AND EXISTS(SELECT 1 FROM generation_work WHERE job=? AND owner=?)`;
  const args=[owner,kind,owner,subject,hash,id,owner];
  const [,,,result] = await db.batch([
    db.prepare(`INSERT OR IGNORE INTO generation_jobs(id,owner,dedupe,kind,stage,retry_of,updated)
      SELECT ?,?,?,?,'accepted',?,? WHERE
      (SELECT count(*) FROM generation_jobs WHERE owner=? AND updated>?)<48
      AND NOT EXISTS(SELECT 1 FROM generation_jobs j JOIN generation_work w ON j.id=w.job
        WHERE j.owner=? AND j.kind=? AND w.subject=? AND w.catalog=? AND j.stage IN ('accepted','running','verifying','awaiting_approval'))
      AND (? IS NULL OR EXISTS(
        SELECT 1 FROM generation_jobs j JOIN generation_work w ON j.id=w.job
        WHERE j.owner=? AND j.id=? AND j.kind=? AND w.subject=?
        AND (j.stage IN ('hold','failed','insufficient') OR
          (w.catalog<>? AND j.stage IN ('accepted','running','verifying','awaiting_approval')))
        AND NOT EXISTS(SELECT 1 FROM generation_jobs x WHERE x.owner=j.owner AND x.retry_of=j.id)))`)
      .bind(id,owner,request,kind,retryOf,now,owner,now-3600,owner,kind,subject,hash,retryOf,owner,retryOf,kind,subject,hash),
    db.prepare(`INSERT INTO generation_work(job,owner,subject,catalog,seed,requested)
      SELECT id,owner,?,?,?,updated FROM generation_jobs WHERE owner=? AND id=?`)
      .bind(subject,hash,seed,owner,id),
    // Its process may still be running. Retire the old state, not the
    // reservation: it occupies the global slot through the original deadline.
    db.prepare(`UPDATE generation_jobs SET stage='hold',reason='input_changed',updated=unixepoch()
        WHERE ${superseded}`).bind(...args),
    db.prepare(projection+" AND j.dedupe=?").bind(owner,request),
  ]);
  const row = result.results[0];
  ok(row && row.subject===subject && row.catalog===hash && row.kind===kind && row.retry_of===retryOf);
  return project(catalog,auth,row,hash);
}
