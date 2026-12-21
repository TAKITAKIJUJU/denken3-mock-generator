// Private build subprocess for tools.route1_release. No network or credential use.
import assert from "node:assert/strict";
import {mkdir,readFile,writeFile,access} from "node:fs/promises";
import {resolve,dirname} from "node:path";
import {pathToFileURL} from "node:url";
import {canonicalBytes,fingerprint,versions} from "./contracts.mjs";
import {originalRows} from "./v25-original-row-input.mjs";
import {originalMockReleases,buildEmpirical} from "./empirical-runtime.mjs";

const purpose="denken3-original-mock-owner-v1";
const subjects=["theory","power"];

export function learnerForm(form,subject,index){
  assert.equal(form.subject,subject);
  assert.equal(form.form_id,subject+"-original-form-"+(index+1));
  assert.equal(form.origin,"original");
  assert.equal(form.time_minutes,90);
  const theory=subject==="theory";
  const items=form.majors.map((major,i)=>{
    const elective=theory&&i>=16;
    assert.equal(major.question_number,i+1);
    assert.equal(major.elective,elective);
    assert.equal(major.source_type,"calculation");
    assert(major.parts.every(p=>p.explanation2way));
    return {...major,number:i+1,kind:major.family,choice_group:elective?"B":null};
  });
  return {subject,mode:"original",presentation:"learner",approval:false,
    schema:theory?"v25-theory-elective-exam/1":"v25-sector-set/1",
    duration_minutes:90,max_points:100,items,
    ...(theory?{selection:{group:"B",offered:[17,18],select:1}}:{})};
}

export async function manifestFor(catalog,rules,forms,profiles){
  assert.equal(profiles.length,3);
  assert.equal(forms.length,3);
  const candidates=forms.flatMap((form,i)=>form.candidates.map(candidate=>({
    ...candidate,profileIds:[profiles[i].id]
  })));
  return {purpose,catalog,subject:rules.profile.subject,rules:await fingerprint(rules),profiles,candidates};
}

// Re-read through the actual owner reader until every fixed form has been
// resolved and its row versions checked. Each profile has one candidate per slot.
export async function validateRelease({owner,config,bucket,plans}){
  const pins=originalMockReleases(owner,config.catalog,JSON.stringify(config));
  for(const [subject,{rules,forms}] of plans){
    const release=pins[subject];
    assert(release);
    const remaining=new Set(forms.map(f=>JSON.stringify(f.digests)));
    assert.equal(remaining.size,3);
    for(let seed=1;remaining.size&&seed<=64;seed++){
      const plan=await buildEmpirical({bucket,release,subject,rules,seed,label:"",originalMock:true});
      const key=JSON.stringify(plan.empirical.items);
      assert(forms.some(f=>JSON.stringify(f.digests)===key));
      remaining.delete(key);
    }
    assert.equal(remaining.size,0);
  }
}

async function main(){
  process.umask(0o077);
  for(let dir=process.cwd();;dir=dirname(dir)){
    await access(resolve(dir,".git")).then(()=>assert.fail("Git tree"),e=>assert.equal(e.code,"ENOENT"));
    if(dirname(dir)===dir)break;
  }
  let input="";
  process.stdin.setEncoding("utf8");
  for await(const chunk of process.stdin)input+=chunk;
  const {batch,owner,catalog,review}=JSON.parse(input);
  assert.equal(owner.personal?.purpose,"denken3-owner-only-v1");
  assert.equal(batch.approval,false);
  const plans=new Map(),config={schema:purpose,catalog,releases:{}};
  const dir=review?"cbt/v1":"review/packets";
  await mkdir(dir,{recursive:true});
  const save=(path,data)=>writeFile(path,data,{flag:"wx",mode:0o600});
  async function put(obj){
    const hash=await fingerprint(obj);
    await save(dir+"/"+hash,canonicalBytes(obj));
    return hash;
  }
  let rows=0;
  for(const subject of subjects){
    const rules=owner.courses.find(c=>c.mode==="D"&&c.rules.profile.subject===subject)?.rules;
    assert(rules);
    const expectedRulesSha=await fingerprint(rules);
    const forms=[];
    for(const [i,form] of batch.subjects[subject].forms.entries()){
      const doc=learnerForm(form,subject,i);
      const projected=await originalRows(doc,{courseRules:rules,expectedRulesSha});
      for(const [hash,bytes] of projected.packets){
        const packet=JSON.parse(new TextDecoder().decode(bytes));
        assert.equal(await put(packet),hash);
        rows++;
      }
      forms.push(projected);
      if(!review){
        await save("review/"+form.form_id+".json",JSON.stringify(doc));
        const candidates=[];
        for(const c of projected.candidates){
          const packet=JSON.parse(await readFile(dir+"/"+c.digest));
          assert.equal(await fingerprint(packet),c.digest);
          candidates.push({...c,versions:await versions(packet.row,rules)});
        }
        await save("review/"+form.form_id+".inventory.json",canonicalBytes({
          catalog,subject,rules:expectedRulesSha,candidates,approved:false
        }));
      }
    }
    plans.set(subject,{rules,forms});
    if(review){
      const {profiles,admission}=review[subject];
      const manifest=await put(await manifestFor(catalog,rules,forms,profiles));
      assert.equal(admission.manifest,manifest);
      assert.equal(admission.compositionCount,3);
      config.releases[subject]={manifest,admission:await put(admission),until:admission.until};
    }
  }
  assert.equal(rows,105);
  if(review){
    const bucket={async get(key){
      assert(/^cbt\/v1\/[a-f0-9]{64}$/.test(key));
      return new Blob([await readFile(key)]);
    }};
    await validateRelease({owner,config,bucket,plans});
    await save("ORIGINAL_MOCK_RELEASES.json",canonicalBytes(config));
  }
  console.log(JSON.stringify({verified:true,rows,forms:6,released:Boolean(review),objects:review?rows+4:0}));
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  main().catch(()=>{console.error("HOLD: Route 1 release");process.exitCode=1;});
}
