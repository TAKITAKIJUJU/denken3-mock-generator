// Offline projection only. This tool never registers or uploads a release.
// The caller must verify the private review record and source bytes first.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {access,mkdir,readFile,realpath,rename,rm,writeFile} from "node:fs/promises";
import {basename,dirname,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {originalRows} from "./v25-original-row-input.mjs";
import {ownerNaturalV26Releases,ownerNaturalV26Rules,readOwnerNaturalV26Form} from "./owner-natural.mjs";

const purpose="denken3-v26-personal-release-v1";
const prefix="cbt/v26-owner/v1/";
const scope="owner-personal-only";
const digest=s=>typeof s==="string"&&/^[0-9a-f]{64}$/.test(s)&&!/^0+$/.test(s);
const hash=bytes=>createHash("sha256").update(bytes).digest("hex");

function learnerForm(form,subject){
  assert(form?.schema==="natural-mock/v2.6"&&form.subject===subject&&form.origin==="original"&&form.approval===false);
  assert(form.status==="audit_pending","HOLD_WRONG_REVIEW_STAGE");
  const theory=subject==="theory",law=subject==="law";
  assert.equal(form.time_minutes,law?65:90);
  assert.equal(form.majors.length,theory?18:law?13:17);
  for(const [i,major] of form.majors.entries()){
    assert.equal(major.question_number,i+1);
    assert.equal(major.elective,theory&&i>=16);
    assert(major.parts.every(p=>p.explanation2way&&p.gates_passed===true),"HOLD_EXPLANATION_2WAY");
  }
  if(!law){
    const series=theory?["transient","coil_energy","capacitor_charge"]:["sending","hydro_output","copper_loss"];
    const matches=form.majors.filter(m=>m.section==="A"&&m.source_type==="calculation"&&series.includes(m.family));
    assert.equal(matches.length,1,"HOLD_NEW_READING_AND_COMPARISON");
    const [compare]=matches;
    assert(compare?.parts[0]?.svg&&compare.parts[0].choices.every(x=>x.text.startsWith("（ア）")&&x.text.includes("（イ）")),
      "HOLD_NEW_READING_AND_COMPARISON");
  }
  if(law)assert.equal(form.as_of,"2026-04-01");
  return {
    subject,mode:"original",presentation:"learner",approval:false,explanationPolicy:"explanation-2way/v1",
    schema:theory?"v25-theory-elective-exam/1":"v25-sector-set/1",
    duration_minutes:form.time_minutes,max_points:100,
    ...(theory?{selection:{group:"B",offered:[17,18],select:1}}:{}),
    ...(law?{law_date:form.as_of}:{}),
    items:form.majors.map((major,i)=>({...major,number:i+1,kind:major.family,
      choice_group:theory&&i>=16?"B":null})),
  };
}

// Require the caller to pin the exact reviewed UTF-8 source file and provide
// an explicit owner-only grant. A pack is not independent editorial approval.
export async function buildV26OwnerPack({ownerBytes,catalog,source,review,until}){
  assert(digest(catalog)&&hash(ownerBytes)===catalog,"HOLD_CATALOG_PIN");
  const owner=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(ownerBytes));
  assert(owner?.personal?.purpose==="denken3-owner-only-v1");
  const zipSha256=hash(source);
  assert(review?.scope===scope&&review.sourceSha256===zipSha256,
    "HOLD_OWNER_REVIEW_PIN");
  assert(Number.isSafeInteger(until)&&until>Math.floor(Date.now()/1000),"HOLD_GRANT_EXPIRY");
  const batch=JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(source));
  assert(batch&&typeof batch==="object"&&!Array.isArray(batch));
  const names=Object.keys(batch);
  assert(names.length>0&&names.every(s=>["law","power","theory"].includes(s)));
  const replacement=review.replacesRoute1??[];
  assert(Array.isArray(replacement)&&new Set(replacement).size===replacement.length&&
    replacement.every(s=>s!=="law"&&names.includes(s)),"HOLD_REPLACEMENT_SCOPE");
  const objects=new Map(),releases={};
  const put=async packet=>{
    const bytes=canonicalBytes(packet),key=hash(bytes);
    assert(!objects.has(key),"HOLD_DUPLICATE_PACKET");
    objects.set(key,bytes);
    return key;
  };
  for(const subject of names.sort()){
    const rules=ownerNaturalV26Rules(owner,subject);
    assert(rules&&Array.isArray(batch[subject])&&batch[subject].length>=1&&batch[subject].length<=12);
    const rulePin=await fingerprint(rules),forms=[],used=new Set();
    for(const [index,form] of batch[subject].entries()){
      const doc=learnerForm(form,subject),digests=[];
      for(const m of form.majors){
        assert(!used.has(m.family),"HOLD_REUSED_FAMILY");
        used.add(m.family);
      }
      const {packets,digests:ordered}=await originalRows(doc,{courseRules:rules,expectedRulesSha:rulePin});
      for(const [i,key] of ordered.entries()){
        const packet=JSON.parse(new TextDecoder().decode(packets.get(key)));
        if(subject==="law"&&doc.items[i].evidence)packet.meta.evidence=doc.items[i].evidence;
        digests.push(await put(packet));
      }
      forms.push({id:subject+"-v26-form-"+(index+1),digests});
    }
    const common={purpose,catalog,subject,rules:rulePin,zipSha256};
    const manifest=await put({...common,forms});
    const replace=replacement.includes(subject)?{replacesRoute1:true}:{};
    const admission=await put({...common,scope,independentEditorialApproval:false,manifest,until,...replace});
    releases[subject]={manifest,admission,until,forms:forms.length,...replace};
  }
  const config={schema:purpose,catalog,zipSha256,releases};
  const pins=ownerNaturalV26Releases(owner,catalog,JSON.stringify(config));
  assert.deepEqual(Object.keys(pins).sort(),names);
  const load=async key=>JSON.parse(new TextDecoder().decode(objects.get(key)));
  for(const subject of names){
    for(let i=1;i<=pins[subject].forms;i++){
      await readOwnerNaturalV26Form({load,release:pins[subject],subject,
        rules:ownerNaturalV26Rules(owner,subject),form:i+(subject==="law"?0:3)});
    }
  }
  return {config,objects};
}

// Admit the original first sitting for history only after a byte-for-byte
// match of every row. Worker load still checks each frozen digest and order.
export async function retainFirst(pack,owner,previous,load){
  const catalog=pack.config.catalog;
  const old=ownerNaturalV26Releases(owner,catalog,JSON.stringify(previous));
  assert.deepEqual(Object.keys(old).sort(),["law","power","theory"]);
  for(const [subject,release] of Object.entries(old)){
    const next=pack.config.releases[subject];
    assert(release.forms===1&&next&&release.replacesRoute1===next.replacesRoute1);
    const {digests}=await readOwnerNaturalV26Form({release,load,subject,
      rules:ownerNaturalV26Rules(owner,subject),form:subject==="law"?1:4});
    const manifest=JSON.parse(Buffer.from(pack.objects.get(next.manifest)));
    assert.deepEqual(manifest.forms[0].digests,digests);
    next.resume={manifest:release.manifest,admission:release.admission,until:release.until};
  }
  assert.equal(Object.keys(ownerNaturalV26Releases(owner,catalog,JSON.stringify(pack.config))).length,3);
}

async function main(){
  process.umask(0o077);
  const [catalogPath,batchPath,reviewPath,untilRaw,out,previous]=process.argv.slice(2);
  assert(catalogPath&&batchPath&&reviewPath&&out);
  const parent=await realpath(dirname(resolve(out))),dest=resolve(parent,basename(resolve(out)));
  for(let dir=parent;;dir=dirname(dir)){
    await access(resolve(dir,".git")).then(()=>assert.fail("Git tree"),e=>assert.equal(e.code,"ENOENT"));
    if(dirname(dir)===dir)break;
  }
  await access(dest).then(()=>assert.fail("destination exists"),e=>assert.equal(e.code,"ENOENT"));
  const ownerBytes=await readFile(catalogPath),source=await readFile(batchPath);
  const review=JSON.parse(await readFile(reviewPath,"utf8"));
  const pack=await buildV26OwnerPack({ownerBytes,catalog:hash(ownerBytes),source,review,until:Number(untilRaw)});
  if(previous||review.previousSha256){
    const raw=await readFile(resolve(previous,"OWNER_NATURAL_V26_RELEASES.json"));
    assert(hash(raw)===review.previousSha256);
    await retainFirst(pack,JSON.parse(ownerBytes),JSON.parse(raw),async k=>{
      const bytes=await readFile(resolve(previous,prefix,k));
      assert(hash(bytes)===k);
      return JSON.parse(bytes);
    });
  }
  const tmp=await (await import("node:fs/promises")).mkdtemp(resolve(parent,".v26-pack-"));
  try{
    const storage=resolve(tmp,prefix);
    await mkdir(storage,{recursive:true,mode:0o700});
    for(const [key,bytes] of pack.objects){
      const path=resolve(storage,key);
      await writeFile(path,bytes,{flag:"wx",mode:0o600});
      assert.equal(hash(await readFile(path)),key,"HOLD_OBJECT_READBACK");
    }
    await writeFile(resolve(tmp,"OWNER_NATURAL_V26_RELEASES.json"),canonicalBytes(pack.config),{flag:"wx",mode:0o600});
    await rename(tmp,dest);
  }catch(e){
    await rm(tmp,{force:true,recursive:true}); throw e;
  }
  console.log(JSON.stringify({forms:Object.fromEntries(Object.entries(pack.config.releases).map(([s,r])=>[s,r.forms])),
    objects:pack.objects.size,independentEditorialApproval:false}));
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  main().catch(()=>{console.error("HOLD: v2.6 owner-only packaging");process.exitCode=1;});
}
