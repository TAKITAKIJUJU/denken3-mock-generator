import test from "node:test";
import {readFileSync} from "node:fs";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";
import {requireTwoWay,projectTwoWay,requireDisplay,versions} from "./contracts.mjs";
import {calc,knowledge,annual,original,practice} from "./v25-two-way.fixture.mjs";
import {setup as mockSetup} from "./v25-theory-full-local.mjs";
import {setup as drillSetup} from "./v25-sector-local.mjs";

test("2WAY validation checks kind, chosen position, duplicate pathways and intermediate equations",async()=>{
  const good=calc(), k=knowledge();
  assert.equal(requireTwoWay(good,1,"calculation"),good);
  assert.equal(requireTwoWay(k,1,"knowledge"),k);
  requireTwoWay(knowledge("true"),1,"knowledge");
  for(const damage of [
    x=>delete x.fast.pitfalls,x=>x.detailed.steps.pop(),
    x=>x.fast.steps=x.detailed.steps.map(s=>s.text),x=>x.fast.look="ここで微 積分する。",
    x=>x.detailed.steps[1].math=x.detailed.steps[0].math,
    x=>{x.detailed.steps[1].math="N = 99";x.detailed.steps[0].math="R = 28";},
    x=>x.detailed.intuition="<svg onload=x>",
  ]){
    const data=structuredClone(good);damage(data);
    assert.throws(()=>requireTwoWay(data,1),/HOLD_EXPLANATION_2WAY/);
  }
  for(const damage of [
    x=>delete x.select,x=>x.choices.pop(),x=>x.choices[1].correction=null,x=>x.choices[0].correct=false,
    x=>x.choices[0].reason=x.choices[1].reason,x=>x.choices[3].index=4
  ]){
    const data=structuredClone(k);damage(data);
    assert.throws(()=>requireTwoWay(data,1),/HOLD_EXPLANATION_2WAY/);
  }
  assert.throws(()=>requireTwoWay(k,0),/HOLD_EXPLANATION_2WAY/);
  assert.throws(()=>requireTwoWay(good,1,"knowledge"),/HOLD_EXPLANATION_2WAY/);
  const item=original().items[0].parts[0], order=item.choices.toReversed();
  assert.equal(projectTwoWay(item,{ordered:order}).explanation2way.choices[3].correct,false);
  assert.throws(()=>projectTwoWay(item,{ordered:order.slice(1)}),/HOLD_EXPLANATION_2WAY/);
  const row={number:"1",stem:"合成",figure:"",solution_figure:"",parts:[{number:"",prompt:"合成",columns:[],choices:[],points:5,correct:2,lines:["旧"],rationales:[],formula:""}]};
  requireDisplay(row,"original",{});
  const updated=structuredClone(row);updated.parts[0].explanation2way=k;
  requireDisplay(updated,"original",{});
  requireDisplay(updated,"source",{}); // source lineage can be used in separately approved mixed forms
  const [a,b]=await Promise.all([versions(row,{}),versions(updated,{})]);
  assert.notEqual(a.explanation,b.explanation);
  for(const key of ["body","figures","scoring"])assert.equal(a[key],b[key]);
});
test("strict builders HOLD partially annotated non-past modes rather than use legacy",async()=>{
  for(const [make,setup,opts] of [[annual,mockSetup,{annualSample:true}],[original,mockSetup,{}],[practice,drillSetup,{}]]){
    const d=make();delete d.items[0].parts[0].explanation2way;
    await assert.rejects(setup(d,opts),/HOLD_EXPLANATION_2WAY/);
  }
});

test("runtime and browser gate remain in lockstep; release digest matches Python",async()=>{
  const get = (url,after) => {
    const source=readFileSync(new URL(url,import.meta.url),"utf8");
    const start=source.indexOf("function validTwoWayView(");
    assert(start>=0);
    return source.slice(start,source.indexOf(after,start)).trim();
  };
  assert.equal(get("./contracts.mjs","export function requireTwoWay"),get("../templates/personal-practice.js","function renderTwoWayView"));
  const question={number:"1",stem:"合成",figure:"",solution_figure:"",parts:[{number:"",prompt:"合成",
    columns:[],choices:[],points:5,correct:2,lines:["合成"],rationales:[],formula:"",explanation2way:knowledge()}]};
  const actual=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
    "import json,sys;from denken3.schema2_release import schema2_versions;x=json.load(sys.stdin);print(json.dumps(schema2_versions(x,{})))"],
    {cwd:fileURLToPath(new URL("../",import.meta.url)),input:JSON.stringify(question),encoding:"utf8"}));
  assert.deepEqual(await versions(question,{}),actual);
});
