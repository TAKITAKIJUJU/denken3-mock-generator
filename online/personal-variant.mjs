// Local importer for three private adaptations. No source PDF, draft, key,
// independent answer text or cloud credential is exported into this module.
// Freeze the blind, author review and independent result separately: matching
// a changed set of inputs to one another alone is not sufficient.
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
import {fingerprint,versions,summary,requireDisplay} from "./contracts.mjs";

const records=[
  ["theory","理論","C-theory-r6l-r3","令和6年度下期",
   "bb649df8b33c88616b668d8839b1b4152b53a408493ebfe8c3487714676ca0a5",
   "5e973ad6bd10788cb4f12cacd6e0ac0acaa6f2976f1452cd770e2e7183d46174",
   "1c679354a9f637d14c15d83ac43f4aa7cb64b6c2dc226fcc1c37e8ac0b84c56d",
   "静電気 静電気 電磁気 電磁気 直流回路 直流回路 直流回路 単相交流 単相交流 過渡現象 電子回路 電磁気 電子回路 電気計測 三相交流 電気計測 静電気 電子回路"],
  ["power","電力","C-power-r7u-r2","令和7年度上期",
   "150bef6de0aee7078068d047aae63762bd034408d32ab001baaa791d21a292e5",
   "ec8f11176dd92de9acf0398d55e4cc8e8449a5e3aa76572f7b8fd4dc8e699e44",
   "ea7ac2ef8056cef64236d29bb433f1a44f149365b19b0f2ca889cf1f3990a346",
   "水力発電 火力発電 火力発電 原子力発電 その他の発電 変電設備 配電 架空送電 架空送電 地中送電 配電 架空送電 配電 電気材料 水力発電 変電設備 配電"],
  ["law","法規","C-law-r7u-r2","令和7年度上期",
   "3706181c9a30ffa606235d1d45e0d8de220ad941ebdaac96fdf8d1f76704edd3",
   "e60e40ab2660ca377e3769c39c930bdd33c8ec9b72e34b514d7bfae046af8b6e",
   "5145909b8a2e051bb3a2aee3529fbd18acf1d861745e052c2979090137da4948",
   "法令 法令 技術基準・解釈 技術基準・解釈 技術基準・解釈 技術基準・解釈 技術基準・解釈 技術基準・解釈 技術基準・解釈 電気施設管理 電気施設管理 電気施設管理 電気施設管理"],
];
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const checked=async (path,hash)=>{
  const bytes=await readFile(path);
  assert.equal(sha(bytes),hash,"C: unrecognized version");
  return JSON.parse(bytes);
};
const txt=s=>typeof s==="string" && s.trim().length>0;
const esc=x=>x.replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;");
function table(rows){
  if(!rows)return "";
  assert(rows.length>1 && rows.every(r=>r.length===rows[0].length && r.every(txt)));
  return '<table><thead><tr>'+rows[0].map(c=>'<th scope="col">'+esc(c)+'</th>').join("")+
    '</tr></thead><tbody>'+rows.slice(1).map(r=>'<tr>'+r.map(c=>'<td>'+esc(c)+'</td>').join("")+'</tr>').join("")+
    '</tbody></table>';
}
async function rulesFor(subject){
  const raw=async file=>JSON.parse(await readFile(new URL(file,import.meta.url),"utf8"));
  if(subject!=="theory")return (await raw("./completion-shapes.json"))[subject];
  const rules=await raw("./theory-shape.json");
  Object.assign(rules,{year:2024,term:"second",sitting:"theory:2024:second"});
  Object.assign(rules.profile,{session:"2025-03-23",id:"theory-r6-lower",
    paper_url:"https://www.shiken.or.jp/chief/upload/20250323_ch_third_q01.pdf",
    answers_url:"https://www.shiken.or.jp/chief/upload/20250323_ch_third_a01.pdf"});
  return rules;
}
export async function addVariants(bank,store,privateRoot){
  const report=[], additions={},courses=[];
  const blind=join(privateRoot,"04_C_3subjects_blind_01","blind");
  const opened=join(privateRoot,"05_C_3subjects_review_01");
  for(const [subject,name,version,term,paperSha,reviewSha,independentSha,t] of records){
    const [p,r,x,rules]=await Promise.all([checked(join(blind,version+".json"),paperSha),
      checked(join(opened,"opened",version+".json"),reviewSha),
      checked(join(opened,"independent","c-"+subject,"answers.json"),independentSha),rulesFor(subject)]);
    assert(x.input_sha256===paperSha && r.prekey_sha256===paperSha && x.html_sha256===r.blind_html_sha256 &&
      sha(await readFile(join(blind,version+".html")))===x.html_sha256 && x.index_origin===1);
    assert([p,r,x].every(o=>o.mode==="C" && o.version===version) && x.subject===subject &&
      p.session===rules.sitting && p.source===rules.profile.paper_url && r.session===p.session && p.source===r.source &&
      p.max_score===100 && p.minutes===rules.profile.minutes &&
      p.law_basis_day===rules.profile.legal_reference_day && p.law_basis_day===x.as_of &&
      p.status==="PRIVATE REVIEW ONLY / HOLD" && !r.formal_approval && !r.rights_clearance);
    const topics=t.split(" ");
    assert([p.items,r.items,topics].every(arr=>arr.length===rules.slots.length));
    const course={label:name+" C · "+term+" 改変（固定）",mode:"C",rules,choices:[],keys:[],shuffled:false,
      note:"公表筆記の改変版です。公式問題そのものではありません。本人の学習用・固定内容。"+
      (p.law_basis_day?"法令基準日 "+p.law_basis_day+"（出題当時）。":"")};
    const rulePin=await fingerprint(rules);
    const result={subject,version,paperSha,reviewSha,independentSha,major:0,units:0,options:0,svg:0,tables:0,
      marked:0,displayFlags:[],scope:"private study only; no formal clearance",source:p.source,lawDay:p.law_basis_day};
    for(const [i,q] of p.items.entries()){
      const key=r.items[i],slot=rules.slots[i];
      if(slot.group)course.choices.push(i);
      assert(q.number===i+1 && key.id===q.id && key.review==="HOLD" &&
        /^[0-9a-f]{64}$/.test(key.source_paper) && q.attribution.includes("公表問題を改変") &&
        q.attribution.includes(term) && q.attribution.includes(slot.section+"問題 問"+q.number+"（"));
      assert.equal(q.parts.length,key.parts.length);
      assert.deepEqual(q.parts.map(v=>v.points),slot.points);
      assert(q.figures.every(s=>s.startsWith("<svg ") && s.endsWith("</svg>") &&
        !/<(?:script|foreignObject|image|use|a|style)\b|\son\w+\s*=|\shref\s*=/i.test(s)));
      result.svg+=q.figures.length;
      if(q.table)result.tables++;
      const row={number:slot.number,stem:[q.stem,q.attribution].filter(Boolean).join("\n"),
        figure:q.figures.join("")+table(q.table),solution_figure:"",
        parts:q.parts.map((j,k)=>{
          const v=key.parts[k],d=x.details[result.units++],sub=slot.section==="A"?"":"ab"[k];
          const label=slot.number+sub;
          assert(j.id===v.id && d.part===v.id && d.qid===key.id && d.label===label &&
            x.answers[label]===v.choice && d.choice===v.choice && d.unique===true &&
            d.value===j.options[v.choice-1] && d.option_verdicts.length===5 &&
            d.option_verdicts.every((b,h)=>b===(h===v.choice-1)));
          assert(j.options.length===5 && j.options.every(txt) && v.by_choice.length===5 &&
            v.by_choice.every(txt) && txt(v.lesson??key.lesson) && txt(j.prompt));
          result.options+=5;
          const part={number:sub?"("+sub+")":"",prompt:j.prompt,columns:[],points:j.points,
            choices:j.options.map((text,h)=>({id:"c"+(h+1),text,cells:[],math:""})),correct:v.choice,
            lines:[v.lesson??key.lesson],rationales:v.by_choice,formula:""};
          if(txt(key.basis)){
            part.teaching={basis:key.basis,referenceDay:p.law_basis_day,afterIdea:false,mathml:[]};
          }
          return part;
        })};
      const flags=requireDisplay(row,"modified",{enforceDisplay:true}).review;
      if(flags.length)result.displayFlags.push({number:q.number,parts:flags});
      const meta={id:key.id,family:"C-"+key.original,revision:Number(version.split("-r").at(-1)),
        origin:{kind:"modified",sitting:p.session,position:slot.section+slot.number,status:"official-written",
          item:key.original,sourceVersion:key.source_paper,recipeVersion:version},
        topic:topics[i],secondary:[key.skill],day:p.law_basis_day,legal:subject==="law"};
      const binding={object:store(row),meta,rules:rulePin,slot:slot.number},hash=await fingerprint(binding);
      assert(!bank.members[hash] && !additions[hash]);
      additions[hash]={binding,versions:await versions(row,rules),state:"owner-personal",
        scope:"official-written-educational",rights:"not_granted",specialist:"not_granted"};
      course.keys.push(hash);result.major++;
    }
    const facts=summary(course);
    assert.equal(facts.listed,result.units);assert.equal(facts.graded,subject==="law"?16:20);
    assert.equal(facts.maximum,100);assert.equal(facts.listed,x.details.length);assert.equal(facts.listed,r.units);
    result.marked=facts.graded;report.push(result);courses.push(Object.assign(course,facts));
  }
  Object.assign(bank.members,additions);bank.courses.push(...courses);
  return report;
}
