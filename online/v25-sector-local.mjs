// Offline UI fixture. Does not sign releases, publish, change a Worker, or import production bindings.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {projectTwoWay,twoWayRequested,components,fingerprint,versions,summary,requireDisplay,inspectDisplayLabels} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";
import {put} from "./synthetic.mjs";
const repo=fileURLToPath(new URL("../",import.meta.url));
export const localOrigin="https://v25-sector-isolated.test";
const uniq=a=>Array.isArray(a)&&new Set(a).size===a.length;
const text=s=>typeof s==="string"&&Boolean(s.trim());
const topicNames={hydro:"水力発電",thermal:"火力発電",substation:"変電",transmission:"送電",distribution:"配電",protection:"保護・調相",statutes:"電気関係法規",technical_standards:"電気設備技術基準・解釈",facility_management:"電気施設管理"};
export const subjectLabel={law:"法規",power:"電力"};
export function validateFrame(d){
  assert.equal(d.schema,"v25-sector-set/1");assert.equal(d.presentation,"learner");
  assert(["power","law"].includes(d.subject)&&["practice","original"].includes(d.mode),"sector mode");
  assert.equal(d.approval,"isolated_only");const law=d.subject==="law",full=d.mode==="original";
  assert.equal(d.law_date,law?"2026-04-01":null,"law reference day");
  const n=full?(law?13:17):5,a=full?(law?10:14):5;
  assert.equal(d.items.length,n,"frame length");assert(uniq(d.items.map(q=>q.id)));assert(uniq(d.items.map(q=>q.kind)),"duplicate substantive family");
  const flat=d.items.flatMap(q=>q.parts);assert(uniq(flat.map(p=>p.id)));
  let points=0;
  for(const [i,q] of d.items.entries()){
    assert(text(q.id)&&text(q.domain)&&text(q.kind)&&Number(q.number)===i+1,"item identity");
    assert.equal(q.section,i<a?"A":"B");
    const expected=i<a?[law?6:5]:law?(i===12?[7,7]:[6,7]):[5,5];
    assert.deepEqual(q.parts.map(p=>p.points),expected,"official source subpart weights");
    for(const p of q.parts){
      assert(text(p.id)&&text(p.stem)&&p.status==="candidate"&&p.gates_passed===true,"held/ungated item");
      assert(!/(?:回路型|問い|条件)\s*[:：]|\b(?:v_rms|vbe|rin|c_f)\s*=/.test(p.stem),"debug stem");
      assert.equal(p.choices.length,5);assert(uniq(p.choices.map(c=>c.id))&&p.choices.every(c=>text(c.id)&&text(c.text)));
      assert.equal(p.choices[p.answer_index]?.id,p.answer_id);
      assert(p.steps.length&&p.steps.every(text)&&p.choices.filter(c=>c.id!==p.answer_id).every(c=>text(p.distractor_reasons[c.id])));
      points+=p.points;
    }
  }
  assert.equal(d.max_points,points);assert.equal(points,full?100:law?30:25);
  if(full)assert.equal(d.duration_minutes,law?65:90);
}
function nativeFrame(d){
  const lawday=d.law_date, subj=d.subject;
  // Official allocation, but no representation as an actual dated official paper.
  const slots=d.items.map((q,i)=>({number:String(i+1),section:q.section,group:null,points:q.parts.map(p=>p.points)}));
  return {year:2026,term:"annual",sitting:subj+":2026:annual",profile:{id:"isolated-original-frame",subject:subj,
    session:"2026-04-01",revision:1,legal_reference_day:lawday,paper_url:"urn:fixture:no-official-paper",
    answers_url:"urn:fixture:no-official-key",rules_state:"recorded-topic-and-scoring",minutes:d.duration_minutes,maximum:d.max_points,
    a:slots.filter(s=>s.section==="A").map(s=>s.points[0]),required_b:slots.filter(s=>s.section==="B").map(s=>s.points),optional_b:[]},slots};
}
export async function catalogFor(d,dir){
  const twoWay=twoWayRequested(d);
  validateFrame(d);
  const full=d.mode==="original",sub=d.subject,day=d.law_date,label=subjectLabel[sub];
  const rules=full?nativeFrame(d):{schema:"pool-member-v1",subject:sub,legal_reference_day:day};
  const hash=await fingerprint(rules),keys=[];
  const spec=d.items.map(q=>{const s=[...new Set(q.parts.map(p=>p.svg).filter(Boolean))];assert(s.length<=1,"B parts have conflicting diagrams");return s[0]||"";});
  const converted=JSON.parse(execFileSync(process.env.PYTHON||"python3",[join(repo,"tools/v25_theory_cbt_svg.py")],
    {input:JSON.stringify(spec.filter(Boolean)),encoding:"utf8",maxBuffer:16*1024*1024}));
  const cat={schema:2,members:{},courses:[],pools:[],enemies:[],retained:[]};let fi=0;
  for(const [k,q] of d.items.entries()){
    const b=q.section==="B", stem=b?q.shared_stem:q.parts[0].stem;
    assert(text(stem),"missing shared conditions");
    const row={number:full?String(k+1):"",stem,figure:spec[k]?converted[fi++]:"",solution_figure:"",
      parts:q.parts.map((p,i)=>{
        if(b)assert(p.stem.startsWith(stem),"shared given drift");
        const prompt=b?p.stem.slice(stem.length).trim():"最も適切なものを一つ選べ。";assert(text(prompt));
        const {errors}=inspectDisplayLabels(p.choices.map(c=>c.text),"D");assert(!errors.length,errors.join(";"));
        return {number:b?["(a)","(b)"][i]:"",prompt,points:p.points,correct:p.answer_index+1,lines:p.steps,
          ...projectTwoWay(p,{required:twoWay,expectedKind:q.source_type==="knowledge"?"knowledge":q.source_type==="calculation"?"calculation":undefined}),
          rationales:p.choices.map(c=>c.id===p.answer_id?"独立検算と表示選択肢が一致する。":p.distractor_reasons[c.id]),
          columns:[],formula:"",choices:p.choices.map(({id,text})=>({id,text,cells:[],math:""}))};
      })};
    requireDisplay(row,"original",{mode:"synthetic"});
    const binding={object:await put(dir,row),rules:hash,slot:full?String(k+1):q.section+":"+q.parts.map(p=>p.points).join("+"),
      meta:{id:q.id,family:q.kind,topic:q.domain,secondary:[],origin:{kind:"original"},revision:1,legal:sub==="law",day}};
    const key=await fingerprint(binding),m=cat.members[key]={binding,versions:await versions(row,rules),state:"synthetic-ready"};
    for(const gate of ["rights","specialist"])m[gate]=Object.fromEntries(components.map(component=>[component,
      {gate,component,target:key,version:m.versions[component],decision:"synthetic-pass",evidence:"LOCAL_UI_FIXTURE_ONLY"}]));
    keys.push(key);
  }
  if(full){
    const course={label:label+"・完全オリジナル模試（隔離）",note:"採点経路のみ検証。難易度未校正・正式登録なし。",mode:"D",rules,keys,choices:[],shuffled:false};
    Object.assign(course,summary(course));cat.courses.push(course);
  }else{
    cat.pools.push({id:sub+"-practice",contractVersion:1,active:true,synthetic:true,label:label+"・隔離分野別演習",note:"難易度未校正・正式登録なし",mode:"E",kind:"topic_drill",
      subject:sub,memberRules:rules,keys,topics:[...new Set(d.items.map(q=>q.domain))].map(id=>({id,label:topicNames[id]||id})),
      rules:{schema:"topic-drill-v1",subject:sub,legal_reference_day:day,maxQuestions:5,revision:1,secondsPerQuestion:150,minSeconds:120}});
  }return cat;
}
export async function setup(d){
  const dir=await mkdtemp(join(tmpdir(),"v25-sector-cbt-"));let app;
  try{
    const cat=await catalogFor(d,dir);
    const [html,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
      "from denken3.personal_web import _page; import json; h,c=_page(public_online=True,unified_entry=True,formal_modes=True); print(json.dumps([h.decode(),c]))"],
      {cwd:repo,encoding:"utf8",maxBuffer:8*1024*1024}));app=await runtime(html,csp,true,{formalModes:true});
    await app.replace(cat,{objectDir:join(dir,"objects")});return app;
  }catch(e){if(app)await app.dispose();throw e;}finally{await rm(dir,{recursive:true,force:true});}
}
