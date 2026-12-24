import {test} from "node:test";
import assert from "node:assert/strict";
import {readFile} from "node:fs/promises";
import {gzipSync} from "node:zlib";
import {createHash,randomUUID} from "node:crypto";
import {privateRuntime,runtimeModules} from "./personal-test-runtime.mjs";
const sha=x=>createHash("sha256").update(x).digest("hex");
test("S-02 actual local immutable attempt writes reject invalid scoring (manual and deadline)",{timeout:120000},async()=>{
 const b=new Map(),put=x=>{const h=sha(x);b.set(h,x);return h;};
 const cat=put(Buffer.from(JSON.stringify({schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},pools:[],enemies:[],retained:[],courses:[]})));
 const mrow=(n)=>({number:String(n),stem:"synthetic "+n,figure:"",solution_figure:"",parts:[{number:"",points:5,correct:1,columns:[],prompt:"synthetic",choices:Array.from({length:5},(_,j)=>({cells:[],text:"candidate "+j,math:""})),lines:["synthetic"],formula:"",rationales:[]}]});
 const mutations=[r=>{},r=>r[0].parts[0].correct=null,r=>r[0].parts[0].correct=6,r=>r[0].parts[0].choices.pop(),r=>r[0].parts[0].choices[0].text="",r=>{r[0].parts[0].points=0;r[1].parts[0].points=10},r=>{r[0].parts[0].points=5.5;r[1].parts[0].points=4.5}];
 const papers=[];for(const [i,fn]of mutations.entries()){const rows=[mrow(1),mrow(2)];fn(rows);const archive=put(gzipSync(Buffer.from(JSON.stringify(rows))));papers.push({kind:"past",catalog:cat,index:10000+i,subject:"theory",year:2001+i,term:"annual",title:"synthetic paper "+i,archive,choices:[],maximum:10,count:2,listed:2,graded:2,seconds:5400,optional:0,numbers:["1","2"],partCounts:[1,1]});}
 const modules={"entry.mjs":`import {guestHandler} from "./guest-entry.mjs";
  import {hasPrivateSession} from "./personal-entry.mjs";import {unifiedHandler} from "./unified-entry.mjs";
  import {publication} from "./publication.mjs";export default unifiedHandler(guestHandler('<html lang="ja"></html>',"",{
  retireSource:false,retireAuthored:false,release:publication(${JSON.stringify(papers)})}),hasPrivateSession);`};
 for(const n of new Set([...runtimeModules,"guest-entry","unified-entry","publication","owner-past"])) modules[n+".mjs"]=await readFile(new URL(n+".mjs",import.meta.url),"utf8");
 const {request,instance,db}=await privateRuntime({pin:cat,objects:[...b],productionModules:modules});
 try{
 const api=async(name,doc)=>{const r=await request("/api/"+name,doc);assert.equal(r.status,200,name);return r.json()};
 for(const [i,p]of papers.entries()){
  for(const expired of [false,true]){
   const draft=await api("plans",{index:p.index,request:randomUUID()}),s=await api("start",{planId:draft.planId,request:randomUUID()});
   const snap=()=>db.prepare("SELECT result,snapshot,version,answers FROM attempts WHERE id=?").bind(s.id).first();
   if(expired) await db.prepare("UPDATE attempts SET deadline=? WHERE id=?").bind(Math.floor(Date.now()/1000)-1,s.id).run();
   const before=await snap();
   const r=expired?await request("/api/session",{id:s.id}):await request("/api/submit",{id:s.id,selected:null,answers:{"1.1":"1","2.1":"1"},flags:[],write_version:s.write_version});
   if(!i){assert.equal(r.status,200);assert.equal((await r.json()).result.score,expired?0:10);assert.notDeepEqual(await snap(),before);}
   else {assert.equal(r.status,409,"bad input cannot finalize");assert.deepEqual(await snap(),before,"result/snapshot/version/answers unchanged");}
  }
 }
 } finally {await instance.dispose()}
});
