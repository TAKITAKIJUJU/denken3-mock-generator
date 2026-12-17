// Synthetic only; no learner material or private archive is checked into Git.
import {test} from "node:test";
import assert from "node:assert/strict";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {catalogFor} from "./v25-theory-practice-local.mjs";
function fixture(){
  const items=["electronics","ac"].flatMap(domain=>Array.from({length:5},(_,k)=>({
    domain,id:domain+k,kind:"synthetic-"+k,target:"fixture",status:"candidate",gates_passed:true,stem:"動作検査 "+domain+k,
    svg:'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 40"><path d="M0 5L65 10" style="fill:none;stroke:black;" /></svg>',
    steps:["試験用手順"],distractor_reasons:{"2":"検証","3":"検証","4":"検証","5":"検証"},
    answer_index:0,answer_id:"1",choices:[3,5,1,2,4].map((n,j)=>({id:String(j+1),text:n+".00 mA"}))
  })));
  return {items,presentation:"learner",compilation:{status:"PASS",sets:Object.fromEntries(["electronics","ac"].map(d=>[d,items.filter(x=>x.domain===d).map(x=>x.id)]))}};
}
test("isolated theory practice adapter binds only the selected two sets; reordered physical answers keep the correct key",async t=>{
  const dir=await mkdtemp(join(tmpdir(),"v25-projection-"));t.after(()=>rm(dir,{recursive:true,force:true}));
  const input=fixture(),cat=await catalogFor(input,dir);
  assert.equal(cat.pools[0].keys.length,10);assert.equal(cat.courses.length,0);
  const {readFile}=await import("node:fs/promises");
  for(const m of Object.values(cat.members)){
    const row=JSON.parse(await readFile(join(dir,"objects",m.binding.object)));
    assert.equal(row.parts[0].correct,3);
    assert.equal(row.parts[0].choices[2].text,"3.00 mA");
    assert.equal(row.parts[0].rationales[2],"独立計算と表示値が一致する。");
    assert(!row.figure.includes("style="));assert(row.figure.includes('stroke="black"'));
  }
  await assert.rejects(catalogFor({...input,presentation:"audit"},dir),/learner projection/);
  const leaked=structuredClone(input);leaked.items[0].stem="回路型: fixture";await assert.rejects(catalogFor(leaked,dir),/debug fields/);
  input.items[0].gates_passed=false;await assert.rejects(catalogFor(input,dir),/eligible/);
});
