// Test-only bridge for unregistered practice candidates. No real owner session,
// production overlay, durable approval or deployment is ever produced.
import assert from "node:assert/strict";
import {readFile,mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {canonicalBytes,fingerprint,versions,validCIndex} from "./contracts.mjs";
import {catalogFor as theory} from "./v25-theory-practice-local.mjs";
import {catalogFor as sector} from "./v25-sector-local.mjs";
import {setupLocalB} from "./v25-formal-b-local.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";
const policy="local-practice-never-approved-v1";
const hex=b=>createHash("sha256").update(b).digest("hex");
const topic={
  electronics:"theory:電子回路",ac:"theory:単相交流",
  distribution:"power:配電",facility_management:"law:電気施設管理"
};

export async function setupIntegratedC({docs,modules,ownerBytes,archiveObjects=[],exam=null,allowFixture=true,supply="on"}){
  assert(modules?.["entry.mjs"]?.includes("import {integratedHandler}"),"requires integrated bundle");
  const ownerPin=hex(ownerBytes),owner=JSON.parse(ownerBytes);
  assert.equal(owner.personal?.purpose,"denken3-owner-only-v1");
  const objects=new Map([[ownerPin,ownerBytes],...archiveObjects]);
  const put=x=>{const bytes=canonicalBytes(x),k=hex(bytes);objects.set(k,bytes);return k;};
  const until=Math.floor(Date.now()/1000)+1800, releases={}, expected=new Map();
  const scope=await mkdtemp(join(tmpdir(),"v25-local-c-"));
  try {
    for(const d of docs){
      const subject=d.subject??"theory", day=subject==="law"?"2026-04-01":null;
      assert(!releases[subject] && ["theory","power","law"].includes(subject));
      assert(subject==="theory"||d.mode==="practice");
      const members=Object.values((await (subject==="theory"?theory:sector)(d,scope)).members);
      const rel=releases[subject]={rules:{profile:{subject,minutes:subject==="law"?65:90,maximum:100,legal_reference_day:day,session:day},
        slots:members.map((m,n)=>({number:String(n+1),points:[subject==="law"?6:5],section:"A",group:null}))},
        until,practice:[],admission:put({policy,subject,productionEligible:false}),tieWeights:{}};
      assert.equal(members.length,subject==="theory"?10:5);
      for(const [i,{binding:{object,meta:old}}] of members.entries()){
        const raw=await readFile(join(scope,"objects",object));
        assert.equal(hex(raw),object);
        const row={...JSON.parse(raw),number:String(i+1)}, field=topic[old.topic];
        assert(field&&field.startsWith(subject+":"),"unrecognized topic");
        const meta={...old,topic:field,family:"O-"+await fingerprint([subject,old.family]),day};
        const k=put({row,meta});
        assert(!expected.has(row.stem));
        expected.set(row.stem,{row,meta});
        rel.practice.push({mode:"E",subject,digest:k,id:meta.id,topic:field,number:row.number,
          legalAsOf:day,revision:meta.revision,scope:"owner-only",usageEvidence:put({policy,k}),
          attribution:"隔離候補・正式承認なし",family:meta.family,originRef:null,until,independent:true,standalone:true,
          setApproved:false,versions:await versions(row,rel.rules)});
      }
      rel.manifest=put({policy,scope:subject,grants:rel.practice});
    }
  }finally{await rm(scope,{recursive:true,force:true});}
  const practice=put({schema:2,personal:{purpose:"denken3-owner-only-v1",study:{policy,version:1,releases}},
    members:{},courses:[],pools:[],enemies:[],retained:[]});
  // The native private overlay contract requires a non-empty legacy-C index.
  // This entry deliberately has no packet object and can never start an A/C
  // edition; the integrated Worker exposes neither edition nor its pin.
  const marker=await fingerprint(policy);
  const index={schema:"c-index-v1",base:practice,editions:[{subject:"theory",sitting:"theory:2000:annual",
    key:marker,object:marker,approval:marker,label:"隔離マーカー（供給なし）",until,revision:1}]};
  assert(validCIndex(index,practice));
  const overlay=put({schema:"personal-overlay-v1",catalog:ownerPin,practice,editions:put(index)});
  const local={...modules};
  if(allowFixture){
    // Precisely one trust-boundary substitution, only in immutable local
    // module source. The unchanged bundle rejects this same candidate corpus.
    const guard='study.policy!=="personal_study_approved"';
    assert.equal(local["worker.mjs"].split(guard).length,2);
    local["worker.mjs"]=local["worker.mjs"].replace(guard,'study.policy!=="'+policy+'"');
    const grant="...g,catalog:pin,manifest:r.manifest,admission:r.admission";
    assert.equal(local["personal-generation.mjs"].split(grant).length,2);
    local["personal-generation.mjs"]=local["personal-generation.mjs"].replace(grant,
      '...g,approved:study.policy==="'+policy+'"||g.approved,catalog:pin,manifest:r.manifest,admission:r.admission');
  }
  const app=exam&&allowFixture
    ? await setupLocalB(exam,{integrated:true,integratedModules:local,ownerBytes,archiveObjects:objects,
        localOverlay:overlay,supply})
    : await privateRuntime({pin:ownerPin,objects,productionModules:local,
    ownerProductionFixture:{integratedSupply:supply,localOverlay:overlay}});
  return {...app,expected,officialAdmission:false};
}
