import {test} from "node:test";
import assert from "node:assert/strict";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {createHash} from "node:crypto";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fingerprint,inspectDisplayLabels,requireDisplay,versions} from "./contracts.mjs";
import {inspectCandidate} from "./assembly.mjs";
import {poolFixture} from "./phase2-fixture.mjs";
import {runtime} from "./test-runtime.mjs";

const question = labels => ({figure:"",parts:[{columns:[],
  choices:labels.map((text,i)=>({text,cells:[],math:"",id:"stable-"+i}))}]});
const d = q => requireDisplay(q,"original",{mode:"signed",multi:true});
const held = q => assert.throws(()=>d(q),{name:"RangeError",message:"HOLD"});

test("D readback after admission: exact signed SI order; archived C and source are not permuted",()=>{
  const ordered = ["−0.3 [mA]","−2 × 10⁻⁴ A","0 [A]","＋０．１ µA","1/2 uA"];
  d(question(ordered));
  for (const ranks of ["12354","32451","12453","31245","41235","12453"]) {
    const q = question(Array.from(ranks,x=>ordered[Number(x)-1]));
    const frozen = structuredClone(q);
    held(q);
    assert.throws(()=>requireDisplay(q,"original",{mode:"synthetic"}),/HOLD/);
    assert.throws(()=>requireDisplay(q,"original",{mode:"signed",enforceDisplay:true}),/HOLD/);
    for (const origin of ["source","modified"]) requireDisplay(q,origin,{mode:"signed",multi:true});
    requireDisplay(q,"original",{mode:"signed"});
    assert.deepEqual(frozen,q);
  }
});

test("Equivalent, dimension mismatch, invalid scalar, repeated displayed cells, cue leaks: generic response only",()=>{
  for (const labels of [["1 Ω","0.001 kohm","2 Ω","3 Ω","4 Ω"], ["−0.00 V","0 V","1 V","2 V","3 V"],
    ["½ V","5e-1 V","2 V","3 V","4 V"],["1","2","3","4","1/0"],["1 V","2 A","3 V","4 V","5 V"],
    ["1","2","3","4","1e999"],["甲","乙","丙","乙 ","戊"],["甲","乙","丙","丁","正解：戊"]]) held(question(labels));
  const q = question(["増加","低下","同じ","一定","変化なし"]);
  q.figure="<svg><text>正答は③</text></svg>";
  held(q);
  q.figure="";
  q.parts[0].columns=["甲","乙"];
  q.parts[0].choices.forEach((c,i)=>c.cells=["Y",String(5-i)]);
  d(q);
  q.parts[0].choices[0].cells=["Y","1"];
  held(q);
});

test("browser receives positions and visible fields, not IDs, explanations or private diagnostics",async t=>{
  const r=await runtime("","",true);
  t.after(()=>r.dispose());
  const cookie=(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const call=async (path,payload)=>{
    const response=await r.request("/api/"+path,payload,{cookie});
    assert.equal(response.status,200);
    assert.match(response.headers.get("cache-control"),/no-store/);
    return response.json();
  };
  const {planId}=await call("plans",{index:0,request:crypto.randomUUID()});
  const state=await call("start",{planId,request:crypto.randomUUID()});
  for (const {parts} of state.view.questions) for (const {choices} of parts) {
    assert.deepEqual(choices.map(c=>c.text),Array.from("12345"));
    for (const c of choices) assert.deepEqual(Object.keys(c).sort(),["cells","math","text"]);
  }
  assert(!/rationale|correct|warnings|display_checks|expected_id|W_KEY|review_required/.test(JSON.stringify(state)));
  // Keep the original plan and attempt; a new disordered edition cannot
  // create a second plan even when all of its synthetic hashes match.
  const labels=["64 800","21 600","28 800","36 000","50 400"];
  const bucket=await r.bucket();
  const get=async k=>JSON.parse(await (await bucket.get("cbt/v1/"+k)).text());
  const {object,bytes}=await withLabels(r.bank,r.bank.courses[0],get,labels);
  await bucket.put("cbt/v1/"+object,bytes);
  await r.replace(r.bank);
  const denied=await r.request("/api/plans",{index:0,request:crypto.randomUUID()},{cookie});
  assert.equal(denied.status,409);
  assert.doesNotMatch(await denied.text(),/64 800|E_NUMERIC|HOLD|display|choice/);
  assert.equal((await (await r.db()).prepare("SELECT count(*) AS n FROM plans").first()).n,1);
});

test("bounded exact display corpus shared by the author and the Worker",async ()=>{
  const vectors=JSON.parse(await readFile(new URL("../fixtures/display-choices.json",import.meta.url),"utf8"));
  for (const c of vectors) {
    const got=inspectDisplayLabels(c.labels,c.mode);
    assert.equal(got.kind,c.kind,c.id);
    assert.equal(got.order,c.order??null,c.id);
    assert.deepEqual(got.errors,c.errors??[],c.id);
    assert.deepEqual(got.permutation,c.permutation??[0,1,2,3,4],c.id);
    assert.equal(got.review_required,Boolean(c.errors?.length || c.review),c.id);
    if (c.values) assert.deepEqual(got.values,c.values,c.id);
    const origin=({C:"modified",B:"source"})[c.mode]??"original";
    const run=()=>requireDisplay(question(c.labels),origin,{mode:"signed",multi:true});
    if (c.errors?.length) assert.throws(run,/HOLD/,c.id);
    else assert.deepEqual(run().review,c.review?[0]:[],c.id);
  }
  for (const bad of ["9".repeat(129),"0".repeat(8001),{},null]) held(question(["1","2","3","4",bad]));
  const q=question(["a","b","c","d","e"]);
  q.figure='<svg><g data-correct-choice="1"></g></svg>';
  held(q);
  q.figure="";
  q.parts[0].prompt="正解は1";
  held(q);
});

// Rebind all synthetic digests to the *new* bytes. A rejection due merely to
// an outdated hash would not demonstrate the admission/selection guard.
async function withLabels(bank,route,load,labels) {
  const key=route.keys[0],m=bank.members[key];
  const q=await load(m.binding.object);
  q.parts[0].choices.forEach((c,i)=>c.text=labels[i]);
  const bytes=JSON.stringify(q);
  m.binding.object=createHash("sha256").update(bytes).digest("hex");
  m.versions=await versions(q,route.memberRules??route.rules);
  const next=await fingerprint(m.binding);
  for (const gate of ["specialist","rights"]) for (const [part,proof] of Object.entries(m[gate])) {
    proof.target=next;
    proof.version=m.versions[part];
  }
  delete bank.members[key];
  bank.members[next]=m;
  for (const r of [...bank.courses,...bank.pools??[]]) r.keys=r.keys.map(k=>k===key?next:k);
  return {q,next,bytes,object:m.binding.object};
}

test("D/E reject disordered JIS bytes, B preserves original order",async t=>{
  const root=await mkdtemp(join(tmpdir(),"cbt-displays-"));
  t.after(()=>rm(root,{recursive:true,force:true}));
  const bank=await poolFixture(root,{variants:1,courses:false});
  const get=async k=>JSON.parse(await readFile(join(root,"objects",k),"utf8"));
  const labels=["64 800","21 600","28 800","36 000","50 400"];
  const [dPool,bPool,ePool]=bank.pools;
  const inspect=async (pool,mutant)=>inspectCandidate(bank,mutant.next,pool,
    await fingerprint(pool.memberRules),async k=>{assert.equal(k,mutant.object);return mutant.q;},
    {mode:"synthetic",ok:true});
  const mutant=await withLabels(bank,dPool,get,labels);
  for (const pool of [dPool,ePool]) await assert.rejects(inspect(pool,mutant),/HOLD/);
  const source=await withLabels(bank,bPool,get,labels);
  const before=structuredClone(source.q);
  assert.equal((await inspect(bPool,source)).ok,true);
  assert.deepEqual(source.q,before);
});
