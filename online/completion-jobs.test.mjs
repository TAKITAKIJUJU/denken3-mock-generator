import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {paper} from "./phase1-fixture.mjs";
import {runtime} from "./test-runtime.mjs";
import {canonicalBytes,components,fingerprint,releaseStatement} from "./contracts.mjs";
import {claim,transition,runLocal,inspectSignedEdition} from "./completion-admin.mjs";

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
  const status=await runLocal(db,owner,jobId,catalog);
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
  const reserve=()=>claim(db,owner,job,catalog,version);
  const race=await Promise.all([reserve(),reserve(),reserve()]);
  assert.equal(race.filter(Boolean).length,1);
  const ticket=race.find(Boolean);
  assert.equal((await api("jobs")).jobs[0].stage,"running");
  await assert.rejects(claim(db,"a".repeat(64),job,catalog,version));
  await assert.rejects(transition(db,{...ticket,owner:"b".repeat(64)},"verifying",null,output));
  await assert.rejects(transition(db,{...ticket,work:{...ticket.work,seed:ticket.work.seed+1}},"verifying",null,output));
  await assert.rejects(transition(db,ticket,"ready",null,output));
  await assert.rejects(transition(db,ticket,"awaiting_approval","review_pending",output));
  const review=token=>transition(db,token,"verifying",null,output);
  await review(ticket);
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
  await review(restarted);
  const completed=await Promise.allSettled([
    transition(db,restarted,"awaiting_approval","review_pending",output),
    transition(db,restarted,"failed","inspection_failed"),
  ]);
  assert.equal(completed.filter(x=>x.status==="fulfilled").length,1);
  assert.equal(await reserve(),null);

  const {jobId:d}=await api("jobs",submit("law","authoring"));
  const dClaim=await claim(db,owner,d,catalog,version);
  await review(dClaim);
  await assert.rejects(transition(db,dClaim,"awaiting_approval","review_pending",output));
  await transition(db,dClaim,"hold","authoring_unavailable",output);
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
