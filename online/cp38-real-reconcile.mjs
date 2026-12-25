import assert from "node:assert/strict";import {readFile,writeFile} from "node:fs/promises";import {resolve,join,dirname} from "node:path";import {fileURLToPath} from "node:url";import {pastHistory} from "./past-history.mjs";import {publication} from "./publication.mjs";
const P=resolve(dirname(fileURLToPath(import.meta.url)),"../..",".."),W=resolve(P,"..");
const read=async p=>JSON.parse(await readFile(p)),modules=await read(join(P,"build/modules.json"));
const suffix=modules["entry.mjs"].split("const [page,csp,records,resumeOnly]=")[1];
// JSON array comes before ;const. Parse without ever importing production Worker bindings.
const end=suffix.indexOf(";\n");let arr;for(let idx=end;idx>0;idx=suffix.lastIndexOf(";",idx-1)){try{arr=JSON.parse(suffix.slice(0,idx));break;}catch{}}
if(!arr)throw Error("records parse");
const release=publication(arr[2],undefined,arr[3]);const groups=await read(join(P,"private-live-graded.json"));const out=[];
for(const [partition,rows] of groups.entries()){
 const db={prepare(){return{bind(){return{async all(){return{results:rows}}}}}}};
 const h=await pastHistory(db,"test",new URLSearchParams("dashboard=1"),{release,env:{}});
 for(const e of h.entries){
  const orig=rows.find(x=>x.id===e.id),saved=JSON.parse(orig.result),snap=JSON.parse(orig.snapshot||"null");
  assert.equal(saved.score,e.score);assert.equal(saved.maximum,e.maximum);
  if(e.sections){assert.equal(e.sections.A.earned+e.sections.B.earned,e.score);assert.equal(e.sections.A.maximum+e.sections.B.maximum,e.maximum);}
  for(const p of e.parts){const q=snap.parts.find(x=>x.slot===p.slot);assert.equal(p.points,q.points);assert.equal(p.status,q.status);assert.equal(p.earned,p.selected?q.earned:null);}
  const plan=JSON.parse(orig.plan),r=release.dashboardRecord(plan);
  if(r&&e.parts.length){
    const capture=await read(join(W,"cp36/build/views",[r.subject,r.year,r.term].join("-")+".json"));
    for(const p of e.parts.filter(p=>p.selected)) {
      const known=capture.reviews.find(x=>x.review[p.slot])?.review[p.slot];assert(known);assert.deepEqual(p.correct,known.accepted_ordinals??[known.correct]);
    }
  }
 }
 const subjects={};
 for(const s of ["theory","power","law"]){const es=h.entries.filter(e=>e.subject===s),full=es.filter(e=>e.scope==="full"&&e.maximum===100),recent=full.slice(0,5),p=es.flatMap(e=>e.parts.filter(p=>p.selected));subjects[s]={count:es.length,full:full.length,partial:es.filter(e=>e.scope==="partial").length,unknownScope:es.filter(e=>e.scope==="unknown").length,recentCount:recent.length,mean:recent.length?recent.reduce((n,e)=>n+e.score,0)/recent.length:null,minimum:recent.length?Math.min(...recent.map(e=>e.score)):null,goal:recent.length?recent.filter(e=>e.score>=60).length:null,sectionCoverage:es.filter(e=>e.sections).length,activeParts:p.length,topicParts:p.filter(q=>q.topic).length,correctKeyParts:p.filter(q=>q.correct?.length).length};}
 out.push({partition:partition===0?"more_graded_records":"other_preserved_partition",gradedDBRows:rows.length,eligiblePastAttempts:h.entries.length,subjects});
}
await writeFile(join(P,"evidence/real-data-aggregate.json"),JSON.stringify({strictSavedResultParity:true,strictSnapshotPartParity:true,exactCP36ReviewOrdinalParity:true,aggregateOnly:out,liveWrites:false},null,2));console.log(JSON.stringify(out));
