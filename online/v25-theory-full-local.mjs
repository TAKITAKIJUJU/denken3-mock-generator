// Test-only bridge for the actual fixed-course shell. Never creates an admission,
// calibration record, deployable owner catalog or production binding.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import {projectTwoWay,twoWayRequested,components,fingerprint,versions,requireDisplay,summary,inspectDisplayLabels} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";
import {put} from "./synthetic.mjs";
const root=fileURLToPath(new URL("../",import.meta.url));
export const localOrigin="https://v25-full-isolation.test";
const marker="LOCAL_DISPLAY_TEST_ONLY";
const uniq=xs=>new Set(xs).size===xs.length;
const nonempty=x=>typeof x==="string"&&x.trim();
const clean=s=>nonempty(s)&&!/(?:回路型|問い|条件)\s*[:：]|(?:^|\s)(?:c_f|vbe|v_rms|rin|rf)\s*=/.test(s);

// Refuse an incomplete set, even if its caller relabels the object or requests 100 points.
export function assertFrame(doc,{annualSample=false}={}){
  assert.equal(doc?.schema,"v25-theory-full-exam/1");
  assert(Array.isArray(doc.items)&&doc.items.length>0&&uniq(doc.items.map(x=>x.id))&&uniq(doc.items.map(x=>+x.number)));
  assert(doc.items.every(x=>Number.isSafeInteger(+x.number)&&+x.number>0&&["A","B"].includes(x.section)&&
    x.parts?.length===(x.section==="A"?1:2)&&x.parts.every(p=>p.status==="candidate"&&p.gates_passed===true)));
  if(doc.mode==="original"){
    assert(!annualSample&&doc.items.length===17&&doc.duration_minutes===90&&doc.max_points===100);
    assert(doc.items.every((x,i)=>+x.number===i+1&&x.section===(i<14?"A":"B")));
  }else{
    assert.equal(doc.mode,"annual_partial");assert(annualSample,"HOLD_INCOMPLETE_OFFICIAL_FRAME");
    const indices=doc.items.map(x=>+x.number).concat(doc.holds.map(x=>+x.number)).sort((a,b)=>a-b);
    assert(doc.holds.length&&doc.holds.every(x=>nonempty(x.reason))&&indices.length===doc.source_slots&&indices.every((x,i)=>x===i+1));
    assert(doc.items.every(x=>x.section==="A"),"Partial preview supports whole standalone A only");
  }
}
function fixtureRules(doc){
  // Synthetic working frame, NOT an official paper, date, declaration of
  // difficulty or original source position. Source slot is retained separately.
  const original=doc.mode==="original",max=doc.items.flatMap(x=>x.parts).length*5;
  return {year:2000,term:"annual",sitting:"theory:2000:annual",profile:{
    id:"test-only-projected-frame",subject:"theory",session:"2000-09-01",revision:1,legal_reference_day:null,
    paper_url:"urn:fixture:no-official-paper",answers_url:"urn:fixture:no-official-key",rules_state:"recorded-topic-and-scoring",
    minutes:original?90:Math.max(1,Math.ceil(max*90/100)),maximum:max,
    a:doc.items.filter(x=>x.section==="A").map(()=>5),optional_b:[],
    required_b:doc.items.filter(x=>x.section==="B").map(()=>[5,5])},
    slots:doc.items.map((x,i)=>({number:String(i+1),section:x.section,group:null,points:x.parts.map(()=>5)}))};
}
export async function catalogFor(doc,dir,opts={}){
  const twoWay=twoWayRequested(doc);
  assertFrame(doc,opts);const original=doc.mode==="original",mode=original?"D":"C";
  const rules=fixtureRules(doc),ruleHash=await fingerprint(rules);
  const rawSvgs=doc.items.map(x=>{
    const ss=[...new Set(x.parts.map(p=>p.svg).filter(Boolean))];
    assert(ss.length<=1,"B parts must share one diagram");return ss[0]||"";
  });
  const figs=JSON.parse(execFileSync(process.env.PYTHON||"python3",[join(root,"tools","v25_theory_cbt_svg.py")],
    {input:JSON.stringify(rawSvgs.filter(Boolean)),encoding:"utf8",maxBuffer:16*1024*1024}));
  const course={label:original?"理論・完全オリジナル模試（隔離・17大問）":"理論・年度別改変模試（部分試作・完成回ではありません）",
    note:original?"指定の17大問・20欄。難易度未校正、選択Bの第2候補なし。":"出典：電気技術者試験センター（"+doc.year+"年度"+({first:"上期",second:"下期",annual:""}[doc.term])+"・第三種理論筆記）。数値等を改変。部分検証のみ、年度全体の開始不可。",
    rules,mode,keys:[],choices:[],shuffled:false};
  const cat={schema:2,members:{},courses:[course],retained:[],pools:[],enemies:[]};let figI=0;
  for(const [i,x] of doc.items.entries()){
    const slot=rules.slots[i],isB=x.section==="B";
    assert(x.parts.every(p=>clean(p.stem))&&(!isB||clean(x.shared_stem)),"learner text required");
    const heading=original?"":("対象回の問"+x.number+"（部分試作）\n");
    const row={number:slot.number,stem:heading+(isB?x.shared_stem:x.parts[0].stem),
      figure:rawSvgs[i]?figs[figI++]:"",solution_figure:"",parts:x.parts.map((p,j)=>{
        assert.equal(p.choices.length,5);assert(uniq(p.choices.map(c=>c.id))&&p.choices.every(c=>nonempty(c.id)&&nonempty(c.text)));
        assert.equal(p.choices[p.answer_index]?.id,p.answer_id);
        const {errors}=inspectDisplayLabels(p.choices.map(c=>c.text),mode);assert(!errors.length,errors.join(";"));
        assert(p.steps?.length>0&&p.steps.every(nonempty));assert(isB?p.stem.startsWith(x.shared_stem):true,"B shared conditions drift");
        const prompt=isB?p.stem.slice(x.shared_stem.length).trim():"最も適切なものを一つ選べ。";
        assert(nonempty(prompt),"B must have a subquestion");
        const rationales=p.choices.map(c=>c.id===p.answer_id?"独立計算と表示値が一致する。":p.distractor_reasons[c.id]);
        assert(rationales.every(nonempty));
        return {number:isB?["(a)","(b)"][j]:"",prompt,points:5,correct:p.answer_index+1,lines:p.steps,rationales,
          ...projectTwoWay(p,{required:twoWay,expectedKind:x.source_type==="knowledge"?"knowledge":x.source_type==="calculation"?"calculation":undefined}),columns:[],formula:"",
          choices:p.choices.map(c=>({id:c.id,text:c.text,math:"",cells:[]}))};
      })};
    requireDisplay(row,original?"original":"modified",{mode:"synthetic"});
    const binding={object:await put(dir,row),rules:ruleHash,slot:slot.number,meta:{id:x.id,family:x.id,topic:x.domain,secondary:[],revision:1,legal:false,day:null,
      origin:original?{kind:"original"}:{kind:"modified",status:"synthetic-match",sitting:rules.sitting,position:slot.section+slot.number,
        item:doc.year+":"+doc.term+":"+x.section+x.number,sourceVersion:"local-subset",recipeVersion:"fixture1"}}};
    const key=await fingerprint(binding);
    const m=cat.members[key]={binding,versions:await versions(row,rules),state:"synthetic-ready"};
    for(const gate of ["rights","specialist"])m[gate]=Object.fromEntries(components.map(component=>[component,{
      component,gate,decision:"synthetic-pass",target:key,version:m.versions[component],evidence:marker}]));
    course.keys.push(key);
  }
  Object.assign(course,summary(course));return cat;
}
export async function setup(doc,opts={}){
  const dir=await mkdtemp(join(tmpdir(),"v25-full-exam-"));let app;
  try{
    const catalog=await catalogFor(doc,dir,opts);
    const [html,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c","from denken3.personal_web import _page; import json; h,c=_page(public_online=True,unified_entry=True,formal_modes=True);print(json.dumps([h.decode(),c]))"],{cwd:root,encoding:"utf8",maxBuffer:8388608}));
    app=await runtime(html,csp,true,{formalModes:true});
    await app.replace(catalog,{objectDir:join(dir,"objects")});return app;
  }catch(e){if(app)await app.dispose();throw e;}finally{await rm(dir,{recursive:true,force:true});}
}
