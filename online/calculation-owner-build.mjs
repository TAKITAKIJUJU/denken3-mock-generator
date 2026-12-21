// Offline only. Inputs and output are private. Never print exception payloads.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash} from "node:crypto";
import {access,mkdir,mkdtemp,readFile,realpath,rename,rm,writeFile} from "node:fs/promises";
import {basename,dirname,resolve} from "node:path";
import {fileURLToPath,pathToFileURL} from "node:url";
import {canonicalBytes,projectTwoWay,inspectDisplayLabels} from "./contracts.mjs";
import {practiceVariant as schema,practicePrefix,practiceRegistry,readPractice} from "./owner-natural.mjs";

const hash=b=>createHash("sha256").update(b).digest("hex");
const scope="owner-personal-only";
const parse=b=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(b));
const unique=a=>new Set(a).size===a.length;

function expand(d){
  if(d.schema==="v25-theory-practice-expansion-bundle/1")return Object.values(d.sets).flatMap(expand);
  if(d.compilation){
    assert(["denken3-theory-bank-review/1","local-theory-expanded-c/1"].includes(d.schema_version)&&
      d.presentation==="learner"&&d.compilation.status==="PASS"&&(!d.subject||d.subject==="theory")&&
      (!d.mode||d.mode==="practice"));
    const map=new Map(d.items.map(p=>[p.id,p]));
    assert(map.size===d.items.length);
    return Object.entries(d.compilation.sets).map(([domain,ids])=>({subject:"theory",domain,items:ids.map(id=>map.get(id))}));
  }
  assert(d.mode==="practice");
  if(d.subject==="theory"){
    assert(d.schema==="v25-theory-practice-expansion/1"&&d.max_points===25);
    return [d];
  }
  assert(d.schema==="v25-sector-set/1"&&d.presentation==="learner"&&d.approval==="isolated_only"&&
    d.law_date===(d.subject==="law"?"2026-04-01":null)&&d.max_points===(d.subject==="law"?30:25));
  return [{...d,domain:d.field}];
}

function packet({subject,domain,items},catalog,sourceSha256){
  const law=subject==="law",day=law?"2026-04-01":null;
  assert(items.length===5);
  const rows=items.map((g,i)=>{
    const theory=subject==="theory",p=theory?g:g.parts[0];
    assert(theory||g.section==="A"&&g.number===i+1&&g.source_type==="calculation"&&g.parts.length===1);
    assert(typeof g.kind==="string"&&g.kind.trim()&&!/(?:回路型|条件|問い)\s*[:：]/u.test(p.stem));
    assert(g.domain===domain&&p.domain===domain&&p.gates_passed===true&&p.status==="candidate"&&!p.knowledge);
    const points=law?6:5;
    assert((theory&&p.points===undefined)||p.points===points);
    const report=inspectDisplayLabels(p.choices.map(c=>c.text),"D");
    assert(report.errors.every(e=>e==="E_NUMERIC_ORDER"));
    const ordered=report.errors.length?report.permutation.map(j=>p.choices[j]):p.choices;
    const correct=ordered.findIndex(c=>c.id===p.answer_id)+1;
    const part={number:"",prompt:"最も適切なものを一つ選べ。",points,correct,columns:[],formula:"",
      lines:p.steps,choices:ordered.map(({id,text})=>({id,text,cells:[],math:""})),
      rationales:ordered.map(c=>c.id===p.answer_id?"独立計算と表示値が一致する。":p.distractor_reasons[c.id]),
      ...projectTwoWay(p,{required:true,ordered,expectedKind:"calculation"})};
    return {row:{number:String(i+1),stem:p.stem,figure:p.svg||"",solution_figure:"",parts:[part]},
      meta:{id:g.id,family:theory?g.kind+":"+p.target:g.kind,topic:domain,secondary:[],origin:{kind:"original"},revision:1,legal:law,day}};
  });
  assert(unique(rows.map(x=>x.row.stem)));
  return {schema,catalog,subject,domain,day,sourceSha256,rows};
}

export async function verifyPractice(config,load){
  const registry=practiceRegistry({personal:{purpose:"denken3-owner-only-v1"}},config.catalog,config);
  assert(registry.size&&["law","power","theory"].every(s=>config.sets.some(x=>x.subject===s)));
  const ids=[],stems=[];
  for(const set of registry.values()){
    const {plan,rows}=await readPractice(set,async key=>{
      const bytes=await load(key);
      assert(bytes.length<=524288&&hash(bytes)===key);
      return parse(bytes);
    });
    stems.push(...rows.map(r=>r.stem.normalize("NFKC").replace(/\s/g,"")));
    ids.push(...plan.entries.map(e=>e.id));
  }
  assert(unique(ids)&&unique(stems));
}

export async function buildPractice(ownerBytes,source,review,base=null){
  const catalog=hash(ownerBytes),sourceSha256=hash(source);
  assert(parse(ownerBytes).personal?.purpose==="denken3-owner-only-v1"&&review.scope===scope&&
    review.catalog===catalog&&review.sourceSha256===sourceSha256);
  const docs=parse(source).flatMap(expand);
  assert(docs.length>0&&docs.length<=48);
  const prepared=parse(execFileSync(process.env.PYTHON||"python",["-m","tools.calculation_sets"],{
    cwd:fileURLToPath(new URL("../",import.meta.url)),input:JSON.stringify(docs),maxBuffer:64*1024*1024,stdio:"pipe"}));
  const objects=new Map();
  const sets=prepared.map(d=>{
    const bytes=canonicalBytes(packet(d,catalog,sourceSha256)),key=hash(bytes);
    objects.set(key,bytes);
    return {subject:d.subject,domain:d.domain,key};
  });
  if(base){
    // Reproduce all four fixed sets from the trusted recipes, independent of the grant.
    const reference=parse(execFileSync(process.env.PYTHON||"python",["-c",
      "import json; from tools.calculation_extension import extension; print(json.dumps(extension()))"],
      {cwd:fileURLToPath(new URL("../",import.meta.url)),stdio:"pipe"}));
    assert(hash(canonicalBytes(parse(source)))===hash(canonicalBytes(reference)),"HOLD_CALCULATION_MISMATCH");
    const prior=parse(base.raw);
    assert(hash(base.raw)===base.pin&&base.pin===review.baseSha256&&prior.catalog===catalog&&
      prior.until===review.until&&prior.sets.length===5);
    await verifyPractice(prior,base.load);
    const pattern=arr=>arr.map(s=>s.subject).sort().join(",");
    assert(pattern(prior.sets)==="law,power,theory,theory,theory");
    assert(pattern(sets)==="law,law,power,power"&&unique([...prior.sets,...sets].map(s=>s.subject+"/"+s.domain)));
    const expected=["law/demand_control","law/facility_efficiency","power/substation","power/transmission"];
    assert.deepEqual(sets.map(s=>s.subject+"/"+s.domain).sort(),expected);
    for(const {key} of prior.sets)objects.set(key,await base.load(key));
    sets.unshift(...prior.sets.map(set=>({sourceSha256:prior.sourceSha256,...set})));
  }
  const config={schema,catalog,scope,sourceSha256,sets,until:review.until};
  await verifyPractice(config,key=>objects.get(key));
  return {config,objects};
}

async function main([op,...args]){
  process.umask(0o077);
  if(op==="verify"){
    const [dir,pin]=args;
    const data=await readFile(resolve(dir,"practice.json"));
    assert(hash(data)===pin);
    const config=parse(data);
    await verifyPractice(config,k=>readFile(resolve(dir,practicePrefix,k)));
    console.log("PASS",config.sets.length);
    return;
  }
  assert(op==="build"&&args.length===4||op==="append"&&args.length===6);
  const [owner,source,grant,out,dir,pin]=args;
  const parent=await realpath(dirname(resolve(out))),dest=resolve(parent,basename(resolve(out)));
  const absent=p=>access(p).then(()=>assert.fail(),e=>assert.equal(e.code,"ENOENT"));
  for(let d=parent;;d=dirname(d)){
    await absent(resolve(d,".git"));
    if(d===dirname(d))break;
  }
  await absent(dest);
  const base=op==="append"?{raw:await readFile(resolve(dir,"practice.json")),pin,
    load:k=>readFile(resolve(dir,practicePrefix,k))}:null;
  const {config,objects}=await buildPractice(await readFile(owner),await readFile(source),parse(await readFile(grant)),base);
  const tmp=await mkdtemp(resolve(parent,".practice-"));
  try{
    await mkdir(resolve(tmp,practicePrefix),{recursive:true});
    for(const [key,b] of objects)await writeFile(resolve(tmp,practicePrefix,key),b,{flag:"wx"});
    const bytes=canonicalBytes(config);
    await writeFile(resolve(tmp,"practice.json"),bytes,{flag:"wx"});
    await verifyPractice(config,k=>readFile(resolve(tmp,practicePrefix,k)));
    await rename(tmp,dest);
    console.log("PASS",objects.size,hash(bytes));
  }catch(e){await rm(tmp,{recursive:true,force:true});throw e;}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)
  main(process.argv.slice(2)).catch(()=>{console.error("HOLD calculation pack");process.exitCode=1;});
