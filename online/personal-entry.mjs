// Explicit private entry. Not imported by the public deployment script.
// An environment pin grants one owner's educational use, not redistribution.
import {isTrackAPath,serveTrackA,retiredTrackA,trackAUnauthorized} from "./track-a-owner.mjs";
import * as ownerNatural from "./owner-natural.mjs";
import {handler} from "./worker.mjs";
import {browserCode,codeFormat,cookie,ownerHash} from "./browser-owner.mjs";
import {handlePasskeyRequest} from "./passkey.mjs";
import {hasPrivateSession,ownerPinConfigured,ownerSessionCookie,pinLockSeconds,verifyOwnerPin} from "./owner-auth.mjs";
import {exportOwnerHistory,syncStatus} from "./history-rescue.mjs";
import {serviceWorkerScript} from "./offline-past.mjs";

export {hasPrivateSession} from "./owner-auth.mjs";
import * as study from "./completion-study.mjs";
import * as life from "./material-life.mjs";
import * as instant from "./personal-generation.mjs";
import {components} from "./contracts.mjs";

const hash=/^[a-f0-9]{64}$/;
const headers={"X-Robots-Tag":"noindex, nofollow, noarchive","Cache-Control":"private, no-store",
  "Referrer-Policy":"no-referrer","X-Content-Type-Options":"nosniff","X-Frame-Options":"DENY",
  "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; script-src 'self'; connect-src 'self'; form-action 'self'; frame-ancestors 'none'; base-uri 'none'"};
const jsonHeaders={...headers,"Content-Type":"application/json; charset=utf-8"};
const denied=()=>new Response("Unavailable",{status:404,headers});
const authRequiredPaths=new Set([
  "/api/past-history","/api/discard","/api/sync-status","/api/history-export","/api/sync-align",
  "/api/offline-past/manifest","/api/offline-past/pack","/api/offline-past/sync",
]);
const login=(pinEnabled,status=200)=>new Response(`<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>電験三種 CBT · 本人確認</title><style>:root{color-scheme:only light}html,body{background:#fff;color:#16264a;margin:0;padding:0;font:1rem/1.5 system-ui,-apple-system,sans-serif}main{box-sizing:border-box;max-width:24rem;margin:0 auto;padding:24px 16px 32px}h1{font-size:1.35rem;margin:0 0 4px;color:#102d49}.sub{margin:0 0 18px;font-size:.9rem;color:#465e73}.card{border:1px solid #c9d9e9;border-radius:12px;padding:16px;background:#fff;margin-bottom:14px}.alert{background:#fff0ec;color:#8c2414;border:1px solid #c95440;border-radius:10px;padding:10px;margin:0 0 14px;font-size:.9rem;font-weight:650}.status{background:#f4f8fc;color:#102d49;border:1px solid #c3d2e2;border-radius:10px;padding:10px;margin:10px 0 0;font-size:.88rem}.status[data-state=error]{background:#fff0ec;color:#8c2414;border-color:#c95440}label,input,button{display:block}label{font-size:.88rem;font-weight:700;color:#243b53;margin-bottom:6px}input,button{box-sizing:border-box;width:100%;min-height:44px;font:inherit;border-radius:10px;touch-action:manipulation}input{padding:8px 10px;border:1px solid #8aa0b5;background:#fff;color:#16264a;margin:0 0 12px}button{padding:10px 14px;border:1px solid #155598;background:#fff;color:#103a60;font-weight:750;cursor:pointer}button.primary{background:#155598;color:#fff;border-color:#155598}button:active:not(:disabled){transform:translateY(1px) scale(.985)}button:disabled{opacity:.6}.hint{margin:8px 0 0;font-size:.78rem;color:#465e73}</style><main><h1>電験三種 CBT</h1><p class="sub">個人専用学習サイト</p>${status===429?"<p class=alert role=alert>PINでのログインは一時停止中です。15分後に再試行できます。</p>":status===401?"<p class=alert role=alert>PINを確認してください。</p>":""}<section class="card"><button id="passkey-login-btn" class="primary" type="button" hidden>パスキーでログイン</button><p id="passkey-status" class="status" role="status" hidden></p><p class="hint">登録済みの端末では、生体認証や画面ロックでログインできます。</p></section>${pinEnabled?'<section class="card"><form method="post" action="/private-login"><label for="private">8桁のオーナーPIN</label><input id="private" name="pin" type="password" inputmode="numeric" pattern="[0-9]{8}" minlength="8" maxlength="8" autocomplete="current-password" required><button type="submit">PINでログイン</button></form></section>':""}</main><script src="/passkey/login.js" defer></script></html>`,
  {status,headers:{...headers,"Referrer-Policy":"same-origin","Content-Type":"text/html; charset=utf-8",
    ...(status===429?{"Retry-After":String(pinLockSeconds)}:{})}});

export async function authorizePersonal(catalog) {
  const fail={mode:"owner-personal",ok:false};
  if(catalog?.schema!==2 || catalog.personal?.purpose!=="denken3-owner-only-v1" ||
     catalog.release!==undefined || catalog.ownerHold!==undefined ||
     !Array.isArray(catalog.courses) || !Array.isArray(catalog.pools) ||
     !Array.isArray(catalog.enemies) || !Array.isArray(catalog.retained) || !catalog.members)
    return fail;
  const ownerMembers=new Map();
  for(const [k,m] of Object.entries(catalog.members)){
    const kind=m?.binding?.meta?.origin?.kind;
    if(!hash.test(k)||m.state!=="owner-personal"||!["original","source","modified"].includes(kind)||
       !components.every(c=>hash.test(m.versions?.[c]||""))||
       (kind==="original"?m.scope!=="private-original":m.scope!=="official-written-educational"))return fail;
    ownerMembers.set(k,m);
  }
  return {mode:"owner-personal",ok:true,ownerMembers,enforceDisplay:true};
}

export function personalHandler(page,csp,{retireSource=false,retireAuthored=true,release,formalModes=false,integratedOwner=false}={}){
  if(integratedOwner&&(!release||!formalModes||retireSource||!retireAuthored))throw RangeError("invalid integrated owner options");
  const app=handler(page,csp,{study,ownerAttemptActions:true,personal:authorizePersonal,life,instant,ownerNatural,retireSource,retireAuthored,release,formalModes,integratedOwner});
  const swVersion="cp60-"+(csp.match(/sha256-([A-Za-z0-9+/=]+)/)?.[1]||"v1").replace(/[^A-Za-z0-9]/g,"").slice(0,16);
  const swBody=serviceWorkerScript(swVersion);
  return {async fetch(req,env){
    try{
      const u=new URL(req.url);
      if(!["cbt.tshr-admin.com","denken3-final-isolated.toughstar.workers.dev","denken3-final.test"].includes(u.hostname)||
        u.host!==env.HOST||u.protocol!=="https:"||env.PERSONAL_OWNER!=="yes"||
        !hash.test(env.PERSONAL_KEY||"")||!codeFormat.test(env.PERSONAL_HISTORY_KEY||"")||
        !hash.test(env.CATALOG||"")||!env.DB||!env.BANK||!env.API_LIMIT||!env.START_LIMIT||
        env.RELEASE_TRUST!==undefined||env.OWNER_HOLD_TRUST!==undefined)return denied();
      // Temporary staging must stop even if the operator's connection drops;
      // the production-ready candidate has no 600-second admission clock.
      if(u.hostname==="denken3-final-isolated.toughstar.workers.dev" &&
        (!/^\d{13}$/.test(env.PERSONAL_UNTIL||"")||Number(env.PERSONAL_UNTIL)<=Date.now()||
          Number(env.PERSONAL_UNTIL)>Date.now()+3600000))return denied();
      if(isTrackAPath(u.pathname)&&u.pathname!=="/api/track-a")return retiredTrackA(req);
      const signedIn=await hasPrivateSession(req,env);
      const pinEnabled=ownerPinConfigured(env);
      if(u.pathname==="/robots.txt")return new Response("User-agent: *\nDisallow: /\n",{headers:{...headers,"Content-Type":"text/plain"}});
      if(u.pathname.startsWith("/passkey/"))return handlePasskeyRequest(req,env,{signedIn,headers});
      if(u.pathname==="/private-login"&&req.method==="POST"){
        if(!pinEnabled||req.headers.get("origin")!==u.origin||req.headers.get("sec-fetch-site")==="cross-site"||
           req.headers.get("content-type")!=="application/x-www-form-urlencoded"||!req.body||
           !(await env.START_LIMIT.limit({key:"private-login"})).success)return denied();
        const input=req.body.getReader(),buf=new Uint8Array(96);let used=0;
        for(;;){
          const {value,done}=await input.read();if(done)break;
          if(used+value.length>buf.length){await input.cancel();return denied();}
          buf.set(value,used);used+=value.length;
        }
        const params=new URLSearchParams(new TextDecoder("utf-8",{fatal:true}).decode(buf.subarray(0,used)));
        const pin=[...params].length===1?params.get("pin"):null;
        const result=await verifyOwnerPin(env,pin);
        if(result!=="ok")return login(true,result==="locked"?429:401);
        // Align PIN login with Passkey login: always bind the authenticated
        // browser to the shared owner history identity (PERSONAL_HISTORY_KEY).
        const outHeaders=new Headers({...headers,Location:"/"});
        outHeaders.append("Set-Cookie",await ownerSessionCookie(env));
        outHeaders.append("Set-Cookie",cookie(env.PERSONAL_HISTORY_KEY));
        return new Response(null,{status:303,headers:outHeaders});
      }
      if(!signedIn){
        if(isTrackAPath(u.pathname))return trackAUnauthorized();
        if(authRequiredPaths.has(u.pathname))
          return new Response(JSON.stringify({error:"本人認証が必要です。",reasonCode:"auth_required"}),{status:401,headers:jsonHeaders});
        if(u.pathname==="/cp31-sw.js")return denied();
        return req.method==="GET"&&!u.pathname.startsWith("/api/")?login(pinEnabled):denied();
      }
      if(u.pathname==="/cp31-sw.js"&&req.method==="GET"){
        return new Response(swBody,{status:200,headers:{
          "Content-Type":"application/javascript; charset=utf-8",
          "Cache-Control":"private, no-store",
          "Service-Worker-Allowed":"/",
          "X-Content-Type-Options":"nosniff",
          "X-Robots-Tag":"noindex, nofollow, noarchive",
        }});
      }
      if(isTrackAPath(u.pathname))return serveTrackA(req,env,release?.trackA);
      // Preserve the existing browser recovery identity on the production domain
      // so detached data can be inspected/exported safely before alignment.
      // A newly authenticated browser without a session cookie defaults to the
      // stable shared owner identity and persists it via Set-Cookie on reads.
      const incomingCode=browserCode(req);
      let forwarded=req;
      if(!incomingCode){
        if((req.headers.get("Cookie")||"").split(";").some(c=>c.trim().startsWith("__Host-cbt_session=")))return denied();
        const h=new Headers(req.headers);
        const other=(h.get("Cookie")||"").split(";").filter(c=>!c.trim().startsWith("__Host-cbt_session="));
        h.set("Cookie",[...other,"__Host-cbt_session="+env.PERSONAL_HISTORY_KEY].join(";"));
        forwarded=new Request(req,{headers:h});
      }
      const effectiveCode=incomingCode||env.PERSONAL_HISTORY_KEY;
      if(u.pathname==="/api/sync-status"&&req.method==="GET"){
        if(req.headers.get("sec-fetch-site")==="cross-site")return new Response(JSON.stringify({error:"この接続元からの操作はできません。"}),{status:403,headers:jsonHeaders});
        const ip=req.headers.get("CF-Connecting-IP")||"unknown";
        if(!(await env.API_LIMIT.limit({key:ip})).success)return new Response(JSON.stringify({error:"時間をおいて操作してください。"}),{status:429,headers:jsonHeaders});
        const db=env.DB.withSession("first-primary");
        const [curOwner,canOwner]=await Promise.all([ownerHash(effectiveCode),ownerHash(env.PERSONAL_HISTORY_KEY)]);
        const outHeaders=new Headers(jsonHeaders);
        if(!incomingCode)outHeaders.append("Set-Cookie",cookie(env.PERSONAL_HISTORY_KEY));
        return new Response(JSON.stringify(await syncStatus(db,curOwner,canOwner)),{status:200,headers:outHeaders});
      }
      if(u.pathname==="/api/history-export"&&req.method==="GET"){
        if(req.headers.get("sec-fetch-site")==="cross-site")return new Response(JSON.stringify({error:"この接続元からの操作はできません。"}),{status:403,headers:jsonHeaders});
        const ip=req.headers.get("CF-Connecting-IP")||"unknown";
        if(!(await env.API_LIMIT.limit({key:ip})).success)return new Response(JSON.stringify({error:"時間をおいて操作してください。"}),{status:429,headers:jsonHeaders});
        const db=env.DB.withSession("first-primary");
        const curOwner=await ownerHash(effectiveCode);
        return new Response(JSON.stringify(await exportOwnerHistory(db,curOwner)),{status:200,headers:jsonHeaders});
      }
      if(u.pathname==="/api/sync-align"&&req.method==="POST"){
        if(req.headers.get("origin")!==u.origin||req.headers.get("sec-fetch-site")==="cross-site")
          return new Response(JSON.stringify({error:"この接続元からの操作はできません。"}),{status:403,headers:jsonHeaders});
        const ip=req.headers.get("CF-Connecting-IP")||"unknown";
        if(!(await env.API_LIMIT.limit({key:ip})).success||!(await env.START_LIMIT.limit({key:ip})).success)
          return new Response(JSON.stringify({error:"時間をおいて操作してください。"}),{status:429,headers:jsonHeaders});
        let doc;
        try{
          if(req.headers.get("content-type")!=="application/json"||!req.body)throw new RangeError();
          doc=await req.json();
        }catch{return new Response(JSON.stringify({error:"入力形式が不正です。"}),{status:400,headers:jsonHeaders});}
        if(!doc||typeof doc!=="object"||Array.isArray(doc)||Object.keys(doc).length!==1||doc.confirm!==true)
          return new Response(JSON.stringify({error:"確認フラグが必要です。"}),{status:400,headers:jsonHeaders});
        const canOwner=await ownerHash(env.PERSONAL_HISTORY_KEY);
        const outHeaders=new Headers(jsonHeaders);
        outHeaders.append("Set-Cookie",cookie(env.PERSONAL_HISTORY_KEY));
        return new Response(JSON.stringify({aligned:true,sharedOwnerPrefix:canOwner.slice(0,12)}),{status:200,headers:outHeaders});
      }
      const res=await app.fetch(forwarded,{HOST:env.HOST,ISOLATED:"yes",DB:env.DB,BANK:env.BANK,
        API_LIMIT:env.API_LIMIT,START_LIMIT:env.START_LIMIT,CATALOG:env.CATALOG,
        // Owner authentication above protects this grant. A recovered browser
        // may retain its earlier history identity; that identity is not a permission.
        ...(!formalModes&&release&&u.hostname==="cbt.tshr-admin.com"&&
          env.LOCAL_STUDY===undefined&&
          env.PERSONAL_UNTIL===undefined&&env.PERSONAL_C_PIN===undefined?Object.fromEntries(
          ["OWNER_NATURAL_MOCK_RELEASES","OWNER_NATURAL_V26_RELEASES"].flatMap(k=>
            typeof env[k]==="string"&&env[k].length<=4096?[[k,env[k]]]:[])):{}),
        // Only this authenticated owner and its stable history can use the
        // separate overlay. Never forward test flags or login keys as pins.
        ...(u.hostname==="cbt.tshr-admin.com"&&env.PERSONAL_STUDY_MODE==="owner-v1"&&
          browserCode(forwarded)===env.PERSONAL_HISTORY_KEY&&env.LOCAL_STUDY===undefined&&
          env.PERSONAL_UNTIL===undefined&&hash.test(env.PERSONAL_STUDY_PIN||"")?
          {OWNER_OVERLAY:env.PERSONAL_STUDY_PIN}:{}),
        // Stage-2 source wiring only. No binding exists by default. The operator
        // envelope remains separate from the existing strict manifest/admission
        // reader, and can never be supplied by a request or an unrelated history.
        ...(formalModes&&u.hostname==="cbt.tshr-admin.com"&&env.PERSONAL_ORIGINAL_MOCK_MODE==="owner-v1"&&
          browserCode(forwarded)===env.PERSONAL_HISTORY_KEY&&env.LOCAL_STUDY===undefined&&
          env.PERSONAL_UNTIL===undefined&&env.PERSONAL_C_PIN===undefined&&
          typeof env.ORIGINAL_MOCK_RELEASES==="string"&&env.ORIGINAL_MOCK_RELEASES.length<=4096?
          {ORIGINAL_MOCK_RELEASES:env.ORIGINAL_MOCK_RELEASES}:{}),
        // Independent cutover stop switch. Keep each evidence pin mounted
        // when supply is OFF so existing frozen attempts still authenticate.
        ...(integratedOwner&&u.hostname==="cbt.tshr-admin.com"&&env.PERSONAL_V25_SUPPLY==="on"&&
          browserCode(forwarded)===env.PERSONAL_HISTORY_KEY&&env.LOCAL_STUDY===undefined&&
          env.PERSONAL_UNTIL===undefined&&env.PERSONAL_C_PIN===undefined?{OWNER_V25_SUPPLY:"on"}:{}),
        // Old local addenda stay test-only.
        ...(u.hostname==="denken3-final.test" ? {
          ...(env.LOCAL_STUDY==="yes"&&browserCode(forwarded)===env.PERSONAL_HISTORY_KEY?
            {ORIGINAL_MOCK_RELEASES:env.ORIGINAL_MOCK_RELEASES}:{}),
          PERSONAL_C_PIN:env.PERSONAL_C_PIN,
          ...(env.LOCAL_STUDY==="yes"?{LOCAL_STUDY_OWNER:env.PERSONAL_HISTORY_KEY}:{})} : {})});
      const alignCookie=!incomingCode&&req.method==="GET"&&res.ok&&(u.pathname==="/"||u.pathname==="/api/courses")&&
        !(res.headers.get("Set-Cookie")||"").includes("__Host-cbt_session=");
      // Only reached after signedIn verification; expose expiry, never token.
      const leaseExpires=Number((req.headers.get("Cookie")||"").match(/(?:^|;\s*)__Host-cbt_private=(\d+)\./)?.[1]||0);
      const ownerShell=req.method==="GET"&&u.pathname==="/"&&res.ok&&(res.headers.get("Content-Type")||"").includes("text/html");
      const manifest=req.method==="GET"&&u.pathname==="/api/offline-past/manifest"&&res.ok;
      const cacheRead=req.method==="GET"&&res.ok&&(u.pathname==="/api/courses"||u.pathname==="/api/past-history");
      if(alignCookie||ownerShell||manifest||cacheRead){
        const outHeaders=new Headers(res.headers);
        if(cacheRead)outHeaders.set("X-CBT-Offline-Owner",(await ownerHash(effectiveCode)).slice(0,12));
        if(ownerShell){outHeaders.set("X-CBT-Offline-Shell",swVersion);outHeaders.set("X-CBT-Offline-Lease",String(leaseExpires));}
        if(alignCookie)outHeaders.append("Set-Cookie",cookie(env.PERSONAL_HISTORY_KEY));
        if(manifest){outHeaders.delete("Content-Length");return Response.json({...await res.json(),leaseExpires},{status:res.status,headers:outHeaders});}
        return new Response(res.body,{status:res.status,statusText:res.statusText,headers:outHeaders});
      }
      return res;
    }catch{return denied();}
  }};
}
