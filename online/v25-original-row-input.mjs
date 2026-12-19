// Local build-side conversion only. Produces original row packets, not an admission or release.
// Rows can be handed to the existing independent release builder after review. No Cloudflare client.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {projectTwoWay,twoWayRequested,canonicalBytes,fingerprint,summary,requireDisplay} from "./contracts.mjs";
const clean=x=>typeof x==="string"&&x.trim()&&!/(?:回路型|問い|条件)\s*[:：]|(?:c_f|vbe|v_rms|rin|rf)\s*=/.test(x);
export async function originalRows(doc,{courseRules=null,expectedRulesSha=null}={}){
  const twoWay=twoWayRequested(doc);
  const subject=doc.subject??(doc.schema==="v25-theory-elective-exam/1"?"theory":null);
  assert(["theory","power","law"].includes(subject)&&doc.mode==="original"&&doc.presentation==="learner","original learner inputs only");
  const {law,power}=JSON.parse(await readFile(new URL("./completion-shapes.json",import.meta.url)));
  let rules=structuredClone(subject==="theory"?JSON.parse(await readFile(new URL("./theory-shape.json",import.meta.url))):({law,power})[subject]);
  assert.equal(doc.schema,subject==="theory"?"v25-theory-elective-exam/1":"v25-sector-set/1");
  assert.equal(doc.items.length,rules.slots.length);assert.equal(doc.max_points,rules.profile.maximum);
  assert.equal(doc.duration_minutes,rules.profile.minutes);const day=doc.law_date??null;
  if(subject==="theory")assert.deepEqual(doc.selection,{group:"B",offered:[17,18],select:1});
  if(subject==="law")assert.equal(day,"2026-04-01");else assert.equal(day,null);
  // Use only the scoring shape of the observed paper, never date this original
  // rehearsal as an actual exam, nor conflate the law target with its source.
  rules.year=2026;rules.term="annual";rules.sitting=subject+":2026:annual";
  Object.assign(rules.profile,{id:subject+"-v25-original-draft",session:"2026-04-01",legal_reference_day:day,
    paper_url:"urn:internal:original-no-official-paper",answers_url:"urn:internal:original-no-official-key"});
  // Optional future operator-specified, independently pinned target course.
  // A local draft cannot silently adopt another course shape or statutory day.
  if(courseRules!==null||expectedRulesSha!==null){
    assert(courseRules&&typeof expectedRulesSha==="string"&&/^[0-9a-f]{64}$/.test(expectedRulesSha)&&
      expectedRulesSha===await fingerprint(courseRules),"HOLD_RULES_PIN");
    assert(courseRules.profile?.subject===subject&&courseRules.profile.legal_reference_day===day&&
      courseRules.profile.minutes===doc.duration_minutes&&courseRules.profile.maximum===doc.max_points&&
      Array.isArray(courseRules.slots)&&courseRules.slots.length===rules.slots.length&&
      courseRules.slots.every((x,i)=>{const y=rules.slots[i];return x.number===y.number&&x.section===y.section&&
        x.group===y.group&&JSON.stringify(x.points)===JSON.stringify(y.points);}),"HOLD_RULES_CONTRACT");
    assert(!day||day<=courseRules.profile.session,"HOLD_STATUTORY_DATE");rules=structuredClone(courseRules);
  }
  const figures=doc.items.map(q=>{const s=[...new Set(q.parts.map(p=>p.svg).filter(Boolean))];assert(s.length<=1);return s[0]||"";});
  const pics=!figures.some(Boolean)?[]:JSON.parse(execFileSync(process.env.PYTHON||"python3",[fileURLToPath(new URL("../tools/v25_theory_cbt_svg.py",import.meta.url))],
    {input:JSON.stringify(figures.filter(Boolean)),encoding:"utf8",maxBuffer:32*1024*1024}));
  const packets=new Map(),digests=[],candidates=[];let fi=0;
  for(const [i,q] of doc.items.entries()){
    const s=rules.slots[i],b=s.section==="B";assert.equal(String(q.number),s.number);assert.equal(q.section,s.section);
    assert.equal(q.choice_group??null,s.group);assert.deepEqual(q.parts.map(p=>p.points),s.points);
    const stem=b?q.shared_stem:q.parts[0].stem;
    assert(clean(stem)&&clean(q.id)&&clean(q.kind)&&clean(q.domain));
    const row={number:s.number,stem,figure:figures[i]?pics[fi++]:"",solution_figure:"",
      parts:q.parts.map((p,j)=>{
        assert(p.status==="candidate"&&p.gates_passed===true&&clean(p.stem));
        if(b)assert(p.stem.startsWith(stem));const prompt=b?p.stem.slice(stem.length).trim():"最も適切なものを一つ選べ。";
        assert(clean(prompt)&&p.choices.length===5&&new Set(p.choices.map(c=>c.id)).size===5&&p.choices.every(c=>clean(c.id)&&clean(c.text)));
        assert(Number.isInteger(p.answer_index)&&p.choices[p.answer_index].id===p.answer_id);
        assert(p.steps?.length&&p.steps.every(x=>typeof x==="string"&&x.trim()));
        const rationales=p.choices.map(c=>c.id===p.answer_id?"表示された選択肢を独立に照合済み。":p.distractor_reasons[c.id]);assert(rationales.every(clean));
        return {number:b?["(a)","(b)"][j]:"",prompt,points:s.points[j],correct:p.answer_index+1,lines:p.steps,rationales,
          ...projectTwoWay(p,{required:twoWay,expectedKind:q.source_type==="knowledge"?"knowledge":q.source_type==="calculation"?"calculation":undefined}),
          columns:[],formula:"",choices:p.choices.map(({id,text})=>({id,text,cells:[],math:""}))};
      })};
    requireDisplay(row,"original",{enforceDisplay:true});
    // Structural descriptors, not a difficulty certificate. Keep the source
    // skill when present; otherwise identify template + actual requested quantity.
    const skills=[...new Set(q.parts.map(p=>p.skill||[q.kind,p.target].filter(Boolean).join(":")))];
    const stages=Math.max(...q.parts.map(p=>p.steps.length));
    assert(stages>=1&&stages<=20&&skills.every(clean));
    const demand={skills,stages,level:q.dependency?"extended":stages<=2?"foundation":"standard"};
    const meta={demand,id:q.id,family:q.kind,topic:q.domain,secondary:[],origin:{kind:"original"},revision:1,legal:subject==="law",day};
    const packet={row,meta},digest=await fingerprint(packet);digests.push(digest);packets.set(digest,canonicalBytes(packet));
    candidates.push({id:q.id,family:q.kind,subject,topic:q.domain,secondary:[],skill:skills[0],
      demand:q.source_type==="knowledge"?"knowledge":"calculation",targetNumber:s.number,number:s.number,
      points:s.points,section:s.section,group:s.group,category:"N",origin:"original",legalAsOf:day,digest});
  }
  assert.equal(new Set(doc.items.map(q=>q.kind)).size,doc.items.length,"duplicate family");
  const choices=rules.slots.flatMap((s,i)=>s.group?[i]:[]),facts=summary({rules,keys:doc.items.map(x=>x.id),choices,shuffled:false});
  return {subject,packets,digests,candidates,rules,choices,facts};
}
