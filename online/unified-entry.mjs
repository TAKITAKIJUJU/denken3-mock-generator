import {modeVersionHeader,presentModes} from "./contracts.mjs";
// Single surface over the unchanged guest/owner authority and storage routes.
// This marker is a stale-tab guard, never an authentication credential.
export const scopeHeader = "X-CBT-View-Scope";
export function unifiedHandler(delegate, hasPrivateSession,{formalModes=false,ownerFormalOnly=false,retireTopic=false}={}) {
  return {async fetch(request, env) {
    const url = new URL(request.url);
    const sameOrigin = url.origin === "https://" + env.HOST;
    if(retireTopic && sameOrigin && /^\/(?:practice|topic|topics|topic-practice)(?:\/|$)/.test(url.pathname)){
      const headers={"Cache-Control":"private, no-store","X-Robots-Tag":"noindex, nofollow, noarchive"};
      return ["GET","HEAD"].includes(request.method)
        ? new Response(null,{status:302,headers:{...headers,Location:"/"}})
        : new Response(null,{status:404,headers});
    }
    const api = sameOrigin && url.pathname.startsWith("/api/");
    const requested = request.headers.get(scopeHeader);
    const scope = api ? await hasPrivateSession(request, env) ? "entitled" : "public" : null;
    const formalApi=formalModes&&api&&(!ownerFormalOnly||scope==="entitled");
    const version=formalApi?request.headers.get(modeVersionHeader):null;
    let response;
    if (api && requested !== null && requested !== scope) {
      response = Response.json({reasonCode:"view_scope_changed",
        error:"利用できる教材の範囲が変わりました。このページを開き直してください。"},
      {status:409});
    } else if (version!==null && version!=="2") {
      response=Response.json({reasonCode:"unsupported_mode_version",
        error:"このページの学習モードに対応していません。開き直してください。"},{status:400});
    } else if (api && request.method === "GET" && url.pathname === "/api/view-scope") {
      response = Response.json({ready:true});
    } else {
      // Both-flag priority and all history ownership checks remain in the
      // C27 delegate. Missing marker supports old clients; it grants nothing.
      response = await delegate.fetch(request, env);
    }
    const headers = new Headers(response.headers);
    headers.set("Cache-Control","private, no-store");
    const vary = (headers.get("Vary") || "").split(",").map(x=>x.trim()).filter(Boolean);
    const names = api ? ["Cookie",scopeHeader,...(formalApi?[modeVersionHeader]:[])] : ["Cookie"];
    for (const name of names)
      if(!vary.includes("*")&&!vary.some(x=>x.toLowerCase()===name.toLowerCase()))vary.push(name);
    headers.set("Vary", vary.join(", "));
    if (api) headers.set(scopeHeader, scope);
    if(version==="2"){
      headers.set(modeVersionHeader,"2");
      if((headers.get("Content-Type")||"").includes("application/json")){
        headers.delete("Content-Length");
        headers.delete("ETag");
        return Response.json(presentModes(await response.json()),{status:response.status,headers});
      }
    }
    return new Response(response.body,{status:response.status,statusText:response.statusText,headers});
  }};
}
