// Run locally with private approvals and TRUSTED pins from the policy process,
// never from a user submission. Outputs counts only, never question content,
// per-slot answers, IDs, credentials, error payloads or the underlying bank.
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {randomUUID,randomBytes,createHash} from "node:crypto";
import {privateRuntime} from "./personal-test-runtime.mjs";
import {registerStudy} from "./personal-study.mjs";
import {canonicalBytes,fingerprint} from "./contracts.mjs";

const read=async path=>JSON.parse(await readFile(path,"utf8"));
const digest=b=>createHash("sha256").update(new Uint8Array(b)).digest("hex");
const stats={scope:"local-owner",production:false,realAndroid:false};
let phase="registration";
async function check(){
  const sets=await read(process.env.SETS_FILE),bank=await read(process.env.BANK_FILE);
  const t=performance.now();
  const reg=await registerStudy({sets,bank,setsPin:process.env.SETS_PIN,bankPin:process.env.BANK_PIN});
  assert(!reg.holds.length&&reg.counts.sets===2&&reg.counts.bank===bank.length&&
    reg.counts.F===bank.length&&reg.counts.E===bank.length);
  stats.compilationMs=Math.round(performance.now()-t);
  Object.assign(stats,{registered:reg.counts,baseBytes:reg.objects.get(reg.pin).length,
    basePin:reg.pin,indexPin:reg.cPin});
  const app=await privateRuntime(reg);
  try{
    let calls=0,max=0;
    const api=async(path,doc,expected=200,options)=>{
      const t=performance.now();
      const response=await app.request("/api/"+path,doc,options);
      const bytes=await response.text();
      calls++;max=Math.max(max,performance.now()-t);
      assert.equal(response.status,expected);
      if(expected===200)return JSON.parse(bytes);
    };
    phase="CAS read-back";
    for(const [key,bytes] of reg.objects){
      const got=await app.bucket.get("cbt/v1/"+key);
      assert(got&&got.size===bytes.length&&digest(await got.arrayBuffer())===key);
    }
    stats.casVerified=reg.objects.size;
    phase="isolation and plan authorization";
    const subject="theory";
    const other={cookie:"__Host-cbt_private="+app.sessionToken+"; __Host-cbt_session="+randomBytes(32).toString("hex")};
    const list=await api("courses");
    assert(list.instant.every(i=>!i.D&&!i.F&&!i.empirical));
    const topics=list.instant.flatMap(i=>(i.bankTopics??[]).map(topic=>({subject:i.subject,topic})));
    assert(topics.length===6);
    const item=list.instant.find(x=>x.subject===subject);
    const planDoc=(mode,extra={})=>({subject,mode,request:randomUUID(),...extra});
    const drill=(mode,extra={})=>planDoc(mode,{variant:"bank-practice",...extra});
    const c=()=>planDoc("C",{edition:item.cEditions[0].key});
    const startDoc=plan=>({request:randomUUID(),planId:plan.planId});
    const start=async plan=>{
      assert(plan.stage==="ready"&&plan.generated===0);
      const opened=await api("start",startDoc(plan));
      assert(!opened.review&&!opened.result&&!/"(correct|rationales|explanation|tieWeights|usageEvidence)":/.test(JSON.stringify(opened)));
      return opened;
    };
    const finish=async opened=>{
      // Deliberately unanswered practice on a disposable owner. No edits to
      // attempt rows, snapshots, scores, deadlines, counters or gate thresholds.
      const graded=await api("submit",{id:opened.id,answers:{},flags:[],
        selected:opened.view.questions.find(q=>q.optional)?.number??null,write_version:opened.write_version});
      assert(graded.result.score===0&&graded.result.unanswered>0&&Object.keys(graded.review).length>0);
      return graded;
    };
    for(const cookie of ["","__Host-cbt_private="+randomBytes(32).toString("hex")]){
      await api("courses",null,404,{cookie});await api("instant",c(),404,{cookie});
    }
    assert(!(await api("courses",null,200,other)).instant.length);
    await api("instant",c(),409,other);
    await api("instant",{...c(),approval:"personal_study_approved"},409);
    assert((await api("instant",planDoc("D"))).reasonCode==="supply_retired");
    assert((await api("instant",planDoc("F"))).reasonCode==="supply_retired");
    assert((await api("instant",drill("F"))).reasonCode==="insufficient_data");
    stats.ownerOnly=true;
    phase="C to F";
    let previous;
    for(let i=0;i<3;i++){
      const p=await api("instant",c());
      const started=await start(p);
      await api("session",{id:started.id},404,other);
      await finish(started);previous=started.id;
    }
    const analysis=await api("analysis?subject="+subject);
    assert(analysis.skills.length&&analysis.trend.length===3&&analysis.weaknesses.some(w=>w.state==="weak"&&
      w.attempts>=2&&w.gradedParts>=10));
    const f3=await api("instant",drill("F",{count:3}));
    assert(f3.count===3&&analysis.weaknesses.some(w=>w.state==="weak"&&w.topic===f3.topic));
    const f=await start(f3);
    assert.equal(f.view.questions.length,3);
    await finish(f);
    assert((await api("instant",drill("F",{count:5}))).reasonCode==="supply_insufficient");
    const f1=await api("instant",drill("F"));
    assert.equal(f1.count,1);
    await finish(await start(f1));
    const fReport=await api("analysis?subject=theory&mode=F");
    assert(fReport.trend.length===2&&fReport.skills.length&&fReport.totals.gradedParts===4);
    stats.weakness={sourceCAttempts:3,thresholdUnchanged:true,F:[3,1],fiveInsufficient:true};
    phase="E all registered topics";
    for(const x of topics){
      const d=drill("E",x),p=await api("instant",d);
      assert.equal((await api("instant",d)).planId,p.planId);
      assert.equal(p.topic,x.topic);
      assert(p.note.includes("電気技術者試験センター")&&p.note.includes("改変"));
      const opened=await start(p);
      const slot=opened.view.questions[0].parts[0].slot;
      const saved=await api("save",{id:opened.id,answers:{[slot]:"1"},flags:[],selected:null,write_version:opened.write_version});
      const resumed=await api("session",{id:opened.id});
      assert(resumed.write_version===saved.write_version&&resumed.answers[slot]==="1");
      await finish(resumed);
    }
    stats.E={topics:topics.length,resume:true,nonce:true};
    phase="deny withdrawn starts, preserve attempts";
    const pending=await api("instant",c());
    assert(pending.planId);
    const entry=reg.index.editions.find(e=>e.subject===subject);
    await app.withdrawStudy(entry.key);
    await app.mountC(reg.cPin);
    await api("start",startDoc(pending),409);
    const next=await api("courses");
    assert(!next.instant.find(x=>x.subject===subject).C&&next.instant.find(x=>x.subject==="power").C);
    assert((await api("session",{id:previous})).review);
    const replacement={...reg.index,editions:reg.index.editions.filter(e=>e.subject!==subject)};
    const newPin=await fingerprint(replacement);
    await (await app.instance.getR2Bucket("BANK")).put("cbt/v1/"+newPin,canonicalBytes(replacement));
    assert((await app.activateStudyC(reg.cPin,newPin)).meta.changes===1);
    await app.mountC(newPin);
    assert((await api("courses")).instant.find(x=>x.subject==="power").C);
    await app.mountC(reg.cPin);
    assert(!(await api("courses")).instant.some(x=>x.C));
    assert((await api("session",{id:previous})).review);
    stats.withdrawal={staleIndexBlocked:true,startedReviewPreserved:true,independentSubjects:true};
    stats.requests={count:calls,worstLocalRoundTripMs:Math.ceil(max)};
  }finally{await app.close();}
}
try{await check();console.log(JSON.stringify(stats,null,2));}
catch(e){
  console.error("Isolated study check failed:",phase,e.name,e.stack.match(/personal-study-check\.mjs:(\d+)/)?.[1]??"setup");
  process.exitCode=1;
}
