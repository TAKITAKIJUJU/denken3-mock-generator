import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {paper} from "./phase1-fixture.mjs";
import {runtime} from "./test-runtime.mjs";
import {canonicalBytes,components,fingerprint,releaseStatement} from "./contracts.mjs";
import {claim,transition,runLocal,inspectSignedEdition,reviewStep,runnerCode} from "./completion-admin.mjs";

const digest = bytes => createHash("sha256").update(bytes).digest("hex");
const id=()=>crypto.randomUUID();
const submit=(subject="law",kind="variant")=>({request:id(),subject,kind});
const version="1".repeat(64), output="2".repeat(64);
async function setup(t) {
  const r = await runtime("","",true,{completion:true});
  t.after(()=>r.dispose());
  const open = async ()=>(await r.request("/api/jobs")).headers.get("set-cookie").split(";")[0];
  const first=await open(), second=await open();
  let ip=0;
  const api=async (path,body,expect=200,cookie=first)=>{
    const response=await r.request("/api/"+path,body,{cookie,ip:"192.0.2."+(++ip)});
    const value=await response.json();
    assert.equal(response.status,expect,path+" "+JSON.stringify(value).slice(0,120));
    return value;
  };
  const db=await r.db();
  const work=job=>db.prepare("SELECT * FROM generation_work WHERE job=?").bind(job).first();
  return {r,db,api,work,first,second};
}

test("job-only recovery, deduplication, non-secret projection and plan revalidation",async t=>{
  const {r,api,first,second}=await setup(t);
  const {code}=await api("recovery-code",{});
  const doc=submit();
  const [a,b]=await Promise.all([api("jobs",doc),api("jobs",doc)]);
  assert.deepEqual(a,b);
  assert.equal(a.stage,"accepted");
  assert.equal(a.planId,null);
  await api("jobs",{...doc,subject:"power"},409);
  await api("jobs",submit(),409);
  await api("plans",{index:0,request:doc.request},409);
  await api("start",{planId:a.jobId,request:id()},409);
  for (const extra of [{subject:"machines"},{kind:"assembly"},{stage:"ready"},{owner:"x"},
      {seed:123},{budget:1},{cost:0},{planId:id()},{retryOf:null},{reason:"x"},{lease:"x"}])
    await api("jobs",{...submit("power"),...extra},409);
  await api("jobs?owner=test",undefined,409);
  await api("jobs/claim",{},404);
  const other=await api("jobs",undefined,200,second);
  assert.equal(other.jobs.length,0);
  const restored=await r.request("/api/recover",{code});
  assert.equal(restored.headers.get("set-cookie").split(";")[0],first);
  const ready=await api("plans",{index:0,request:id()});
  const list=await api("jobs");
  assert.equal(list.jobs.length,2);
  assert.equal(list.jobs[0].planId,ready.planId);
  assert.equal(list.jobs[0].startable,true);
  assert.equal(list.runner,"offline");
  for (const job of list.jobs) {
    assert.equal(typeof job.leaseExpired,"boolean");
    assert.deepEqual(Object.keys(job).sort(),["jobId","kind","stage","subject","mode","label",
      "updated","planId","startable","attemptId","retryable","reasonCode","leaseExpired","retryOf"].sort());
  }
  assert(!/lease(?!Expired)|input_sha|catalog|seed|owner|secret|frozen|approval_key|correct|rationales/.test(JSON.stringify(list)));
  const revoked=structuredClone(r.bank);
  revoked.members[revoked.courses[0].keys[0]].rights.figures.decision="revoked";
  await r.replace(revoked);
  const held=(await api("jobs")).jobs[0];
  assert.equal(held.stage,"hold"); assert.equal(held.planId,null);
  await api("start",{planId:ready.planId,request:id()},409);
});

test("local operator runs the real Python adapter twice, never releases a draft",async t=>{
  const {api,db,work}=await setup(t);
  const {jobId}=await api("jobs",submit("law"));
  const {owner,catalog}=await work(jobId);
  const events=[];
  const status=await runLocal(db,owner,jobId,catalog,50000,event=>events.push(event));
  t.diagnostic(JSON.stringify(events));
  assert.deepEqual(events.map(e=>e.phase),["version","prepare","inspect"]);
  assert(events.every(e=>e.exitCode===0 && !e.fault && !e.timedOut && e.correlationId===jobId));
  assert.equal(status.claimed,true);
  assert.equal(status.compared,2,JSON.stringify(status));
  assert(["awaiting_approval","hold"].includes(status.stage));
  const {jobs:[row]}=await api("jobs");
  assert.equal(row.stage,status.stage);
  assert(!row.startable && !row.planId);
  const proof=await db.prepare("SELECT * FROM generation_leases WHERE job=?").bind(jobId).first();
  assert(proof.checked>=proof.claimed && proof.finished>=proof.checked && proof.output_sha.length===64);
  assert.equal(await claim(db,owner,jobId,catalog,version),null);
  assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,0);
  assert.equal((await db.prepare("SELECT count(*) n FROM attempts").first()).n,0);
});

test("reservations are atomic, owner-bound, expiring, version-pinned, bounded and single-use",async t=>{
  const {api,db,work,second}=await setup(t);
  const {jobId:job}=await api("jobs",submit("power"));
  const {owner,catalog}=await work(job);
  const code=await runnerCode();
  const reserve=()=>claim(db,owner,job,catalog,code);
  const race=await Promise.all([reserve(),reserve(),reserve()]);
  assert.equal(race.filter(Boolean).length,1);
  const ticket=race.find(Boolean);
  assert.equal((await api("jobs")).jobs[0].stage,"running");
  await assert.rejects(claim(db,"a".repeat(64),job,catalog,version));
  await assert.rejects(transition(db,{...ticket,owner:"b".repeat(64)},"verifying",null,output));
  await assert.rejects(transition(db,{...ticket,work:{...ticket.work,seed:ticket.work.seed+1}},"verifying",null,output));
  await assert.rejects(transition(db,ticket,"ready",null,output));
  await assert.rejects(transition(db,ticket,"awaiting_approval","review_pending",output));
  const review=async token=>{
    const real=await reviewStep(db,token,"prepare");
    await assert.rejects(transition(db,token,"verifying",null,real.output));
    await assert.rejects(transition(db,token,"verifying",null,{...real}));
    await transition(db,token,"verifying",null,real);
    return real;
  };
  const prepared=await review(ticket);
  assert.equal((await api("jobs")).jobs[0].stage,"verifying");
  await assert.rejects(transition(db,ticket,"awaiting_approval","review_pending",version));
  const expire=lease=>db.prepare(`UPDATE generation_leases SET claimed=claimed-180,
     expires=expires-180,checked=checked-180 WHERE lease=?`).bind(lease).run();
  assert.equal((await api("jobs")).jobs[0].leaseExpired,false);
  await expire(ticket.lease);
  assert.equal((await api("jobs")).jobs[0].leaseExpired,true);
  const restarted=await reserve();
  assert(restarted && restarted.pin===ticket.pin && restarted.lease!==ticket.lease);
  await assert.rejects(transition(db,ticket,"failed","inspection_failed"));
  assert.equal((await api("jobs")).jobs[0].leaseExpired,false);
  await assert.rejects(transition(db,restarted,"verifying",null,version));
  await assert.rejects(transition(db,restarted,"verifying",null,prepared));
  assert.deepEqual(await review(restarted),prepared);
  const inspected=await reviewStep(db,restarted,"inspect");
  await assert.rejects(transition(db,restarted,"awaiting_approval","review_pending",inspected.output));
  const completed=await Promise.allSettled([
    transition(db,restarted,inspected.reason==="review_pending"?"awaiting_approval":"hold",inspected.reason,inspected),
    transition(db,restarted,"failed","inspection_failed"),
  ]);
  assert.equal(completed.filter(x=>x.status==="fulfilled").length,1);
  assert.equal(await reserve(),null);

  const {jobId:d}=await api("jobs",submit("law","authoring"));
  const dClaim=await claim(db,owner,d,catalog,code);
  await review(dClaim);
  await assert.rejects(transition(db,dClaim,"awaiting_approval","review_pending",output));
  const baseline=await reviewStep(db,dClaim,"inspect");
  await assert.rejects(transition(db,dClaim,"awaiting_approval","review_pending",baseline));
  await transition(db,dClaim,"hold","authoring_unavailable",baseline);
  assert.equal((await api("jobs")).jobs[0].retryable,true);
  const retry={...submit("law","authoring"),retryOf:d};
  await api("jobs",retry,409,second);
  await api("jobs",{...retry,subject:"theory"},409);
  const next=await api("jobs",retry);
  assert.deepEqual(await api("jobs",retry),next);
  await api("jobs",{...retry,request:id()},409);
  const last=await claim(db,owner,next.jobId,catalog,version);
  await transition(db,last,"failed","generation_failed");
  const other=await api("jobs",submit("law"));
  assert.equal(await claim(db,owner,other.jobId,catalog,version),null);
  assert.equal((await api("jobs")).jobs[0].stage,"accepted");
  assert.equal((await db.prepare("SELECT count(*) n FROM generation_leases").first()).n,4);
});

test("lease exhaustion, changed inputs, keyset paging and 48 combined jobs per hour",async t=>{
  const {api,db,work,r,first}=await setup(t);
  const a=await api("jobs",submit("power")), b=await api("jobs",submit("theory"));
  const {owner,catalog}=await work(a.jobId);
  for (let i=0;i<2;i++) {
    const c=await claim(db,owner,a.jobId,catalog,version);
    await db.prepare("UPDATE generation_leases SET claimed=claimed-200,expires=expires-200 WHERE lease=?").bind(c.lease).run();
    await assert.rejects(transition(db,c,"failed","generation_failed"));
  }
  assert.equal(await claim(db,owner,a.jobId,catalog,version),null);
  assert.equal(await claim(db,owner,b.jobId,output,version),null);
  assert.deepEqual((await api("jobs")).jobs.map(x=>x.reasonCode),["input_changed","lease_exhausted"]);
  await db.batch(Array.from({length:45},()=>db.prepare(`INSERT INTO generation_jobs
    (id,owner,dedupe,kind,stage,reason,updated) VALUES(?,?,?,'assembly','failed','not customer visible',unixepoch())`)
    .bind(id(),owner,id())));
  const docs=[submit("power"),submit("law"),submit("theory")];
  const replies=await Promise.all(docs.map(doc=>r.request("/api/jobs",doc,{cookie:first})));
  assert.deepEqual(replies.map(x=>x.status).sort(),[200,409,409]);
  await api("jobs",docs[replies.findIndex(x=>x.status===200)]);
  const page=await api("jobs");
  const last=await api("jobs?before="+page.before);
  assert.equal(new Set([...page.jobs,...last.jobs].map(j=>j.jobId)).size,48);
  assert.equal(last.before,null);
  assert(!JSON.stringify(page).includes("customer visible"));
  assert.equal((await db.prepare("SELECT count(*) n FROM generation_work").first()).n,3);
});

test("isolated fixed edition preflight demands a pinned signed version and both decisions",async t=>{
  const dir=await mkdtemp(join(tmpdir(),"completion-preflight-"));
  t.after(()=>rm(dir,{recursive:true,force:true}));
  const bank=await paper(dir);
  const keys=await crypto.subtle.generateKey("Ed25519",true,["sign","verify"]);
  const spki=Buffer.from(await crypto.subtle.exportKey("spki",keys.publicKey)).toString("base64");
  const pem="-----BEGIN PUBLIC KEY-----\n"+spki+"\n-----END PUBLIC KEY-----";
  // Ephemeral training fixture only. No real registry, output or credentials.
  for (const [key,m] of Object.entries(bank.members)) {
    m.state="approved";
    const h=m.versions;
    m.audit={checkerVersion:"3",candidateRef:{id:m.binding.meta.id,revision:1},
      candidateSha256:await fingerprint([key,"test"]),dependencySha256:await fingerprint([key,"deps"]),
      localHashes:h,auditInputHash:await fingerprint(["3",h.body,h.figures])};
    for (const gate of ["rights","specialist"]) for (const c of components)
      Object.assign(m[gate][c],{decision:"approved",sourceHash:h[c],reviewSha256:await fingerprint([key,"fixture"])});
  }
  const check=async (b,trust=pem,corrupt=false)=>{
    const signature=Buffer.from(await crypto.subtle.sign("Ed25519",keys.privateKey,canonicalBytes(releaseStatement(b)))).toString("hex");
    const bytes=canonicalBytes({...b,release:{purpose:"denken3-schema2-release-v1",signature}});
    const pin=digest(bytes);
    return inspectSignedEdition(async key=>key===pin?bytes:corrupt?new Uint8Array():
      readFile(join(dir,"objects",key)),pin,trust,0);
  };
  assert.equal((await check(bank)).delivery,"HOLD");
  await assert.rejects(check(bank,"invalid"));
  await assert.rejects(check(bank,pem,true));
  for (const gate of ["rights","specialist"]) {
    const invalid=structuredClone(bank);
    invalid.members[bank.courses[0].keys[0]][gate].scoring.decision="pending";
    await assert.rejects(check(invalid));
  }
});

test("two operator processes race against one persisted lease and a killed claimant cannot finish",async t=>{
  // Reach the same SQLite writer through independent processes. Miniflare
  // CAS is covered separately above; neither test calls a live D1 binding.
  const {DatabaseSync}=await import("node:sqlite");
  const {spawn}=await import("node:child_process");
  const {once}=await import("node:events");
  const dir=await mkdtemp(join(tmpdir(),"completion-claims-")), file=join(dir,"fixture.db");
  const sql=new DatabaseSync(file);
  const children=[];
  t.after(async()=>{
    for (const child of children) if (child.exitCode===null && child.signalCode===null) child.kill();
    sql.close();
    await rm(dir,{recursive:true,force:true});
  });
  for (const name of ["0001_attempts","0002_plans","0004_generation"])
    sql.exec(await readFile(new URL("./migrations/"+name+".sql",import.meta.url),"utf8"));
  const owner="a".repeat(64),job=id(),catalog="3".repeat(64);
  sql.prepare("INSERT INTO generation_jobs VALUES(?,?,?,'variant','accepted',NULL,NULL,NULL,unixepoch())")
    .run(job,owner,id());
  sql.prepare("INSERT INTO generation_work VALUES(?,?,'theory',?,10,unixepoch())").run(job,owner,catalog);
  const source=`
    import {DatabaseSync} from "node:sqlite";
    import {claim} from "./completion-admin.mjs";
    const sql=new DatabaseSync(process.argv[1]);
    sql.exec("PRAGMA busy_timeout=5000");
    const db={
      prepare(query) {
        const stmt=sql.prepare(query);
        return {bind(...params){return {first:()=>stmt.get(...params),run:()=>({meta:stmt.run(...params)})}}};
      },
      batch(ops) {
        sql.exec("BEGIN IMMEDIATE");
        try {const rows=ops.map(o=>o.run());sql.exec("COMMIT");return rows;}
        catch(e) {sql.exec("ROLLBACK");throw e;}
      },
    };
    process.send("ready");
    process.once("message",async args=>{
      const won=!!await claim(db,...args);
      process.send(won);
      if (won) setInterval(()=>{},1000);
      else process.disconnect();
    });
  `;
  const ready=Array.from({length:2},()=>{
    const child=spawn(process.execPath,["--input-type=module","-e",source,file],
      {cwd:new URL("./",import.meta.url),stdio:["ignore","ignore","ignore","ipc"]});
    children.push(child);
    return once(child,"message");
  });
  await Promise.all(ready);
  const wins=await Promise.all(children.map(async c=>{
    const result=once(c,"message"); c.send([owner,job,catalog,version]); return (await result)[0];
  }));
  assert.equal(wins.filter(Boolean).length,1);
  const winner=children[wins.indexOf(true)];
  const ended=once(winner,"exit");
  winner.kill("SIGKILL");
  assert.equal((await ended)[1],"SIGKILL");
  assert.equal(sql.prepare("SELECT count(*) n FROM generation_leases WHERE finished IS NULL").get().n,1);
  assert.equal(sql.prepare("SELECT stage FROM generation_jobs").get().stage,"running");
  assert.equal(sql.prepare("SELECT count(*) n FROM plans").get().n,0);
});

test("operator deadline, changed code after interruption and an incomplete packet cannot publish",async t=>{
  const {api,db,work}=await setup(t);
  const {jobId:a}=await api("jobs",submit("theory"));
  const {owner,catalog}=await work(a);
  await assert.rejects(runLocal(db,owner,a,catalog,50001));
  const failed={claimed:true,stage:"failed",reason:"generation_failed"};
  assert.deepEqual(await runLocal(db,owner,a,catalog,1),failed);
  const {jobId:b}=await api("jobs",submit("power"));
  const ticket=await claim(db,owner,b,catalog,version);
  await db.prepare("UPDATE generation_leases SET claimed=claimed-180,expires=expires-180 WHERE lease=?").bind(ticket.lease).run();
  assert.equal(await claim(db,owner,b,catalog,output),null);
  const {jobId:c}=await api("jobs",submit("law"));
  const {subject,seed}=await work(c);
  const pin=await fingerprint({job:c,catalog,subject,seed,code:await runnerCode(),kind:"variant"});
  const {mkdir,writeFile}=await import("node:fs/promises");
  const root=new URL("../.catalog-data/completion-review/",import.meta.url);
  await mkdir(root,{recursive:true,mode:0o700});
  const partial=new URL(pin+"/",root);
  await mkdir(partial,{mode:0o700});
  t.after(()=>rm(partial,{force:true,recursive:true}));
  await writeFile(new URL("manifest.json",partial),"{",{mode:0o600});
  const trace=[];
  assert.deepEqual(await runLocal(db,owner,c,catalog,50000,e=>trace.push(e)),failed);
  t.diagnostic(JSON.stringify(trace));
  assert(trace.at(-1).phase==="prepare" && trace.at(-1).exitCode===4 &&
    trace.at(-1).fault==="packet_mismatch" && !trace.at(-1).timedOut);
  const list=await api("jobs");
  assert.deepEqual(list.jobs.map(j=>j.reasonCode),["generation_failed","input_changed","generation_failed"]);
  assert(list.jobs.every(j=>!j.startable && !j.planId));
  assert.equal((await db.prepare("SELECT count(*) n FROM generation_leases WHERE checked IS NOT NULL").first()).n,0);
});

test("the last plan slot and the global operator budget are independent and atomic", async t=>{
  const {r,db,api,first,work}=await setup(t);
  const doc={index:0,request:id()};
  const initial=await api("plans",doc);
  await db.batch(Array.from({length:22},()=>db.prepare(`INSERT INTO plans
    SELECT ?,owner,?,course_index,created,frozen FROM plans WHERE id=?`).bind(id(),id(),initial.planId)));
  const contested=await Promise.all([1,2,3].map(()=>r.request("/api/plans",{index:0,request:id()},{cookie:first})));
  assert.deepEqual(contested.map(r=>r.status).sort(),[200,409,409]);
  assert.deepEqual(await api("plans",doc),initial);
  assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,24);
  assert.equal((await db.prepare("SELECT count(*) n FROM generation_jobs WHERE stage='ready'").first()).n,2);
  for (let i=0; i<13; i++) {
    const cookie=(await r.request("/api/jobs")).headers.get("set-cookie").split(";")[0];
    const {jobId}=await api("jobs",submit("law"),200,cookie);
    const {owner,catalog}=await work(jobId);
    const reservation=await claim(db,owner,jobId,catalog,version);
    if (i<12) await transition(db,reservation,"failed","generation_failed");
    else assert.equal(reservation,null);
  }
  assert.equal((await db.prepare("SELECT count(*) n FROM generation_leases").first()).n,12);
});

test("an awaiting-review request suppresses duplicates on the same catalog only",async t=>{
  const {api,db,work,r,second}=await setup(t);
  const original=submit("theory"), first=await api("jobs",original);
  const {owner}=await work(first.jobId);
  await db.prepare("UPDATE generation_jobs SET stage='awaiting_approval',reason='review_pending' WHERE id=?")
    .bind(first.jobId).run();
  assert.equal((await api("jobs",original)).jobId,first.jobId);
  await api("jobs",submit("theory"),409);
  const other=await api("jobs",submit("theory"),200,second);
  assert.notEqual(other.jobId,first.jobId);
  const view=await api("jobs");
  assert.equal(view.jobs.length,1);
  assert.equal(view.jobs[0].stage,"awaiting_approval");
  await r.replace({...r.bank,courses:r.bank.courses.map((c,i)=>i?c:{...c,label:c.label+" (revision)"})});
  const replacement=await api("jobs",submit("theory"));
  assert.notEqual(replacement.jobId,first.jobId);
  const retired=await (await r.db()).prepare("SELECT stage,reason FROM generation_jobs WHERE owner=? AND id=?")
    .bind(owner,first.jobId).first();
  assert.deepEqual(retired,{stage:"hold",reason:"input_changed"});
});

test("a stale runner pin yields one bound HOLD event, not a draft or reusable receipt",async t=>{
  const {api,db,work,second}=await setup(t);
  const {jobId}=await api("jobs",submit("law"));
  const {owner,catalog}=await work(jobId);
  const ticket=await claim(db,owner,jobId,catalog,version);
  const error=await reviewStep(db,ticket,"prepare").catch(e=>e);
  assert.equal(error.fault,"dependency_changed");
  await assert.rejects(transition(db,ticket,"hold","input_changed",{...error}));
  await assert.rejects(transition(db,{...ticket},"hold","input_changed",error));
  await assert.rejects(transition(db,ticket,"verifying",null,error));
  await transition(db,ticket,"hold","input_changed",error);
  await assert.rejects(transition(db,ticket,"hold","input_changed",error));
  const {jobs:[row]}=await api("jobs");
  assert.equal(row.stage,"hold");
  assert.equal(row.reasonCode,"input_changed");
  assert(row.retryable && row.jobId===jobId && !row.startable && !row.planId);
  assert.deepEqual((await api("jobs",undefined,200,second)).jobs,[]);
  assert.deepEqual(await db.prepare(`SELECT output_sha, checked, finished IS NOT NULL as complete
    FROM generation_leases WHERE job=?`).bind(jobId).first(),{output_sha:null,checked:null,complete:1});
});

test("operator diagnostics record deadline and signal without leaking either",async t=>{
  const {api,db,work}=await setup(t);
  const {jobId}=await api("jobs",submit("law"));
  const {owner,catalog}=await work(jobId);
  const events=[];
  const result=await runLocal(db,owner,jobId,catalog,1,event=>{
    events.push(event);
    throw new Error("log writer unavailable");
  });
  assert.deepEqual(result,{claimed:true,stage:"failed",reason:"generation_failed"});
  assert.deepEqual(events.map(e=>e.phase),["version","prepare"]);
  const [v,d]=events;
  assert.equal(v.exitCode,0);
  assert.equal(d.fault,"deadline");
  assert(d.timedOut && d.deadlineMs===1 && d.signal==="SIGKILL" && d.exitCode===null);
  for (const e of events) {
    assert.equal(e.correlationId,jobId);
    assert(Number.isSafeInteger(e.elapsedMs) && e.elapsedMs>=0);
    assert.deepEqual(Object.keys(e).sort(),["code","correlationId","deadlineMs","elapsedMs","exitCode",
      "fault","load1","phase","rssMiB","signal","timedOut"]);
    assert.equal(e.code,v.code);
    assert.match(e.code,/^[a-f0-9]{64}$/);
    assert(e.rssMiB>0 && e.load1>=0);
    assert(JSON.stringify(e).length<320);
  }
  const {jobs:[row]}=await api("jobs");
  assert(row.jobId===d.correlationId && row.reasonCode==="generation_failed" && row.retryable);
  assert(!/deadline|diagnostic|exitCode|stderr|signal|timedOut|input_sha|seed|lease(?!Expired)/.test(JSON.stringify(row)));
});

test("typed proof holds at prepare/inspect are not receipts; I/O, signal and spawn fail closed", async t=>{
  const {r,api,db,work}=await setup(t);
  // Test-process-only instrumentation; no runner switch in the adapter.
  // Preserve execFile pipes, Python exit translation, D1 CAS and HTTP projection.
  const {default:child}=await import("node:child_process");
  const {syncBuiltinESMExports}=await import("node:module");
  const exec=child.execFile;
  let action, injection;
  const hook=t.mock.method(child,"execFile",(py,args,...rest)=>{
    if (args.at(-1)!==action || !args.includes("denken3.completion_runner"))
      return exec(py,args,...rest);
    if (injection==="spawn") return exec("/no-such-test-runner/denki",args,...rest);
    return exec(py,["-B","-c",injection,action],...rest);
  });
  syncBuiltinESMExports();
  t.after(()=>{hook.mock.restore(); syncBuiltinESMExports();});
  const stop=reason=>`
from denken3 import completion_runner as runner
from denken3.knowledge import logic
def stop(*args):
    raise logic._SolverStopped("${reason}")
logic._Solver.check=stop
runner.main()
`;
  for (const [phase,script,fault,code,held] of [
    ["prepare",stop("timeout"),"solver_timeout",5,true],
    ["prepare",stop("resource_limit"),"solver_budget",6,true],
    ["inspect",stop("unsupported"),"solver_unknown",8,true],
    ["prepare","import os, signal; os.kill(os.getpid(),signal.SIGKILL)","signal",null,false],
    ["prepare","spawn","spawn_failed",null,false],
    ["prepare","import sys; sys.exit(7)","storage_failure",7,false],
    ["prepare","print('{}')","packet_mismatch",0,false],
  ]) {
    action=phase;
    injection=script;
    const cookie=(await r.request("/api/jobs")).headers.get("set-cookie").split(";")[0];
    const {jobId}=await api("jobs",submit(phase==="inspect"?"law":"power"),200,cookie);
    const {owner,catalog}=await work(jobId);
    const events=[];
    const status=await runLocal(db,owner,jobId,catalog,50000,async e=>{
      events.push(e);
      throw new Error("offline diagnostic collector");
    });
    const last=events.at(-1);
    t.diagnostic(JSON.stringify(last));
    assert.equal(last.phase,phase);
    assert.equal(last.fault,fault);
    assert.equal(last.exitCode,code);
    assert.equal(last.signal,fault==="signal"?"SIGKILL":null);
    assert(!last.timedOut);
    const {jobs:[row]}=await api("jobs",undefined,200,cookie);
    const reason=held?"verification_incomplete":"generation_failed";
    assert.deepEqual(status,{claimed:true,stage:held?"hold":"failed",reason});
    assert(row.retryable && row.stage===status.stage && row.reasonCode===reason && !row.planId && !row.startable);
    assert(!/solver|storage_failure|signal|spawn_failed|input_sha|owner|seed|exitCode|load1|rssMiB|packet_mismatch/.test(JSON.stringify(row)));
    const lease=await db.prepare("SELECT * FROM generation_leases WHERE job=?").bind(jobId).first();
    assert(lease.finished && lease.event);
    assert.equal(lease.checked!==null,phase==="inspect");
    assert.equal(lease.output_sha!==null,phase==="inspect");
    assert.equal(await claim(db,owner,jobId,catalog,version),null);
  }
  assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,0);
});

test("a broken direct operator logger cannot reject a version response",async ()=>{
  const code=await runnerCode(()=>{throw new Error("synchronous logger unavailable");});
  assert.match(code,/^[a-f0-9]{64}$/);
  assert.equal(await runnerCode(async ()=>{throw new Error("async logger unavailable");}),code);
});
