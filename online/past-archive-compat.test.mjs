import test from "node:test";
import assert from "node:assert/strict";
import {permitted} from "./contracts.mjs";
import {publication} from "./publication.mjs";
const pin="a".repeat(64), oldHash="b".repeat(64), newHash="c".repeat(64);
const owner={ok:true,mode:"owner-personal"};
const prior={kind:"past",catalog:pin,index:10001,archive:oldHash,subject:"law",year:2001,
  term:"annual",numbers:["7","11"],choices:[],partCounts:[1,2],maximum:15,seconds:3900,title:"prior"};
const next={...prior,archive:newHash,numbers:["6","7","11"],maximum:20,partCounts:[1,1,2],title:"current"};
const gate=publication([next],undefined,[prior]);
const auth={...owner,papers:gate.registry(pin,owner)};
const offers=gate.offers(pin,{courses:[]},auth);
const plan=gate.planPaper(prior,owner);
test("previous archive is in the owner registry but never a new offer",()=>{
  assert.deepEqual(offers,[next]);
  assert.equal(auth.papers.size,2);
  assert.equal(gate.match(plan,offers),undefined);
  assert.deepEqual(gate.match(gate.planPaper(next,owner),offers),next);
});
test("frozen positions, archive and label remain available only to owner attempts",()=>{
  assert.equal(permitted({schema:2},plan,auth),true);
  assert.deepEqual(plan.entries.map(e=>e.binding.slot),["7","11"]);
  assert.deepEqual(plan.entries.map(e=>e.order.length),[1,2]);
  assert.equal(gate.matchStarted(plan,offers,auth),prior);
  assert.equal(gate.title(plan,offers,auth),"prior");
  assert.equal(gate.matchStarted({...plan,catalog:"0".repeat(64)},offers,auth),undefined);
  assert.equal(permitted({schema:2},{...plan,entries:[...plan.entries].reverse()},auth),false);
  const guest={...auth,mode:"guest"};
  assert.equal(gate.registry(pin,guest).size,0);
  assert.equal(gate.matchStarted(plan,offers,guest),undefined);
  assert.equal(gate.registry("0".repeat(64),owner).size,0);
});

const privateFixture=process.env.DENKEN_PAST_COMPAT_FIXTURE;
test("isolated Worker opens all retained versions and offers only current real papers",{
  skip:!privateFixture,timeout:120000,
},async()=>{
  const {readFile}=await import("node:fs/promises");
  const {join}=await import("node:path");
  const {createHash,randomUUID}=await import("node:crypto");
  const {privateRuntime,runtimeModules}=await import("./personal-test-runtime.mjs");
  const {readPaper}=await import("./owner-past.mjs");
  const file=(...parts)=>readFile(join(privateFixture,...parts));
  const json=async(...parts)=>JSON.parse(await file(...parts));
  const current=await json("compat-active.json"), retained=await json("compat-resume.json");
  const old=await json("live-old-archives.json");
  const bank=await file("live-bank.json");
  const catalog=createHash("sha256").update(bank).digest("hex");
  const dictionary="0113d201d16a53861eb97c6980673a5e0cea115e704906e67015074f0dc05855";
  assert.equal(current.length,105);
  assert.equal(current.reduce((n,r)=>n+(r.count??r.keys.length),0),1428);
  assert.equal(current.filter(r=>r.subject==="law").reduce((n,r)=>n+(r.count??r.keys.length),0),310);
  assert.equal(retained.length,27);
  for(const r of old){
    const found=current.find(c=>c.catalog===r.catalog&&c.subject===r.subject&&c.year===r.year&&c.term===r.term);
    assert.equal(found?.index,r.index);
  }
  const fresh=current.find(r=>r.subject==="law"&&r.archive&&retained.some(p=>p.index===r.index));
  assert(fresh);
  const bytes=new Map(await Promise.all(retained.map(async r=>[r.archive,await file("frozen-live",r.archive+".gz")])));
  bytes.set(fresh.archive,await file("import","owner",fresh.archive+".gz"));
  bytes.set(dictionary,await file("runtime-law-math.gz"));
  const loadBucket={BANK:{get:async key=>{
    const value=bytes.get(key.slice("cbt/v1/".length));
    return value?new Blob([value]):null;
  }}};
  const modules={
    "entry.mjs":`import {guestHandler} from "./guest-entry.mjs";
      import {hasPrivateSession} from "./personal-entry.mjs";
      import {unifiedHandler} from "./unified-entry.mjs";
      import {publication} from "./publication.mjs";
      export default unifiedHandler(guestHandler('<html lang="ja"></html>',"",{
        retireSource:false,retireAuthored:false,
        release:publication(${JSON.stringify(current)},undefined,${JSON.stringify(retained)})
      }),hasPrivateSession);`,
  };
  for(const n of new Set([...runtimeModules,"guest-entry","unified-entry","publication","owner-past"])){
    modules[n+".mjs"]=await readFile(new URL(n+".mjs",import.meta.url),"utf8");
  }
  const {request,instance,db,history,sessionToken}=await privateRuntime({
    pin:catalog,objects:[[catalog,bank],...bytes],productionModules:modules,
  });
  try{
    const who=createHash("sha256").update(history).digest("hex");
    const now=Math.floor(Date.now()/1000);
    const result=async(path,options,status=200,context)=>{
      const r=await request(path,options,context);
      assert.equal(r.status,status,path);
      return r.headers.get("content-type")?.includes("json")?r.json():null;
    };
    const offersApi=await result("/api/courses",null);
    assert.equal(offersApi.courses.length,105);
    for(const c of current)assert.equal(offersApi.courses.find(x=>x.courseIndex===c.index)?.label,c.title);
    const samples=[];
    for(const r of retained){
      const p=gate.planPaper(r,owner);
      const planId=randomUUID(), id=randomUUID(), nonce=randomUUID();
      const frozen=JSON.stringify(p);
      await db.prepare("INSERT INTO plans (id,owner,nonce,course_index,created,frozen) VALUES(?,?,?,?,?,?)")
        .bind(planId,who,randomUUID(),r.index,now,frozen).run();
      await db.prepare("INSERT INTO attempts (id,owner,nonce,intent,plan,label,started,deadline,plan_id) VALUES(?,?,?,?,?,?,?,?,?)")
        .bind(id,who,nonce,"{}",frozen,r.title,now,now+r.seconds,planId).run();
      await db.batch(p.entries.map((entry,position)=>db.prepare(
        "INSERT INTO question_exposures (owner,attempt,position,member,family,source,prior_member,prior_family,prior_source,exposed) VALUES(?,?,?,?,?,?,0,0,0,?)"
      ).bind(who,id,position,entry.id,entry.family,entry.source,now)));
      const opened=await result("/api/session",{id});
      assert.deepEqual(opened.view.questions.map(q=>q.number),r.numbers);
      assert.deepEqual(opened.view.questions.map(q=>q.optional),r.numbers.map((_,i)=>r.choices.includes(i)));
      assert.equal(opened.view.maximum,r.maximum);
      assert(!opened.review);
      // This is the exact old R2 object, independently of the API projection.
      const rows=await readPaper(loadBucket,r);
      samples.push({r,rows,planId,id,nonce,opened});
    }
    const historyApi=await result("/api/history",null);
    assert.equal(historyApi.history.length,27);
    for(const {r,id} of samples){
      const entry=historyApi.history.find(x=>x.id===id);
      assert(entry?.available);
      assert.equal(entry.label,r.title);
    }
    const {r,rows,planId,id,nonce,opened}=samples[0];
    assert.equal((await result("/api/start",{planId,request:nonce})).id,id);
    await result("/api/start",{planId,request:randomUUID()},409);
    const selected=r.choices.length?r.numbers[r.choices[0]]:null;
    const answers=Object.fromEntries(rows.flatMap((q,i)=>r.choices.includes(i)&&q.number!==selected?[]:
      q.parts.map((p,j)=>[`${i+1}.${j+1}`,String(p.correct)])));
    const saved=await result("/api/save",{id,selected,answers,flags:[],write_version:opened.write_version});
    const graded=await result("/api/submit",{id,selected,answers,flags:[],write_version:saved.write_version});
    assert.equal(graded.result.score,r.maximum);
    const reviewed=await result("/api/session",{id});
    assert.deepEqual(reviewed.review,graded.review);
    assert(Object.values(reviewed.review).every(p=>p.answerOnly));
    for(const s of samples.slice(1)){
      const optional=s.r.choices;
      const pick=optional.length?s.r.numbers[optional[0]]:null;
      const complete=Object.fromEntries(s.rows.flatMap((q,i)=>optional.includes(i)&&q.number!==pick?[]:
        q.parts.map((p,j)=>[`${i+1}.${j+1}`,String(p.correct)])));
      const finished=await result("/api/submit",{id:s.id,selected:pick,answers:complete,
        flags:[],write_version:s.opened.write_version});
      assert.equal(finished.result.score,s.r.maximum);
      const checked=await result("/api/session",{id:s.id});
      assert.deepEqual(checked.review,finished.review);
      assert(Object.values(checked.review).every(p=>p.answerOnly));
    }
    await result("/api/session",{id},404,{cookie:""});
    await result("/api/session",{id},404,{cookie:`__Host-cbt_private=${sessionToken}; __Host-cbt_session=${"d".repeat(64)}`});
    // A second isolated learner avoids the existing per-owner daily quotas.
    const freshSession={cookie:`__Host-cbt_private=${sessionToken}; __Host-cbt_session=${"e".repeat(64)}`};
    const planned=await result("/api/plans",{index:fresh.index,request:randomUUID()},200,freshSession);
    const started=await result("/api/start",{planId:planned.planId,request:randomUUID()},200,freshSession);
    assert.deepEqual(started.view.questions.map(q=>q.number),fresh.numbers);
    assert(!started.review);
    const row=await db.prepare("SELECT plan FROM attempts WHERE id=?").bind(started.id).first();
    assert.equal(JSON.parse(row.plan).archive,fresh.archive);
  }finally{await instance.dispose();}
});
