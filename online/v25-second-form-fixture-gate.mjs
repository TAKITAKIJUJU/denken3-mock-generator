// Offline browser entry guard, not an authorization signal or an admission reader.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
const hash=b=>createHash("sha256").update(b).digest("hex");
const pointer=/^[0-9a-f]{64}$/;
const word=x=>typeof x==="string"&&x.trim().length>0;
const need=(pass,description)=>assert(pass,"HOLD: "+description);
const subjectOf=d=>d.subject??(d.schema==="v25-theory-elective-exam/1"?"theory":null);
const fields=(major)=>major.parts;

function parse(raw,sha){
  need(raw instanceof Uint8Array&&typeof sha==="string"&&pointer.test(sha)&&hash(raw)===sha,"fixture byte pin mismatch");
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(raw));
}

function frame(doc,subject){
  const theory=subject==="theory";
  need(subjectOf(doc)===subject&&doc.mode==="original"&&doc.presentation==="learner"&&
       doc.items?.length===(theory?18:17)&&doc.duration_minutes===90&&doc.max_points===100,"incomplete learner frame");
  const seen=new Set(), seenParts=new Set(), cases=new Set();
  for(const [i,g] of doc.items.entries()){
    const b=i>=14;
    need(g.number===i+1&&g.section===(b?"B":"A")&&(g.choice_group??null)===(theory&&i>=16?"B":null),
         "wrong section, order, or choice group");
    need(word(g.id)&&word(g.kind)&&!seen.has(g.id)&&g.parts?.length===(b?2:1),"duplicate or malformed major");
    seen.add(g.id);
    for(const p of fields(g)){
      need(p.status==="candidate"&&p.gates_passed===true&&word(p.id)&&word(p.case_fingerprint)&&word(p.stem)&&
          !seenParts.has(p.id)&&!cases.has(p.case_fingerprint)&&p.points===5,"ungated field or duplicate identity");
      seenParts.add(p.id);cases.add(p.case_fingerprint);
    }
  }
  return {seen,seenParts,cases};
}

export function checkSecondForm({firstBytes,secondBytes,proofBytes,firstPin,secondPin,proofPin}){
  const first=parse(firstBytes,firstPin), second=parse(secondBytes,secondPin), p=parse(proofBytes,proofPin);
  const subject=subjectOf(first);
  need(["theory","power"].includes(subject)&&p.schema==="local-original-pair-rehearsal/1"&&p.subject===subject&&
    p.productionEligible===false&&p.pairState==="FEASIBLE"&&p.firstPinned===firstPin&&p.secondPinned===secondPin,
    "missing sealed fixed-first feasibility replay");
  const a=frame(first,subject);frame(second,subject);
  need(Array.isArray(p.fixedFirstKeys)&&Array.isArray(p.secondKeys)&&p.fixedFirstKeys.length===first.items.length&&
    p.secondKeys.length===second.items.length&&p.fixedFirstKeys.every((k,i)=>k===first.items[i].id)&&
    p.secondKeys.every((k,i)=>k===second.items[i].id),"ordered solver witness changed");
  const norm=s=>s.normalize("NFKC").replace(/\s+/gu,"");
  const stems=new Set(first.items.flatMap(g=>fields(g).map(x=>norm(x.stem))));
  const f=new Set(first.items.map(g=>g.kind));
  for(const g of second.items){
    need(!a.seen.has(g.id)&&!f.has(g.kind),"borrowed first-form family");
    for(const x of fields(g)){
      need(!a.seenParts.has(x.id)&&!a.cases.has(x.case_fingerprint)&&!stems.has(norm(x.stem)),
        "borrowed first-form case or text");
    }
  }
  need(p.secondNewA=== (subject==="theory"?14:13)&&p.admittedArchiveA===(subject==="theory"?0:1)&&
    p.sharedFamilies===0,"new A inventory did not meet the requested frame");
  return {subject,firstOffered:first.items.length,secondOffered:second.items.length,
    newA:p.secondNewA,archivedA:p.admittedArchiveA,borrowedFirst:0,scope:"LOCAL_ONLY"};
}
