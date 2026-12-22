import {migrateLocalPinLimit,pinFixture} from "./owner-auth-fixture.mjs";
// No production access. Miniflare dispatch only; block network egress.
// Synthetic base/history + independently pinned, private, real C and E/F artifacts.
// Application-level checks print only phase, counts and timings.
import assert from "node:assert/strict";
import {Miniflare} from "miniflare";
import {readFile,readdir} from "node:fs/promises";
import {join} from "node:path";
import {fileURLToPath} from "node:url";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {runtimeModules} from "./personal-test-runtime.mjs";
import {prepareOverlay} from "./personal-study.mjs";
import {backupPersonal,restorePersonal} from "./personal-backup.mjs";
import {canonicalBytes,fingerprint,summary,versions} from "./contracts.mjs";
import {authorizeGuest} from "./guest-entry.mjs";
import {loadBody} from "./material-life.mjs";
import {startPlan} from "./plans.mjs";
import {authorizePersonal} from "./personal-entry.mjs";

const root=fileURLToPath(new URL("./",import.meta.url));
const sha=b=>createHash("sha256").update(Buffer.from(b)).digest("hex");
const rnd=()=>randomBytes(32).toString("hex");
const read=async f=>JSON.parse(await readFile(f,"utf8"));
const testHost="cbt.tshr-admin.com",origin="https://"+testHost;
const zero="0".repeat(64);
const info={localOnly:true,productionAccess:false,base:"synthetic",attempts:"disposable",calls:0};
let phase="base";
async function fixture(guest){
  const profiles={...await read(join(root,"completion-shapes.json")),theory:await read(join(root,"theory-shape.json"))};
  const base={schema:2,members:{},courses:[],pools:[],enemies:[],retained:[],drills:{},
    personal:{purpose:guest?"denken3-guest-reference-v1":"denken3-owner-only-v1",revision:1}};
  const blobs=new Map();
  function store(x){const b=canonicalBytes(x),k=sha(b);blobs.set(k,b);return k;}
  const poolId=(s,m)=>s+"-legacy-"+m;
  for(const [subject,shape] of Object.entries(profiles)){
    const count=subject==="law"?3:2;
    const day=shape.profile.legal_reference_day;
    const mr={schema:"pool-member-v1",subject,legal_reference_day:day};
    const poolKeys=[];
    for(let r=0;r<count+(guest?0:2);r++){
      const mode=r<count?"A":r===count?"C":"D";
      const rules=structuredClone(shape);
      const keys=[],choices=[];
      const courseId=subject+"-"+mode+"-"+r;
      for(const [i,slot] of rules.slots.entries()){
        if(slot.group)choices.push(i);
        const id=courseId+"-"+i;
        const row={stem:"合成動作確認 "+(guest?"g":"o")+id,number:slot.number,figure:"",solution_figure:"",
          parts:slot.points.map((points,n)=>({number:slot.section==="A"?"":"("+(n?"b":"a")+")",
            prompt:"合成確認",columns:[],choices:Array.from({length:5},(_,j)=>({id:"z"+j,text:String(10+j),math:"",cells:[]})),
            points,correct:1+(n+i)%5,lines:["復習表示テスト"],rationales:[],formula:""}))};
        const origin=mode==="D"?{kind:"original"}:{kind:mode==="C"?"modified":"source",
          status:"official-written",sitting:rules.sitting,position:slot.section+slot.number,item:id,
          ...(mode==="C"?{sourceVersion:"synth",recipeVersion:"synth"}:{})};
        const meta={id,family:id,topic:"fixture",revision:1,secondary:[],day,legal:day!==null,origin};
        async function bind(row,meta,rule,slot){
          const binding={meta,object:store(row),rules:await fingerprint(rule),slot};
          const k=await fingerprint(binding);
          base.members[k]={binding,versions:await versions(row,rule),state:"owner-personal",
            scope:guest?"public-official-reference":mode==="D"?"private-original":"official-written-educational"};
          return k;
        }
        keys.push(await bind(row,meta,rules,slot.number));
        if(mode==="A")poolKeys.push(await bind({...row,number:""},{...meta,id:"pool-"+id},mr,slot.section+":"+slot.points.join("+")));
      }
      const c={mode,keys,choices,rules,shuffled:false,label:"旧合成 "+courseId,note:"合成動作確認"};
      base.courses.push({...c,...summary(c)});
    }
    const p={contractVersion:1,active:true,synthetic:true,label:"旧合成",note:"",subject,keys:poolKeys,memberRules:mr};
    base.pools.push({...p,id:poolId(subject,"B"),mode:"B",kind:"variable_mock",rules:shape});
    for(let i=0;i<(subject==="law"?2:1);i++)base.pools.push({...p,id:poolId(subject,"E"+i),mode:"E",
      kind:"topic_drill",topics:[{id:"fixture",label:"合成確認"}],rules:{schema:"topic-drill-v1",subject,
        revision:1,secondsPerQuestion:150,minSeconds:120,maxQuestions:8,legal_reference_day:day}});
  }
  if(!guest){
    const d=base.courses.find(c=>c.mode==="D");
    base.retained.push(d);
    base.enemies.push([d.keys[0],base.courses[0].keys[0]]);
  }
  assert((await (guest?authorizeGuest:authorizePersonal)(base)).ok);
  const pin=store(base);
  return {pin,base,blobs};
}

async function rehearse(){
  const started=performance.now();
  const [priv,guest]=await Promise.all([fixture(false),fixture(true)]);
  const sets=await read(process.env.SETS_FILE),bank=await read(process.env.BANK_FILE);
  const input={legacy:priv.base,catalog:priv.pin,sets,bank,setsPin:process.env.SETS_PIN,bankPin:process.env.BANK_PIN};
  phase="pack";
  const result=await prepareOverlay(input);
  assert(result.counts.bank===348&&result.counts.sets>=2);
  assert.equal(await fingerprint(priv.base),priv.pin);
  await assert.rejects(prepareOverlay({...input,legacy:guest.base,catalog:guest.pin}));
  const conflicting=structuredClone(priv.base);
  conflicting.courses.find(c=>c.mode==="C").rules.sitting=result.index.editions[0].sitting;
  await assert.rejects(prepareOverlay({...input,legacy:conflicting,catalog:await fingerprint(conflicting)}),/collision/);
  info.pack={...result.counts,legacyMembers:Object.keys(priv.base.members).length,guestMembers:Object.keys(guest.base.members).length};
  const key=rnd(),history=rnd();
  const pinAuth=pinFixture();
  let cookie;
  const options={compatibilityDate:"2026-07-30",modulesRoot:root,
    modules:[{type:"ESModule",path:join(root,"local-rehearsal.mjs"),
      contents:'import {guestHandler} from "./guest-entry.mjs"; export default guestHandler(\'<html lang="ja">\',"");'},
      ...[...runtimeModules,"guest-entry"].map(n=>({type:"ESModule",path:join(root,n+".mjs")}))],
    bindings:{HOST:testHost,CATALOG:priv.pin,GUEST_READY:"yes",GUEST_CATALOG:guest.pin,
      PERSONAL_OWNER:"yes",PERSONAL_KEY:key,PERSONAL_HISTORY_KEY:history,...pinAuth.bindings},
    d1Databases:{DB:"local-owner",PASSKEY_DB:"local-auth",GUEST_DB:"local-guest",FRESH_DB:"local-recovery"},
    r2Buckets:{BANK:"local-owner",GUEST_BANK:"local-guest",FRESH_BANK:"local-recovery"},
    ratelimits:Object.fromEntries(["API_LIMIT","START_LIMIT","GUEST_API_LIMIT","GUEST_START_LIMIT","GUEST_TOTAL_LIMIT"]
      .map((n,i)=>[n,{simple:{limit:350,period:60},namespace_id:String(974199011+i)}])),
    outboundService:()=>{throw Error("no egress");}};
  const m=new Miniflare(options);
  const db=()=>m.getD1Database("DB"),bucket=()=>m.getR2Bucket("BANK");
  const load=async(d,file)=>{
    const sql=await readFile(join(root,file),"utf8");
    await d.batch(sql.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean).map(x=>d.prepare(x)));
  };
  const put=async(r,objects)=>{
    const entries=[...objects];
    for(let i=0;i<entries.length;i+=6)await Promise.all(entries.slice(i,i+6).map(async([k,b])=>{
      assert(sha(b)===k);
      const name="cbt/v1/"+k;
      await r.put(name,b,{onlyIf:{etagDoesNotMatch:"*"}});
      assert.equal(sha(await (await r.get(name)).arrayBuffer()),k);
    }));
  };
  const mode={PERSONAL_STUDY_MODE:"owner-v1",PERSONAL_STUDY_PIN:result.pin};
  const mount=extras=>m.setOptions({...options,bindings:{...options.bindings,...extras}});
  let guestCookie;
  const api=async(path,doc,status=200,token=cookie,host=origin)=>{
    const r=await m.dispatchFetch(host+"/api/"+path,{method:doc?"POST":"GET",
      headers:{...(token?{Cookie:token}:{}),...(doc?{Origin:host,"Content-Type":"application/json"}:{})},
      body:doc?JSON.stringify(doc):undefined});
    info.calls++;
    if(r.status!==status)throw new Error(path.split("?")[0]+" status "+r.status+"/"+status);
    if(!token&&path==="courses")guestCookie=r.headers.get("set-cookie")?.split(";")[0];
    assert(r.headers.get("Cache-Control").includes("no-store"));
    const bytes=await r.text();
    assert(!bytes.includes(key)&&!bytes.includes(history));
    return bytes.startsWith("{")?JSON.parse(bytes):{};
  };
  const start=p=>({planId:p.planId,request:randomUUID()});
  const nonce=()=>({request:randomUUID()});
  const edit=a=>({id:a.id,answers:{"1.1":"1"},flags:[],selected:a.view.questions.find(q=>q.optional)?.number??null,write_version:a.write_version});
  const hasNew=x=>x.instant.some(i=>i.cSittings?.length||i.bankTopics?.length);
  const integrity=(a,b)=>assert.equal(sha(JSON.stringify(a)),sha(JSON.stringify(b)));
  const rules=await readdir(join(root,"migrations"));
  try{
    phase="old catalogs";
    for(const [database,binding,pack] of [["DB","BANK",priv],["GUEST_DB","GUEST_BANK",guest]]){
      const d=await m.getD1Database(database);
      for(const f of rules.filter(name=>/^000[1-8]_/.test(name)).sort())await load(d,"migrations/"+f);
      if(database==="GUEST_DB")await load(d,"guest-scope.sql");
      await put(await m.getR2Bucket(binding),pack.blobs);
    }
    await migrateLocalPinLimit(m);
    const login=await m.dispatchFetch(origin+"/private-login",{method:"POST",headers:{
      Origin:origin,"content-type":"application/x-www-form-urlencoded"},body:new URLSearchParams({pin:pinAuth.pin}).toString(),
      redirect:"manual"});
    cookie=login.headers.get("set-cookie")?.split(";")[0];
    assert(login.status===303&&cookie?.startsWith("__Host-cbt_private="));
    const old=await api("courses"),publicOld=await api("courses",null,200,"");
    assert(publicOld.guest&&!hasNew(publicOld)&&publicOld.variableMocks.length===3&&publicOld.topicDrills.length===4);
    assert(!hasNew(old)&&old.courses.length===3&&old.courses.every(c=>c.mode==="C"));
    assert(old.variableMocks.length===3&&old.topicDrills.length===4);
    const oldPlan=async()=>api("plans",{index:old.courses[0].courseIndex,...nonce()});
    const a=await api("start",start(await oldPlan()));
    const saved=await api("save",edit(a));
    const b=await api("start",start(await oldPlan()));
    const priorGrade=await api("submit",edit(b));
    const before=await api("analysis?subject="+old.courses[0].subject);
    const beforeList=await api("history");
    assert(priorGrade.review&&before.trend.length===1);
    const backup=()=>Promise.all([db(),bucket()]).then(([db,bucket])=>
      backupPersonal({db,bucket,owner:sha(history),writersPaused:true}));
    const oldSnapshot=await backup();
    assert.equal(oldSnapshot.attempts,2);
    phase="overlay staged";
    await load(await db(),"migrations/0009_private_study.sql");
    await put(await bucket(),result.objects);
    info.casReadBack=result.objects.size;
    assert.equal((await backup()).seal,oldSnapshot.seal);
    const change=async (expected,generation,next,revocation=null)=>{
      const d=await db();
      return (await d.prepare("UPDATE private_study_head SET cpin=?,generation=generation+1,withdrawals=CASE WHEN ? IS NULL THEN withdrawals ELSE json_insert(withdrawals,'$[#]',?) END WHERE id=1 AND catalog=? AND cpin=? AND generation=?")
        .bind(next,revocation,revocation,priv.pin,expected,generation).run()).meta.changes;
    };
    await mount(mode);
    assert(!hasNew(await api("courses")));
    await (await db()).prepare("INSERT INTO private_study_head VALUES(1,?,?,1,'[]')").bind(priv.pin,result.pin).run();
    await mount({});
    assert(!hasNew(await api("courses")));
    await mount({...mode,PERSONAL_STUDY_PIN:rnd()});
    assert(!hasNew(await api("courses")));
    await mount({...mode,HOST:"denken3-final.test"});
    assert(!hasNew(await api("courses",null,200,cookie,"https://denken3-final.test")));
    await mount({...mode,HOST:"denken3-final-isolated.toughstar.workers.dev",PERSONAL_UNTIL:String(Date.now()+600000)});
    assert(!hasNew(await api("courses",null,200,cookie,"https://denken3-final-isolated.toughstar.workers.dev")));
    phase="active overlay";
    await mount(mode);
    const current=await api("courses");
    assert(hasNew(current)&&current.instant.reduce((n,i)=>n+i.cSittings.length,0)===sets.length);
    for(const part of ["courses","variableMocks","topicDrills"])integrity(current[part],old[part]);
    integrity(await api("history"),beforeList);
    integrity(before,await api("analysis?subject="+old.courses[0].subject));
    assert.equal((await backup()).seal,oldSnapshot.seal);
    assert.equal((await api("session",{id:a.id})).write_version,saved.write_version);
    integrity((await api("session",{id:b.id})).review,priorGrade.review);
    info.baseline={historySeal:true,saved:1,submitted:1,analysis:true,legacyC:old.courses.length,
      sourceB:old.variableMocks.length,sourceE:old.topicDrills.length,AHidden:true,DHidden:true};
    const sourceE=await api("plans",{poolId:"theory-legacy-E0",size:1,policy:"random",topic:"fixture",...nonce()});
    assert(sourceE.planId);
    const sourceB=await api("plans",{poolId:"theory-legacy-B",policy:"random",...nonce()});
    assert(sourceB.planId);
    await api("plans",{index:priv.base.courses.findIndex(c=>c.mode==="A"),...nonce()},409);
    await api("plans",{index:priv.base.courses.findIndex(c=>c.mode==="D"),...nonce()},409);
    const choose=subject=>({subject,mode:"C",sitting:subject+":2023:second",...nonce()});
    const extra=()=>({subject:"theory",mode:"E",variant:"bank-practice",
      topic:current.instant.find(i=>i.subject==="theory").bankTopics[0],...nonce()});
    const c=await api("instant",choose("theory"));
    assert(c.planId);
    const concurrent=await Promise.all([1,2].map(async()=>m.dispatchFetch(origin+"/api/start",{
      method:"POST",headers:{Cookie:cookie,Origin:origin,"Content-Type":"application/json"},
      body:JSON.stringify(start(c))})));
    assert.deepEqual(concurrent.map(x=>x.status).sort(),[200,409]);
    const opened=await concurrent.find(r=>r.ok).json();
    assert(!opened.review&&!opened.result&&!/"(correct|rationales|explanation|tieWeights|usageEvidence)":/.test(JSON.stringify(opened)));
    assert((await api("instant",choose("theory"))).reasonCode==="no_new_c_set");
    const exercise=await api("start",start(await api("instant",extra())));
    assert(!exercise.review&&!exercise.result);
    const exResult=await api("submit",edit(exercise));
    assert(exResult.review);
    phase="isolation";
    const other=cookie+"; __Host-cbt_session="+rnd();
    assert(guestCookie);
    await api("session",{id:opened.id},409,"");
    for(const visitor of [guestCookie,other,guestCookie+"; __Host-cbt_private="+rnd()]){
      const courses=await api("courses",null,200,visitor);
      assert(!hasNew(courses));
      if(visitor!==other)integrity(courses,publicOld);
      await api("session",{id:opened.id},404,visitor);
      await api("instant",choose("theory"),visitor===other?200:409,visitor).then(x=>assert(!x.planId));
      await api("instant",extra(),visitor===other?200:409,visitor).then(x=>assert(!x.planId));
      assert(!(await api("history",null,200,visitor)).history.length);
    }
    await api("courses",null,404,cookie+"; __Host-cbt_session=broken");
    const viaPath=await m.dispatchFetch(origin+"/cbt/v1/"+result.pin,{headers:{Cookie:cookie}});
    assert.equal(viaPath.status,404);
    assert(!(await (await m.getR2Bucket("GUEST_BANK")).head("cbt/v1/"+result.pin)));
    info.separation={guestUnchanged:true,ownerLogin:true,otherSession:true,wrongKey:true,noDirectObject:true,noPregradeKey:true,
      testAndPreviewBlocked:true,offByDefault:true,ownerOnly:true};
    phase="withdrawals";
    const waiting=await api("instant",choose("power"));
    assert(waiting.planId);
    const entry=result.index.editions.find(e=>e.subject==="power");
    const keyFor="cbt/v1/"+entry.object;
    await (await bucket()).delete(keyFor);
    await api("start",start(waiting),409);
    await put(await bucket(),new Map([[entry.object,result.objects.get(entry.object)]]));
    const pending=await api("instant",extra());
    assert(pending.planId);
    // Interrupt a start after immutable body verification but before its SQL
    // insert. A concurrent operator withdrawal must win without an exposure.
    const d=await db(),r2=await bucket(),person=sha(history);
    const snap={...await authorizePersonal(priv.base),retireAuthored:true,cEditions:result.index.editions,
      studyHead:await d.prepare("SELECT * FROM private_study_head WHERE id=1").first()};
    let raceReached=false;
    await assert.rejects(startPlan(d,priv.base,person,start(waiting),snap,
      async plan=>{
        const body=await loadBody(d,r2,person,plan);
        assert.equal(await change(result.pin,1,result.pin,entry.key),1);
        raceReached=true;
        return body;
      }),RangeError);
    assert(raceReached&&!await d.prepare("SELECT id FROM attempts WHERE plan_id=?").bind(waiting.planId).first());
    // The same stale request view is still valid for an unchanged source
    // pool: the private head is not its admission authority.
    const unchanged=await startPlan(d,priv.base,person,start(sourceE),snap,
      async plan=>{assert(plan.entries.length===1&&!plan.generated);return [];},
      undefined,undefined,true);
    assert(unchanged.row?.plan_id===sourceE.planId);
    assert((await api("session",{id:unchanged.row.id})).view.questions.length===1);
    assert.equal(await change(result.pin,1,result.pin),0);
    await assert.rejects(d.prepare("UPDATE private_study_head SET generation=generation+1,withdrawals='[]' WHERE id=1").run(),/study update refused/);
    await assert.rejects(d.prepare("DELETE FROM private_study_head WHERE id=1").run(),/stop new study/);
    await api("start",start(waiting),409);
    const list=await api("courses");
    assert(!list.instant.find(i=>i.subject==="power").cSittings.length);
    assert.equal(await change(result.pin,2,zero),1);
    assert(!hasNew(await api("courses")));
    await api("start",start(pending),409);
    await api("start",start(waiting),409);
    const review=await api("session",{id:exercise.id});
    integrity(review.review,exResult.review);
    const oldC=await api("session",{id:opened.id});
    integrity(oldC.view,opened.view);
    assert((await api("submit",edit(oldC))).review);
    assert((await api("session",{id:a.id})).write_version===saved.write_version);
    assert.equal(await change(zero,3,result.pin),1);
    assert(!(await api("courses")).instant.find(i=>i.subject==="power").cSittings.length);
    await api("start",start(waiting),409);
    info.cutover={concurrentStart:"one winner",withdrawalDuringStart:true,stagedInactive:true,mismatchClosed:true,
      missingPacketClosed:true,staleUpdateClosed:true,withdrawnRetained:true,unsafeUndoRejected:true,stopResume:true,
      submittedReviewIntact:true,oldAttemptIntact:true,legacyStartSurvivesGenerationChange:true};
    if(result.index.editions.some(e=>e.subject==="law")){
      phase="law";
      const lawStart=await api("start",start(await api("instant",choose("law"))));
      assert(!lawStart.review&&lawStart.view.questions.length===13);
      const graded=await api("submit",edit(lawStart));
      assert(graded.review&&graded.result.maximum===100&&Object.keys(graded.review).length===16);
      assert((await api("analysis?subject=law")).trend.length>=1);
      info.law={start:true,graded:true,review:true,analysis:true};
    }
    phase="scratch restore";
    const after=await backup();
    const fresh=await m.getD1Database("FRESH_DB");
    for(const f of rules.filter(name=>/^000[1-6]_/.test(name)).sort())await load(fresh,"migrations/"+f);
    const restored=await restorePersonal({db:fresh,bucket:await m.getR2Bucket("FRESH_BANK"),
      owner:sha(history),writersPaused:true,target:"fresh-offline",bytes:after.bytes,externalSeal:after.seal});
    assert(restored.verified&&restored.seal===after.seal);
    await load(fresh,"migrations/0009_private_study.sql");
    assert(!await fresh.prepare("SELECT * FROM private_study_head").first());
    assert.equal(sha(await (await (await bucket()).get("cbt/v1/"+priv.pin)).arrayBuffer()),priv.pin);
    // The generated E/F body is a pointer. Reattach, and hash-check, the
    // private CAS separately before trying to review an old practice item.
    const restoredBucket=await m.getR2Bucket("FRESH_BANK");
    await put(restoredBucket,priv.blobs);
    await put(restoredBucket,result.objects);
    const exPlan=JSON.parse((await fresh.prepare("SELECT plan FROM attempts WHERE id=? AND owner=?").bind(exercise.id,person).first()).plan);
    integrity(await loadBody(fresh,restoredBucket,person,exPlan),await loadBody(d,r2,person,exPlan));
    info.scratch={restoredPracticeCAS:true,restored:restored.attempts,bodies:restored.bodies,seal:true,activationNotRestored:true,baseUnchanged:true};
    info.ms=Math.round(performance.now()-started);
  }finally{await m.dispose();}
}
try{await rehearse();console.log(JSON.stringify(info,null,2));}
catch(e){
  console.error("Private rehearsal stopped",phase,e.name,/^[a-z-]+ status [0-9]+\/[0-9]+$/.test(e.message)?e.message:"",e.stack?.match(/personal-rollout-check\.mjs:(\d+)/)?.[1]??"setup");
  process.exitCode=1;
}
