import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {aggregatePastHistory} from "./past-history.mjs";
const js=readFileSync(new URL("../templates/personal-practice.js",import.meta.url),"utf8");
function local(rows){
  const sessions=rows.map((r,index)=>({index,result:JSON.parse(r.result),finished:r.started*1000,view:{label:"x"}}));
  return Function("sessions","offline","localSession","validSession","formatPastSitting","formatPastJst",
    js.slice(js.indexOf("function reviewMatches"),js.indexOf("function localOutcome"))+js.slice(js.indexOf("function comparePastRate"),js.indexOf("function ensurePastScoreCache"))+"return localPastScoreHistory()")(
    sessions,{courses:rows.map(()=>({subject:"law",year:2020}))},i=>sessions[i],()=>true,String,String);
}
for(const run of [aggregatePastHistory,local]) for(const pair of [
  [[30,50],[55,100]],[[80,100],[35,50]],[[45,50],[85,100]]
]) test("A01 "+run.name+" "+pair,()=>{
  const rows=pair.map(([score,maximum],i)=>({rowid:i+1,id:String(i),started:i+100,
    result:JSON.stringify({score,maximum}),plan:JSON.stringify({edition:{mode:"A",rules:{subject:"law",sitting:"law:2020:annual"}}})}));
  const before=JSON.stringify(rows);
  const {summary,sittings:[s],entries:[e]}=run(rows);
  assert.equal(s.passed,true);
  assert.deepEqual([s.bestScore,s.maximum],pair[0]);
  assert.equal(summary.bestScore,pair[0][0]);
  assert.equal(s.latestDelta,null);
  assert.equal(e.deltaFromPrevious,null);
  assert.equal(s.progression,pair.map(x=>x.join("/")).join(" → ")+"点");
  assert.equal(JSON.stringify(rows),before);
});
