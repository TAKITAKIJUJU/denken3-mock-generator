// Operator-only LOCAL rehearsal. Explicit opt-in and temporary Miniflare storage.
// No signer, release, production route, approved records, upload or export.
// Synthetic gate records below certify only that the harness can be exercised;
// they cannot be admitted by the signed delivery path.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {allowedMember,components,fingerprint,requireDisplay,summary,versions} from "./contracts.mjs";
import {runtime} from "./test-runtime.mjs";
import {put} from "./synthetic.mjs";

const rawHash=b=>createHash("sha256").update(b).digest("hex");
const [flag, paperPath, reviewPath, ...other]=process.argv.slice(2);
if (flag!=="--local-hold" || !paperPath || !reviewPath || other.length)
  throw new Error("Usage: node online/private-d-rehearsal.mjs --local-hold PAPER.json REVIEW.json");

const python=process.env.DENKEN3_PYTHON || "python3";
const intake=JSON.parse(execFileSync(python,["-m","denken3.draft_intake",paperPath,reviewPath],
  {cwd:new URL("../",import.meta.url),encoding:"utf8",stdio:["ignore","pipe","pipe"]}));
assert.equal(intake.release,"HOLD");
const p=await readFile(paperPath), k=await readFile(reviewPath);
assert.equal(rawHash(p),intake.paper_sha256);
assert.equal(rawHash(k),intake.review_sha256);
const paper=JSON.parse(p), key=JSON.parse(k);
const load=async file=>JSON.parse(await readFile(new URL(file,import.meta.url),"utf8"));
const rules=structuredClone(paper.subject==="theory" ? await load("./theory-shape.json") :
  (await load("./completion-shapes.json"))[paper.subject]);
const referenceDay=paper.as_of??null;
if (paper.subject==="law") {
  // This is only the date stated by the candidate, not legal verification.
  assert.match(referenceDay??"",/^\d{4}-\d{2}-\d{2}$/);
  const y=Number(referenceDay.slice(0,4));
  rules.profile.legal_reference_day=referenceDay;
  rules.profile.id="fixture-law-reference";
  rules.profile.session=y+"-12-01"; // local shape metadata, not an official sitting
  assert(referenceDay<=rules.profile.session);
  rules.year=y;
  rules.sitting="law:"+y+":"+rules.term;
}
const label=({theory:"理論",power:"電力",law:"法規"})[paper.subject]+"（ローカル検証のみ）";
const root=await mkdtemp(join(tmpdir(),"denken3-private-d-hold-"));
let r;
try {
  const bank={schema:2,members:{},courses:[],retained:[],drills:{},enemies:[]};
  const course={label,note:"HOLD：承認・配信なし",rules,mode:"D",keys:[],choices:[],shuffled:false};
  const rows=[];
  const rulesPin=await fingerprint(rules);
  for (let i=0;i<paper.questions.length;i++) {
    const q=paper.questions[i], number=String(q.number);
    if(q.group) course.choices.push(i);
    const row={number,stem:q.stem,figure:q.figure || "",solution_figure:"",
      parts:q.parts.map((part,j)=>{
        const sub=q.section==="A"?"":"ab"[j], proof=key.units[number+sub];
        const steps=typeof proof.steps==="string" ? proof.steps.split(/\r?\n/).filter(x=>x.trim()) : proof.steps;
        assert(Array.isArray(steps) && steps.length && steps.every(x=>typeof x==="string" && x.trim()));
        return {number:sub?"("+sub+")":"",prompt:part.prompt,columns:[],
          choices:part.options.map((text,x)=>({id:"c"+(x+1),text,cells:[],math:""})),points:part.points,
          correct:proof.choice,lines:[...(proof.idea?[proof.idea]:[]),...steps],rationales:proof.rationale,formula:""};
      })};
    requireDisplay(row,"original",{mode:"synthetic",ok:true});
    const object=await put(root,row), meta={id:"local-d-"+i,family:"local-d-"+i,revision:paper.version,
      origin:{kind:"original"},topic:"local-rehearsal",secondary:[],legal:paper.subject==="law",day:referenceDay};
    const binding={object,meta,rules:rulesPin,slot:number};
    const memberKey=await fingerprint(binding);
    const m={binding,state:"synthetic-ready",versions:await versions(row,rules)};
    for(const gate of ["rights","specialist"]) m[gate]=Object.fromEntries(components.map(component=>
      [component,{component,gate,decision:"synthetic-pass",target:memberKey,version:m.versions[component],evidence:"local rehearsal only"}]));
    assert(!allowedMember(m,memberKey,{mode:"signed",ok:true}));
    bank.members[memberKey]=m;
    course.keys.push(memberKey);
    rows.push(row);
  }
  Object.assign(course,summary(course));
  bank.courses.push(course);
  r=await runtime("","",true,{completion:true});
  await r.replace(bank,{objectDir:join(root,"objects")});
  const issueCookie=async ()=>(await r.request("/api/courses")).headers.get("set-cookie").split(";")[0];
  const owner=await issueCookie(), otherOwner=await issueCookie();
  const op=async (path,data,expected=200,cookie=owner)=>{
    const res=await r.request("/api/"+path,data,{cookie});
    assert.equal(res.status,expected,path);
    assert.match(res.headers.get("cache-control"),/no-store/);
    return res.json();
  };
  const checks=[];
  for(const i of course.choices.length?course.choices:[null]) {
    const picked=i===null?null:rows[i].number;
    const plan=await op("plans",{index:0,request:crypto.randomUUID()});
    const start={planId:plan.planId,request:crypto.randomUUID()};
    const initial=await op("start",start);
    assert.equal((await op("start",start)).id,initial.id);
    assert.equal(initial.view.maximum,100);
    assert.equal(initial.view.questions.length,rows.length);
    assert.equal(initial.remaining,Math.min(initial.remaining,course.seconds));
    assert(initial.remaining>course.seconds-10);
    assert.equal(initial.review,undefined);
    const answers={};
    for(const [n,shown] of initial.view.questions.entries()) {
      const expected=rows[n];
      assert.deepEqual(Object.keys(shown).sort(),["figure","number","optional","parts","stem"]);
      assert.equal(shown.stem,expected.stem);
      assert.equal(shown.figure,expected.figure);
      for(const [j,part] of shown.parts.entries()) {
        assert.deepEqual(Object.keys(part).sort(),["choices","columns","number","points","prompt","slot"]);
        assert(part.choices.every(c=>Object.keys(c).sort().join(",")==="cells,math,text"));
        assert.deepEqual(part.choices.map(c=>c.text),expected.parts[j].choices.map(c=>c.text));
        if(!shown.optional || shown.number===picked) answers[part.slot]=String(expected.parts[j].correct);
      }
    }
    if (i!==null) {
      const notPicked=initial.view.questions.find(q=>q.optional&&q.number!==picked);
      const bad={...answers,[notPicked.parts[0].slot]:"1"};
      await op("save",{id:initial.id,selected:picked,answers:bad,flags:[],write_version:initial.write_version},409);
    }
    const state={id:initial.id,selected:picked,answers,flags:[],write_version:initial.write_version};
    const saved=await op("save",state);
    assert.equal((await op("save",state)).write_version,saved.write_version);
    const resumed=await op("session",{id:initial.id});
    assert.deepEqual(resumed.answers,answers);
    assert.equal(resumed.review,undefined);
    await op("session",{id:initial.id},404,otherOwner);
    const graded=await op("submit",{...state,write_version:resumed.write_version});
    assert.deepEqual(graded.result,{score:100,maximum:100,unanswered:0});
    assert.deepEqual(Object.keys(graded.review).sort(),Object.keys(answers).sort());
    for(const [slot,v] of Object.entries(graded.review)) {
      const [n,j]=slot.split(".").map(Number), original=rows[n-1].parts[j-1];
      assert.equal(v.correct,original.correct);
      assert.deepEqual(v.rationales,original.rationales);
    }
    checks.push({selectedB:picked,gradedFields:Object.keys(graded.review).length,maximum:graded.result.maximum});
  }
  const recent=await op("history");
  assert.equal(recent.history.length,checks.length);
  assert.equal((await op("history",undefined,200,otherOwner)).history.length,0);
  console.log(JSON.stringify({id:intake.id,version:intake.version,subject:intake.subject,
    paper_sha256:intake.paper_sha256,review_sha256:intake.review_sha256,referenceDay,
    majors:intake.majors,units:intake.units,routes:checks,mode:"local-unsigned-test-only",
    facts:["display-contract","exact-options","pre-submit-restricted-projection","owner-scoped-save-resume","submit-review-history"],
    specialist:"not_granted",rights:"not_granted",release:"HOLD"}));
} finally {
  try {if(r) await r.dispose();}
  finally {await rm(root,{recursive:true,force:true});}
}
