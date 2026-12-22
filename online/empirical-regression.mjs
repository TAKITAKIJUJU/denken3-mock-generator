import {sessionToken} from "./owner-auth-fixture.mjs";
// Isolated Miniflare test for the actual owner-personal R2 object set.
// Baseline adapted from actual-modes.mjs, guest-check.mjs. No live bindings.
import {readFile,readdir,writeFile} from 'node:fs/promises';
import {resolve,join,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createRequire} from 'node:module';
import assert from 'node:assert/strict';
import {createHash,randomUUID,randomBytes} from 'node:crypto';
import {runtimeModules} from './personal-test-runtime.mjs';
import {checkedSnapshot} from './analysis.mjs';
import {instantTopics} from './instant.mjs';
import {bodyKey} from './material-life.mjs';
if(process.argv.length!==4)throw Error("Usage: node online/empirical-regression.mjs PRIVATE_BANK OUTPUT_JSON");
const root=dirname(fileURLToPath(import.meta.url)),bank=resolve(process.argv[2]),output=resolve(process.argv[3]);
const {Miniflare}=createRequire(join(root,'package.json'))('miniflare');
const key=randomBytes(32).toString('hex'),history=randomBytes(32).toString('hex');
const host='denken3-final.test',origin='https://'+host;
const sha=b=>createHash('sha256').update(b).digest('hex');
const pin=(await readFile(join(bank,'catalog.sha256'),'utf8')).trim();
const objects=new Map(await Promise.all((await readdir(join(bank,'objects'))).map(async k=>{
 const buf=await readFile(join(bank,'objects',k)); assert.equal(sha(buf),k); return [k,buf];
})));
const catalog=JSON.parse(objects.get(pin));
const modules=runtimeModules.map(n=>({type:'ESModule',path:join(root,n+'.mjs')}));
const moduleDigests=Object.fromEntries(await Promise.all(modules.map(async f=>[f.path.split('/').at(-1),sha(await readFile(f.path))])));
const out={test:'owner-personal actual bank: existing modes only, not empirical D',pin,objects:objects.size,moduleDigests,records:[],calls:[],completed:false};
const instance=new Miniflare({
 compatibilityDate:'2026-07-30',modulesRoot:root,
 modules:[{type:'ESModule',path:join(root,'private-test-local.mjs'),
 contents:'import {personalHandler} from "./personal-entry.mjs"; export default personalHandler("","",{retireSource:true,retireAuthored:false});'},...modules],
 bindings:{HOST:host,PERSONAL_OWNER:'yes',PERSONAL_KEY:key,PERSONAL_HISTORY_KEY:history,CATALOG:pin},
 ratelimits:{API_LIMIT:{simple:{limit:800,period:60},namespace_id:'972179011'},START_LIMIT:{simple:{limit:200,period:60},namespace_id:'972179012'}},
 d1Databases:{DB:'one-owner'},r2Buckets:{BANK:'workbooks'},outboundService:()=>{throw Error('egress forbidden');}
});
const token=await sessionToken(key);
const request=async(path,doc,{cookie='__Host-cbt_private='+token,site=origin}={})=>
 instance.dispatchFetch(origin+path,{method:doc==null?'GET':'POST',headers:{...(cookie?{Cookie:cookie}:{}),...(doc==null?{}:{Origin:site,'Content-Type':'application/json'})},body:doc==null?undefined:JSON.stringify(doc)});
const r={request,instance,history,token};
const {records,calls}=out;
const uid=randomUUID;
const post=(route,doc,status=200,options)=>api(route,doc,status,options);
async function api(route,doc,status=200,options){
  const t=performance.now(), response=await r.request("/api/"+route,doc,options);
  const body=await response.text();
  calls.push({route,status:response.status,elapsed:Math.round((performance.now()-t)*10)/10,bytes:Buffer.byteLength(body)});
  assert.equal(response.status,status,route);return JSON.parse(body);
}
let area;
async function take(subject,mode,plan,{remove=false,partial=false}={}){
  assert.equal(plan.stage,"ready",JSON.stringify(plan));
  const nonce={planId:plan.planId,request:uid()};
  const a=await post("start",nonce);
  if(["A","B","C","D"].includes(mode))assert.equal(a.view.maximum,100);
  assert(!a.review && !/"correct"\s*:/.test(JSON.stringify(a)));
  const opt=a.view.questions.filter(q=>q.optional).at(mode==="B"?0:-1);
  const optional=opt?.number??null;
  const parts=a.view.questions.filter(q=>!q.optional||q.number===optional).flatMap(q=>q.parts);
  const answers=partial?{}:Object.fromEntries(parts.map(x=>[x.slot,"1"]));
  // Record a bounded observed interval without fabricating stored study time.
  if(!area){
    const dbRow=await r.db.prepare("SELECT started FROM attempts WHERE id=?").bind(a.id).first();
    await new Promise(ok=>setTimeout(ok,1150));
    await post("activity",{id:a.id,token:uid(),seconds:1,end:dbRow.started+1});
    area=a.id;
  }
  const doc={id:a.id,answers,selected:optional,flags:[],write_version:a.write_version};
  const saved=await post("save",doc);
  assert(!saved.view);assert.equal(saved.id,a.id);
  const same=await post("save",doc);assert.equal(same.write_version,saved.write_version);
  const restored=await post("session",{id:a.id});
  assert.deepEqual(restored.answers,answers);
  assert.equal(restored.selected,optional);
  assert(!restored.review);
  assert.deepEqual(restored.view,a.view);
  const other="__Host-cbt_private="+r.token+"; __Host-cbt_session="+"a".repeat(64);
  await post("session",{id:a.id},404,{cookie:other});
  const grade=await post("submit",{...doc,write_version:restored.write_version});
  const planDoc=JSON.parse((await r.db.prepare("SELECT frozen FROM plans WHERE id=?").bind(plan.planId).first()).frozen);
  const row=await r.db.prepare("SELECT * FROM attempts WHERE id=?").bind(a.id).first();
  const snapshot=checkedSnapshot(row,subject);
  assert.equal(snapshot.mode,mode);
  const pk=planDoc.generated?JSON.parse(await (await r.bucket.get(bodyKey(planDoc.generated))).text()).rows:planDoc.objects.map(o=>JSON.parse(objects.get(o)));
  let expected=0;
  for(const part of parts){
    const [i,j]=part.slot.split(".").map(Number);
    const k=pk[i-1].parts[j-1];
    assert.equal(grade.review[part.slot].correct,k.correct);
    if(answers[part.slot]===String(k.correct))expected+=k.points;
  }
  assert.equal(expected,grade.result.score);
  const reviewed=await post("session",{id:a.id});
  assert.deepEqual(reviewed.review,grade.review);
  assert.deepEqual(reviewed.result,grade.result);
  const answerBody=grade.review;
  const analysisBefore=await api("analysis?subject="+subject);
  assert(analysisBefore.totals.gradedParts>=parts.length);
  const hBefore=(await api("history")).history.find(x=>x.id===a.id);
  assert.deepEqual(hBefore.result,grade.result);assert.equal(hBefore.available,true);
  assert.equal(Object.values(answerBody).filter(v=>v.lines?.length).length,parts.length);
  let removed=false;
  if(remove){
    const v=grade.retention.revision;
    const kept=await post("material-life",{id:a.id,action:"keep",revision:v});
    assert.equal(kept.state,"pinned");
    await post("session",{id:a.id});
    const active=await post("material-life",{id:a.id,action:"unpin",revision:kept.revision});
    assert.equal(active.state,"active");
    const done=await post("material-life",{id:a.id,action:"finish",revision:active.revision});
    assert.equal(done.state,"removed");
    await post("session",{id:a.id},409);
    assert.equal(await r.bucket.head(bodyKey(planDoc.generated)),null);
    const after=await r.db.prepare("SELECT snapshot,result FROM attempts WHERE id=?").bind(a.id).first();
    assert.equal(after.snapshot,row.snapshot);assert.equal(after.result,row.result);
    const h=(await api("history")).history.find(x=>x.id===a.id);
    assert.deepEqual(h.result,grade.result);assert.equal(h.available,false);
    const afterAnalysis=await api("analysis?subject="+subject);
    for(const key of ["totals","topics","weaknesses","formats","trend"]) assert.deepEqual(afterAnalysis[key],analysisBefore[key]);
    removed=true;
  }
  records.push({subject,mode,delivery:plan.kind??"stable",count:pk.length,fields:parts.length,
    generationRecipeCount:plan.generated??null,origins:planDoc.entries.reduce((m,e)=>{const k=e.binding.meta.origin.kind;m[k]=(m[k]??0)+1;return m;},{}),
    suppliedExplanations:Object.keys(answerBody).length,checkedScoreAgainstStoredKey:true,historyChecked:true,analysisAfterRemoval:removed,foreignCookieRejected:true,
    maximum:grade.result.maximum,graded:true,removed,mathML:Object.values(answerBody).reduce((n,v)=>n+(v.teaching?.mathml.length??0),0),
    basis:Object.values(answerBody).filter(v=>v.teaching?.basis).length});
}
try{
  const db=await instance.getD1Database("DB"),bucket=await instance.getR2Bucket("BANK");
  Object.assign(r,{db,bucket});
  for(const file of (await readdir(join(root,"migrations"))).filter(x=>x.endsWith(".sql")).sort()){
    const m=await readFile(join(root,"migrations",file),"utf8");
    await db.batch(m.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean).map(s=>db.prepare(s)));
  }
  for(const [k,b] of objects)await bucket.put("cbt/v1/"+k,b);
  assert.equal((await r.request("/api/courses",null,{cookie:""})).status,404);
  const list=await api("courses");
  assert(list.personal && list.instant.length===3);
  assert(!list.courses.some(c=>c.mode==="A"));
  await post("plans",{index:3,request:uid()},409);
  await post("instant",{subject:"theory",mode:"D",request:uid()},403,{site:"https://example.invalid"});
  for(const subject of ["theory","power","law"]){
    for(const mode of ["C","D"]){
      const index=list.courses.find(x=>x.subject===subject&&x.mode===mode&&x.available)?.courseIndex??-1;
      if(index<0){records.push({subject,mode,held:true});continue;}
      await take(subject,mode,await post("plans",{index,request:uid()}));
    }
    for(const mode of ["B","E"]){
      const pool=(mode==="B"?list.variableMocks:list.topicDrills).find(x=>x.subject===subject);
      if(!pool){records.push({subject,mode,held:true});continue;}
      await take(subject,mode,await post("plans",{poolId:pool.poolId,policy:"random",request:uid(),...(mode==="E"?{topic:"all",size:4}:{})}));
    }
    for(const mode of ["C","D"]){
      if(!list.instant.find(x=>x.subject===subject)?.[mode])continue;
      const doc={subject,mode,request:uid()};
      const plan=await post("instant",doc);
      const duplicate=await post("instant",doc);
      assert.equal(duplicate.planId,plan.planId);
      assert((await api("courses")).ready.some(x=>x.planId===plan.planId));
      await take(subject,mode,plan,{remove:true,partial:mode==="C"});
    }
    await api("analysis?subject="+subject);
    await api("mistakes?subject="+subject);
    let f=await post("instant",{subject,mode:"F",request:uid()});
    // If the natural route tests didn't yet accumulate enough evidence,
    // deliberately complete real reviewed E questions unanswered. This is
    // an explicit dummy score scenario, never user's data or fake DB rows.
    const targets=list.topicDrills.filter(x=>x.subject===subject).flatMap(pool=>
      pool.topics.filter(t=>instantTopics(subject).includes(t.id)&&t.count>0).map(topic=>({pool,topic})))
      .sort((a,b)=>b.topic.count-a.topic.count);
    for(let n=0;f.stage!=="ready"&&n<4&&targets.length;n++){
      const {pool,topic}=targets[0];
      await take(subject,"E",await post("plans",{poolId:pool.poolId,policy:"random",request:uid(),topic:topic.id,
        size:Math.min(8,pool.maxQuestions,topic.count)}),{partial:true});
      f=await post("instant",{subject,mode:"F",request:uid()});
    }
    if(f.stage==="ready")await take(subject,"F",f,{remove:true,partial:true});
    else records.push({subject,mode:"F",notReady:f.reasonCode});
  }
  assert.equal(records.filter(r=>!r.held&&!r.notReady).length,records.length);
  for(const subject of ["theory","power","law"]){
    for(const mode of ["B","C","D","E","F"])assert(records.some(x=>x.subject===subject&&x.mode===mode&&x.graded));
  }
  const owner=createHash("sha256").update(r.history).digest("hex");
  const a=await r.db.prepare("SELECT id FROM attempts WHERE owner=? ORDER BY rowid LIMIT 1").bind(owner).first();
  const recovery=await post("recovery-code",{});
  assert.equal(recovery.code,r.history);
  const other="__Host-cbt_private="+r.token+"; __Host-cbt_session="+"a".repeat(64);
  await post("session",{id:a.id},404,{cookie:other});
  await post("recover",{code:recovery.code},200,{cookie:other});
  assert.deepEqual((await r.db.prepare("PRAGMA quick_check").all()).results,[{quick_check:"ok"}]);
  assert.deepEqual((await r.db.prepare("PRAGMA foreign_key_check").all()).results,[]);

  out.completed=true;
  console.log("actual-mode route checks passed",records.length,calls.length);
}finally{
  await writeFile(output,JSON.stringify(out,null,2));
  await instance.dispose();
}
