// Trusted operator module for a *local* D1 binding. No fetch route, token,
// public runner switch, production configuration, paid AI or release signing.
import {execFile} from "node:child_process";
import {loadavg} from "node:os";
import {existsSync,writeSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {createHash} from "node:crypto";
import {authorizeCatalog, fingerprint, permitted, prepare} from "./contracts.mjs";

const sha = v=>typeof v==="string" && /^[0-9a-f]{64}$/.test(v);
const check = v=>{ if (!v) throw new RangeError("review unavailable"); };
const cwd = fileURLToPath(new URL("../",import.meta.url));

// Operator-only diagnostics. The existing, owner-scoped public jobId serves
// as correlation ID; never append diagnostics to a job reason or return them
// to the browser. No stdout/stderr, paths, seed, lease or owner in events.
// Private protocol paired with completion_runner.Exit. Contradictory
// premises are distinct from a failed search, timeout or ordinary FALSE.
const faults = new Map([[1,"child_failed"],[2,"invalid_input"],[3,"dependency_changed"],
  [4,"packet_mismatch"],[5,"solver_timeout"],[6,"solver_budget"],[7,"storage_failure"],
  [8,"solver_unknown"],[9,"premises_unsat"],[10,"insufficient"]]);
const heldFaults = new Map([
  ["dependency_changed","input_changed"],
  ...["solver_timeout","solver_budget","solver_unknown","premises_unsat","insufficient"]
    .map(fault=>[fault,"verification_incomplete"]),
]);
class AdapterFault extends Error {
  constructor(fault) { super("local inspection failed"); this.fault=fault; }
}
function diagnostics(job,sink) {
  const correlationId = typeof job==="string" && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(job)
    ? job : null;
  let code=null;
  return (phase,start,fault,details={})=>{
    // Even collecting diagnostics must not gate a transition. These samples
    // are operator RSS and host 1-minute load, NOT child memory or Worker CPU.
    try {
      if (sha(details.code)) code=details.code;
      const event=Object.freeze({correlationId,phase,fault,
        elapsedMs:Math.round(performance.now()-start),...details,code,
        rssMiB:Math.round(process.memoryUsage.rss()/1048576),
        load1:Math.round(loadavg()[0]*100)/100});
      if (sink) Promise.resolve(sink(event)).catch(()=>{});
      else if (fault) writeSync(2,JSON.stringify(event)+"\n");
    } catch { /* operator log sink unavailable */ }
  };
}

// Only the operator process has this adapter. All values arrive as data over
// stdin. No lease, owner, authentication key or configurable command is sent.
async function python(action, input, deadline=50000, report, valid) {
  check(Number.isSafeInteger(deadline) && deadline>0 && deadline<=50000);
  const py = existsSync(cwd+".venv/bin/python") ? cwd+".venv/bin/python" : "python3";
  const deadlineMs=action==="version"?6000:deadline, start=performance.now();
  return new Promise((resolve,reject)=>{
    let timedOut=false, writeFailed=false;
    const proc = execFile(py,["-B","-m","denken3.completion_runner",action],{
      cwd,maxBuffer:8192,killSignal:"SIGKILL",
      env:{PATH:process.env.PATH,LANG:"C.UTF-8",PYTHONDONTWRITEBYTECODE:"1"},
    },(error,stdout)=>{
      clearTimeout(timer);
      const exitCode=error ? (Number.isSafeInteger(error.code)?error.code:null) : 0;
      const signal=/^SIG[A-Z0-9]{1,12}$/.test(error?.signal) ? error.signal : null;
      let fault=null, result;
      // Under contention the poll callback may beat an overdue timer.
      // A successful but late response cannot enter the receipt map.
      if (!error && performance.now()-start>=deadlineMs) timedOut=true;
      if (timedOut) fault="deadline";
      else if (error?.code==="ERR_CHILD_PROCESS_STDIO_MAXBUFFER") fault="output_limit";
      else if (signal) fault="signal";
      else if (error) fault=faults.get(exitCode) ?? (exitCode===null?"spawn_failed":"child_failed");
      else if (writeFailed) fault="stdin_failed";
      else {
        try {
          result=JSON.parse(stdout);
          if (!valid(result)) fault="packet_mismatch";
        } catch {fault="invalid_output";}
      }
      const code=action==="version" ? (!fault ? result.code : null) : input.code;
      try {
        const event=report?.(action,start,fault,{exitCode,signal,timedOut,deadlineMs,code});
        Promise.resolve(event).catch(()=>{});
      } catch { /* direct reviewStep/runnerCode diagnostic unavailable */ }
      if (fault) reject(new AdapterFault(fault));
      else resolve(result);
    });
    // Record who issued the kill. An unrelated SIGKILL is not a timeout.
    const timer=setTimeout(()=>{timedOut=proc.kill("SIGKILL");},deadlineMs);
    // Wait for the bounded process result even if it closes stdin early.
    proc.stdin.on("error",()=>{writeFailed=true;});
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
export async function runnerCode(report) {
  const {code} = await python("version",null,undefined,report ?? diagnostics(null),
    result=>result && Object.keys(result).join(" ")==="code" && sha(result.code));
  return code;
}

export async function reviewStep(db,ticket,action,deadline,report) {
  const {owner,job,lease,work,pin}=ticket;
  const inspect=action==="inspect";
  check((inspect || action==="prepare") && work.job===job && await fingerprint(work)===pin);
  const prior=await db.prepare(`SELECT l.output_sha FROM generation_leases l JOIN generation_jobs j
      ON j.id=l.job AND j.owner=l.owner WHERE l.lease=? AND l.owner=? AND l.job=?
      AND l.input_sha=? AND l.code_sha=? AND l.finished IS NULL AND l.claimed<=unixepoch()
      AND l.expires>unixepoch() AND j.stage=? AND (l.checked IS NOT NULL)=?`)
      .bind(lease,owner,job,pin,work.code,inspect?"verifying":"running",+inspect).first();
  check(prior);
  const valid=result=>result && Object.keys(result).sort().join(" ")==="approval compared delivery input output reason" &&
    (work.kind==="authoring" ? result.reason==="authoring_unavailable" :
        ["editor_review","review_pending"].includes(result.reason)) && result.input===pin && sha(result.output) && result.approval==="pending" &&
    result.delivery==="HOLD" && result.compared===2 && (!inspect || prior.output_sha===result.output);
  let result;
  try { result=await python(action,work,deadline,report ?? diagnostics(job),valid); }
  catch (error) {
    if (error instanceof AdapterFault && heldFaults.has(error.fault))
      evidence.set(error,{ticket,action,hold:heldFaults.get(error.fault)});
    throw error;
  }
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
  const held=stage==="hold" && ["input_changed","verification_incomplete"].includes(reason);
  const issued=evidence.get(receipt);
  const previous = (verifying || reason==="generation_failed" || (held && issued?.action==="prepare"))
    ? "running" : "verifying";
  const output=receipt?.output??null;
  if (!failed && !held) {
    check(issued?.ticket===ticket && !issued.hold && issued.action===(verifying?"prepare":"inspect")
      && (verifying || reason===receipt.reason));
  }
  if (held) check(issued?.ticket===ticket && issued.hold===reason);
  else if (verifying) check(reason===null && sha(output));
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
        : (failed || held) ? "" : "AND output_sha=?"}
      AND EXISTS(SELECT 1 FROM generation_jobs WHERE id=? AND owner=? AND stage=?)`)
      .bind(event,...(verifying?[output]:[]),lease,owner,job,pin,work.code,
        ...(verifying?[job,output]:(failed||held)?[]:[output]),job,owner,previous),
    db.prepare(`UPDATE generation_jobs SET stage=?,reason=?,updated=unixepoch()
      WHERE owner=? AND id=? AND stage=?
      AND EXISTS (SELECT 1 FROM generation_leases WHERE lease=? AND event=?)`)
      .bind(stage,reason,owner,job,previous,lease,event),
  ]);
  check(reservation.meta.changes===1 && stageWrite.meta.changes===1);
}

export async function runLocal(db,owner,job,catalog,deadline=50000,onDiagnostic) {
  check(Number.isSafeInteger(deadline) && deadline>0 && deadline<=50000);
  const report=diagnostics(job,onDiagnostic);
  let phase="version", start=performance.now(), ticket;
  try {
    const code = await runnerCode(report);
    phase="claim"; start=performance.now();
    ticket=await claim(db,owner,job,catalog,code);
    if (!ticket) return {claimed:false};
    phase="prepare"; start=performance.now();
    const candidate = await reviewStep(db,ticket,"prepare",deadline,report);
    phase="commit_prepare"; start=performance.now();
    await transition(db,ticket,"verifying",null,candidate);
    phase="inspect"; start=performance.now();
    const proof = await reviewStep(db,ticket,"inspect",deadline,report);
    check(await fingerprint(proof)===await fingerprint(candidate));
    const stage = proof.reason==="review_pending"?"awaiting_approval":"hold";
    phase="commit_inspect"; start=performance.now();
    await transition(db,ticket,stage,proof.reason,proof);
    return {claimed:true,stage,reason:proof.reason,compared:proof.compared};
  } catch (error) {
    if (!(error instanceof AdapterFault)) report(phase,start,"state_or_receipt_rejected");
    if (!ticket) throw new Error("local reservation unavailable");
    const held=evidence.get(error)?.hold;
    const stage=held?"hold":"failed";
    const reason=held ?? (
      (phase==="inspect" || phase==="commit_inspect")?"inspection_failed":"generation_failed");
    // Even a process error may not override a successor, a changed catalog
    // or a transition that was committed before its reply was lost.
    const stopped=performance.now();
    try { await transition(db,ticket,stage,reason,held?error:null); }
    catch {
      report("stop",stopped,"transition_not_confirmed");
      throw new Error("local transition unavailable");
    }
    return {claimed:true,stage,reason};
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
  const plan=await prepare(catalog,course,expected,read,{...auth,enforceDisplay:true});
  check(permitted(catalog,plan,auth));
  return {catalog:expected,edition:await fingerprint(course),count:plan.count,
    checked:"signature+rights+specialist+components",delivery:"HOLD"};
}
