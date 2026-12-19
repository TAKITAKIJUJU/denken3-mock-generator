// Test-only bridge for unregistered practice candidates. No real owner session,
// production overlay, durable approval or deployment is ever produced.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {remedialEligibility,extendRemedial} from "./v25-weakness-eligibility-local.mjs";
import {readFile,mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {createHash} from "node:crypto";
import {isDeepStrictEqual} from "node:util";
import {canonicalBytes,fingerprint,versions,validCIndex} from "./contracts.mjs";
import {catalogFor as theory,expandedCatalogFor,remedialCatalogFor,expansionDomains} from "./v25-theory-practice-local.mjs";
import {catalogFor as sector} from "./v25-sector-local.mjs";
import {setupLocalB} from "./v25-formal-b-local.mjs";
import {privateRuntime} from "./personal-test-runtime.mjs";
const policy="local-practice-never-approved-v1";
const hex=b=>createHash("sha256").update(b).digest("hex");
const topic={
  electronics:"theory:電子回路",ac:"theory:単相交流",
  electrostatics:"theory:静電気",magnetism:"theory:電磁気",dc:"theory:直流回路",transient:"theory:過渡現象",
  three_phase:"theory:三相交流",measurement:"theory:電気計測",
  distribution:"power:配電",facility_management:"law:電気施設管理"
};

// Operator supplies the independently recorded byte pin, not a checksum field within the fixture.
// Compare both parsed runtime documents AND their original byte pins. Old B/C material is never replaced.
export function readExpandedTheory(input,exam,practice){
  const {bytes,sha256,mockBytes,practiceBytes}=input??{}, hold=m=>"HOLD: "+m;
  const isBytes=b=>b instanceof Uint8Array;
  assert(isBytes(bytes)&&isBytes(mockBytes)&&isBytes(practiceBytes)&&typeof sha256==="string"&&hex(bytes)===sha256,
    hold("expansion input bytes or pin"));
  const parse=b=>JSON.parse(Buffer.from(b).toString("utf8"));
  const d=parse(bytes);
  assert(isDeepStrictEqual(parse(mockBytes),exam),hold("mounted theory B differs from snapshot"));
  assert(isDeepStrictEqual(parse(practiceBytes),practice),hold("mounted theory C differs from snapshot"));
  const T="77f8a47e190e983c10f0c98cce54e82d723f0422518bcfb4ed2d0cc0466e5440",P="0fd2a7a68256c1b609bb8ab86123f71852851ab324c395601bbb45d087ada353";
  assert.deepEqual(d.comparators,{exam:hex(mockBytes),practice:hex(practiceBytes),theory:T,power:P},hold("source pin"));
  assert(d.schema_version==="local-theory-expanded-c/1"&&d.productionEligible===false&&d.presentation==="learner"&&
    d.subject==="theory"&&d.mode==="practice"&&d.compilation?.status==="PASS"&&d.audit?.status==="PASS"&&
    d.audit.scope==="local_only_no_registration"&&d.audit.eligible===25&&Array.isArray(d.items)&&d.items.length===25,hold("bundle contract"));
  const domains=Object.keys(expansionDomains).sort();
  assert.deepEqual(Object.keys(d.compilation.sets).sort(),domains,hold("incomplete drill map"));
  assert.deepEqual(Object.keys(d.audit.domains).sort(),domains,hold("incomplete domain evidence"));
  assert(exam?.schema==="v25-theory-elective-exam/1"&&exam.evidence?.corpus_sha256===T&&exam.items?.length===18&&
    practice?.schema_version==="denken3-theory-bank-review/1"&&practice.corpus_sha256===T&&practice.items?.length===10,
    hold("missing complete comparators"));
  const old=exam.items.flatMap(g=>g.parts).concat(practice.items);
  assert(old.length===32&&new Set(old.map(x=>x.id)).size===32,hold("old inventory"));
  const ids=new Set(old.map(x=>x.id)), fps=new Set(old.map(x=>x.case_fingerprint)), families=new Set(old.map(x=>x.kind));
  const chosen=new Map(d.items.map(i=>[i.id,i]));
  for(const domain of domains){
    const a=d.audit.domains[domain], set=d.compilation.sets[domain];
    assert(a.status==="PASS"&&a.count===5&&Array.isArray(set)&&set.length===5,hold("incomplete domain"));
    for(const [k,n] of [["against_mock",110],["against_existing_practice",50]]){
      const g=a[k];
      assert(g?.status==="PASS"&&g.pairs===n&&Number.isFinite(g.max_similarity)&&g.max_similarity>=0&&g.max_similarity<92,
        hold("cross-mode evidence"));
      assert.deepEqual(g.identity_overlap,{id:0,fingerprint:0,exact_normalized_stem:0},hold("cross-mode identity"));
    }
    for(const id of set){
      const i=chosen.get(id);
      assert(i?.domain===domain&&i.presentation==="learner"&&i.status==="candidate"&&i.gates_passed===true&&
        [id,i.kind,i.case_fingerprint].every(x=>typeof x==="string"&&x.length)&&
        !ids.has(id)&&!families.has(i.kind)&&!fps.has(i.case_fingerprint),hold("duplicate or ineligible candidate"));
      ids.add(id);fps.add(i.case_fingerprint);families.add(i.kind);
    }
  }
  return d;
}

export async function setupIntegratedC({docs,modules,ownerBytes,archiveObjects=[],exam=null,allowFixture=true,supply="on",theoryExpansion=null,weaknessLab=null}){
  assert(modules?.["entry.mjs"]?.includes("import {integratedHandler}"),"requires integrated bundle");
  assert(!theoryExpansion||docs.filter(d=>(d.subject??"theory")==="theory").length===1,"HOLD: expansion needs mounted theory practice");
  // Explicit scope: isolated standalone owner practice Worker. The integrated cutover
  // entry remains intentionally disabled for weakness supply.
  assert(!weaknessLab||(allowFixture&&theoryExpansion&&docs.length===1&&docs[0].subject==="theory"&&exam),
    "HOLD: requires full isolated theory inputs");
  let eligibility=null;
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
      const expanded=subject==="theory"&&theoryExpansion!==null;
      if(expanded){
        const bundle=readExpandedTheory(theoryExpansion,exam,d);
        if(weaknessLab){
          const {mixedBytes,mixedSha256,secondBytes,secondSha256}=weaknessLab;
          const args={exam,practice:d,expansion:bundle,mixedBytes,mixedSha256,secondBytes,secondSha256};
          eligibility=remedialEligibility(args);
          if(weaknessLab.additional||weaknessLab.secondA){
            eligibility=extendRemedial({...args,base:eligibility,additional:weaknessLab.additional,secondA:weaknessLab.secondA,learnerPacket:weaknessLab.learnerPacket,independent:weaknessLab.independent});
            members.push(...Object.values((await remedialCatalogFor(eligibility.additional,scope)).members));
          }
        }
        members.push(...Object.values((await expandedCatalogFor(bundle,scope)).members));
      }
      const rel=releases[subject]={rules:{profile:{subject,minutes:subject==="law"?65:90,maximum:100,legal_reference_day:day,session:day},
        slots:members.map((m,n)=>({number:String(n+1),points:[subject==="law"?6:5],section:"A",group:null}))},
        until,practice:[],admission:put({policy,subject,productionEligible:false}),tieWeights:{}};
      assert.equal(members.length,subject==="theory"?(expanded?35+(eligibility?.stats.remedialAdded||0):10):5);
      for(const [i,{binding:{object,meta:old}}] of members.entries()){
        const raw=await readFile(join(scope,"objects",object));
        assert.equal(hex(raw),object);
        const row={...JSON.parse(raw),number:String(i+1)}, field=topic[old.topic];
        assert(field&&field.startsWith(subject+":"),"unrecognized topic");
        const meta={...old,topic:field,family:"O-"+await fingerprint([subject,old.family]),day};
        const k=put({row,meta});
        assert(!expected.has(row.stem));
        expected.set(row.stem,{row,meta});
        const singleGrant={mode:"E",subject,digest:k,id:meta.id,topic:field,number:row.number,
          legalAsOf:day,revision:meta.revision,scope:"owner-only",usageEvidence:put({policy,k}),
          attribution:"隔離候補・正式承認なし",family:meta.family,originRef:null,until,independent:true,standalone:true,
          setApproved:false,versions:await versions(row,rel.rules)};
        if(!eligibility?.additional?.items.some(x=>x.id===meta.id))rel.practice.push(singleGrant);
        if(eligibility?.selected.has(meta.id)){
          // Independent of the single-item grant; attached only after per-family
          // role/duplicate checks on the real, pinned local inputs. Never registered.
          const use=put({policy,usage:"isolated-remedial-set",item:k,family:eligibility.selected.get(meta.id),
            comparator:eligibility.mixedSha256,secondForm:eligibility.secondSha256,expansion:theoryExpansion.sha256,...(eligibility.additionalPin?{remedial:eligibility.additionalPin,secondA:eligibility.secondAPin}:{})});
          rel.practice.push({...singleGrant,mode:"F",setApproved:true,usageEvidence:use});
        }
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
  if(weaknessLab){
    // Use the native standalone formal owner surface and its unmodified threshold,
    // scoring, scope checks and selector. Never enable F in the cutover Worker.
    const [page,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
      "from denken3.personal_web import _page; import json; h,c=_page(public_online=True,unified_entry=True,formal_modes=True); print(json.dumps([h.decode(),c]))"],
      {cwd:fileURLToPath(new URL("../",import.meta.url)),encoding:"utf8",maxBuffer:8*1024*1024}));
    local["entry.mjs"]='import {personalHandler,hasPrivateSession} from "./personal-entry.mjs";import {unifiedHandler} from "./unified-entry.mjs";'+
      'export default unifiedHandler(personalHandler('+JSON.stringify(page)+','+JSON.stringify(csp)+
      ',{retireSource:true,retireAuthored:true,formalModes:true}),hasPrivateSession,{formalModes:true});';
    const app=await privateRuntime({pin:ownerPin,objects,productionModules:local,ownerProductionFixture:{localOverlay:overlay}});
    return {...app,expected,eligibility:eligibility.stats,eligibleIds:new Set(eligibility.selected.keys()),officialAdmission:false};
  }
  const app=exam&&allowFixture
    ? await setupLocalB(exam,{integrated:true,integratedModules:local,ownerBytes,archiveObjects:objects,
        localOverlay:overlay,supply})
    : await privateRuntime({pin:ownerPin,objects,productionModules:local,
    ownerProductionFixture:{integratedSupply:supply,localOverlay:overlay}});
  return {...app,expected,officialAdmission:false};
}
