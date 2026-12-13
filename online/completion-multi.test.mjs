import {test} from "node:test";
import assert from "node:assert/strict";
import {authorizeCatalog,components,fingerprint,prepare,releaseStatement} from "./contracts.mjs";
import {multiIdentity,inspectMulti} from "./completion-multi.mjs";
import {fixtureIssuer,installSignedFixture,multiFixture,signedTestBank} from "./completion-multi-fixture.mjs";
import {splitCatalog} from "./completion-shards.mjs";
import {runtime} from "./test-runtime.mjs";
import {importSignedEdition} from "./completion-import.mjs";

const id=()=>crypto.randomUUID();
const now=()=>Math.floor(Date.now()/1000);
function bySubject(input,subject) {
  const bank=structuredClone(input.bank);
  bank.courses=bank.courses.filter(c=>c.rules.profile.subject===subject);
  bank.pools=bank.pools.filter(p=>p.subject===subject);
  const keys=new Set([...bank.courses,...bank.pools].flatMap(e=>e.keys));
  bank.members=Object.fromEntries([...keys].map(k=>[k,bank.members[k]]));
  return bank;
}

test("signed multi: scoped Registry, gates, exact audit and full-supply validation",async()=>{
  const input=await signedTestBank(), issuer=await fixtureIssuer();
  const law=bySubject(input,"law");
  const bundle=await multiFixture(law,{...input,issuer});
  const bank=bundle.bank, original=bundle.receipt.statement;
  const first=b=>b.members[b.courses[0].keys[0]];
  const read=async k=>JSON.parse(await input.loadBytes(k));
  const inspect=(b,s=original,registry=bundle.registry,load=read)=>
    inspectMulti(b,s.catalog,s,registry,load,issuer.trustPem);
  assert.equal((await inspect(bank)).delivery,"HOLD");
  // A Schema 2 release alone does not authorize A/C or source pools.
  const schema2=await authorizeCatalog(bank,issuer.trustPem);
  for (const c of bank.courses.filter(c=>c.mode!=="D"))
    await assert.rejects(prepare(bank,c,original.catalog,read,schema2));
  await assert.rejects(inspect(bank,{...original,purpose:"denken3-isolated-fixed-d-v1"}));
  await assert.rejects(inspect(bank,{...original,expires:now()}));
  await assert.rejects(inspect(bank,{...original,withdrawn:["a".repeat(64),"b".repeat(64)]}));
  await assert.rejects(inspect(bank,original,{...bundle.registry,records:bundle.registry.records.slice(1)}));
  const changed=structuredClone(bank);
  first(changed).audit.dependencySha256="a".repeat(64);
  changed.release.signature=await issuer.sign(releaseStatement(changed));
  await assert.rejects(inspect(changed)); // independent registry unchanged
  for (const key of ["stem","figure","lines","points"]) {
    const object=bank.members[bank.pools[1].keys.at(-1)].binding.object;
    await assert.rejects(inspect(bank,original,bundle.registry,async k=>{
      const q=await read(k);
      if (k===object) {
        if (key==="stem" || key==="figure") q[key]+="!";
        else if (key==="lines") q.parts[0].lines.push("!");
        else q.parts[0].points++;
      }
      return q;
    }));
  }
  // Even internally signed malformed packages are unacceptable. Exercise
  // policy after signature AND Registry checks, not just detached signatures.
  const mutations=[
    b=>first(b).audit.auditInputHash="0".repeat(64),
    b=>first(b).binding.meta.day=null,
    b=>first(b).binding.meta.origin.sitting="law:2024:first",
    b=>b.courses[0].rules.profile.legal_reference_day=null,
    b=>b.courses[1].rules.profile.revision++,
    b=>b.courses[0].keys.pop(),
    b=>b.courses[1].keys[1]=b.courses[0].keys[1],
    b=>b.courses[1].mode="D",
    b=>b.courses[1].choices.push(1),
    b=>b.courses[2].keys[0]=b.courses[2].keys[1],
    b=>b.retained.push(structuredClone(b.courses[0])),
    b=>b.enemies.push([b.courses[1].keys[0],b.courses[1].keys[1]]),
    b=>b.pools[0].subject="power",
    b=>b.pools[1].mode="D",
    b=>b.pools[2].mode="F",
    b=>b.pools[2].keys.push(b.pools[2].keys[0]),
    b=>b.members[b.pools[1].keys.at(-1)].state="HOLD",
    b=>b.members[b.pools[0].keys.at(-1)].audit.dependencySha256="0".repeat(64),
    ...components.flatMap(c=>["rights","specialist"].map(g=>b=>first(b)[g][c].decision="pending")),
  ];
  for (const edit of mutations) {
    const b=structuredClone(bank);
    edit(b);
    b.release.signature=await issuer.sign(releaseStatement(b));
    const {edition,registry}=await multiIdentity(b);
    const s={...original,edition,registry:await fingerprint(registry),catalog:await fingerprint(b)};
    await assert.rejects(inspect(b,s,registry),String(edit));
  }
});

test("signed multi: independently re-admitted retained version resumes, old planning and revoked material stop",async t=>{
  const r=await runtime("","",true,{completion:true});
  t.after(()=>r.dispose());
  const v=await installSignedFixture(r);
  const cookie=(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  let ip=80;
  const req=async (op,doc,status=200)=>{
    const response=await r.request("/api/"+op,doc,{cookie,ip:"192.0.2."+(ip++)});
    assert.equal(response.status,status,op);
    return response.json();
  };
  const plan=()=>req("plans",{index:0,request:id()});
  const old=await plan(), waiting=await plan();
  const start={planId:old.planId,request:id()};
  const attempt=await req("start",start);
  const operator=async pkg=>importSignedEdition({...pkg,checkpoint:v.checkpoint,db:await r.db(),bucket:await r.bucket()});
  const renewed=await v.issuer.seal({...v.receipt.statement,generation:2,previous:await fingerprint(v.receipt)});
  assert.equal((await operator({...v,receipt:renewed})).generation,2);
  await req("start",{planId:waiting.planId,request:id()},409);
  assert.equal((await req("jobs")).jobs.find(j=>j.jobId===waiting.jobId).startable,false);
  assert.equal((await req("start",start)).id,attempt.id);
  const changed=structuredClone(v.input.bank);
  changed.retained.push(changed.courses.shift());
  // Re-admit the old course for resume only, across a transport change.
  const v2=await multiFixture(changed,{...v.input,issuer:v.issuer,split:splitCatalog,
    generation:3,previous:await fingerprint(renewed)});
  assert.equal(JSON.parse(new TextDecoder().decode(v2.objects.get(v2.receipt.statement.catalog))).schema,3);
  await assert.rejects(operator({...v2,registry:v.registry}));
  assert.equal((await operator(v2)).generation,3);
  assert.equal((await operator(v2)).generation,3);
  await r.replace(v2.receipt.statement.catalog,{releaseTrust:v.trustPem,admissionCheckpoint:v.checkpoint});
  const offered=await req("courses");
  assert.equal(offered.courses.length,8);
  assert.equal((await req("session",{id:attempt.id})).id,attempt.id);
  await req("start",{planId:waiting.planId,request:id()},409);
  const saved=await req("submit",{id:attempt.id,answers:{},selected:"17",flags:[],write_version:0});
  assert.equal(saved.result.score,0);
  const prev=v2.receipt.statement;
  const revoke=await v.issuer.seal({...prev,generation:4,state:"revoked",
    previous:await fingerprint(v2.receipt),withdrawn:[prev.edition,prev.registry]});
  assert.equal((await operator({...v2,receipt:revoke})).state,"revoked");
  await req("session",{id:attempt.id},409);
  const history=(await req("history")).history;
  assert.equal(history[0].available,false);
  assert.equal(history[0].result.score,saved.result.score);
  await assert.rejects(operator(v2));
});
