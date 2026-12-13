import {test} from "node:test";
import assert from "node:assert/strict";
import {requireDisplay} from "./contracts.mjs";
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
    return response.json();
  };
  const {planId}=await call("plans",{index:0,request:crypto.randomUUID()});
  const state=await call("start",{planId,request:crypto.randomUUID()});
  for (const {parts} of state.view.questions) for (const {choices} of parts) {
    assert.deepEqual(choices.map(c=>c.text),Array.from("12345"));
    for (const c of choices) assert.deepEqual(Object.keys(c).sort(),["cells","math","text"]);
  }
  assert(!/rationale|correct|warnings|display_checks|expected_id|W_KEY/.test(JSON.stringify(state)));
});
