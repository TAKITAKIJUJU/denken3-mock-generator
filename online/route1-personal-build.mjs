// Offline only. An explicit owner grant is not an independent editorial admission.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {access,mkdir,readFile,writeFile} from "node:fs/promises";
import {dirname,resolve} from "node:path";
import {pathToFileURL} from "node:url";
import {canonicalBytes,fingerprint} from "./contracts.mjs";
import {originalRows} from "./v25-original-row-input.mjs";
import {learnerForm} from "./route1-release.mjs";
import {ownerNaturalMockReleases,readOwnerNaturalForm} from "./owner-natural.mjs";

const purpose="denken3-route1-personal-release-v1";
const hash=/^[a-f0-9]{64}$/;
export function assertInputs({scope,batch,catalog,zipSha256,until,owner}){
  assert.equal(scope,"owner-personal-only");
  assert.equal(batch.approval,false);
  assert.equal(batch.route,"route1_original_only");
  assert.equal(batch.origin,"original");
  assert.deepEqual(Object.keys(batch.subjects).sort(),["power","theory"]);
  assert.equal(owner.personal?.purpose,"denken3-owner-only-v1");
  assert(hash.test(zipSha256)&&hash.test(catalog)&&Number.isSafeInteger(until)&&until>Math.floor(Date.now()/1000));
}

async function main(){
  process.umask(0o077);
  for(let dir=process.cwd();;dir=dirname(dir)){
    await access(resolve(dir,".git")).then(()=>assert.fail("git tree"),e=>assert.equal(e.code,"ENOENT"));
    if(dirname(dir)===dir)break;
  }
  let input=""; process.stdin.setEncoding("utf8");
  for await(const chunk of process.stdin) input+=chunk;
  const payload=JSON.parse(input);
  assertInputs(payload);
  const {batch,catalog,zipSha256,owner,until,scope}=payload;
  const releases={},plans=[],dir="cbt/route1-owner/v1";
  await mkdir(dir,{recursive:true,mode:0o700});
  const objects=new Set();
  const save=(path,bytes)=>writeFile(path,bytes,{flag:"wx",mode:0o600});
  const put=async obj=>{
    const bytes=canonicalBytes(obj),digest=createHash("sha256").update(bytes).digest("hex");
    assert(!objects.has(digest),"unexpected duplicate object");
    await save(dir+"/"+digest,bytes);
    objects.add(digest);
    return digest;
  };
  let parts=0;
  for(const subject of ["theory","power"]){
    const rules=owner.courses.find(c=>c.mode==="D"&&c.rules?.profile?.subject===subject)?.rules;
    assert(rules);
    const rulesPin=await fingerprint(rules),common={purpose,catalog,subject,rules:rulesPin,zipSha256},forms=[];
    for(const [i,form] of batch.subjects[subject].forms.entries()){
      const projected=await originalRows(learnerForm(form,subject,i),{courseRules:rules,expectedRulesSha:rulesPin});
      for(const [key,bytes] of projected.packets){
        const obj=JSON.parse(new TextDecoder().decode(bytes));
        assert(obj.row.parts.every(p=>p.explanation2way));
        parts+=obj.row.parts.length;
        assert.equal(await put(obj),key);
      }
      forms.push({id:form.form_id,digests:projected.digests});
    }
    assert.equal(forms.length,3);
    const manifest=await put({...common,forms});
    const admission=await put({...common,scope,independentEditorialApproval:false,manifest,until});
    releases[subject]={manifest,admission,until,forms:forms.length};
    plans.push({subject,rules,forms});
  }
  const config={schema:purpose,catalog,zipSha256,releases};
  const pins=ownerNaturalMockReleases(owner,catalog,JSON.stringify(config));
  const load=async digest=>{
    assert(hash.test(digest));
    const bytes=await readFile(dir+"/"+digest);
    assert.equal(createHash("sha256").update(bytes).digest("hex"),digest);
    return JSON.parse(bytes);
  };
  for(const {subject,rules,forms} of plans){
    for(const [index,form] of forms.entries()){
      const result=await readOwnerNaturalForm({load,release:pins[subject],subject,rules,form:index+1});
      assert.deepEqual(result.digests,form.digests);
      assert.equal(result.rows.length,form.digests.length);
      assert(result.rows.every(({row})=>row.parts.every(p=>p.explanation2way)));
    }
  }
  assert.equal(parts,126);
  assert.equal(objects.size,109);
  await save("OWNER_NATURAL_MOCK_RELEASES.json",canonicalBytes(config));
  console.log(JSON.stringify({forms:6,parts,objects:objects.size,independentEditorialApproval:false}));
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  main().catch(()=>{console.error("HOLD: owner-only packaging");process.exitCode=1;});
}
