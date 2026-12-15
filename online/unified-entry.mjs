// Single surface over the unchanged guest/owner authority and storage routes.
// This marker is a stale-tab guard, never an authentication credential.
export const scopeHeader = "X-CBT-View-Scope";
export function unifiedHandler(delegate, hasPrivateSession) {
  return {async fetch(request, env) {
    const url = new URL(request.url);
    const sameOrigin = url.origin === "https://" + env.HOST;
    const api = sameOrigin && url.pathname.startsWith("/api/");
    const requested = request.headers.get(scopeHeader);
    const scope = api ? await hasPrivateSession(request, env) ? "entitled" : "public" : null;
    let response;
    if (api && requested !== null && requested !== scope) {
      response = Response.json({reasonCode:"view_scope_changed",
        error:"利用できる教材の範囲が変わりました。このページを開き直してください。"},
      {status:409});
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
    const names = api ? ["Cookie",scopeHeader] : ["Cookie"];
    for (const name of names)
      if(!vary.includes("*")&&!vary.some(x=>x.toLowerCase()===name.toLowerCase()))vary.push(name);
    headers.set("Vary", vary.join(", "));
    if (api) headers.set(scopeHeader, scope);
    return new Response(response.body,{status:response.status,statusText:response.statusText,headers});
  }};
}
