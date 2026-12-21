import assert from "node:assert/strict";
import test from "node:test";
import {readFile} from "node:fs/promises";
import {canonicalBytes,fingerprint,versions} from "./contracts.mjs";
import {profileKey} from "./empirical-d.mjs";
import {manifestFor,validateRelease,learnerForm} from "./route1-release.mjs";

test("Route 1 projection preserves elective identity and requires every 2WAY part",()=>{
  const form={subject:"theory",form_id:"theory-original-form-1",origin:"original",time_minutes:90,
    majors:Array.from({length:18},(_,i)=>({question_number:i+1,elective:i>=16,
      source_type:"calculation",parts:[{explanation2way:{}}]}))};
  const doc=learnerForm(form,"theory",0);
  assert.deepEqual(doc.items.filter(x=>x.choice_group).map(x=>x.number),[17,18]);
  assert.equal(doc.approval,false);
  assert.throws(()=>learnerForm(form,"theory",1));
  form.majors[0].parts.push({});
  assert.throws(()=>learnerForm(form,"theory",0));
});

// All papers, identities and proof data below are fabricated in memory.
test("native reader resolves three intact profiles and rejects stale proofs and bytes",async()=>{
  const rules=JSON.parse(await readFile(new URL("theory-shape.json",import.meta.url)));
  const owner={personal:{purpose:"denken3-owner-only-v1"}};
  const catalog=await fingerprint(owner),objects=new Map();
  const put=async value=>{
    const id=await fingerprint(value);
    objects.set("cbt/v1/"+id,new Blob([canonicalBytes(value)]));
    return id;
  };
  const bucket={get:async key=>objects.get(key)};
  const forms=[],profiles=[],proofs=[];
  for(const day of ["2023-08-20","2024-08-18","2025-08-31"]){
    const base="https://www.shiken.or.jp/chief/upload/"+day.replaceAll("-","")+"_ch_third_";
    const slots=rules.slots.map(s=>({...s,skill:"test",topic:"fixture",secondary:[],
      demand:"calculation",category:"N",confirmed:true,evidence:catalog}));
    profiles.push({id:day,subject:"theory",sittingDay:day,state:"verified",seconds:5400,
      paper:base+"q01.pdf",answers:base+"a01.pdf",comparison:"test only",evidence:catalog,slots});
    const candidates=[];
    for(const slot of slots){
      const id="test-"+day+"-"+slot.number;
      const meta={id,family:id,topic:slot.topic,secondary:[],origin:{kind:"original"},
        revision:1,legal:false,day:null,demand:{skills:["test"],stages:1,level:"standard"}};
      const row={number:slot.number,stem:id,figure:"",solution_figure:"",
        parts:slot.points.map((points,j)=>({points,number:slot.section==="A"?"":j?"(b)":"(a)",
          prompt:"fixture",columns:[],correct:1,lines:["fixture"],rationales:Array(5).fill("test"),
          formula:"",choices:Array.from({length:5},(_,i)=>({id:String(i+1),text:String(i+1),cells:[],math:""}))}))};
      const candidate={...slot,id,family:id,subject:"theory",targetNumber:slot.number,
        origin:"original",legalAsOf:null,digest:await put({row,meta})};
      candidates.push(candidate);
      proofs.push({...candidate,profileIds:[day],signature:profileKey(candidate),use:"original-mock",
        reviewer:"test verifier",producer:"test author",primaryVerified:true,keyVerified:true,
        ownerRights:true,displayVerified:true,explanationVerified:true,similarityVerified:true,
        originalEvidence:catalog,specialistEvidence:catalog,rightsEvidence:catalog,
        difficultyEvidence:catalog,versions:await versions(row,rules)});
    }
    forms.push({candidates,digests:candidates.map(c=>c.digest)});
  }
  const m=await manifestFor(catalog,rules,forms,profiles);
  const manifest=await put(m),until=Math.floor(Date.now()/1000)+600;
  const admission={manifest,until,catalog,purpose:m.purpose,subject:m.subject,rules:m.rules,
    scope:"owner-only",independent:true,profileEvidence:catalog,assemblyEvidence:catalog,
    difficultyEvidence:catalog,difficulty:"independently-calibrated",use:"original-mock",
    compositionCount:3,proofs};
  async function run(a){
    const config={schema:m.purpose,catalog,releases:{theory:{manifest,until,admission:await put(a)}}};
    return validateRelease({owner,config,bucket,plans:new Map([["theory",{rules,forms}]])});
  }
  await run(admission);
  await assert.rejects(run({...admission,difficulty:"estimated"}),/HOLD/);
  await assert.rejects(run({...admission,manifest:catalog}),/HOLD/);
  const changed=structuredClone(admission);
  changed.proofs.at(-1).versions.body=catalog;
  await assert.rejects(run(changed),/item contract mismatch/);
  objects.set("cbt/v1/"+forms[1].digests[0],new Blob(["changed"]));
  await assert.rejects(run(admission));
});
