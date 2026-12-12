/** Private deploy, after Zero Trust onboarding and confirmation of free plan. */
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {fixture} from "./synthetic.mjs";

const host = "cbt.tshr-admin.com";
const name = "denken3-cbt";
const database = "denken3-cbt-history";
const bucket = "denken3-private";
const root = new URL("./",import.meta.url);
const read = file => readFile(new URL(file,root),"utf8");
const [mode, dir] = process.argv.slice(2);
const {CF_DEPLOY_TOKEN, CF_ACCOUNT_ID, CBT_OWNER_EMAIL, CBT_FREE_CONFIRMED, CBT_LIVE_SMOKE_VERIFIED} = process.env;
if (!["synthetic","promote"].includes(mode) || !dir || !CF_DEPLOY_TOKEN
    || !/^[0-9a-f]{32}$/.test(CF_ACCOUNT_ID || "") || !CBT_OWNER_EMAIL || CBT_FREE_CONFIRMED !== "true"
    || (mode === "promote" && CBT_LIVE_SMOKE_VERIFIED !== "true"))
  throw new Error("Missing deployment prerequisites. See the private operations guide.");

const account = "/accounts/" + CF_ACCOUNT_ID;
async function api(path, {method="GET",body, raw=false, allowed=[]} = {}) {
  const headers = {Authorization:"Bearer "+CF_DEPLOY_TOKEN};
  if (body && !(body instanceof FormData))
    headers["Content-Type"] = raw ? "application/octet-stream" : "application/json";
  const response = await fetch("https://api.cloudflare.com/client/v4"+path,{
    method,headers,body:body === undefined || raw || body instanceof FormData ? body : JSON.stringify(body),
    redirect:"error",
  });
  if (allowed.includes(response.status)) return null;
  if (!response.ok) throw new Error(`${method} ${path.replace(CF_ACCOUNT_ID,"[account]")} returned ${response.status}`);
  if (raw && method === "GET") return Buffer.from(await response.arrayBuffer());
  const envelope = await response.json();
  if (!envelope.success) throw new Error("Cloudflare rejected a deployment operation");
  return envelope.result;
}

const zone = (await api("/zones?name=tshr-admin.com")).find(z => z.account.id===CF_ACCOUNT_ID && z.status==="active");
if (!zone) throw new Error("Dedicated zone missing from selected account.");
const organization = await api(account+"/access/organizations");
const apps = (await api(account+"/access/apps?per_page=100")).filter(app => app.domain === host);
if (apps.length !== 1 || apps[0].type !== "self_hosted" || !apps[0].aud
    || (apps[0].destinations || []).some(d => d.uri !== host))
  throw new Error("Set up the exact hostname Access application first.");
const policies = await api(account+"/access/apps/"+apps[0].id+"/policies");
if (policies.length !== 1 || policies[0].decision !== "allow"
    || policies[0].include?.length !== 1
    || policies[0].include[0].email?.email?.toLowerCase() !== CBT_OWNER_EMAIL.toLowerCase())
  throw new Error("Access must allow exactly the CBT owner.");
const authDomain = organization.auth_domain;
if (typeof authDomain !== "string") throw new Error("Access team domain unavailable.");
const team = new URL(authDomain.startsWith("https://") ? authDomain : "https://"+authDomain).hostname;
if (!team.endsWith(".cloudflareaccess.com")) throw new Error("Incorrect Access team domain.");
const domains = await api(account+"/workers/domains?hostname="+host);
if (domains.some(d=>d.hostname===host && d.service!==name)) throw new Error("CBT hostname is occupied.");
const connected = domains.some(d=>d.hostname===host && d.service===name);
if (mode==="promote" && !connected) throw new Error("Validate the live synthetic deployment first.");
const dns = await api("/zones/"+zone.id+"/dns_records?name="+host);
if (!connected && dns.length) throw new Error("CBT DNS already exists.");
const storage = account+"/r2/buckets/"+bucket;
const r2dev = await api(storage+"/domains/managed");
const custom = await api(storage+"/domains/custom");
const customDomains = custom.domains ?? custom;
if (r2dev.enabled !== false || !Array.isArray(customDomains) || customDomains.length)
  throw new Error("R2 must stay private.");

const page = await readFile(join(dir,"index.html"),"utf8");
const csp = await readFile(join(dir,"csp.txt"),"utf8");
if (page.includes('id="offline"') || !csp.includes("connect-src 'self'")) throw new Error("Provide the keyless online shell.");
const catalog = mode === "synthetic" ? await fixture(dir) : (await readFile(join(dir,"catalog.sha256"),"utf8")).trim();
if (!/^[0-9a-f]{64}$/.test(catalog)) throw new Error("Invalid catalog hash.");
const manifest = JSON.parse(await readFile(join(dir,"objects",catalog),"utf8"));
if (connected && mode === "synthetic") {
  const settings = await api(account+"/workers/scripts/"+name+"/settings");
  if (settings.bindings?.find(b=>b.name==="CATALOG")?.text !== catalog)
    throw new Error("The hostname already has a different teaching edition.");
}
const files = new Set([catalog,...Object.values(manifest.members).map(q=>q.object)]);
if (files.size > 1000 || ![...files].every(k=>/^[0-9a-f]{64}$/.test(k)))
  throw new Error("Invalid object set.");
for (const key of files) {
  const bytes = await readFile(join(dir,"objects",key));
  if (createHash("sha256").update(bytes).digest("hex") !== key) throw new Error("R2 input hash mismatch.");
  const path = storage+"/objects/"+encodeURIComponent("cbt/v1/"+key);
  const old = await api(path,{raw:true,allowed:[404]});
  if (old && !bytes.equals(old)) throw new Error("Existing object content mismatch.");
  if (!old) await api(path,{method:"PUT",body:bytes,raw:true});
}
let db = (await api(account+"/d1/database?name="+database)).find(d=>d.name===database);
if (!db) db = await api(account+"/d1/database",{method:"POST",body:{name:database}});
const query = account+"/d1/database/"+db.uuid+"/query";
const records = await api(query,{method:"POST",body:{sql:"SELECT name FROM sqlite_master WHERE name IN ('attempts','exposures')"}});
const count = records[0].results.length;
if (count===0) await api(query,{method:"POST",body:{sql:await read("migrations/0001_attempts.sql")}});
else if (count!==2) throw new Error("Incomplete database migration.");

const scripts = account+"/workers/scripts/"+name;
const form = new FormData();
const plain = {HOST:host,CATALOG:catalog,ACCESS_TEAM:team,ACCESS_AUD:apps[0].aud};
const bindings = [
  {type:"d1",name:"DB",id:db.uuid},
  {type:"r2_bucket",name:"BANK",bucket_name:bucket},
  ...Object.entries(plain).map(([name,text])=>({type:"plain_text",name,text})),
  {type:"secret_text",name:"OWNER_EMAIL",text:CBT_OWNER_EMAIL},
];
form.append("metadata",new Blob([JSON.stringify({main_module:"entry.mjs",
  compatibility_date:"2026-07-30",bindings,observability:{enabled:false}})],{type:"application/json"}));
for (const file of ["auth.mjs","worker.mjs"])
  form.append(file,new Blob([await read(file)],{type:"application/javascript+module"}),file);
form.append("entry.mjs",new Blob([`import {handler} from "./worker.mjs";
export default handler(${JSON.stringify(page)},${JSON.stringify(csp)});`],{type:"application/javascript+module"}),"entry.mjs");
await api(scripts,{method:"PUT",body:form});
await api(scripts+"/subdomain",{method:"POST",body:{enabled:false,previews_enabled:false}});
if (!connected) await api(account+"/workers/domains",{method:"PUT",body:{hostname:host,zone_id:zone.id,service:name}});
for (const path of ["/","/api/courses","/cbt/v1/"+catalog]) {
  const status = await fetch("https://"+host+path,{redirect:"manual"});
  if (![302,303,307,401,403].includes(status.status))
    throw new Error("Live unauthenticated request was not confirmed blocked.");
}
console.log("Deploy completed. Verify the owner sign-in and full synthetic flow on the exact hostname.");
