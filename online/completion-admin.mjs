// Trusted operator module for a *local* D1 binding. No fetch route, token,
// public runner switch, production configuration, paid AI or release signing.
import {execFile} from "node:child_process";
import {existsSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {createHash} from "node:crypto";
import {authorizeCatalog, fingerprint, permitted, prepare} from "./contracts.mjs";

const sha = v=>typeof v==="string" && /^[0-9a-f]{64}$/.test(v);
const check = v=>{ if (!v) throw new RangeError("review unavailable"); };
const cwd = fileURLToPath(new URL("../",import.meta.url));

// Only the operator process has this adapter. All values arrive as data over
// stdin. No lease, owner, authentication key or configurable command is sent.
async function python(action, input, deadline=50000) {
  check(Number.isSafeInteger(deadline) && deadline>0 && deadline<=50000);
  const py = existsSync(cwd+".venv/bin/python") ? cwd+".venv/bin/python" : "python3";
  return new Promise((resolve,reject)=>{
    const fail = ()=>reject(new Error("local inspection failed"));
    const proc = execFile(py,["-B","-m","denken3.completion_runner",action],{
      cwd,timeout:action==="version"?6000:deadline,maxBuffer:8192,killSignal:"SIGKILL",
      env:{PATH:process.env.PATH,LANG:"C.UTF-8",PYTHONDONTWRITEBYTECODE:"1"},
    },(error,stdout)=>{
      if (error) return fail();
      try { resolve(JSON.parse(stdout)); } catch { fail(); }
    });
    proc.stdin.on("error",fail);
    proc.stdin.end(input ? JSON.stringify(input) : "");
  });
}

const waiting = "stage IN ('accepted','running','verifying')";
const noCurrent = `NOT EXISTS(SELECT 1 FROM generation_leases
    WHERE job=generation_jobs.id AND expires>unixepoch() AND finished IS NULL)`;

// The local operator selects one known job, not arbitrary learner input.
// A crashed reservation counts against budgets. Expired attempts never revive.
export async function claim(db,owner,job,catalog,code) {
  check(sha(owner) && sha(catalog) && sha(code));
  const input = await db.prepare(`SELECT w.job,w.catalog,w.subject,w.seed,j.kind
      FROM generation_work w JOIN generation_jobs j ON w.owner=j.owner AND w.job=j.id
      WHERE w.owner=? AND w.job=?`).bind(owner,job).first();
  check(input);
  const work = Object.freeze({...input,code}), pin = await fingerprint(work);
  const lease = crypto.randomUUID();
  const [,,started] = await db.batch([
    db.prepare(`UPDATE generation_jobs SET updated=unixepoch(),
      stage=CASE WHEN (SELECT count(*) FROM generation_leases WHERE job=?)>=2 THEN 'failed' ELSE 'hold' END,
      reason=CASE WHEN (SELECT count(*) FROM generation_leases WHERE job=?)>=2 THEN 'lease_exhausted' ELSE 'input_changed' END
      WHERE owner=? AND id=? AND ${waiting} AND ${noCurrent}
      AND (?<>? OR EXISTS(SELECT 1 FROM generation_leases WHERE job=? AND input_sha<>?)
           OR (SELECT count(*) FROM generation_leases WHERE job=?)>=2)`)
      .bind(job,job,owner,job,input.catalog,catalog,job,pin,job),
    db.prepare(`INSERT INTO generation_leases(lease,owner,job,claimed,expires,input_sha,code_sha)
      SELECT ?,owner,id,unixepoch(),unixepoch()+120,?,? FROM generation_jobs
      WHERE owner=? AND id=? AND ${waiting}
      AND EXISTS(SELECT 1 FROM generation_work WHERE job=generation_jobs.id
        AND owner=generation_jobs.owner AND catalog=? AND subject=? AND seed=?)
      AND kind=? AND (SELECT count(*) FROM generation_leases WHERE job=?)<2
      AND NOT EXISTS(SELECT 1 FROM generation_leases WHERE job=? AND input_sha<>?)
      AND NOT EXISTS(SELECT 1 FROM generation_leases WHERE expires>unixepoch() AND finished IS NULL)
      AND (SELECT count(*) FROM generation_leases WHERE claimed>unixepoch()-3600)<12
      AND (SELECT count(*) FROM generation_leases WHERE owner=? AND claimed>unixepoch()-3600)<4`)
      .bind(lease,pin,code,owner,job,catalog,work.subject,work.seed,work.kind,job,job,pin,owner),
    db.prepare(`UPDATE generation_jobs SET stage='running',reason=NULL,updated=unixepoch()
      WHERE owner=? AND id=? AND ${waiting} AND EXISTS(SELECT 1 FROM generation_leases WHERE lease=?)`)
      .bind(owner,job,lease),
  ]);
  return started.meta.changes===1 ? Object.freeze({owner,job,lease,work,pin}) : null;
}

// A digest string alone is not evidence of either the subprocess or readback.
// Receipts cannot be serialized, replayed from a previous claim or fabricated
// by the adapter caller. Crashed operators must reclaim and re-read both phases.
const evidence = new WeakMap();
export async function runnerCode() {
  const {code} = await python("version");
  check(sha(code));
  return code;
}

export async function reviewStep(db,ticket,action,deadline) {
  const {owner,job,lease,work,pin}=ticket;
  const inspect=action==="inspect";
  check((inspect || action==="prepare") && work.job===job && await fingerprint(work)===pin);
  const prior=await db.prepare(`SELECT l.output_sha FROM generation_leases l JOIN generation_jobs j
      ON j.id=l.job AND j.owner=l.owner WHERE l.lease=? AND l.owner=? AND l.job=?
      AND l.input_sha=? AND l.code_sha=? AND l.finished IS NULL AND l.claimed<=unixepoch()
      AND l.expires>unixepoch() AND j.stage=? AND (l.checked IS NOT NULL)=?`)
      .bind(lease,owner,job,pin,work.code,inspect?"verifying":"running",+inspect).first();
  check(prior);
  const result=await python(action,work,deadline);
  check(result.input===pin && sha(result.output) && result.approval==="pending" &&
    result.delivery==="HOLD" && result.compared===2 && (!inspect || prior.output_sha===result.output));
  const receipt=Object.freeze(result);
  evidence.set(receipt,{ticket,action});
  return receipt;
}

// Compare-and-swap both sidecar evidence and public stage in a D1 batch.
// The one-use event ensures a racing loser cannot publish its outcome.
export async function transition(db,ticket,stage,reason,receipt=null) {
  const {owner,job,lease,work,pin} = ticket;
  check(work.job===job && await fingerprint(work)===pin);
  const verifying=stage==="verifying", failed=stage==="failed";
  const previous = verifying || reason==="generation_failed" ? "running" : "verifying";
  const output=receipt?.output??null;
  if (!failed) {
    const issued=evidence.get(receipt);
    check(issued?.ticket===ticket && issued.action===(verifying?"prepare":"inspect")
      && (verifying || reason===receipt.reason));
  }
  if (verifying) check(reason===null && sha(output));
  else if (failed) check(["generation_failed","inspection_failed"].includes(reason) && receipt===null);
  else if (stage==="awaiting_approval") check(work.kind==="variant" && reason==="review_pending" && sha(output));
  else check(stage==="hold" && sha(output) &&
      (work.kind==="authoring" ? reason==="authoring_unavailable" : reason==="editor_review"));
  if (!failed) evidence.delete(receipt);
  const event = crypto.randomUUID();
  const [reservation,stageWrite] = await db.batch([
    db.prepare(`UPDATE generation_leases SET event=?,${verifying
      ? "checked=unixepoch(),output_sha=?" : "finished=unixepoch()"}
      WHERE lease=? AND owner=? AND job=? AND input_sha=? AND code_sha=?
      AND claimed<=unixepoch() AND expires>unixepoch() AND finished IS NULL
      AND ${previous==="running"?"checked IS NULL":"checked IS NOT NULL"}
      ${verifying ? `AND NOT EXISTS(SELECT 1 FROM generation_leases prior
        WHERE prior.job=? AND prior.output_sha IS NOT NULL AND prior.output_sha<>?)`
        : failed ? "" : "AND output_sha=?"}
      AND EXISTS(SELECT 1 FROM generation_jobs WHERE id=? AND owner=? AND stage=?)`)
      .bind(event,...(verifying?[output]:[]),lease,owner,job,pin,work.code,
        ...(verifying?[job,output]:failed?[]:[output]),job,owner,previous),
    db.prepare(`UPDATE generation_jobs SET stage=?,reason=?,updated=unixepoch()
      WHERE owner=? AND id=? AND stage=?
      AND EXISTS (SELECT 1 FROM generation_leases WHERE lease=? AND event=?)`)
      .bind(stage,reason,owner,job,previous,lease,event),
  ]);
  check(reservation.meta.changes===1 && stageWrite.meta.changes===1);
}

export async function runLocal(db,owner,job,catalog,deadline=50000) {
  check(Number.isSafeInteger(deadline) && deadline>0 && deadline<=50000);
  const code = await runnerCode();
  const ticket = await claim(db,owner,job,catalog,code);
  if (!ticket) return {claimed:false};
  let verifying=false;
  try {
    const candidate = await reviewStep(db,ticket,"prepare",deadline);
    await transition(db,ticket,"verifying",null,candidate);
    verifying=true;
    const proof = await reviewStep(db,ticket,"inspect",deadline);
    check(await fingerprint(proof)===await fingerprint(candidate));
    const stage = proof.reason==="review_pending"?"awaiting_approval":"hold";
    await transition(db,ticket,stage,proof.reason,proof);
    return {claimed:true,stage,reason:proof.reason,compared:proof.compared};
  } catch {
    const reason = verifying?"inspection_failed":"generation_failed";
    // Lease expiry/concurrent takeover must not alter the successor's row.
    await transition(db,ticket,"failed",reason);
    return {claimed:true,stage:"failed",reason};
  }
}

// Separate signed-release gate, NOT a conversion of an unsigned draft. The
// local operator pins the catalog digest independently (not from a learner).
// Only D fixed editions are supported here; A/B/C lack official signed joins.
export async function inspectSignedEdition(loadBytes,expected,trustPem,index) {
  const read = async key=>{
    check(sha(key));
    const bytes=await loadBytes(key);
    check(bytes instanceof Uint8Array && bytes.length<=524288 &&
      createHash("sha256").update(bytes).digest("hex")===key);
    return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
  };
  const catalog=await read(expected);
  const auth=await authorizeCatalog(catalog,trustPem);
  check(auth.mode==="signed" && auth.ok && Number.isSafeInteger(index) && index>=0);
  const course=catalog.courses[index];
  check(course?.mode==="D");
  const plan=await prepare(catalog,course,expected,read,auth);
  check(permitted(catalog,plan,auth));
  return {catalog:expected,edition:await fingerprint(course),count:plan.count,
    checked:"signature+rights+specialist+components",delivery:"HOLD"};
}
