// Isolated synthetic fixtures only. Never pass external admissions to these tests.
import {fixture,storeSyntheticEvidence} from "./c-package-fixture.mjs";
import {fingerprint} from "./contracts.mjs";

export async function repin({pkg,receipt}){
  receipt.packageSha=await fingerprint(pkg);
  return {pkg,receipt,pin:await fingerprint(receipt)};
}

export async function fixtureSet(index,set_id,revision=1,stem=set_id){
  const f=await fixture(index,revision);
  const source=await fixture(index,1);
  const {paper,answers}=source.receipt.evidence;
  f.receipt.evidence.answers=answers;
  f.receipt.evidence.keyTranscript=f.pkg.keyTranscriptSha256=await storeSyntheticEvidence({
    sitting:f.pkg.rules.sitting,answer_sha256:answers,key_pages:[1],
    rows:source.pkg.items.map(x=>({number:x.row.number,positions:x.row.parts.map(p=>p.correct)})),
  });
  f.receipt.evidence.paper=paper; // corrections do not move the underlying source
  Object.assign(f.pkg,{schema:"c-sitting-v2",set_id});
  Object.assign(f.receipt,{schema:"c-approval-v2",set_id});
  for(const item of f.pkg.items) {
    item.source_paper=paper;
    item.id+="-"+set_id;
    item.row.stem+="・"+stem+"・"+item.row.number;
  }
  return repin(f);
}
