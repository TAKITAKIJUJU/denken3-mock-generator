import {readFile} from "node:fs/promises";
import {put} from "./synthetic.mjs";
import {components,fingerprint,summary,versions} from "./contracts.mjs";

export async function paper(path,revision=1,mode="D", profile = null, {media = false} = {}) {
  const rules = profile ?? JSON.parse(await readFile(new URL("./theory-shape.json",import.meta.url)));
  const members = {}, keys = [], choices = [];
  const subject = rules.profile.subject, day = rules.profile.legal_reference_day;
  const keyPrefix = profile ? subject+"-" : "";
  const ruleHash = await fingerprint(rules);
  for (const [i,slot] of rules.slots.entries()) {
    if (slot.group) choices.push(i);
    const q = {number:slot.number,stem:"合成教材 "+revision+"・"+slot.number,figure:"",solution_figure:"",
      parts:slot.points.map((points,j)=>({
        number:slot.section==="A"?"":["(a)","(b)"][j],prompt:"操作確認用",columns:[],
        choices:Array.from({length:5},(_,k)=>({id:"c"+k,text:String(k+1),cells:[],math:""})),
        points,correct:1+(i+j)%5,lines:["合成復習 "+revision],rationales:[],formula:"",
      }))};
    if (media && !i) {
      q.figure = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 100">'+
        '<rect x="20" y="20" width="380" height="60" fill="#e2edf6" stroke="#234"/>'+
        '<text x="40" y="54">操作確認用の図</text></svg>';
      q.parts[0].choices[0].math = '<math xmlns="http://www.w3.org/1998/Math/MathML"><mrow>'+
        Array.from({length:12}, () => '<mfrac><msub><mi>x</mi><mn>12</mn></msub><mn>12345</mn></mfrac><mo>+</mo>').join("")+
        '<mn>1</mn></mrow></math>';
    }
    const origin = mode === "D" ? {kind:"original"} : {
      kind:mode==="C"?"modified":"source",sitting:rules.sitting,position:slot.section+slot.number,
      item:"mock-"+i,status:"synthetic-match",
      ...(mode==="C"?{sourceVersion:"mock-1",recipeVersion:"test-2"}:{})};
    const meta = {id:keyPrefix+mode+"-test-"+i,family:keyPrefix+"test-"+i,revision,origin,topic:"test"+i%3,
      secondary:[],legal:day!==null,day};
    const binding = {object:await put(path,q),meta,rules:ruleHash,slot:slot.number};
    const key = await fingerprint(binding);
    keys.push(key);
    const m = members[key] = {binding,state:"synthetic-ready",versions:await versions(q,rules)};
    for (const gate of ["rights","specialist"])
      m[gate] = Object.fromEntries(components.map(component=>[component,{component,gate,
        decision:"synthetic-pass",target:key,version:m.versions[component],evidence:"test-only-"+gate}]));
  }
  const course = {label:({theory:"理論",power:"電力",law:"法規"})[subject]+" "+(profile ? mode+" " : "")+"合成模試",note:"隔離試験用",rules,mode,keys,choices,shuffled:false};
  Object.assign(course,summary(course));
  return {schema:2,members,courses:[course],retained:[],drills:{},enemies:[]};
}
