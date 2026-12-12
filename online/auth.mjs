const decode = s => Uint8Array.from(atob(s.replaceAll("-", "+").replaceAll("_", "/")), c => c.charCodeAt(0));
const json = s => JSON.parse(new TextDecoder().decode(decode(s)));

export async function owner(request, env, getKeys) {
  const token = request.headers.get("Cf-Access-Jwt-Assertion");
  if (!token || token.length > 8192 || !/^[a-z0-9-]+\.cloudflareaccess\.com$/.test(env.ACCESS_TEAM)
      || !env.ACCESS_AUD || !env.OWNER_EMAIL) return false;
  try {
    const parts = token.split(".");
    if (parts.length !== 3 || parts.some(s => !/^[\w-]+$/.test(s))) return false;
    const [header, claims, sig] = parts;
    const {alg, kid} = json(header);
    const {iss, aud, exp, nbf, email, type} = json(claims);
    const now = Math.floor(Date.now() / 1000);
    const issuer = "https://" + env.ACCESS_TEAM;
    if (alg !== "RS256" || typeof kid !== "string" || iss !== issuer || type !== "app"
        || !Array.isArray(aud) || !aud.includes(env.ACCESS_AUD) || !Number.isInteger(exp) || exp <= now
        || (nbf !== undefined && (!Number.isInteger(nbf) || nbf > now))
        || typeof email !== "string" || email.toLowerCase() !== env.OWNER_EMAIL.toLowerCase()) return false;
    const keys = await getKeys(issuer + "/cdn-cgi/access/certs");
    const jwk = keys.find(k => k.kid === kid && k.kty === "RSA");
    if (!jwk) return false;
    const key = await crypto.subtle.importKey("jwk", jwk, {name:"RSASSA-PKCS1-v1_5", hash:"SHA-256"}, false, ["verify"]);
    return await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, decode(sig),
      new TextEncoder().encode(header + "." + claims));
  } catch {
    return false;
  }
}
