// Separate public reference mode: anonymous browser session, separate DB and
// bucket. Never pass the private identity or catalog to the guest handler.
import {isTrackAPath,retiredTrackA,trackAUnauthorized} from "./track-a-owner.mjs";
import {handler} from "./worker.mjs";
import {personalHandler,hasPrivateSession} from "./personal-entry.mjs";
import * as study from "./completion-study.mjs";
import * as life from "./material-life.mjs";
import {createInstant,offerings,readyPlans} from "./personal-generation.mjs";
import {components} from "./contracts.mjs";

const pin=/^[a-f0-9]{64}$/;
const guestName="__Host-cbt_guest";
const appName="__Host-cbt_session";
const publicPurpose="denken3-guest-reference-v1";
const denied=()=>new Response("Unavailable",{status:404,
  headers:{"Cache-Control":"no-store","X-Robots-Tag":"noindex, nofollow, noarchive"}});
const later=()=>new Response(JSON.stringify({error:"アクセスが混み合っています。少し待ってから開いてください。"}),{status:429,
  headers:{"Content-Type":"application/json","Cache-Control":"no-store","X-Robots-Tag":"noindex"}});

export async function authorizeGuest(catalog) {
  const fail={mode:"owner-personal",ok:false};
  if(catalog?.schema!==2||catalog.personal?.purpose!==publicPurpose||
    catalog.release!==undefined||catalog.ownerHold!==undefined||catalog.personal.templates!==undefined||
    !Array.isArray(catalog.courses)||catalog.courses.length!==7||catalog.courses.some(x=>x.mode!=="A")||
    !Array.isArray(catalog.pools)||catalog.pools.length!==7||catalog.pools.some(x=>!["B","E"].includes(x.mode))||
    !Array.isArray(catalog.enemies)||!Array.isArray(catalog.retained)||catalog.retained.length||
    !catalog.members)return fail;
  const ownerMembers=new Map();
  for(const [key,m] of Object.entries(catalog.members)){
    if(!pin.test(key)||m?.state!=="owner-personal"||m.scope!=="public-official-reference"||
      m.binding?.meta?.origin?.kind!=="source" || m.binding.meta.origin.status!=="official-written"||
      !components.every(c=>pin.test(m.versions?.[c]||"")))return fail;
    ownerMembers.set(key,m);
  }
  if(ownerMembers.size!==218)return fail;
  return {mode:"owner-personal",ok:true,ownerMembers,enforceDisplay:true};
}

export function guestHandler(page,csp,{retireSource=true,retireAuthored=true,release,formalModes=false,ownerDelegate}={}) {
  const owner=ownerDelegate??personalHandler(page,csp,{retireSource,retireAuthored,release,formalModes});
  const guestPage=page.replace('<html lang="ja">','<html lang="ja" data-cbt-channel="guest">');
  if(guestPage===page)throw Error("missing guest marker");
  // Allow F only: either public past-question assembly or the independent
  // recipe engine. The latter receives no owner course or source workbook.
  const instant={offerings:c=>offerings(c).map(x=>({...x,C:false,D:false})),readyPlans,
    createInstant:(db,c,p,o,doc,a,b,load)=>createInstant(db,c,p,o,doc,a,b,load,{guest:true})};
  const guest=handler(guestPage,csp,{study,life,personal:authorizeGuest,instant,retireSource,retireAuthored,release:release && {...release,offers:()=>[],presentPast:undefined},formalModes});
  let guestScope;
  return {async fetch(req,env){
    const u=new URL(req.url);
    if(u.pathname==="/private-login"||u.pathname.startsWith("/passkey/")||await hasPrivateSession(req,env))return owner.fetch(req,env);
    if(u.origin==="https://"+env.HOST&&isTrackAPath(u.pathname))return u.pathname==="/api/track-a"?trackAUnauthorized():retiredTrackA(req);
    if(u.origin==="https://"+env.HOST&&u.pathname==="/cp31-sw.js")return denied();
    if(u.origin==="https://"+env.HOST&&["/api/past-history","/api/discard","/api/sync-status","/api/history-export","/api/sync-align","/api/offline-past/manifest","/api/offline-past/pack","/api/offline-past/sync"].includes(u.pathname))
      return new Response(JSON.stringify({error:"本人認証が必要です。",reasonCode:"auth_required"}),{status:401,
        headers:{"Content-Type":"application/json; charset=utf-8","Cache-Control":"private, no-store",
          "X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","X-Frame-Options":"DENY",
          "X-Robots-Tag":"noindex, nofollow, noarchive"}});
    if(u.origin!=="https://"+env.HOST||env.GUEST_READY!=="yes"||!pin.test(env.GUEST_CATALOG||"")||
      env.GUEST_CATALOG===env.CATALOG||!env.GUEST_DB||!env.GUEST_BANK||
      !env.GUEST_API_LIMIT||!env.GUEST_START_LIMIT||!env.GUEST_TOTAL_LIMIT||
      !["cbt.tshr-admin.com","denken3-guest.test","denken3-guest-preview.toughstar.workers.dev"].includes(u.hostname))
      return denied();
    if(u.hostname==="denken3-guest-preview.toughstar.workers.dev"&&
      (!/^\d{13}$/.test(env.GUEST_UNTIL||"")||Number(env.GUEST_UNTIL)<=Date.now()))return denied();
    if(["/api/recover","/api/recovery-code","/api/jobs"].includes(u.pathname))return denied();
    if(u.pathname.startsWith("/api/")){
      if(!(await env.GUEST_TOTAL_LIMIT.limit({key:"guest"})).success)return later();
      if(guestScope!==env.GUEST_DB){
        try{
          const row=await env.GUEST_DB.prepare("SELECT name FROM guest_scope LIMIT 1").first();
          if(row?.name!==publicPurpose)return denied();
          guestScope=env.GUEST_DB;
        }catch{return denied();}
      }
    }
    const matches=(req.headers.get("Cookie")||"").split(";").map(x=>x.trim()).filter(x=>x.startsWith(guestName+"="));
    const token=matches.length===1 ? matches[0].slice(guestName.length+1) : "";
    const h=new Headers(req.headers);
    h.delete("Cookie");h.delete("Authorization");
    if(pin.test(token))h.set("Cookie",appName+"="+token);
    const out=await guest.fetch(new Request(req,{headers:h}),{
      HOST:env.HOST,ISOLATED:"yes",DB:env.GUEST_DB,BANK:env.GUEST_BANK,
      CATALOG:env.GUEST_CATALOG,API_LIMIT:env.GUEST_API_LIMIT,START_LIMIT:env.GUEST_START_LIMIT,
    });
    const headers=new Headers(out.headers);
    const cookie=headers.get("Set-Cookie");
    if(cookie){
      if(!cookie.startsWith(appName+"="))return denied();
      headers.set("Set-Cookie",guestName+cookie.slice(appName.length).replace("Max-Age=34560000","Max-Age=15552000"));
    }
    if(req.method==="GET"&&u.pathname==="/api/courses"&&out.ok){
      const data=await out.json();headers.delete("Content-Length");
      return Response.json({...data,guest:true},{headers,status:200});
    }
    return new Response(out.body,{status:out.status,headers});
  }};
}
