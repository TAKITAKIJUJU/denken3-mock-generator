// Manual: node --js-base-64 online/completion-scale.mjs
// Synthetic-only; no credentials, external network, repository data, or live bindings.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {performance} from "node:perf_hooks";
import {pathToFileURL} from "node:url";
import {completionHandler} from "./completion-entry.mjs";
import {components,fingerprint,summary,versions} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";

const read = async rel => JSON.parse(await readFile(new URL(rel,import.meta.url),"utf8"));
const body = value => Buffer.from(JSON.stringify(value));
const digest = bytes => createHash("sha256").update(bytes).digest("hex");
const empty = () => ({schema:2,members:{},courses:[],retained:[],drills:{},enemies:[],pools:[]});

export async function scaleBank(objects) {
  const shapes = {theory:await read("./theory-shape.json"),...await read("./completion-shapes.json")};
  const source = new Map(), pools = Object.create(null);
  const put = value => {
    const bytes = body(value), hash = digest(bytes);
    objects.set(hash,bytes);
    return hash;
  };
  let majors=0, units=0, assetBytes=0, illustrated=0;
  const makeMember = async (rules,slot,year,mode) => {
    const subject = rules.profile?.subject ?? rules.subject;
    const day = rules.profile?.legal_reference_day ?? rules.legal_reference_day ?? null;
    const id = [subject,year,mode,slot.section+slot.number].join("-");
    const facet = Number(slot.number)%6;
    // Dense but inert, non-repeated mock figure content; no external references.
    const figure = Number(slot.number)%4===0
      ? '<svg viewBox="0 0 320 180" aria-label="合成検証用の図">' +
        Array.from({length:48},(_,k)=>'<path fill="none" stroke="black" d="M'+
          ((k*53+year)%280)+' '+((k*29+year)%140)+' l 15 8 13 -7"/>').join("") + '</svg>'
      : "";
    const q={number:mode==="A"?slot.number:"",stem:"合成負荷試験専用 "+id+"。入力と出力の接続関係を整理するテスト用フィクスチャ。".repeat(4),
      figure,solution_figure:figure,
      parts:slot.points.map((points,j)=>({number:slot.section==="A"?"":["(a)","(b)"][j],
        prompt:"合成フィクスチャの条件を適用する",columns:[],
        choices:Array.from({length:5},(_,k)=>({id:"c"+k,text:"検証用の選択肢 "+(k+1),cells:[],math:""})),
        points,correct:(Number(slot.number)+year+j)%5+1,
        lines:["合成試験専用。教材・採点品質の証拠ではない。"],rationales:[],formula:"",
      }))};
    const origin = mode==="D"?{kind:"original"}:{
      kind:"source",sitting:[subject,year,"annual"].join(":"),
      position:slot.section+slot.number,item:id,status:"synthetic-match",
    };
    const meta={id,family:id,revision:1,origin,topic:"topic-"+facet,secondary:["synth-foundation-"+facet],
      legal:day!==null,day,demand:{level:"standard",skills:["fixture"],stages:2}};
    const binding={object:put(q),meta,rules:await fingerprint(rules),
      slot:mode==="A"?slot.number:slot.section+":"+slot.points.join("+")};
    const key=await fingerprint(binding);
    const member={binding,state:"synthetic-ready",versions:await versions(q,rules)};
    for (const gate of ["rights","specialist"]) {
      member[gate]=Object.fromEntries(components.map(component=>[component,{component,gate,decision:"synthetic-pass",
        target:key,version:member.versions[component],evidence:"synthetic-scale-only"}]));
    }
    majors++;
    units+=q.parts.length;
    if (figure) {illustrated++; assetBytes+=2*Buffer.byteLength(figure);}
    return [key,member];
  };
  for (const [subject,original] of Object.entries(shapes)) {
    for (let year = subject==="law"?2011:1995; year<=2025; year++) {
      const rules=structuredClone(original);
      Object.assign(rules,{sitting:[subject,year,"annual"].join(":"),term:"annual",year});
      Object.assign(rules.profile,{id:subject+"-synth-"+year,session:year+"-08-31",
        paper_url:"https://example.invalid/paper/"+year+"/"+subject,
        answers_url:"https://example.invalid/answer/"+year+"/"+subject,
        legal_reference_day:subject==="law"?year+"-04-01":null});
      const entries=await Promise.all(rules.slots.map(slot=>makeMember(rules,slot,year,"A")));
      const course={label:"合成負荷試験 "+subject+" "+year,note:"実試験の収録ではない",rules,mode:"A",
        keys:entries.map(([key])=>key),choices:rules.slots.flatMap((s,i)=>s.group?[i]:[]),shuffled:false};
      Object.assign(course,summary(course));
      source.set(course.rules.sitting,{course,entries});
    }
    const memberRules={schema:"pool-member-v1",subject,legal_reference_day:original.profile.legal_reference_day};
    const sets={};
    for (const mode of ["B","D"]) {
      sets[mode]=[];
      // 8 annual variant families per slot per subject, distinct from the fixed A records.
      for (let year=2018;year<=2025;year++)
        sets[mode].push(...await Promise.all(original.slots.map(slot=>makeMember(memberRules,slot,year,mode))));
    }
    const common={contractVersion:1,subject,active:true,synthetic:true,label:"合成負荷試験 "+subject,note:"実教材非対応",memberRules};
    pools[subject]={entries:[...sets.B,...sets.D],pools:["B","D"].map(mode=>({...common,id:subject+"-scale-"+mode,
      mode,keys:sets[mode].map(([key])=>key),kind:"variable_mock",rules:original,constraints:{searchBudget:4000}}))};
    const topics=Array.from({length:6},(_,n)=>({id:"topic-"+n,label:"合成分野"+n}));
    pools[subject].pools.push({...common,id:subject+"-scale-E",mode:"E",kind:"topic_drill",keys:sets.D.map(([key])=>key),topics,
      rules:{schema:"topic-drill-v1",subject,legal_reference_day:original.profile.legal_reference_day,maxQuestions:8,
        revision:1,minSeconds:120,secondsPerQuestion:150}});
  }
  function view(subjects,firstYear=1995) {
    const bank=empty();
    for (const {course,entries} of source.values())
      if (subjects.includes(course.rules.profile.subject) && course.rules.year>=firstYear) {
        bank.courses.push(course);
        Object.assign(bank.members,Object.fromEntries(entries));
      }
    for (const subject of subjects) {
      bank.pools.push(...pools[subject].pools);
      Object.assign(bank.members,Object.fromEntries(pools[subject].entries));
    }
    // Search-exhaustion negative: healthy content, deliberately insufficient search budget.
    bank.pools.push({...bank.pools.find(p=>p.id===subjects[0]+"-scale-B"),
      id:subjects[0]+"-scale-budget",constraints:{searchBudget:1}});
    return bank;
  }
  assert.equal(objects.size,majors);
  assert.equal(source.size,77);
  const cases=[...source.values()].map(x=>x.course);
  const fixedMajors=cases.reduce((n,c)=>n+c.count,0);
  const fixedUnits=cases.reduce((n,c)=>n+c.listed,0);
  assert.equal(fixedMajors,1280);
  assert.equal(fixedUnits,1542);
  return {view,metadata:{years:Object.fromEntries(Object.keys(shapes)
    .map(s=>[s,cases.filter(c=>c.rules.profile.subject===s).length])),
    fixedMajors,fixedUnits,allMajors:majors,allUnits:units,illustrated,figureUtf8Bytes:assetBytes,
    objectBytes:[...objects.values()].reduce((n,b)=>n+b.length,0),
    largestObject:Math.max(...[...objects.values()].map(b=>b.length))}};
}

export async function benchmarkScale() {
  const objects=new Map();
  const memory=()=>Math.round(process.memoryUsage().rss/1024/1024*10)/10;
  const rssStartMiB=memory();
  let stamp=performance.now();
  const {view,metadata}=await scaleBank(objects);
  const buildMs=Math.round(performance.now()-stamp);
  const {fetch}=completionHandler("","");
  const host="cbt.scale.invalid";
  // Actual handler & local Miniflare D1 SQL, measured in Node. R2 adapter counts requests and
  // bytes without emulating transport latency. Success does not certify platform limits.
  assert(typeof Uint8Array.prototype.toHex==="function","On Node 24, use node --js-base-64.");
  const runtimeDB=await runtime("", "", false, {completion:true});
  let DB=await runtimeDB.db();
  let scope="cohort";
  const measured=[];
  let observed, serial=0, cookie="";
  const env={ISOLATED:"yes",HOST:host,DB:{withSession:()=>DB}, BANK:{async get(key) {
    const bytes=objects.get(key.slice("cbt/v1/".length));
    observed.gets++;
    if (!bytes) return null;
    observed.lookupBytes+=bytes.length;
    return {size:bytes.length,async arrayBuffer() {observed.readBytes+=bytes.length;return bytes;}};
  }},API_LIMIT:{async limit(){return {success:true};}},START_LIMIT:{async limit(){return {success:true};}}};
  const nonce=()=> "scale-check-"+String(++serial).padStart(8,"0");
  const stage=(label,bank)=>{
    const bytes=body(bank);
    env.CATALOG=digest(bytes);
    objects.set(env.CATALOG,bytes);
    return {label,manifestBytes:bytes.length,sittings:bank.courses.length,memberCount:Object.keys(bank.members).length,
      candidateCounts:bank.pools.map(p=>[p.id,p.keys.length])};
  };
  async function call(path,method,testStatus,label=path) {
    const headers=new Headers();
    if(cookie) headers.set("Cookie",cookie);
    if(method!==undefined){
      headers.set("Origin","https://"+host);
      headers.set("Content-Type","application/json");
    }
    observed={gets:0,lookupBytes:0,readBytes:0};
    stamp=performance.now();
    const response=await fetch(new Request("https://"+host+"/api/"+path,{
      headers,method:method===undefined?"GET":"POST",body:method===undefined?undefined:JSON.stringify(method),
    }),env);
    const serialized=await response.text();
    measured.push({scope,label,status:response.status,ms:+(performance.now()-stamp).toFixed(2),
      ...observed,responseBytes:Buffer.byteLength(serialized),rssMiB:memory()});
    const data=JSON.parse(serialized);
    assert.equal(response.status,testStatus,label+" "+JSON.stringify(data));
    if(response.headers.has("set-cookie")) cookie=response.headers.get("set-cookie").split(";")[0];
    return data;
  }
  try {
    const full=stage("full-77-cohort",view(["theory","power","law"]));
    assert(full.manifestBytes>2*1024*1024);
    const fullResponse=await call("courses",undefined,503,"full manifest availability");
    assert.match(fullResponse.error,/読み込めません/);
    assert.deepEqual(measured.at(-1).gets,1);
    assert.equal(measured.at(-1).readBytes,0);
    const sourceOnly=stage("full-77-cohort-A-only",(()=>{
      const bank=view(["theory","power","law"]);
      const fixedKeys=new Set(bank.courses.flatMap(c=>c.keys));
      bank.pools=[];
      bank.members=Object.fromEntries(Object.entries(bank.members).filter(([key])=>fixedKeys.has(key)));
      return bank;
    })());
    assert(sourceOnly.manifestBytes>2*1024*1024);
    await call("courses",undefined,503,"full fixed-A manifest availability");
    // Confirm the same oversized object failure through actual in-process Miniflare dispatch/R2.
    const d1db=await runtimeDB.db();
    const baseRows=(await d1db.prepare("SELECT count(*) n FROM attempts").first()).n;
    const fullDigest=env.CATALOG;
    const bytes=objects.get(fullDigest);
    await (await runtimeDB.bucket()).put("cbt/v1/"+fullDigest,bytes);
    await runtimeDB.replace(fullDigest);
    DB=await runtimeDB.db();
    const actual=await runtimeDB.request("/api/courses");
    assert.equal(actual.status,503);
    assert.match((await actual.json()).error,/読み込めません/);
    assert.equal((await DB.prepare("SELECT count(*) n FROM attempts").first()).n,baseRows);
    const stages=[full,sourceOnly];
    for (const subject of ["theory","power","law"]) {
      scope=subject;
      cookie="";
      const bank=view([subject]);
      const whole=stage(subject+" scheduled cohort",bank);
      stages.push(whole);
      if (whole.manifestBytes>2*1024*1024) await call("courses",undefined,503,"subject oversize gate");
      // Keep the candidate pools at load; truncate only the cohort's fixed delivery window.
      let slice=whole;
      while (slice.manifestBytes>2*1024*1024) {
        objects.delete(env.CATALOG);
        const removed=bank.courses.shift();
        assert(removed,"no eligible size without changing limits");
        for (const key of removed.keys) delete bank.members[key];
        slice=stage(subject+" active subset",bank);
      }
      if (slice!==whole) stages.push(slice);
      const home=await call("courses",undefined,200);
      assert.equal(home.courses.length,bank.courses.length);
      assert(home.courses.every(x=>x.available===true));
      const insufficient=await call("reinforce",{poolId:subject+"-scale-E",policy:"random",size:2,request:nonce()},
        200,"F empty history negative");
      assert.equal(insufficient.stage,"insufficient");
      let counted=0;
      async function graded(plan,mode) {
        assert.equal(plan.stage,"ready",JSON.stringify(plan));
        const state=await call("start",{planId:plan.planId,request:nonce()},200,mode+" start");
        const full=!["E","F"].includes(mode);
        if(full) assert.equal(state.view.maximum,100);
        const selected=full && subject==="theory"?"17":null;
        const saved=await call("save",{id:state.id,selected,answers:{"1.1":"1"},flags:[],write_version:0},
          200,mode+" save");
        const scored=await call("submit",{id:state.id,selected,answers:{"1.1":"1"},flags:[],
          write_version:saved.write_version},200,mode+" submit");
        assert.equal(scored.result.unanswered,Object.keys(scored.review).length-1);
        assert.equal(scored.view.maximum,state.view.maximum);
        counted++;
      }
      await graded(await call("plans",{index:bank.courses.length-1,request:nonce()},200,"A fixed plan"),"A");
      for (const mode of ["B","D"])
        await graded(await call("plans",{poolId:subject+"-scale-"+mode,request:nonce(),seed:8,policy:"random"},
          200,mode+" bounded plan"),mode);
      const drill={poolId:subject+"-scale-E",policy:"random"};
      for (const topic of ["all","topic-1"])
        await graded(await call("plans",{...drill,topic,request:nonce(),seed:9,size:8},200,"E "+topic+" plan"),"E");
      await graded(await call("reinforce",{...drill,size:2,request:nonce()},200,"F weakness plan"),"F");
      const exhausted=await call("plans",{poolId:subject+"-scale-budget",policy:"random",request:nonce(),seed:1},
        200,"B bounded search negative");
      assert.equal(exhausted.reasonCode,"search_exhausted");
      const history=await call("history",undefined,200);
      assert.equal(history.history.length,counted);
      const analysis=await call("analysis?subject="+subject,undefined,200);
      assert.equal(analysis.trend.length,counted);
    }
    return {metadata,buildMs,rssStartMiB,rssEndMiB:memory(),stages,measured,miniflare:{fullFixedAStatus:actual.status,
      attemptsBeforeAndAfter:baseRows}};
  } finally {
    await runtimeDB.dispose();
  }
}
if (process.argv[1] && import.meta.url===pathToFileURL(process.argv[1]).href) {
  console.log(JSON.stringify(await benchmarkScale(),null,2));
}
