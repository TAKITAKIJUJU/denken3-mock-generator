import {test} from "node:test";
import assert from "node:assert/strict";
import {runtime} from "./test-runtime.mjs";
import {fixtureIssuer,installSignedFixture} from "./completion-multi-fixture.mjs";
import {fingerprint} from "./contracts.mjs";
import {previewVariantApproval,registerApprovedVariant} from "./completion-registration.mjs";
import {importSignedEdition} from "./completion-import.mjs";

test("an independently signed C decision can register only its exact checked, owned job",async t=>{
  const r=await runtime("","",true,{completion:true});t.after(()=>r.dispose());
  const open=async ()=>(await r.request("/api/jobs")).headers.get("set-cookie").split(";")[0];
  const own=await open(),other=await open();
  let i=81;
  const api=async (name,doc,status=200,cookie=own)=>{
    const res=await r.request("/api/"+name,doc,{cookie,ip:"192.0.2."+(i++)});
    assert.equal(res.status,status,name);return res.json();
  };
  const j=await api("jobs",{kind:"variant",subject:"theory",request:crypto.randomUUID()});
  assert.equal(j.stage,"accepted");
  const signed=await installSignedFixture(r);
  const db=await r.db(), bucket=await r.bucket();
  const release=signed.receipt.statement;
  const c=signed.bank.courses.find(c=>c.mode==="C" && c.rules.profile.subject==="theory");
  const work=await db.prepare("SELECT * FROM generation_work WHERE job=?").bind(j.jobId).first();
  const code=await fingerprint(["review-test-version"]);
  const input=await fingerprint({job:j.jobId,catalog:work.catalog,subject:work.subject,seed:work.seed,kind:"variant",code});
  const output=await fingerprint(["review-test-output"]);
  const reviewer=await fixtureIssuer();
  const s={purpose:"denken3-isolated-job-registration-v1",catalog:release.catalog,
    release:await fingerprint(signed.receipt),edition:await fingerprint(c),job:j.jobId,
    owner:work.owner,input,output,expires:Math.floor(Date.now()/1000)+60};
  const seal=()=>reviewer.seal(s);
  const operator={isolated:true,db,bucket,checkpoint:signed.checkpoint,releaseTrust:signed.trustPem,
    reviewTrust:reviewer.trustPem};
  const act=async (receipt,options)=>registerApprovedVariant({...operator,receipt:receipt??await seal(),...options});
  const preview=(options={})=>previewVariantApproval({...operator,owner:s.owner,job:s.job,
    edition:s.edition,expires:s.expires,...options});
  await assert.rejects(preview()); // no checked job to preview
  await assert.rejects(act()); // no completed independent candidate evidence
  // This fixture seeds the finished local review boundary; the actual local
  // runner and its one-use lease are verified by the existing runtime tests.
  await db.batch([
    db.prepare(`INSERT INTO generation_leases(lease,owner,job,claimed,expires,input_sha,code_sha,
      output_sha,checked,finished) VALUES(?,?,?,unixepoch()-4,unixepoch()+60,?,?,?,unixepoch()-2,unixepoch()-1)`)
      .bind(crypto.randomUUID(),work.owner,j.jobId,input,code,output),
    db.prepare("UPDATE generation_jobs SET stage='awaiting_approval',reason='review_pending' WHERE owner=? AND id=?")
      .bind(work.owner,j.jobId),
  ]);
  for (const change of [{input:"b".repeat(64)},{output:"b".repeat(64)},{owner:"b".repeat(64)},
                        {edition:"b".repeat(64)},{release:"b".repeat(64)},{expires:0}])
    await assert.rejects(act(await reviewer.seal({...s,...change})));
  await assert.rejects(act(await signed.issuer.seal(s),{reviewTrust:signed.trustPem+"\n"}));
  assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,0);
  for(const input of [{isolated:false},{owner:"b".repeat(64)},{edition:"b".repeat(64)},{expires:0}])
    await assert.rejects(preview(input));
  const unsigned=await preview();
  assert.deepEqual(unsigned,{statement:s,subject:"theory",delivery:"HOLD",signatureStatus:"unsigned"});
  assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,0);
  assert.equal((await db.prepare("SELECT stage FROM generation_jobs WHERE id=?").bind(s.job).first()).stage,"awaiting_approval");
  const receipt=await reviewer.seal(unsigned.statement);
  const results=await Promise.all([act(receipt),act(receipt)]);
  assert.deepEqual(results[0],results[1]);
  const id=results[0].planId;
  assert.equal(results[0].delivery,"HOLD");
  assert.equal((await db.prepare("SELECT count(*) n FROM plans").first()).n,1);
  assert.equal((await api("jobs")).jobs.find(row=>row.jobId===j.jobId).planId,id);
  assert.deepEqual((await api("jobs",undefined,200,other)).jobs,[]);
  const attempt=await api("start",{planId:id,request:crypto.randomUUID()});
  assert(!/correct|rationales|input_sha|jobApproval/.test(JSON.stringify(attempt)));
  const revoked=await signed.issuer.seal({...release,state:"revoked",generation:2,previous:s.release,
    withdrawn:[release.edition,release.registry]});
  assert.equal((await importSignedEdition({...signed,db,bucket,receipt:revoked})).state,"revoked");
  await assert.rejects(act(receipt));
  await assert.rejects(preview());
  await api("session",{id:attempt.id},409);
});
