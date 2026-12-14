// Node only. Owner's educational use of published WRITTEN papers, not undisclosed CBT.
// No publisher extraction, permissions forged from metadata, score inference or networking.
// See https://www.shiken.or.jp/chief/third/qa/index.html (出典必須、改変時明記).
import {readFile,lstat} from "node:fs/promises";
import {join} from "node:path";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";
import {requireDisplay,fingerprint,versions,summary} from "./contracts.mjs";
import {validatePoolStructure} from "./assembly.mjs";

const names={theory:"理論",power:"電力",law:"法規"};
const template=async file=>JSON.parse(await readFile(new URL(file,import.meta.url),"utf8"));
const dates={"20250831":[2025,"first","令和7年度上期"],"20260322":[2025,"second","令和7年度下期"],"20260830":[2026,"first","令和8年度上期"]};
const sha=buf=>createHash("sha256").update(buf).digest("hex");
const site="https://www.shiken.or.jp/chief/upload/";
const note="図の番号は原問番号。選択肢の順序は原問どおり。図を拡大して確認できます。解説は独自作成です。";

export async function addOfficial(bank,store,root){
  const pins=await template("./official-digests.json");
  const lessons=await template("./official-lessons.json");
  const shapes={...await template("./completion-shapes.json"),theory:await template("./theory-shape.json")};
  const pools=new Map();
  for(const subject of ["theory","power","law"]){
    const law=subject==="law",sname=names[subject],code={theory:"01",power:"02",law:"04"}[subject];
    for(const day of (law?["20260830","20260322","20250831"]:["20260830","20260322"])){
      const id=day+"-"+subject, file=join(root,id+".json");
      const st=await lstat(file);
      assert(st.isFile()&&st.size<8000000);
      const bytes=await readFile(file);
      assert.equal(sha(bytes),pins[id],"Different PDF crop/answer key, verify before use: "+id);
      const data=JSON.parse(bytes);
      const [year,term,vintage]=dates[day];
      const legalDay=law?year+"-04-01":null;
      const label=vintage+" 第三種電気主任技術者試験（筆記）"+sname;
      const caution=law?" 出題時の法令基準日："+legalDay+"。現行法とは異なる場合があります。":"";
      const rules=structuredClone(shapes[subject]);
      Object.assign(rules,{year,term,sitting:[subject,year,term].join(":")});
      Object.assign(rules.profile,{id:"paper-"+id,session:day.slice(0,4)+"-"+day.slice(4,6)+"-"+day.slice(6),
        legal_reference_day:legalDay,paper_url:site+day+"_ch_third_q"+code+".pdf",answers_url:site+day+"_ch_third_a01.pdf"});
      const course={label:sname+" A · "+vintage+" 筆記",note:note+caution,mode:"A",rules,keys:[],choices:[],shuffled:false};
      assert(data.subject===subject && data.day===day && data.questions.length===rules.slots.length && lessons[id].length===data.questions.length);
      const group=subject+(law?"-"+year:"");
      const memberRules={schema:"pool-member-v1",subject,legal_reference_day:legalDay};
      if(!pools.has(group))pools.set(group,{subject,memberRules,keys:[],rules,year,topics:new Set(),papers:0,caution});
      const pool=pools.get(group);
      pool.papers++;
      for(const [i,q] of data.questions.entries()){
        const slot=rules.slots[i],number=slot.number;
        assert(q.number===i+1 && String(q.number)===number && q.parts.length===slot.points.length);
        if(slot.group)course.choices.push(i);
        const [topic,skill,...reasons]=lessons[id][i];
        assert(topic && skill && reasons.length===q.parts.length && reasons.every(r=>typeof r==="string"&&r.length>=24));
        pool.topics.add(topic);
        const item=id+"-"+number;
        const meta={id:item,family:"public-"+item,revision:1,topic,secondary:[],legal:law,day:legalDay,
          demand:{level:slot.section==="A"?"standard":"extended",skills:[skill],stages:slot.points.length},
          origin:{kind:"source",sitting:rules.sitting,position:slot.section+number,item,status:"official-written"}};
        const stem="出典："+label+" 問"+number+"（電気技術者試験センター）"+caution;
        const row={number,stem,figure:q.figure,solution_figure:"",
          parts:q.parts.map(({number:sub,points,correct},j)=>{
            assert.equal(points,slot.points[j]);
            assert.equal(sub,q.parts.length===1?"":["(a)","(b)"][j]);
            assert(Number.isInteger(correct)&&correct>=1&&correct<=5);
            return {number:sub,points,correct,prompt:"原図"+sub+"の選択肢番号を選んでください。",columns:[],
              choices:[1,2,3,4,5].map(n=>({id:"printed-"+n,text:"原図の（"+n+"）",cells:[],math:""})),
              lines:[skill+"｜"+reasons[j],"採点根拠："+label+" 公式解答表 問"+number+sub+" ／ "+points+"点。"],
              rationales:[],formula:""};
          })};
        requireDisplay(row,"source",{enforceDisplay:true});
        for(const fixed of [true,false]){
          const object=fixed?row:{...row,number:""};
          const policy=fixed?rules:memberRules;
          const binding={object:await store(object),meta,rules:await fingerprint(policy),
            slot:fixed?number:slot.section+":"+slot.points.join("+")};
          const k=await fingerprint(binding);
          assert(!Object.hasOwn(bank.members,k));
          bank.members[k]={binding,state:"owner-personal",scope:"official-written-educational",rights:"not_granted",
            specialist:"not_granted",versions:await versions(object,policy)};
          (fixed?course.keys:pool.keys).push(k);
        }
      }
      Object.assign(course,summary(course));bank.courses.push(course);
    }
  }
  for(const [group,{subject,keys,rules,memberRules,year,topics,papers,caution}] of pools){
    const prefix=names[subject],tag=subject==="law"?"（"+year+"年度）":"";
    const common={contractVersion:1,active:true,synthetic:false,subject,keys,memberRules,note:note+caution};
    const add=p=>{validatePoolStructure(p,{mode:"owner-personal"});bank.pools.push(p);};
    // Never mix legal reference years. Require at least two actual source sittings.
    if(papers>=2)add({...common,id:"official-"+group+"-B",kind:"variable_mock",mode:"B",rules,
      label:prefix+" B · 公表過去問ランダム"+tag,constraints:{requireDemand:true,slotTopics:rules.slots.map(s=>
        [...new Set(keys.map(k=>bank.members[k].binding.meta).filter(m=>m.origin.position===s.section+s.number).map(m=>m.topic))])}});
    add({...common,id:"official-"+group+"-E",kind:"topic_drill",mode:"E",label:prefix+" E · 公表過去問の分野演習"+tag,
      rules:{schema:"topic-drill-v1",subject,legal_reference_day:memberRules.legal_reference_day,
        maxQuestions:8,revision:1,minSeconds:180,secondsPerQuestion:300},
      topics:[...topics].map(topic=>({id:topic,label:topic}))});
  }
}
