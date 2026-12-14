import {test} from "node:test";
import assert from "node:assert/strict";
import {canonicalBytes,components,fingerprint,versions,requireDisplay} from "./contracts.mjs";
import {importSignedEdition} from "./completion-import.mjs";
import {signedTestBank,multiFixture} from "./completion-multi-fixture.mjs";
import {draftPart} from "./draft-teaching.mjs";
import {runtime} from "./test-runtime.mjs";

const teaching={mathml:['<math xmlns="http://www.w3.org/1998/Math/MathML" display="block"><mn>5</mn></math>'],
  basis:"合成検証のみ",afterIdea:true,referenceDay:"2026-04-01"};

test("optional teaching readback rejects malformed structure without changing old-format review",()=>{
  const check=part=>requireDisplay({parts:[part]},"original",{mode:"signed"});
  check({});
  check({teaching});
  check({teaching:{mathml:[],basis:"",referenceDay:"",afterIdea:false}});
  assert.throws(()=>check({teaching:null}),/HOLD/);
  for (const patch of [{mathml:null},{mathml:"missing"},{mathml:[4]},{basis:null},{basis:""},
    {mathml:[...teaching.mathml,"truncated"]},{referenceDay:"2026-02-31"},
    {afterIdea:1},{unbound:true},{mathml:Array(33).fill(teaching.mathml[0])}]) {
    assert.throws(()=>check({teaching:{...teaching,...patch}}),/HOLD/);
  }
});

test("D importer binds correct lane, math count and legal assumptions without making legacy rows depend on a new field",async()=>{
  const part={id:"a",options:["1","2","3","4","5"],points:5,prompt:"合成"};
  const proof={choice:1,idea:"見方",steps:["途中","確認"],rationale:["1","2","3","4","5"],math:["5"],basis:teaching.basis};
  const projected=draftPart(part,"a",proof,teaching);
  assert.deepEqual(projected.lines,["見方","途中","確認"]);
  assert.deepEqual(projected.teaching,teaching);
  assert.throws(()=>draftPart(part,"b",proof,teaching));
  for(const bad of [{basis:"変更"},{mathml:[]},{afterIdea:false},{referenceDay:"誤"}])
    assert.throws(()=>draftPart(part,"a",proof,{...teaching,...bad}));
  const row={number:"1",stem:"図",figure:"",solution_figure:"",parts:[projected]};
  const hashes=await versions(row,{});
  for(const bad of [{basis:"変更"},{mathml:[]},{afterIdea:false},{referenceDay:"2026-01-01"}]) {
    const copy=structuredClone(row);Object.assign(copy.parts[0].teaching,bad);
    const after=await versions(copy,{});
    assert.notEqual(hashes.explanation,after.explanation);
    for(const k of ["body","figures","scoring"])assert.equal(hashes[k],after[k]);
  }
  delete row.parts[0].teaching;
  assert.equal((await versions(row,{})).explanation,await fingerprint([[projected.lines,projected.rationales,""]]));
});

test("signed trial carries structured review only after grading, including replay, never the new timed API",async t=>{
  const fixture=await signedTestBank();
  const course=fixture.bank.courses.find(c=>c.mode==="D" && (c.rules.profile?.subject??c.rules.subject)==="law");
  const {keys,rules}=course;
  const [first]=keys;
  const m=fixture.bank.members[first];
  const q=JSON.parse(await fixture.loadBytes(m.binding.object));
  q.parts[0].teaching=teaching;
  const bytes=canonicalBytes(q);m.binding.object=await fingerprint(q);
  const updated=await fingerprint(m.binding);
  keys[0]=updated;m.versions=await versions(q,rules);
  for(const gate of ["rights","specialist"]) for(const k of components)
    Object.assign(m[gate][k],{target:updated,version:m.versions[k]});
  const members=Object.fromEntries(keys.map(k=>[k,k===updated ? m : fixture.bank.members[k]]));
  const single={...fixture.bank,courses:[course],retained:[],pools:[],members,enemies:[]};
  const pack=await multiFixture(single,{loadBytes:k=>k===m.binding.object?bytes:fixture.loadBytes(k)});
  const r=await runtime("","",false,{completion:true,releaseTrust:pack.trustPem,admissionCheckpoint:pack.checkpoint});
  t.after(()=>r.dispose());
  const receipt=await importSignedEdition({...pack,db:await r.db(),bucket:await r.bucket()});
  assert.equal(receipt.delivery,"HOLD");
  const cookie=(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const api=async(path,body)=>{
    const res=await r.request("/api/"+path,body,{cookie});
    assert.equal(res.status,200,path);return res.json();
  };
  const plan=await api("plans",{index:0,request:crypto.randomUUID()});
  const started=await api("start",{planId:plan.planId,request:crypto.randomUUID()});
  const id=started.id;
  const ungraded=await api("session",{id});
  for(const item of [plan,started,ungraded])assert(!/teaching|mathml|合成検証のみ|referenceDay|rationales|correct/.test(JSON.stringify(item)));
  const graded=await api("submit",{id,answers:{},flags:[],selected:null,write_version:0});
  assert.deepEqual(graded.review["1.1"].teaching,teaching);
  assert.deepEqual((await api("session",{id})).review["1.1"].teaching,teaching);
  assert(!Object.hasOwn(graded.review["2.1"],"teaching"));
});
