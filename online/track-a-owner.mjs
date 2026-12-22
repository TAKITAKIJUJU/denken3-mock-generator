// Owner-only worked examples for a frozen input, not instructions for another
// parameter set, exam approval, a new course, or a change to history.
import {trackAHTML,trackAScript,trackAStyle} from "./track-a-ui.mjs";
const prefix="cbt/track-a-owner/v1/", hex=/^[a-f0-9]{64}$/, idFormat=/^A:(?:theory|power)_[A-Za-z0-9_:+-]{1,124}$/;
export const isTrackAPin=p=>typeof p==="string"&&p.length===64&&hex.test(p);
const idOk=id=>typeof id==="string"&&id.length<=138&&idFormat.test(id)&&!/[\r\n]/.test(id);
const obj=o=>o!==null&&typeof o==="object"&&!Array.isArray(o);
const keys=(o,names)=>obj(o)&&Object.keys(o).length===names.length&&names.every(s=>Object.hasOwn(o,s));
const txt=x=>typeof x==="string"&&x.trim().length>0&&x.length<=16384;
const lines=l=>Array.isArray(l)&&l.length>=1&&l.length<=64&&l.every(txt);
const check=ok=>{if(!ok)throw new Error("unavailable owner shelf");};
const viewHeaders={"Cache-Control":"private, no-store","Vary":"Cookie","X-Robots-Tag":"noindex, nofollow, noarchive",
  "Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
  "Cross-Origin-Resource-Policy":"same-origin","Content-Security-Policy":"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"};
const reply=(data,status=200)=>Response.json(data,{status,headers:viewHeaders});
export const trackAUnauthorized=()=>reply({error:"本人認証が必要です。"},401);
const notFound=()=>reply({error:"対象の資料はありません。"},404);
export const isTrackAPath=p=>["/track-a","/track-a.js","/track-a.css","/api/track-a"].includes(p);
export function trackAHomePage(page,pin){
  // The dedicated header is hidden by the existing in-exam state. No changes
  // to the guest's home, courses, answer flow, history, scripts, or CSP hashes.
  if(!isTrackAPin(pin))return page;
  return page.replace(/(<header class="site-head">[\s\S]*?)(<\/header>)/, '$1<a class="study-link" href="/track-a">計算の解説例を開く</a>$2');
}
async function readPinned(bank,pin,limit){
  check(isTrackAPin(pin));
  const blob=await bank.get(prefix+pin);
  check(blob&&Number.isSafeInteger(blob.size)&&blob.size>0&&blob.size<=limit);
  const bytes=await blob.arrayBuffer();
  check(bytes.byteLength===blob.size&&bytes.byteLength<=limit);
  const digest=new Uint8Array(await crypto.subtle.digest("SHA-256",bytes));
  check(Array.from(digest,b=>b.toString(16).padStart(2,"0")).join("")===pin);
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(bytes));
}
function validateRow(e){
  check(keys(e,["id","subject","source","explanation","audit"])&&["theory","power"].includes(e.subject)&&
    idOk(e.id)&&e.id.startsWith("A:"+e.subject+"_"));
  const s=e.source,x=e.explanation,a=e.audit;
  check(keys(s,["kind","stem","choices","answer_index","reference_result","reported_unit"])&&s.kind==="calculation"&&txt(s.stem)&&
    Array.isArray(s.choices)&&s.choices.length===5&&s.choices.every(txt)&&new Set(s.choices).size===5&&
    Number.isInteger(s.answer_index)&&s.answer_index>=0&&s.answer_index<5&&txt(s.reference_result)&&(s.reported_unit===null||txt(s.reported_unit)));
  check(keys(x,["related_formulas","tab_a_beginner","tab_b_exam"])&&lines(x.related_formulas));
  const {tab_a_beginner:b,tab_b_exam:t}=x;
  check(keys(b,["why_this_rule","steps","unit_and_sign_pitfalls"])&&txt(b.why_this_rule)&&lines(b.steps)&&lines(b.unit_and_sign_pitfalls));
  check(keys(t,["first_look","fast_steps","verification","choice_explanations"])&&txt(t.first_look)&&lines(t.fast_steps)&&txt(t.verification)&&
    Array.isArray(t.choice_explanations)&&t.choice_explanations.length===5&&t.choice_explanations.every((c,i)=>
    keys(c,["index","is_correct","reason","correction"])&&c.index===i&&c.is_correct===(i===s.answer_index)&&txt(c.reason)&&
    (c.is_correct?c.correction===null:txt(c.correction))));
  check(keys(a,["archive_sha256","batch","gate","input_sha256","legacy_status","preview_selection","review","source_approved","source_caveats"])&&
    a.source_approved===false&&isTrackAPin(a.archive_sha256)&&isTrackAPin(a.input_sha256)&&Number.isInteger(a.batch)&&a.batch>=0&&a.batch<=4&&
    ["PASSED","HUMAN_REVIEW_ONLY"].includes(a.gate)&&["DRAFT_REVIEW_REQUIRED","HOLD"].includes(a.legacy_status)&&
    ["CANDIDATE_PREVIEW","LEGACY","KEEP_HOLD"].includes(a.preview_selection)&&((a.legacy_status==="HOLD")===(a.preview_selection==="KEEP_HOLD"))&&
    obj(a.review)&&txt(a.review.review_id)&&obj(a.source_caveats));
}
export async function loadTrackA(bank,pin){
  const r=await readPinned(bank,pin,32768);
  check(keys(r,["schema","scope","sourceSha256","count","subjects","excludedIds","enabledCount","approval"])&&
    r.schema==="denken3-owner-track-a-release/v1"&&r.scope==="owner-personal-only"&&r.approval===true&&r.count===105&&
    keys(r.subjects,["theory","power"])&&r.subjects.theory===79&&r.subjects.power===26&&isTrackAPin(r.sourceSha256)&&
    Array.isArray(r.excludedIds)&&r.excludedIds.every(idOk)&&new Set(r.excludedIds).size===r.excludedIds.length&&
    Number.isInteger(r.enabledCount)&&r.enabledCount>0&&r.enabledCount===r.count-r.excludedIds.length);
  const source=await readPinned(bank,r.sourceSha256,1536*1024);
  check(keys(source,["schema","entries"])&&source.schema==="denken3-owner-track-a/v1"&&Array.isArray(source.entries)&&source.entries.length===r.count);
  const excluded=new Set(r.excludedIds),seen=new Set(),inputs=new Set(),counts={theory:0,power:0},details=new Map(),entries=[];
  for(const e of source.entries){
    validateRow(e);
    check(!seen.has(e.id)&&!inputs.has(e.audit.input_sha256));seen.add(e.id);inputs.add(e.audit.input_sha256);counts[e.subject]++;
    const available=!excluded.has(e.id);
    // At minimum exclude *every* caveated row. An explicit release can exclude
    // more (e.g. after a narrower editorial decision), but never an unknown ID.
    check(!available||Object.keys(e.audit.source_caveats).length===0);
    const {gate,legacy_status,preview_selection,source_approved}=e.audit;
    entries.push({id:e.id,subject:e.subject,kind:e.source.kind,available,gate,legacy_status,
      ...(available?{title:Array.from(e.source.stem).slice(0,56).join("")}:{})});
    if(available)details.set(e.id,{id:e.id,subject:e.subject,source:e.source,explanation:e.explanation,
      audit:{gate,legacy_status,preview_selection,source_approved}});
  }
  check(counts.theory===r.subjects.theory&&counts.power===r.subjects.power&&details.size===r.enabledCount&&r.excludedIds.every(id=>seen.has(id)));
  return {index:{count:r.count,enabledCount:r.enabledCount,subjects:counts,entries},details};
}
// Called only inside personalHandler after verified owner-session admission.
// Neither the request nor a binding supplies the immutable release pin.
export async function serveTrackA(req,env,pin){
  const u=new URL(req.url);
  if(req.method!=="GET"||!isTrackAPin(pin)||!isTrackAPath(u.pathname))return notFound();
  if(u.pathname!=="/api/track-a"){
    if(u.search)return notFound();
    const [body,type]=u.pathname==="/track-a"?[trackAHTML(),"text/html"]:u.pathname==="/track-a.js"?[trackAScript(),"text/javascript"]:[trackAStyle(),"text/css"];
    return new Response(body,{headers:{...viewHeaders,"Content-Type":type+"; charset=utf-8"}});
  }
  if(req.headers.get("sec-fetch-site")==="cross-site"||(req.headers.has("origin")&&req.headers.get("origin")!==u.origin))return reply({error:"この接続元からは開けません。"},403);
  const qs=Array.from(u.searchParams);
  if(qs.length&&(qs.length!==1||qs[0][0]!=="id"||!idOk(qs[0][1])))return notFound();
  try{
    if(!(await env.API_LIMIT.limit({key:req.headers.get("CF-Connecting-IP")||"track-a-owner"})).success)return reply({error:"しばらく待ってから開いてください。"},429);
    const shelf=await loadTrackA(env.BANK,pin);
    if(!qs.length)return reply(shelf.index);
    const entry=shelf.details.get(qs[0][1]);return entry?reply({entry}):notFound();
  }catch{return reply({error:"解説例を読み込めません。"},503);}
}
