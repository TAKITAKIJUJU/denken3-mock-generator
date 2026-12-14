import assert from "node:assert/strict";
import {test} from "node:test";
import {readFileSync} from "node:fs";
import {instantTopics,makeInstant} from "./instant.mjs";
import {requireDisplay,provenance} from "./contracts.mjs";

const subjects=["theory","power","law"];
const read=f=>JSON.parse(readFileSync(new URL(f,import.meta.url)));
const rules={theory:read("theory-shape.json"),...read("completion-shapes.json")};
Object.assign(rules.law.profile,{session:"2026-08-30",legal_reference_day:"2026-04-01",id:"personal-law-26"});
Object.assign(rules.law,{year:2026,sitting:"law:2026:first"});
// Independent derivations from the displayed problem, not the parameter IDs,
// RNG, producer's answer, teaching, hashes or input explanations.
function solve(topic,q){
  const [a,b,c,d,e,f,g]=Array.from((q.stem+q.parts.map(p=>p.prompt).join(" ")).replaceAll("−","-")
    .matchAll(/[-+]?\d+(?:\.\d+)?/g),m=>Number(m[0]));
  const fig=[...q.figure.matchAll(/<text[^>]*>([^<]+)<\/text>/g)].map(x=>x[1]);
  switch(topic) {
    case "静電気": return [b/(1+c/a)];
    case "電磁気": return [a*Math.abs(d-c)/b];
    case "直流回路":{
      const R=fig.slice(0,2).map(parseFloat);
      assert.equal(R[0],b);assert.equal(parseFloat(fig[2]),a);
      const voltage=a/(1/R[0]+1/R[1]);
      return [voltage/b];
    }
    case "単相交流": return [c*Math.hypot(1/a,1/b)];
    case "過渡現象": return [d+(a-d)*Math.exp(-g/(b*c))];
    case "電子回路": return [b+b*a];
    case "電気計測": return [a/(c/b-1)];
    case "三相交流":{
      const lineCurrent=a/Math.sqrt(3)/b, before=Math.sqrt(3)*a*lineCurrent;
      return [before,Math.sqrt(3)*a*(Math.sqrt(3)*a/b)-before];
    }
    case "水力発電": return [c*1000*9.8*a*b/100/1000,(c-e)*d*3600];
    case "火力発電": return [a*b*1000*(c/100)*(1-d/100)];
    case "原子力発電":return [a*b*24*(c/b*d/100)];
    case "その他の発電":{
      assert.match(q.stem,/上限を超えるときは上限値で運転する/);
      return [Math.max(0,b*(c/a)**3-d)];
    }
    case "変電設備":return [a+b*(c/100)**2];
    case "架空送電":return [b*(c/a)**2];
    case "地中送電":return [1/(1/b+c/(a*b))];
    case "配電":{
      assert.deepEqual(fig.slice(3).map(parseFloat),[a,b,c,d]);
      const middle=(c+d)*a,end=middle+d*b;
      return [end,c*middle+d*end];
    }
    case "電気材料":return [b*(c/a)/(a/c)];
    case "法令":{
      const result=[];
      for(let i=3;i<fig.length;i+=3){
        const [site,v,p]=fig.slice(i,i+3);
        if(Number(v)>=50 || (site.endsWith("所") && Number(p)>=5000)) continue;
        result.push(site[0]);
      }
      return [result.join("・")];
    }
    case "技術基準・解釈":{
      const result=[];
      for(let i=4;i<fig.length;i+=4){
        const [,u,v,R]=fig.slice(i,i+4).map(Number);
        result.push(R >= (u>300?.4:v>150?.2:.1) ? "適合" : "不適合");
      }
      return [result.join(" ／ ")];
    }
    case "電気施設管理":{
      const [,high,low,start,rise,fall,end]=fig.map(parseFloat);
      const series=Array.from({length:end-start},(_,i)=>i>=rise&&i<fall?high:low);
      return [Math.max(...series)*100/a,series.reduce((s,v)=>s+v,0)];
    }
    default:throw Error("unknown recipe");
  }
}

function verify(subject,{row,meta},i=0) {
  requireDisplay(row,"original",{enforceDisplay:true});
  assert.equal(provenance(meta,rules[subject],rules[subject].slots[i],"D",{mode:"owner-personal"}),null);
  const solution=solve(meta.topic,row);
  assert.equal(solution.length,row.parts.length);
  for(const [j,p] of row.parts.entries()){
    const key=solution[j], labels=p.choices.map(x=>x.text);
    assert.equal(new Set(labels).size,5);
    const possible=labels.map(x=>typeof key==="string"?x===key:Math.abs(Number(x)-key)<0.01);
    assert.equal(possible.filter(Boolean).length,1);
    assert.equal(possible.indexOf(true)+1,p.correct);
    assert(p.lines.length>=3 && p.rationales.length===5 && p.rationales.every(Boolean));
    if(subject==="law")assert(p.teaching.basis && p.teaching.referenceDay==="2026-04-01");
    if(typeof key==="number"){
      assert(labels.every((x,i)=>!i || Number(x)>Number(labels[i-1])));
      assert(p.teaching.mathml.length>0);
    }
  }
}
test("owner-only F: all 20 topics re-solved from actual display, including SVG tables, boundaries and optional units",()=>{
  assert.deepEqual(subjects.map(s=>instantTopics(s).length),[8,9,3]);
  for(const subject of subjects)for(const topic of instantTopics(subject)){
    for(let seed=0;seed<Number(process.env.RECIPE_CHECK_N||12);seed++){
      const opts={subject,mode:"F",topic,seed};
      const built=makeInstant(opts);
      verify(subject,built.rows[0]);
      assert.equal(built.kind,"recipe");
      if(seed===0){
        assert.deepEqual(makeInstant(opts),built);
        const [x]=built.rows;
        const next=makeInstant({...opts,avoid:new Set([x.meta.id])}).rows[0];
        assert.notEqual(x.meta.id,next.meta.id);
        assert.equal(x.meta.family,next.meta.family);
        const altered=structuredClone(x);
        altered.row.parts[0].correct=1+(altered.row.parts[0].correct%5);
        assert.throws(()=>verify(subject,altered));
      }
    }
  }
});
const slots={theory:{1:"静電気",3:"電磁気",7:"直流回路",8:"単相交流",14:"電気計測",15:"三相交流"},
  power:{2:"火力発電",13:"地中送電",17:"配電"},law:{2:"法令",9:"技術基準・解釈",11:"電気施設管理"}};
test("hybrid D: no assembly/new-work confusion, keep published points and B structure, no source mutation",()=>{
  for(const subject of subjects){
    const rule=rules[subject];
    const sourceRows=rule.slots.map(({number,points},i)=>({
      meta:{id:"sample-"+number,topic:slots[subject][number]??"既存",revision:1,origin:{kind:"original"}},
      row:{number,parts:points.map((v,j)=>({points:v,correct:1+(i+j)%5}))}
    }));
    const opts={subject,mode:"D",rules:rule,sourceRows,seed:22};
    const old=structuredClone(opts), built=makeInstant(opts);
    assert.deepEqual(opts,old);
    assert.equal(built.kind,"hybrid");
    assert.equal(built.maximum,100);
    assert.equal(built.generated,Object.keys(slots[subject]).length);
    assert.deepEqual(built.choices,subject==="theory"?[16,17]:[]);
    assert.equal(built.seconds,subject==="law"?3900:5400);
    const seen=new Set(built.rows.map(x=>x.meta.id));
    const after=makeInstant({...opts,avoid:seen});
    for(const [i,x] of built.rows.entries()){
      if(Object.hasOwn(slots[subject],i+1)){
        verify(subject,x,i);
        assert(!seen.has(after.rows[i].meta.id));
      }else assert.deepEqual(x,sourceRows[i]);
      assert.deepEqual(x.row.parts.map(p=>p.points),rule.slots[i].points);
    }
    for(const mutation of [
      x=>x.sourceRows.pop(),x=>x.sourceRows[1].meta.id=x.sourceRows[0].meta.id,
      x=>x.sourceRows[0].row.parts[0].points++,x=>x.sourceRows[0].row.parts[0].correct=0,
      x=>x.sourceRows[0].meta.revision=0,x=>x.sourceRows[0].meta.origin.kind="source"
    ]){const o=structuredClone(opts);mutation(o);assert.throws(()=>makeInstant(o),RangeError);}
  }
});
test("F refuses unsupported topics, modes, wrapped seeds and unmatched legal date",()=>{
  const opts={subject:"law",topic:"法令",mode:"F",seed:21};
  for(const bad of [{topic:"法令?"},{mode:"C"},{seed:-1},{seed:2**32},{subject:"other"},{rules:read("completion-shapes.json").law}])
    assert.throws(()=>makeInstant({...opts,...bad}),RangeError);
});
