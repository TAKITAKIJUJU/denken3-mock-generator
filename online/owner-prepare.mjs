// Local only; no networking. This is a one-use private rehearsal pack, not a
// release. A new key is created for each build; only its public key is exported.
import {generateKeyPairSync,sign,createHash} from "node:crypto";
import {readFile,writeFile,mkdir,lstat} from "node:fs/promises";
import {resolve,join} from "node:path";
import {fileURLToPath} from "node:url";
import {execFileSync} from "node:child_process";
import assert from "node:assert/strict";
import {purpose,target,keyFor,ownerAuthorization} from "./owner-hold-entry.mjs";
import {draftPart} from "./draft-teaching.mjs";
import {summary,prepare,requireDisplay,versions,canonicalBytes,fingerprint,authorizeCatalog,allowedMember} from "./contracts.mjs";

const sha=b=>createHash("sha256").update(b).digest("hex");
const text=async p=>JSON.parse(await readFile(p,"utf8"));
const subjects=["theory","power","law"];
const names=["理論","電力","法規"];
const ids=["THX01","PWX01","LWX01"];
const rawShape=x=>text(new URL(x,import.meta.url));
const python=process.env.DENKEN3_PYTHON || "python3";

export async function ownerPack(root) {
  const mapPath=join(root,"analysis-topics.json");
  let topics=null;
  try {
    const st=await lstat(mapPath);
    assert(st.isFile() && st.size<20000);
    topics=await text(mapPath);
    assert.deepEqual(Object.keys(topics).sort(),[...subjects].sort());
  } catch(e){if(e.code!=="ENOENT")throw e;}
  const objects={},checks=[];
  const bank={schema:2,courses:[],members:{},drills:{},retained:[],enemies:[],
    ownerHold:{purpose,release:"HOLD",sources:[],topics:topics?await fingerprint(topics):null}};
  function store(v){
    const b=canonicalBytes(v),k=sha(b);
    assert(b.length<524288);
    objects["cbt/v1/"+k]=Buffer.from(b).toString("base64");
    return k;
  }
  for(const [i,subject] of subjects.entries()){
    const p=join(root,subject,"blind","paper.json"),r=join(root,subject,"opened","review.json");
    const a=JSON.parse(execFileSync(python,["-m","denken3.draft_intake","--teaching",p,r],
      {cwd:new URL("../",import.meta.url),encoding:"utf8",maxBuffer:2_000_000,stdio:["ignore","pipe","pipe"]}));
    const pb=await readFile(p),rb=await readFile(r);
    assert(a.release==="HOLD" && a.formal_rights==="not_granted" && a.formal_specialist==="not_granted");
    assert(a.paper_sha256===sha(pb) && a.review_sha256===sha(rb) && a.subject===subject && a.id===ids[i]);
    const paper=JSON.parse(pb),review=JSON.parse(rb),source={id:a.id,version:a.version,subject,paper:sha(pb),review:sha(rb)};
    bank.ownerHold.sources.push(source);
    const rules=subject==="theory" ? await rawShape("./theory-shape.json") : (await rawShape("./completion-shapes.json"))[subject];
    const day=paper.as_of??null;
    if (subject==="law") {
      assert.equal(day,"2026-04-01");
      rules.profile.legal_reference_day=day;
      rules.profile.id="owner-hold-law-2026";
      rules.profile.session="2026-08-30";
      rules.year=2026;rules.sitting="law:2026:first";
      rules.profile.paper_url="https://www.shiken.or.jp/chief/upload/20260830_ch_third_q04.pdf";
      rules.profile.answers_url="https://www.shiken.or.jp/chief/upload/20260830_ch_third_a01.pdf";
    } else assert.equal(day,null);
    if(topics)assert.deepEqual(Object.keys(topics[subject]),paper.questions.map(q=>String(q.number)));
    const course={label:names[i]+" D · "+a.id+" v"+a.version,
      note:"本人用の隔離検証。正式配信は保留中。",mode:"D",rules,keys:[],choices:[],shuffled:false};
    const pin=await fingerprint(rules);
    let mathematics=0,bases=0;
    for (const [j,q] of paper.questions.entries()) {
      const number=String(q.number);
      if(q.group)course.choices.push(j);
      const row={number,stem:q.stem,figure:q.figure||"",solution_figure:"",
        parts:q.parts.map((part,l)=>{
          const sub=q.section==="A"?"":"ab"[l],unit=number+sub,teach=a.teaching[unit];
          mathematics+=teach.mathml.length;
          if (teach.basis)bases++;
          return draftPart(part,sub,review.units[unit],teach);
        })};
      requireDisplay(row,"original",{enforceDisplay:true});
      const topic=topics?topics[subject][number]:"未分類";
      assert(typeof topic==="string" && topic.length>0 && topic.length<=60 &&
        /^[\p{L}\p{N} ・（）()／_+−＆-]+$/u.test(topic) && topic.trim()===topic);
      const meta={id:a.id+"-"+number,family:a.id+"-"+number,revision:paper.version,
        origin:{kind:"original"},topic,secondary:[],legal:subject==="law",day};
      const binding={object:store(row),meta,rules:pin,slot:number};
      const k=await fingerprint(binding);
      bank.members[k]={binding,state:"owner-hold",versions:await versions(row,rules),
        rights:"not_granted",specialist:"not_granted"};
      for(const mode of ["signed","synthetic"])assert(!allowedMember(bank.members[k],k,{mode,ok:true}));
      course.keys.push(k);
    }
    Object.assign(course,summary(course));bank.courses.push(course);
    checks.push({...source,majors:a.majors,units:a.units,mathematics,bases,figures:a.figures,
      distinctTopics:new Set(course.keys.map(k=>bank.members[k].binding.meta.topic)).size,
      displayReviewFlags:Object.keys(a.private_display_warnings).length});
  }
  // Complete local dry import: verify every member/version, not just the envelope.
  const catalog=store(bank);
  assert(!(await authorizeCatalog(bank)).ok);
  const {privateKey,publicKey}=generateKeyPairSync("ed25519");
  const pem=publicKey.export({type:"spki",format:"pem"});
  const issued=Math.floor(Date.now()/1000),expires=issued+600;
  const facts={purpose,host:target,catalog,issued,expires,sources:await fingerprint(bank.ownerHold)};
  const seal=async(state,previous,generation)=>{
    const statement={...facts,state,previous,generation};
    const signature=sign(null,canonicalBytes(statement),privateKey).toString("hex");
    const receipt={statement,signature},digest=await fingerprint(receipt);
    const row={singleton:1,generation,digest,catalog,state,expires};
    const item={[keyFor(digest)]:Buffer.from(canonicalBytes(receipt)).toString("base64")};
    return {row,receipt,item};
  };
  const first=await seal("prepared",null,1),second=await seal("revoked",first.row.digest,2);
  const auth=await ownerAuthorization(bank,pem,{receipt:first.receipt,digest:first.row.digest});
  assert(auth.ok);
  auth.admission=first.row.digest;auth.admittedPin=catalog;
  for (const c of bank.courses) await prepare(bank,c,catalog,async k=>{
    const b=Buffer.from(objects["cbt/v1/"+k],"base64");assert.equal(sha(b),k);return JSON.parse(b);
  },auth);
  const checkpoint={catalog,expires,digest:first.row.digest,revoked:second.row.digest};
  const bindings={CATALOG:catalog,EXPIRES:String(expires*1000),OWNER_HOLD_TRUST:pem,OWNER_HOLD_CHECKPOINT:JSON.stringify(checkpoint)};
  return {bindings,objects:{...objects,...first.item},rows:[first.row],
    revoke:{rows:[second.row],objects:second.item},checks,topics:bank.ownerHold.topics,
    purpose,host:target,release:"HOLD",specialist:"not_granted",rights:"not_granted"};
}
if(process.argv[1] && resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  const [flag,input,output,...rest]=process.argv.slice(2);
  assert(flag==="--owner-hold" && input && output && !rest.length,
    "Usage: node online/owner-prepare.mjs --owner-hold PRIVATE_D_ROOT NEW_PRIVATE_DIR");
  const pack=await ownerPack(resolve(input));
  await mkdir(output,{mode:0o700});
  await writeFile(join(output,"portable.json"),JSON.stringify(pack),{mode:0o600,flag:"wx"});
  console.log(JSON.stringify({release:pack.release,expires:new Date(Number(pack.bindings.EXPIRES)).toISOString(),
    objects:Object.keys(pack.objects).length,topics:pack.topics,checks:pack.checks},null,2));
}
