// Only for one authenticated temporary rehearsal. Not referenced by deploy.mjs.
// An owner grant is never a release signature, rights finding or expert approval.
import {handler} from "./worker.mjs";
import {activeAdmissionSQL,admissionBindings,checkpointFrom} from "./completion-authority.mjs";
import {canonicalBytes,fingerprint,parseEd25519Spki,summary,components} from "./contracts.mjs";
import * as jobs from "./completion-jobs.mjs";
import * as study from "./completion-study.mjs";

export const target="denken3-audit5-isolated.toughstar.workers.dev";
export const purpose="denken3-private-original-d-rehearsal-only-v1";
export const keyFor=digest=>"isolated/owner-hold/"+digest;
const pins=[["theory","THX01",18,22],["power","PWX01",17,20],["law","LWX01",13,16]];
const hash=x=>typeof x==="string" && /^[a-f0-9]{64}$/.test(x);
const valid=ok=>{if(!ok) throw new RangeError("private rehearsal unavailable");};
const now=()=>Math.floor(Date.now()/1000);
const fields=(x,s)=>!!x && typeof x==="object" && !Array.isArray(x) && Object.keys(x).sort().join(" ")===s;

async function readOwner(db,bucket,pem,cp) {
  const d=db.withSession ? db.withSession("first-primary") : db;
  const row=await d.prepare("SELECT generation,digest,catalog,state,expires FROM admission_head WHERE singleton=1").first();
  valid(row && cp && hash(cp.digest) && hash(cp.revoked) && hash(cp.catalog) &&
    row.catalog===cp.catalog && row.expires===cp.expires && row.expires>now());
  const first=row.generation===1;
  valid(first ? row.state==="prepared" && row.digest===cp.digest :
    row.generation===2 && row.state==="revoked" && row.digest===cp.revoked);
  // A restored old D1 row alone must never re-open a withdrawn workbook.
  if(first) valid(await bucket.head(keyFor(cp.revoked))===null);
  const object=await bucket.get(keyFor(row.digest));
  valid(object && object.size<4096);
  const receipt=await object.json();
  valid(fields(receipt,"signature statement") && await fingerprint(receipt)===row.digest &&
    typeof receipt.signature==="string" && /^[a-f0-9]{128}$/.test(receipt.signature));
  const s=receipt.statement;
  valid(fields(s,"catalog expires generation host issued previous purpose sources state") &&
    s.purpose===purpose && s.host===target && hash(s.sources) &&
    s.previous===(first?null:cp.digest) && Number.isSafeInteger(s.issued) &&
    s.issued<=now() && Number.isSafeInteger(s.expires) && s.expires-s.issued===600 &&
    ["state","catalog","generation","expires"].every(k=>s[k]===row[k]));
  const der=parseEd25519Spki(pem);valid(der);
  const key=await crypto.subtle.importKey("spki",der,{name:"Ed25519"},false,["verify"]);
  const sig=Uint8Array.from(receipt.signature.match(/../g),x=>parseInt(x,16));
  valid(await crypto.subtle.verify("Ed25519",key,sig,canonicalBytes(s)));
  return {receipt,digest:row.digest};
}

export async function ownerAuthorization(bank,pem,head) {
  try {
    const s=head?.receipt?.statement, scope=bank?.ownerHold;
    // The ordinary loader has already checked SHA-256 of the exact object bytes.
    valid(pem && s?.purpose===purpose && s.host===target && s.state==="prepared" &&
      s.generation===1 && s.expires>now() && hash(head.digest) && hash(s.catalog) &&
      fields(bank,"courses drills enemies members ownerHold retained schema") &&
      bank.schema===2 && fields(bank.drills,"") && Array.isArray(bank.courses) && bank.courses.length===3 &&
      Array.isArray(bank.retained) && !bank.retained.length && Array.isArray(bank.enemies) && !bank.enemies.length &&
      fields(scope,"purpose release sources topics") && scope.release==="HOLD" &&
      scope.purpose===purpose && Array.isArray(scope.sources) && scope.sources.length===3 &&
      (scope.topics===null || hash(scope.topics)) && await fingerprint(scope)===s.sources);
    const ownerMembers=new Map();
    for(const [i,[subject,id,major,count]] of pins.entries()){
      const a=scope.sources[i],c=bank.courses[i];
      valid(a.id===id && a.subject===subject && hash(a.paper) && hash(a.review) &&
        Number.isSafeInteger(a.version) && a.version>0 && c.mode==="D" &&
        c.rules.profile.subject===subject && c.keys.length===major && summary(c).listed===count);
      for(const k of c.keys){
        const m=bank.members[k];
        valid(hash(k) && m?.state==="owner-hold" && !ownerMembers.has(k) &&
          m.specialist==="not_granted" && m.rights==="not_granted" &&
          m.binding.meta.revision===a.version && m.binding.meta.origin?.kind==="original" &&
          components.every(t=>hash(m.versions?.[t])));
        ownerMembers.set(k,m);
      }
    }
    valid(Object.keys(bank.members).length===ownerMembers.size && ownerMembers.size===48);
    return {mode:"owner-hold",ok:true,ownerMembers,enforceDisplay:true};
  } catch {return {mode:"owner-hold",ok:false};}
}

const privateHeaders={"X-Robots-Tag":"noindex, nofollow, noarchive","Cache-Control":"private, no-store",
  "Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY"};
const denied=()=>new Response("Unavailable",{status:404,headers:privateHeaders});
async function credential(req,secret) {
  const match=/^Bearer ([a-f0-9]{64})$/.exec(req.headers.get("Authorization")??"");
  if(!hash(secret)||!match)return false;
  const encode=s=>new TextEncoder().encode(s);
  if(typeof crypto.subtle.timingSafeEqual==="function")
    return crypto.subtle.timingSafeEqual(encode(secret),encode(match[1]));
  // Native WebCrypto comparison on engines without the Worker extension.
  const make=(s,usage)=>crypto.subtle.importKey("raw",encode(s),{name:"HMAC",hash:"SHA-256"},false,[usage]);
  const tag=await crypto.subtle.sign("HMAC",await make(secret,"sign"),encode(purpose));
  return crypto.subtle.verify("HMAC",await make(match[1],"verify"),tag,encode(purpose));
}
export function ownerHoldHandler(page,csp) {
  const app=handler(page,csp,{jobs,study,ownerHold:ownerAuthorization,admission:{
    multiPurpose:purpose,readAuthority:readOwner,checkpointFrom,activeAdmissionSQL,admissionBindings,
    matches:(s,catalog,pin)=>s.purpose===purpose && s.state==="prepared" &&
      s.catalog===pin && s.expires>now() && catalog?.ownerHold?.purpose===purpose,
  }});
  return {async fetch(req,env) {
    try {
    const u=new URL(req.url);
    if(env.HOST!==target || u.origin!=="https://"+target || env.ISOLATED!=="yes" ||
       !await credential(req,env.DRILL_TOKEN) ||
       env.RELEASE_TRUST!==undefined || env.ADMISSION_CHECKPOINT!==undefined ||
       !env.DB || !env.BANK || !env.API_LIMIT || !env.START_LIMIT ||
       !parseEd25519Spki(env.OWNER_HOLD_TRUST)) return denied();
    const cp=checkpointFrom(env.OWNER_HOLD_CHECKPOINT);
    if(!cp || !hash(cp.catalog) || cp.catalog!==env.CATALOG || !Number.isSafeInteger(cp.expires) ||
        cp.expires<=now() || cp.expires>now()+600 || env.EXPIRES!==String(cp.expires*1000) ||
        u.pathname==="/api/jobs" || u.pathname==="/api/reinforce") return denied();
    // Narrow adapter. Do not pass through production release bindings or keys.
    const out=await app.fetch(req,{HOST:target,ISOLATED:"yes",DB:env.DB,BANK:env.BANK,
      API_LIMIT:env.API_LIMIT,START_LIMIT:env.START_LIMIT,CATALOG:cp.catalog,
      RELEASE_TRUST:env.OWNER_HOLD_TRUST,ADMISSION_CHECKPOINT:env.OWNER_HOLD_CHECKPOINT});
    const headers=new Headers(out.headers);
    for(const [k,v] of Object.entries(privateHeaders))headers.set(k,v);
    return new Response(out.body,{headers,status:out.status});
    } catch {return denied();}
  }};
}
