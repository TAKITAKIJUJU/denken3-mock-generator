// Isolated immutable paper/typed overlay, Worker API and D1. Synthetic
// display text; actual original correctness is separately source-audited.
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";
import {resolve} from "node:path";
import assert from "node:assert/strict";
import {createHash,randomUUID} from "node:crypto";
import {gzipSync} from "node:zlib";
import {readFile} from "node:fs/promises";
import {privateRuntime,runtimeModules} from "./personal-test-runtime.mjs";
import {pastPresentationPrefix as prefix} from "./past-presentation.mjs";
const hash=b=>createHash("sha256").update(b).digest("hex");
const bytes=x=>Buffer.from(JSON.stringify(x));
const order=["1","2","3","4","5"],txt=t=>[{text:t}];
const owner={mode:"owner-personal",ok:true};
function rows(sets){
  return Array.from({length:13},(_,i)=>{
    const n=String(i+1);
    return {number:n,stem:"合成問題",figure:"",solution_figure:"",
      parts:[{number:"",points:i<10?7:15,correct:1,...(i===10&&sets?{accepted_ordinals:[1,2]}:{}),
        prompt:"設問",choices:order.map(v=>({text:"候補"+v,math:"",cells:[]})),columns:[],
        lines:["synthetic review"],formula:"",rationales:[]}]};
  });
}
function fixture(){
  const bank=new Map(),put=(x,pre="cbt/v1/")=>{const h=hash(x);bank.set(pre+h,x);return h;};
  const catalog=put(bytes({schema:2,personal:{purpose:"denken3-owner-only-v1"},members:{},pools:[],enemies:[],retained:[],courses:[]}));
  const record=(r,extra={})=>({kind:"past",catalog,index:10000,subject:"theory",year:1999,term:"annual",
    title:"理論1999年度",archive:put(gzipSync(bytes(r))),choices:[11,12],maximum:100,
    count:13,listed:13,graded:12,seconds:5400,optional:2,numbers:r.map(q=>q.number),partCounts:r.map(q=>q.parts.length),...extra});
  const currentRows=rows(true),previousRows=rows(false),previous=record(previousRows);
  const current=record(currentRows,{nativePresentationRequired:true,nativePresentationCount:13,sourceComplete:true});
  const identity={catalog,archive:current.archive},typed={schema:"past-presentation-paper/v1",identity,
    questions:currentRows.map((q,i)=>({position:i+1,number:q.number,member:null,object:null,stem:txt("表示 "+q.number),figure:null,
      parts:q.parts.map(p=>({number:p.number,correct:p.correct,order,sourceIds:order.map(()=>null),
        ...(Object.hasOwn(p,"accepted_ordinals")?{accepted_ordinals:p.accepted_ordinals}:{}),
        prompt:[],choices:p.choices.map(c=>txt(c.text))}))}))};
  const pinFor=(t)=>put(bytes({schema:"past-presentation-index/v1",papers:[{identity,sha256:put(bytes(t),prefix)}]}),prefix);
  return {catalog,bank,record,currentRows,previousRows,previous,current,typed,pin:pinFor(typed),pinFor};
}
const f=fixture(),repo=resolve(fileURLToPath(new URL("../",import.meta.url)));
const [html,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
  "from denken3.personal_web import _page; import json; p,c=_page(public_online=True,unified_entry=True,production=True);print(json.dumps([p.decode(),c]))"],
  {cwd:repo,encoding:"utf8",maxBuffer:16*1024*1024}));
const modules={"entry.mjs":`import {guestHandler} from "./guest-entry.mjs";
 import {hasPrivateSession} from "./personal-entry.mjs"; import {unifiedHandler} from "./unified-entry.mjs"; import {publication} from "./publication.mjs";
 export default unifiedHandler(guestHandler(${JSON.stringify(html)},${JSON.stringify(csp)},{retireSource:false,retireAuthored:false,release:publication(${JSON.stringify([f.current])},undefined,[],${JSON.stringify(f.pin)})}),hasPrivateSession);`};
for(const n of new Set([...runtimeModules,"guest-entry","unified-entry","publication","owner-past"]))modules[n+".mjs"]=await readFile(new URL(n+".mjs",import.meta.url),"utf8");
const rt=await privateRuntime({pin:f.catalog,objects:[...f.bank].filter(([k])=>k.startsWith("cbt/v1/")).map(([k,b])=>[k.slice(7),b]),productionModules:modules});
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||"playwright");
let browser;
try{
 for(const [k,b] of f.bank)if(k.startsWith(prefix))await rt.bucket.put(k,b);
 browser=await chromium.launch({executablePath:process.env.CHROMIUM||"/usr/bin/chromium",args:["--no-sandbox","--disable-background-networking","--disable-component-update","--disable-sync"]});
 const context=await browser.newContext({viewport:{width:360,height:780},isMobile:true,colorScheme:"light",hasTouch:true,serviceWorkers:"block"});
 let outside=0,errors=[],startedId;
 await context.route("**/*",async route=>{
   const req=route.request();
   if(new URL(req.url()).origin!==rt.origin){outside++;return route.abort();}
   const headers=new Headers(req.headers());headers.set("cookie","__Host-cbt_private="+rt.sessionToken);
   const r=await rt.instance.dispatchFetch(req.url(),{headers,method:req.method(),body:req.postDataBuffer()||undefined,redirect:"manual"});
   const h=Object.fromEntries(r.headers);for(const k of ["set-cookie","content-length","content-encoding","transfer-encoding","connection"])delete h[k];
   const data=Buffer.from(await r.arrayBuffer());
   if(new URL(req.url()).pathname==="/api/start"&&r.status===200)startedId=JSON.parse(data).id;
   await route.fulfill({status:r.status,headers:h,body:data});
 });
 const page=await context.newPage();page.setDefaultTimeout(15000);page.on("pageerror",e=>errors.push(String(e)));
 const btn=n=>page.getByRole("button",{name:n,exact:true}),art=page.locator("article.practice-question");
 const assertNoOverflow=async()=>assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth),360);
 await page.goto(rt.origin+"/");await page.locator(".course-row").first().waitFor().catch(async e=>{console.log("page debug",await page.locator("body").innerText(),errors);throw e;});
 assert.equal(await page.locator('.picker [data-kind="past"] .mode-stock').innerText(),"フル 1回 / 一部 0回");
 assert.equal(await page.locator(".course-row").first().getAttribute("data-past-scope"),"full");
 assert.equal(await page.getByRole("heading",{name:"受験を再開"}).count(),0);
 await page.locator(".course-row").filter({hasText:f.current.title}).locator("button.primary").click();
 await btn("開始する").click();await art.waitFor();await assertNoOverflow();
 const go=async n=>{await btn("問題一覧").click();await page.locator(".jump-grid button").filter({has:page.locator("strong").filter({hasText:new RegExp("^問"+n+"(?:・現在)?$")})}).click();await art.getByRole("heading",{name:"問"+n,exact:true}).waitFor();};
 await go(11);assert.equal(await art.locator("h2").innerText(),"問11");
 assert.equal(await art.locator("input[type=radio]").count(),5);assert(!/正答/.test(await art.innerText()));
 await art.locator('input[value="1"]').check();await art.locator('input[value="2"]').check();
 assert.equal(await art.locator("input:checked").count(),1);assert.equal(await art.locator("input:checked").getAttribute("value"),"2");
 await assertNoOverflow();
 await go(12);await btn("このB問題を選ぶ").click();await btn("問題一覧").click();await btn("終了確認へ").click();await btn("提出して採点").click();
 await page.locator(".result-score").waitFor();assert.equal(await page.locator(".result-score").innerText(),"15 / 100点");
 assert.match(await page.locator(".result-stats").innerText(),/正解\s*1欄/);
 await btn("答え合わせを見る").click();await btn("復習一覧").click();await page.locator(".jump-grid button").filter({has:page.locator("strong").filter({hasText:/^問11$/})}).click();await art.getByRole("heading",{name:"問11",exact:true}).waitFor();
 const review=art.locator(".review-summary");assert.equal(await review.locator(".review-outcome-status span:not([aria-hidden])").innerText(),"正解");assert.equal(await review.locator(".review-outcome-score").innerText(),"15 / 15 点");assert.equal(await review.locator(".review-outcome-yours").innerText(),"選択肢 2");assert.equal(await review.locator(".review-outcome-expected").innerText(),"選択肢 1 または 2");
 assert.equal(await review.getAttribute("data-correct"),"true");assert.equal(await art.locator("input:disabled").count(),5);await assertNoOverflow();
 await btn("復習一覧").click();await btn("間違い").click();assert.equal(await page.locator(".jump-grid button").count(),0);
 const stored=await rt.db.prepare("SELECT result,snapshot FROM attempts WHERE id=?").bind(startedId).first();
 assert.equal(JSON.parse(stored.result).score,15);assert.equal(JSON.parse(stored.snapshot).parts.find(p=>p.slot==="11.1").earned,15);
 assert.deepEqual(errors,[]);assert.equal(outside,0);
 console.log(JSON.stringify({production:false,browser:{viewport:[360,780],singleRadio:true,chosen:"2",q11Points:15,score:15,maximum:100,reviewCorrect:true,wrongFilterExcludes:true,homeResumeHidden:true,pageErrors:errors.length,outbound:outside}}));
 await context.close();
}finally{if(browser)await browser.close();await rt.close();}
