import {readFile} from "node:fs/promises";
import {put} from "./synthetic.mjs";
import {components,fingerprint,versions} from "./contracts.mjs";
import {paper} from "./phase1-fixture.mjs";

export async function poolFixture(path, options={}) {
  const rules = options.rules ?? JSON.parse(await readFile(new URL("./theory-shape.json",import.meta.url)));
  const {subject,legal_reference_day:day} = rules.profile;
  const prefix = options.rules ? subject+"-" : "";
  const label = ({theory:"理論",power:"電力",law:"法規"})[subject];
  const catalog = await paper(path,1,"D",options.rules ?? null);
  if (options.courses === false) {catalog.courses=[];catalog.members={};}
  const memberRules={schema:"pool-member-v1",subject,legal_reference_day:day};
  async function populate(mode) {
    const keys=[];
    for (const [i,slot] of rules.slots.entries()) {
      for (let v=0;v<(options.variants??2);v++) {
        if (options.omitB && slot.section==="B") continue;
        const topic=slot.section==="A"?(i%2?"ac":"dc"):"ac";
        const q={number:"",stem:"隔離合成 "+mode+"-"+i+"-"+v,figure:"",solution_figure:"",
          parts:slot.points.map((points,j)=>({
            number:slot.section==="A"?"":["(a)","(b)"][j],prompt:"操作確認用",columns:[],
            choices:Array.from({length:5},(_,n)=>({id:"choice-"+n,text:String(n+1),cells:[],math:""})),
            points,correct:1+(i+j+v)%5,lines:["隔離復習"],rationales:[],formula:"",
          }))};
        const origin=mode==="B"?{kind:"source",sitting:`${subject}:${2023+v}:first`,position:slot.section+slot.number,
          item:"test-source-"+v+"-"+i,status:"synthetic-match"}:{kind:"original"};
        const meta={id:prefix+mode+"-member-"+i+"-"+v,family:prefix+mode+"-family-"+i,revision:1,origin,
          topic,secondary:["foundations"],legal:day!==null,day,
          demand:{level:"standard",skills:["example"],stages:2}};
        const binding={object:await put(path,q),meta,rules:await fingerprint(memberRules),
          slot:slot.section+":"+slot.points.join("+")};
        const key=await fingerprint(binding); keys.push(key);
        const m=catalog.members[key]={binding,state:"synthetic-ready",versions:await versions(q,memberRules)};
        for (const gate of ["rights","specialist"])
          m[gate]=Object.fromEntries(components.map(component=>[component,{component,gate,decision:"synthetic-pass",target:key,version:m.versions[component],evidence:"isolated-fixture"}]));
      }
    }
    return keys;
  }
  const d=await populate("D"), b=options.includeB===false?[]:await populate("B");
  const pool=(mode,keys)=>({contractVersion:1,id:prefix+"pool-"+mode,active:true,synthetic:true,subject,
    label:label+" 隔離可変",note:"隔離合成",memberRules,mode,keys,kind:"variable_mock",
    rules,constraints:{requiredSkills:["example"],requireDemand:true,...options.constraints}});
  catalog.pools=[pool("D",d), ...(b.length?[pool("B",b)]:[]),{
    contractVersion:1,id:prefix+"pool-E",active:true,synthetic:true,subject,label:label+" 隔離演習",
    note:"隔離合成",memberRules,mode:"E",keys:d,kind:"topic_drill",
    rules:{schema:"topic-drill-v1",subject,legal_reference_day:day,maxQuestions:8,
      revision:1,minSeconds:120,secondsPerQuestion:150},
    topics:[{id:"ac",label:"交流"},{id:"dc",label:"直流"}],
  }];
  return catalog;
}
