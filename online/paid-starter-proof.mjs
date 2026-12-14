// Manual isolated proof only: node --js-base-64 online/paid-starter-proof.mjs
// No package input, key input, target URL, live bindings or production signer.
import assert from "node:assert/strict";
import {runtime} from "./test-runtime.mjs";
import {signedTestBank,multiFixture} from "./completion-multi-fixture.mjs";
import {splitCatalog} from "./completion-shards.mjs";
import {importSignedEdition} from "./completion-import.mjs";
import {fingerprint} from "./contracts.mjs";

const fixture=await signedTestBank();
const courses=fixture.bank.courses.filter(c=>c.mode==="D");
const members=Object.fromEntries(courses.flatMap(c=>c.keys.map(k=>[k,fixture.bank.members[k]])));
const pack=await multiFixture({...fixture.bank,courses,members,pools:[]},{...fixture,split:splitCatalog});
const r=await runtime("","",false,{completion:true,releaseTrust:pack.trustPem,admissionCheckpoint:pack.checkpoint});
try {
  const db=await r.db(),storage=await r.bucket();
  const meter={put:0,get:0,putBytes:0};
  const bucket={
    get(key){meter.get++;return storage.get(key);},
    put(key,bytes,options) {
      meter.put++;
      meter.putBytes+=typeof bytes==="string"?Buffer.byteLength(bytes):bytes.byteLength;
      return storage.put(key,bytes,options);
    },
  };
  const install=receipt=>importSignedEdition({...pack,bucket,db,receipt});
  const prepared=await install(pack.receipt);
  assert.equal(prepared.delivery,"HOLD");
  const importR2={...meter};
  const calls=[],subjects=[];
  let cookie,serial=0;
  const request=()=>crypto.randomUUID();
  async function call(path,body,status=200) {
    const start=performance.now();
    const res=await r.request("/api/"+path,body,{cookie,ip:"192.0.2."+(++serial)});
    assert.equal(res.status,status,path);
    const json=await res.json();
    if (!cookie) cookie=res.headers.get("set-cookie").split(";")[0];
    calls.push({path,status,localWallMs:Math.round(performance.now()-start)});
    return json;
  }
  const home=await call("courses");
  assert.deepEqual(home.courses.map(c=>c.subject).sort(),["law","power","theory"]);
  assert(home.courses.every(c=>c.available && c.mode==="D" && c.format==="fixed"));
  const pending=await call("plans",{index:0,request:request()});
  for (const [index,entry] of home.courses.entries()) {
    const plan=await call("plans",{index,request:request()});
    assert.equal(plan.stage,"ready");
    const intent={planId:plan.planId,request:request()};
    const state=await call("start",intent);
    assert.equal((await call("start",intent)).id,state.id);
    assert.equal(state.view.maximum,100);
    const selected=state.view.questions.find(q=>q.optional)?.number??null;
    assert(!/correct|solution_figure|rationales|reviewSha256|auditInputHash/.test(JSON.stringify(state)));
    const draft={id:state.id,selected,answers:{"1.1":"1"},flags:[],write_version:0};
    const saved=await call("save",draft);
    const resumed=await call("session",{id:state.id});
    assert.equal(resumed.answers["1.1"],"1");
    const submitted=await call("submit",{...draft,write_version:saved.write_version});
    const review=await call("session",{id:state.id});
    assert.deepEqual(review.result,submitted.result);
    assert.equal(review.result.unanswered+1,Object.keys(review.review).length);
    subjects.push({subject:entry.subject,questions:state.view.questions.length,graded:Object.keys(review.review).length});
  }
  const before=await call("history");
  assert.equal(before.history.length,3);
  assert(before.history.every(row=>row.available && row.result));
  const s=pack.receipt.statement;
  const revoke=await pack.issuer.seal({...s,state:"revoked",generation:2,
    previous:await fingerprint(pack.receipt),withdrawn:[s.edition,s.registry]});
  assert.equal((await install(revoke)).state,"revoked");
  await call("start",{planId:pending.planId,request:request()},409);
  for (const row of before.history) await call("session",{id:row.id},409);
  assert.equal((await call("courses")).courses.length,0);
  const after=await call("history");
  assert(after.history.every(row=>!row.available));
  const grades=doc=>doc.history.map(({id,result})=>[id,result]);
  assert.deepEqual(grades(after),grades(before));
  await assert.rejects(install(pack.receipt));
  console.log(JSON.stringify({mode:"synthetic fixed D only; Miniflare local",
    subjects,importR2,calls,revoked:true,rollbackDenied:true,gradesKept:after.history.length,
    delivery:"HOLD",paidAndDevice:"not measured"},null,2));
} finally {await r.dispose();}
