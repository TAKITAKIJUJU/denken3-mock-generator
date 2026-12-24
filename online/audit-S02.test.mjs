import test from "node:test";
import assert from "node:assert/strict";
import {validPastAcceptedOrdinals,answerMatches} from "./contracts.mjs";
import {readFileSync} from "node:fs";
// Exercise the private grading boundary without adding a Worker export.
const source=readFileSync(new URL("./worker.mjs",import.meta.url),"utf8");
const grade=Function("validPastAcceptedOrdinals","answerMatches",source.slice(source.indexOf("function active("),source.indexOf("function edited(")).replace("export ","")+"\nreturn grade")(validPastAcceptedOrdinals,answerMatches);
function sample(){
  const parts=[{slot:"1.1",points:5,columns:[],choices:Array.from("12345",text=>({text,math:"",cells:[]}))}];
  return {view:{questions:[{number:"1",optional:false,parts}],maximum:5},keys:{"1.1":{correct:1}},
    plan:{keys:["fixture"],choices:[],entries:[{order:[Array.from("12345")]}],maximum:5}};
}
for(const [name,mutate] of Object.entries({
  missing:(_,k)=>delete k.correct,zero:(_,k)=>k.correct=0,high:(_,k)=>k.correct=6,
  string:(_,k)=>k.correct="1",short:p=>p.choices.pop(),blank:p=>p.choices[0]={},
  points:p=>p.points=0,fraction:p=>p.points=2.5,total:(_,k,s)=>s.view.maximum=6,
  empty:(_,k,s)=>s.view.questions[0].parts=[],structure:(_,k,s)=>s.plan.entries[0].order.push([]),
})) test("S02 "+name,()=>{
  const s=sample();
  mutate(s.view.questions[0].parts[0],s.keys["1.1"],s);
  assert.throws(()=>grade(s.view,s.keys,{},null,s.plan),RangeError);
});
test("S02 valid",()=>{
  const s=sample();
  assert.equal(grade(s.view,s.keys,{"1.1":"1"},null,s.plan).score,5);
});
