// Offline evidence inventory. Not imported by either Worker or the runtime gates.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {registerStudy} from "./personal-study.mjs";

const sum=b=>createHash("sha256").update(b).digest("hex");
const subjects=["theory","power","law"];
const expected={theory:18,power:17,law:13};
const privatePolicy="OWNER_ONLY_APPROVAL";
const publicHold="ANONYMOUS_WEB_SCOPE_AND_STATUS_NOTICE_UNRESOLVED";
const unsafeHold="ASSET_REUSE_OR_REMOTE_DEPENDENCY_UNRESOLVED";

const material=value=>{
  if(!value)return "none";
  if(/^<(?:svg|table)\b/i.test(value)&&
    !/<(?:image|foreignObject|iframe|script|use)\b|\b(?:src|href)\s*=|\bon[a-z]+\s*=|url\s*\(|data:|https?:\/\//i.test(value.replace(/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/g,"")))
    return value.startsWith("<svg")?"inline-svg":"inline-table";
  return "unresolved";
};
function collectLinks(value,result=new Set()){
  if(typeof value==="string")for(const m of value.replace(/xmlns="http:\/\/www\.w3\.org\/2000\/svg"/g,"").matchAll(/https?:\/\/[^\s"'<>）)]+/gi))result.add(m[0]);
  else if(value&&typeof value==="object")for(const child of Object.values(value))collectLinks(child,result);
  return [...result].sort();
}
function assertNoRawManifest(m){
  assert.deepEqual(Object.keys(m).sort(),["basis","cSets","purpose","schema","sharedPractice"]);
  assert.deepEqual(m.cSets,[]);
  assert.deepEqual(m.sharedPractice,[]);
  assert.equal(m.purpose,"c28-not-for-release");
  assert.match(m.basis,/^[a-f0-9]{64}$/);
}
function safeSourceLink(u){
  const v=new URL(u);
  return v.protocol==="https:"&&["www.shiken.or.jp","laws.e-gov.go.jp","www.meti.go.jp"].includes(v.hostname);
}
async function assemble({sets,bank,setsPin,bankPin}){
  // Carry forward existing checks rather than equating a hash with admission.
  const approved=await registerStudy({sets,bank,setsPin,bankPin});
  assert.deepEqual(approved.holds,[]);
  assert.deepEqual(approved.counts,{sets:3,bank:348,E:348,F:348});
  assert.deepEqual(sets.map(s=>s.approval.subject).sort(),[...subjects].sort());
  const rows=[], groupedSets=[];
  async function one(item,a,pkg){
    const assets={question:material(item.row.figure),solution:material(item.row.solution_figure)};
    const links=collectLinks(item.row);
    const assetsUnresolved=Object.values(assets).includes("unresolved")||!links.every(safeSourceLink);
    return {
      id:item.id, revision:pkg?.revision??item.revision, packageSha:a.packageSha,
      contentSha:await fingerprint(item.row), itemEvidenceSha:item.evidence??a.evidenceSha,
      admissionEvidenceSha:a.evidenceSha, approvalSha:await fingerprint(a),
      sitting:item.sitting, subject:item.subject, questionNumber:String(item.row.number),
      sourceOccurrence:item.occurrence, sourcePaperSha:item.source_paper,
      targetLegalDate:item.day, originalLegalDate:pkg?.sourceDay??null,
      attribution:a.attribution, change:item.change,
      route:pkg?"source-derived-fixed-c":"source-derived-six-family-bank", family:a.family??null,
      assets, references:links, physicalCopiesOfOriginal:"not identified in prior material review",
      policy:a.policy, scope:a.scope, uses:a.uses, difficulty:a.difficulty,
      rightsMarker:a.rights, setId:pkg?.set_id??null, currentAccess:"retained-owner-only",
      disposition:assetsUnresolved?"HOLD":"PRIVATE_RETAIN",
      publicReadiness:"HOLD",
      outstanding:assetsUnresolved?[privatePolicy,publicHold,unsafeHold]:[privatePolicy,publicHold]
    };
  }
  for(const {pkg,approval:a} of sets){
    assert.equal(pkg.items.length,expected[a.subject]);
    const entries=await Promise.all(pkg.items.map(item=>one(item,a,pkg)));
    rows.push(...entries);
    const profile=pkg.rules.profile;
    groupedSets.push({id:pkg.set_id,revision:pkg.revision,packageSha:a.packageSha,frameSha:pkg.frameSha,
      sourceAnswersSha:a.answersSha,slotCount:entries.length,minutes:profile.minutes,points:profile.maximum,
      requiredB:profile.required_b,optionalB:profile.optional_b,
      disposition:entries.some(r=>r.disposition==="HOLD")?"HOLD":"PRIVATE_RETAIN"});
  }
  for(const {draft,approval} of bank)rows.push(await one(draft,approval));
  assert.equal(new Set(rows.map(r=>r.id)).size,396);
  const inventory={schema:"c28-rights-inventory-v1",policyReview:"2026-12-15",cuts:{setsPin,bankPin},
    rows,groupedSets,counts:Object.fromEntries(["PUBLIC_CANDIDATE","PRIVATE_RETAIN","HOLD"].map(tag=>
      [tag,rows.filter(r=>r.disposition===tag).length])),
    practice:{unique:348,E:348,F:348,law:0},
    publicReadiness:{scopeHolds:rows.length,effectiveAdditions:0}, activated:false};
  const manifest={schema:"c28-public-candidate-v1",purpose:"c28-not-for-release",
    basis:await fingerprint(inventory),cSets:[],sharedPractice:[]};
  assertNoRawManifest(manifest);
  return {inventory,manifest};
}
async function main(){
  const [setPath,bankPath,destination,...rest]=process.argv.slice(2);
  const {SETS_PIN:setsPin,BANK_PIN:bankPin}=process.env;
  assert(destination&&!rest.length);
  const read=async(path,pin)=>{
    const bytes=await readFile(path);
    assert.equal(sum(bytes),pin,"input readback pin mismatch");
    return JSON.parse(bytes);
  };
  const result=await assemble({sets:await read(setPath,setsPin),bank:await read(bankPath,bankPin),setsPin,bankPin});
  await mkdir(destination,{mode:0o700});
  for(const [name,out] of Object.entries(result)){
    const bytes=canonicalBytes(out), pin=sum(bytes), path=join(destination,name+".json");
    await writeFile(path,bytes,{mode:0o600,flag:"wx"});
    assert.equal(sum(await readFile(path)),pin);
    await writeFile(join(destination,name+".sha256"),pin+"  "+name+".json\n",{mode:0o600,flag:"wx"});
  }
  console.log(JSON.stringify({counts:result.inventory.counts,activated:false}));
}
main().catch(()=>{
  console.error("C28 inventory stopped: verify trusted inputs, private staging and current invariant.");
  process.exitCode=1;
});
