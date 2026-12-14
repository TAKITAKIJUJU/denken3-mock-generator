// Build only in a private workspace. No networking, signing or deployment.
import {createHash} from "node:crypto";
import {writeFile,mkdir} from "node:fs/promises";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import assert from "node:assert/strict";
import {ownerPack} from "./owner-prepare.mjs";
import {authorizePersonal} from "./personal-entry.mjs";
import {canonicalBytes,prepare,summary} from "./contracts.mjs";
import {validatePoolStructure} from "./assembly.mjs";
const sha=b=>createHash("sha256").update(b).digest("hex");
const prefix="cbt/v1/";

export async function personalPack(originals,{official=null,variants=null}={}){
  const old=await ownerPack(originals);
  const objects=new Map();
  const store=v=>{
    const bytes=Buffer.from(canonicalBytes(v)),k=sha(bytes);
    assert(bytes.length<524288,"question object limit");
    objects.set(k,bytes);return k;
  };
  const fromOld=k=>{
    const b=Buffer.from(old.objects[prefix+k],"base64");assert.equal(sha(b),k);return b;
  };
  const bank=JSON.parse(fromOld(old.bindings.CATALOG));
  delete bank.ownerHold;
  bank.personal={purpose:"denken3-owner-only-v1",revision:1};
  bank.pools=[];
  for(const m of Object.values(bank.members)) {
    m.state="owner-personal";m.scope="private-original";
    const k=m.binding.object; objects.set(k,fromOld(k));
  }
  for(const c of bank.courses)c.note="本人用の監査済み先行D（固定版）。人による本試験難度の同等性は未測定。";
  if(official)await (await import("./official-written.mjs")).addOfficial(bank,store,official);
  if(variants)await (await import("./personal-variant.mjs")).addVariants(bank,store,variants);
  const auth=await authorizePersonal(bank);assert(auth.ok);
  // Cache the already audited, fixed C/D input rows as one pinned object
  // per course. This is not a generated mock. It saves up to 17/5 waves of
  // object requests at each generation click, without any new problems yet.
  bank.personal.templates={};
  for(const course of bank.courses){
    Object.assign(course,summary(course));
    if(!["C","D"].includes(course.mode))continue;
    const key=course.mode+":"+course.rules.profile.subject;
    assert(!Object.hasOwn(bank.personal.templates,key));
    bank.personal.templates[key]=store({rows:course.keys.map(k=>JSON.parse(objects.get(bank.members[k].binding.object)))});
  }
  const bytes=Buffer.from(canonicalBytes(bank)),pin=sha(bytes);
  assert(bytes.length<4*1024*1024);
  objects.set(pin,bytes);
  const load=async k=>{
    const b=objects.get(k);assert(b&&sha(b)===k);
    return JSON.parse(b);
  };
  for(const course of bank.courses)await prepare(bank,course,pin,load,auth);
  for(const p of bank.pools)validatePoolStructure(p,auth);
  assert.equal(sha(canonicalBytes(bank)),pin,"course summary was not sealed before validation");
  return {pin,bank,objects};
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const [originals,out,official,variants,...extra]=process.argv.slice(2);
  assert(originals&&out&&!extra.length,"usage: node online/personal-prepare.mjs ORIGINALS OUTPUT [OFFICIAL_ROOT|-] [VARIANTS_ROOT|-]");
  const pack=await personalPack(resolve(originals),{official:official&&official!=="-"?resolve(official):null,
    variants:variants&&variants!=="-"?resolve(variants):null});
  await mkdir(out,{mode:0o700});
  await mkdir(join(out,"objects"),{mode:0o700});
  for(const [k,b] of pack.objects)await writeFile(join(out,"objects",k),b,{mode:0o600,flag:"wx"});
  await writeFile(join(out,"catalog.sha256"),pack.pin+"\n",{mode:0o600,flag:"wx"});
  console.log(JSON.stringify({pin:pack.pin,objects:pack.objects.size,bytes:[...pack.objects.values()].reduce((a,b)=>a+b.length,0),
    courses:pack.bank.courses.map(c=>[c.rules.profile.subject,c.mode,c.count]),pools:pack.bank.pools.map(p=>[p.subject,p.mode,p.keys.length])},null,2));
}
