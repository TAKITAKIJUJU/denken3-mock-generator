// LOCAL TEST ADAPTER ONLY. No authorizations for production; no live Cloudflare, Drive or public objects.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,rm} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {fileURLToPath} from "node:url";
import {projectTwoWay,twoWayRequested,fingerprint,components,versions,inspectDisplayLabels,requireDisplay} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";
import {put} from "./synthetic.mjs";

const repo=fileURLToPath(new URL("../",import.meta.url));
const domains={electronics:"電子回路",ac:"単相交流"};
export const localOrigin="https://v25-cbt-isolated.test";
export const expansionDomains=Object.freeze({electrostatics:"静電気",magnetism:"電磁気",dc:"直流回路・過渡現象",three_phase:"三相交流",measurement:"電気計測"});
export function catalogFor(input,dir){return projectTheory(input,dir,domains,false);}
// Local presentation only. The integrated adapter must first verify the private receipt.
export function expandedCatalogFor(input,dir){return projectTheory(input,dir,expansionDomains,true);}
// Called only after validating the pinned remedial-only input; no ordinary drill grant is made.
export function remedialCatalogFor(input,dir){return projectTheory(input,dir,domains,false,true);}
async function projectTheory(input,dir,labelsByDomain,expanded,remedial=false){
  const twoWay=!remedial&&twoWayRequested(input);
  assert.equal(input.presentation,"learner","expected private learner projection (never the audit bank)");
  const sets=input.compilation?.sets;
  assert.equal(input.compilation?.status,"PASS");
  const items=new Map(input.items.map(i=>[i.id,i]));
  assert.equal(items.size,input.items.length);
  const members={},keys=[],seen=new Set();
  const memberRules={schema:"pool-member-v1",subject:"theory",legal_reference_day:null};
  const catalog={schema:2,members,courses:[],pools:[],enemies:[],retained:[]};
  for(const [domain,label] of Object.entries(labelsByDomain)){
    const ids=sets[domain];assert(Array.isArray(ids)&&(remedial?ids.length>=3&&ids.length<=5:ids.length===5),"invalid domain count");
    const subset=ids.map(id=>{const i=items.get(id);assert(!seen.has(id)&&i?.domain===domain&&i.gates_passed===true&&i.status==="candidate","not an eligible unique candidate");seen.add(id);return i;});
    const projected=JSON.parse(execFileSync(process.env.PYTHON||"python3",[join(repo,"tools","v25_theory_cbt_svg.py")],{input:JSON.stringify(subset.map(i=>i.svg)),encoding:"utf8",maxBuffer:4194304}));
    for(const [n,i] of subset.entries()){
      assert(typeof i.stem==="string" && !/(?:回路型|条件|問い)\s*[:：]|\b(?:c_f|v_rms|vbe|rf|rin)\s*=/.test(i.stem),"audit/debug fields in learner stem");
      assert.equal(new Set(i.choices.map(c=>c.id)).size,5);assert.equal(i.choices[i.answer_index]?.id,i.answer_id);
      const labels=i.choices.map(c=>c.text), inspect=inspectDisplayLabels(labels,"D");
      // Preserve the signed text and keyed answer. Fixed practice requires scalar options ascending.
      assert(inspect.errors.every(e=>e==="E_NUMERIC_ORDER"),"CBT rejects displayed choices: "+inspect.errors.join(","));
      const ordered=inspect.errors.includes("E_NUMERIC_ORDER")?inspect.permutation.map(k=>i.choices[k]):i.choices;
      const p={number:"",prompt:"最も適切なものを一つ選べ。",points:5,columns:[],choices:ordered.map(({id,text})=>({id,text,cells:[],math:""})),
        correct:1+ordered.findIndex(c=>c.id===i.answer_id),lines:[...i.steps],formula:"",
        ...(!remedial ? projectTwoWay(i,{required:twoWay,ordered,expectedKind:"calculation"}) : {}),
        rationales:ordered.map(c=>c.id===i.answer_id?"独立計算と表示値が一致する。":i.distractor_reasons[c.id])};
      assert(p.lines.length&&p.lines.every(s=>typeof s==="string"&&s.trim())&&p.rationales.every(s=>typeof s==="string"&&s.trim()));
      const row={number:"",stem:i.stem,figure:projected[n],solution_figure:"",parts:[p]};
      requireDisplay(row,"original",{mode:"synthetic"});
      // The authoring group "dc" contains three static circuits and two genuine transients;
      // give each item its real one-of-22 field, not the combined tool label.
      const primary=expanded&&domain==="dc"&&["rc_transient_v","rl_transient_current"].includes(i.kind)?"transient":domain;
      const meta={id:i.id,family:i.kind+":"+i.target,origin:{kind:"original"},topic:primary,day:null,legal:false,revision:1,secondary:[]};
      const binding={meta,object:await put(dir,row),rules:await fingerprint(memberRules),slot:"A:5"};
      const key=await fingerprint(binding);keys.push(key);
      const m=members[key]={binding,versions:await versions(row,memberRules),state:"synthetic-ready"};
      for(const gate of ["rights","specialist"])m[gate]=Object.fromEntries(components.map(component=>[component,{component,gate,decision:"synthetic-pass",version:m.versions[component],target:key,evidence:"LOCAL_UI_FIXTURE_ONLY"}]));
    }
  }
  catalog.pools.push({id:"theory-isolated",contractVersion:1,active:true,synthetic:true,subject:"theory",label:"理論・隔離分野別演習",
    note:"隔離スモークテスト（承認・配信なし）",mode:"E",kind:"topic_drill",memberRules,keys,
    rules:{schema:"topic-drill-v1",subject:"theory",legal_reference_day:null,maxQuestions:5,revision:1,minSeconds:120,secondsPerQuestion:150},
    topics:Object.entries(labelsByDomain).map(([id,label])=>({id,label}))});
  return catalog;
}
export async function setup(input){
  const dir=await mkdtemp(join(tmpdir(),"v25-cbt-practice-"));let app;
  try{
    const cat=await catalogFor(input,dir);
    const [html,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c","from denken3.personal_web import _page; import json; h,c=_page(public_online=True,unified_entry=True,formal_modes=True);print(json.dumps([h.decode(),c]))"],{cwd:repo,encoding:"utf8",maxBuffer:8*1024*1024}));
    app=await runtime(html,csp,true,{formalModes:true});
    await app.replace(cat,{objectDir:join(dir,"objects")});
    return app;
  }catch(e){if(app)await app.dispose();throw e;}finally{await rm(dir,{recursive:true,force:true});}
}
