// Explicitly synthetic. No command-line inputs, production pins or real answers.
import {readFile} from "node:fs/promises";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {cAddendum} from "./c-package.mjs";

const topics={theory:"theory:静電気",power:"power:水力発電",law:"law:法令系"};
const read=async name=>JSON.parse(await readFile(new URL(name,import.meta.url),"utf8"));
const primary=await read("./theory-shape.json"),other=await read("./completion-shapes.json");
const second=structuredClone(primary);
Object.assign(second,{sitting:"theory:2024:second",year:2024,term:"second"});
Object.assign(second.profile,{session:"2025-03-23",id:"fixture-lower"});
const base={schema:2,personal:{purpose:"denken3-owner-only-v1",revision:1},members:{},
  courses:[],pools:[],enemies:[],retained:[]};
export const basePin=await fingerprint(base);
const evidenceObjects=new Map();
export const readEvidence=k=>evidenceObjects.get(k);
export async function storeSyntheticEvidence(value){
  const k=await fingerprint(value);
  evidenceObjects.set(k,canonicalBytes(value));return k;
}
async function fake(tag){
  return storeSyntheticEvidence(["synthetic-ONLY",tag]);
}
export async function fixture(index,revision=1){
  const rules=structuredClone([primary,second,other.power,other.law][index]);
  const {subject,legal_reference_day:day}=rules.profile;
  const evidence={};
  for(const k of ["rights","blind","specialist","display","teaching","paper","answers","regulation","errata","law"])
    evidence[k]=await fake([k,index,revision]);
  const items=[];
  for(const slot of rules.slots){
    const number=slot.number,occurrence="fixture:"+rules.sitting+":"+number;
    const parts=slot.points.map((points,j)=>({
      number:slot.section==="A"?"":"("+("ab"[j])+")",prompt:"操作確認用",columns:[],points,
      choices:["甲","乙","丙","丁","戊"].map((text,i)=>({text,id:"x"+i,cells:[],math:""})),
      correct:1+(Number(number)+index+j+revision)%5,lines:["合成表示の確認"],formula:"",
      rationales:Array(5).fill("表示確認用"),
      ...(day?{teaching:{basis:"合成資料",afterIdea:false,referenceDay:day,mathml:[]}}:{})
    }));
    items.push({id:occurrence+"-v"+revision,subject,sitting:rules.sitting,source_paper:evidence.paper,day,
      skill:"表示確認",topic:topics[subject],occurrence,change:"condition",evidence:await fake([occurrence,revision]),
      row:{number,stem:"検証用の合成データ",figure:number==="1"?
        '<svg viewBox="0 0 80 30"><rect x="5" y="5" width="50" height="15" fill="green"/></svg>':"",
        solution_figure:"",parts}});
  }
  const pkg={schema:"c-sitting-v1",revision,rules,frameSha:await fingerprint(rules),sourceDay:day,items};
  const receipt={schema:"c-approval-v1",scope:"owner-isolated-C",state:"active",sitting:rules.sitting,
    revision,packageSha:await fingerprint(pkg),frameSha:pkg.frameSha,author:"fixture-a",reviewer:"fixture-b",
    evidence,until:Math.floor(Date.now()/1000)+3600};
  return {pkg,receipt,pin:await fingerprint(receipt)};
}
export async function fixtureRuntime({page,policy}={}){
  const {privateRuntime}=await import("./personal-test-runtime.mjs");
  const list=await Promise.all([0,1,2,3].map(i=>fixture(i)));
  const {pin,index,objects}=await cAddendum(basePin,list,readEvidence);
  objects.set(basePin,canonicalBytes(base));
  const app=await privateRuntime({pin:basePin,objects,cPin:pin,page,policy});
  return {...app,list,index,pin,objects};
}
