import {test} from "node:test";
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {mkdtemp,readFile,rm,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {tmpdir} from "node:os";
import {paper} from "./phase1-fixture.mjs";
import {authorizeCatalog,canonicalBytes,components,fingerprint,prepare,provenance,permitted,releaseStatement,summary,verifyReleaseSignature,versions} from "./contracts.mjs";
import {put} from "./synthetic.mjs";
import {runtime} from "./test-runtime.mjs";

async function subjectBank(root, profile, sitting) {
  const awards = [...profile.a.map(n=>[n]),...profile.required_b,...profile.optional_b];
  const slots = awards.map((points,i)=>({
    number:String(i+1),
    section:i < profile.a.length ? "A" : "B",
    group:i < profile.a.length + profile.required_b.length ? null : "B",
    points,
  }));
  const rules = {profile,sitting,year:2025,term:"first",slots};
  const ruleHash = await fingerprint(rules);
  const members = {}, keys = [];
  for (const [i,slot] of slots.entries()) {
    const q = {
      number:slot.number,stem:"合成確認 "+profile.subject+"・"+slot.number,figure:"",solution_figure:"",
      parts:slot.points.map((points,j)=>({
        number:slot.section==="A"?"":["(a)","(b)"][j],prompt:"確認",columns:[],
        choices:Array.from({length:5},(_,k)=>({id:"c"+k,text:String(k+1),cells:[],math:""})),
        points,correct:1+(i+j)%5,lines:["解説"],rationales:[],formula:"",
      })),
    };
    const meta = {
      id:`${profile.subject}-${i}`,family:`${profile.subject}-${i}`,revision:1,
      origin:{kind:"original"},topic:"topic"+(i%3),secondary:[],
      legal:profile.subject==="law",day:profile.legal_reference_day ?? null,
    };
    const binding = {object:await put(root,q),meta,rules:ruleHash,slot:slot.number};
    const key = await fingerprint(binding);
    keys.push(key);
    const m = members[key] = {binding,state:"synthetic-ready",versions:await versions(q,rules)};
    for (const gate of ["rights","specialist"])
      m[gate] = Object.fromEntries(components.map(c=>[c,{component:c,gate,decision:"synthetic-pass",
        target:key,version:m.versions[c],evidence:"test-only-"+gate}]));
  }
  const course = {label:profile.subject+" 合成確認",note:"契約確認用",rules,mode:"D",keys,choices:[],shuffled:false};
  Object.assign(course,summary(course));
  return {schema:2,members,courses:[course],retained:[],drills:{},enemies:[]};
}

test("all components require both scoped decisions at creation and on recheck",async t=>{
  const root = await mkdtemp(join(tmpdir(),"contracts-"));
  t.after(()=>rm(root,{recursive:true}));
  const bank = await paper(root);
  const build = (c,edit=q=>q)=>prepare(c,c.courses[0],"test",async k=>
    edit(JSON.parse(await readFile(join(root,"objects",k)))));
  const plan = await build(bank);
  const first = c=>c.members[plan.keys[0]];
  for (const component of components) for (const gate of ["rights","specialist"]) {
    const c = structuredClone(bank);
    first(c)[gate][component].decision = gate==="rights"?"unknown":"pending";
    await assert.rejects(build(c),/HOLD/);
    assert(!permitted(c,plan));
  }
  for (const change of [
    c=>first(c).state="HOLD", c=>first(c).state="revoked",
    c=>first(c).binding.meta.origin.kind="unknown", c=>first(c).binding.meta.legal=true,
    c=>c.courses[0].keys.shift(), c=>c.courses[0].choices.reverse(),
    c=>c.courses[0].rules.slots[0].points[0]++, c=>c.courses[0].rules.profile.optional_b[1][0]++,
    c=>c.courses[0].maximum++, c=>first(c).rights.figures.version="other",
    c=>first(c).specialist.body.target=plan.keys[1], c=>first(c).binding.meta.revision++,
  ]) {
    const c = structuredClone(bank);
    change(c);
    await assert.rejects(build(c),RangeError);
  }
  for (const change of [q=>q.parts[0].points++,q=>q.figure="changed",q=>q.parts[0].choices.reverse()])
    await assert.rejects(build(bank,q=>{change(q);return q;}),RangeError);
});

test("source position, recipe, original identity and legal day cannot substitute for one another",()=>{
  const rules = {sitting:"law:2025:first",profile:{subject:"law",session:"2025-08-31"}};
  const meta = {id:"a",family:"b",revision:1,topic:"t",secondary:[],legal:true,
    origin:{kind:"source",item:"test",status:"synthetic-match",sitting:rules.sitting,position:"A1"}};
  const check = mode=>provenance(meta,rules,{section:"A",number:"1"},mode);
  assert.throws(()=>check("A"),/legal/);
  for (const d of ["2025-02-29","2026-01-01","2025-04-01"]) {
    meta.day = rules.profile.legal_reference_day = d;
    if (d!=="2025-04-01") assert.throws(()=>check("A"),/legal/);
  }
  const source = check("A");
  meta.origin.kind="modified";
  assert.throws(()=>check("C"),/modified/);
  Object.assign(meta.origin,{recipeVersion:"r",sourceVersion:"v"});
  assert.equal(check("C"),source);
  assert.throws(()=>check("D"),/origin/);
  meta.origin.position="A2";
  assert.throws(()=>check("C"),/source/);
});

test("power and law profiles fit Schema 2 contract and enforce provisional, legal day, points and slot rejections",async t=>{
  const root = await mkdtemp(join(tmpdir(),"contracts-subjects-"));
  t.after(()=>rm(root,{recursive:true}));
  const load = async k=>JSON.parse(await readFile(join(root,"objects",k)));

  const powerProfile = {
    id:"power-r7-upper",revision:1,subject:"power",session:"2025-08-31",minutes:90,
    paper_url:"https://www.shiken.or.jp/chief/upload/20250831_ch_third_q02.pdf",
    answers_url:"https://www.shiken.or.jp/chief/upload/20250831_ch_third_a01.pdf",
    rules_state:"recorded-topic-and-scoring",legal_reference_day:null,
    a:Array(14).fill(5),required_b:[[5,5],[5,5],[5,5]],optional_b:[],maximum:100,
  };
  const powerBank = await subjectBank(root,powerProfile,"power:2025:first");
  const powerPlan = await prepare(powerBank,powerBank.courses[0],"power-hash",load);
  assert.deepEqual([powerPlan.count,powerPlan.listed,powerPlan.graded,powerPlan.optional,powerPlan.select],
    [17,20,20,0,0]);
  const provisional = structuredClone(powerBank);
  provisional.courses[0].rules.profile.rules_state = "provisional";
  await assert.rejects(prepare(provisional,provisional.courses[0],"p",load),/rules/);

  const lawProfile = {
    id:"law-r7-upper",revision:2,subject:"law",session:"2025-08-31",minutes:65,
    paper_url:"https://www.shiken.or.jp/chief/upload/20250831_ch_third_q04.pdf",
    answers_url:"https://www.shiken.or.jp/chief/upload/20250831_ch_third_a01.pdf",
    rules_state:"recorded-topic-and-scoring",legal_reference_day:"2025-04-01",
    a:Array(10).fill(6),required_b:[[6,7],[6,7],[7,7]],optional_b:[],maximum:100,
  };
  const lawBank = await subjectBank(root,lawProfile,"law:2025:first");
  const lawPlan = await prepare(lawBank,lawBank.courses[0],"law-hash",load);
  assert.deepEqual([lawPlan.seconds,lawPlan.count,lawPlan.listed,lawPlan.graded,lawPlan.optional],
    [3900,13,16,16,0]);

  const noDay = structuredClone(lawBank);
  noDay.courses[0].rules.profile.legal_reference_day = null;
  await assert.rejects(prepare(noDay,noDay.courses[0],"law-hash",load),/legal/);

  const badPoints = structuredClone(lawBank);
  badPoints.courses[0].rules.slots[10].points = [5,5];
  await assert.rejects(prepare(badPoints,badPoints.courses[0],"law-hash",load),/slot/);

  const missingSlot = structuredClone(lawBank);
  missingSlot.courses[0].rules.slots.pop();
  missingSlot.courses[0].keys.pop();
  await assert.rejects(prepare(missingSlot,missingSlot.courses[0],"law-hash",load),/slots/);
});

test("production boundary blocks Schema 2 outside ISOLATED mode and deploy rejects non-schema-1",async t=>{
  const r = await runtime("","",true,{isolated:"no"});
  t.after(()=>r.dispose());
  const blockedCourses = await r.request("/api/courses");
  assert.equal(blockedCourses.status,503);
  const blockedPlan = await r.request("/api/plans",{index:0,request:crypto.randomUUID()},{cookie:"__Host-cbt_session="+"a".repeat(64)});
  assert.equal(blockedPlan.status,503);

  assert.throws(()=>execFileSync(process.execPath,["deploy.mjs","promote","."],{
    cwd:new URL("./",import.meta.url),
    env:{PATH:process.env.PATH},
    stdio:"pipe",
  }),/Missing deployment prerequisites/);
  const dir = await mkdtemp(join(tmpdir(),"reject-schema2-"));
  t.after(()=>rm(dir,{recursive:true}));
  const key = await put(dir,r.bank);
  await writeFile(join(dir,"catalog.sha256"),key);
  await writeFile(join(dir,"index.html"),"test");
  await writeFile(join(dir,"csp.txt"),"connect-src 'self'");
  // Never contact Cloudflare, even if the preflight ordering regresses.
  const block = "data:text/javascript,"+encodeURIComponent('globalThis.fetch=()=>{throw Error("network disabled")}');
  assert.throws(()=>execFileSync(process.execPath,["--import",block,"deploy.mjs","promote",dir],{
    cwd:new URL("./",import.meta.url),stdio:"pipe",
    env:{PATH:process.env.PATH,CF_ACCOUNT_ID:"0".repeat(32),CF_DEPLOY_TOKEN:"dummy",
      CBT_FREE_CONFIRMED:"true",CBT_LIVE_SMOKE_VERIFIED:"true",CBT_PUBLIC_CATALOG_SHA256:key},
  }),/Isolated editions cannot be deployed/);
  const deploySource = await readFile(new URL("./deploy.mjs",import.meta.url),"utf8");
  assert(deploySource.includes("if (manifest.schema !== 1) throw new Error"));
});

async function makeEd25519Pair() {
  const kp = await crypto.subtle.generateKey("Ed25519",true,["sign","verify"]);
  const spki = Buffer.from(await crypto.subtle.exportKey("spki",kp.publicKey)).toString("base64");
  const pem = `-----BEGIN PUBLIC KEY-----\n${spki.match(/.{1,64}/g).join("\n")}\n-----END PUBLIC KEY-----`;
  return {privateKey:kp.privateKey,pem};
}

async function signCatalog(bank, privateKey) {
  const signed = structuredClone(bank);
  delete signed.release;
  for (const [key,m] of Object.entries(signed.members)) {
    m.state = "approved";
    const localHashes = Object.fromEntries(components.map(c=>[c,m.versions[c]]));
    m.audit = {
      checkerVersion:"3",
      candidateRef:{id:m.binding.meta.id,revision:m.binding.meta.revision},
      candidateSha256:await fingerprint([key,"candidate"]),
      dependencySha256:await fingerprint([key,"deps"]),
      localHashes,
      auditInputHash:await fingerprint(["3",localHashes.body,localHashes.figures]),
    };
    const reviewSha = await fingerprint([key,"review"]);
    for (const c of components) {
      m.rights[c] = {
        component:c,gate:"rights",decision:"approved",target:key,
        version:m.versions[c],sourceHash:localHashes[c],evidence:"test-rights-"+c,
      };
      m.specialist[c] = {
        component:c,gate:"specialist",decision:"approved",target:key,
        version:m.versions[c],sourceHash:localHashes[c],reviewSha256:reviewSha,evidence:"test-spec-"+c,
      };
    }
  }
  const sig = Buffer.from(await crypto.subtle.sign("Ed25519",privateKey,canonicalBytes(releaseStatement(signed)))).toString("hex");
  signed.release = {purpose:"denken3-schema2-release-v1",signature:sig};
  return signed;
}

test("Ed25519 signed Schema 2 release enforces independent signature, trust key, audit hashes and non-synthetic isolation",async t=>{
  const root = await mkdtemp(join(tmpdir(),"contracts-signed-"));
  t.after(()=>rm(root,{recursive:true}));
  const load = async k=>JSON.parse(await readFile(join(root,"objects",k)));
  const synth = await paper(root);
  const {privateKey,pem} = await makeEd25519Pair();
  const {pem:otherPem} = await makeEd25519Pair();
  const signed = await signCatalog(synth,privateKey);

  const authOk = await authorizeCatalog(signed,pem);
  assert.deepEqual(authOk,{mode:"signed",ok:true});
  const plan = await prepare(signed,signed.courses[0],"signed-hash",load,authOk);
  assert(permitted(signed,plan,authOk));

  // Missing trust key, wrong key, forged sig, embedded key, and unsigned approved material must all fail.
  assert.deepEqual(await authorizeCatalog(signed,undefined),{mode:"signed",ok:false});
  assert.deepEqual(await authorizeCatalog(signed,otherPem),{mode:"signed",ok:false});
  assert.deepEqual(await authorizeCatalog(signed,"not-a-pem"),{mode:"signed",ok:false});
  assert(!permitted(signed,plan));
  await assert.rejects(prepare(signed,signed.courses[0],"signed-hash",load),/HOLD/);

  const drills = structuredClone(signed);
  drills.drills.theory = {label:"unsigned",keys:[]};
  assert.equal(await verifyReleaseSignature(drills,pem),false);
  assert(!permitted(synth,plan));
  for (const value of [0.25,2**53,NaN,"\ud800"]) assert.throws(()=>canonicalBytes(value));

  const forged = structuredClone(signed);
  forged.release.signature = ("0"===forged.release.signature[0]?"1":"0")+forged.release.signature.slice(1);
  assert.equal(await verifyReleaseSignature(forged,pem),false);

  const embedded = structuredClone(signed);
  embedded.publicKey = pem;
  assert.equal(await verifyReleaseSignature(embedded,pem),false);

  // Synthetic catalog under a configured trust key fails closed; unsigned "approved" fails under synthetic mode.
  assert.deepEqual(await authorizeCatalog(synth,pem),{mode:"signed",ok:false});
  const unsignedApproved = structuredClone(signed);
  delete unsignedApproved.release;
  const synthAuth = await authorizeCatalog(unsignedApproved,undefined);
  assert.deepEqual(synthAuth,{mode:"synthetic",ok:true});
  assert(!permitted(unsignedApproved,plan,synthAuth));
  await assert.rejects(prepare(unsignedApproved,unsignedApproved.courses[0],"x",load,synthAuth),/HOLD/);

  // Tampering with auditInputHash, sourceHash, or reviewSha256 (and re-signing) is rejected by prepare/permitted.
  const firstKey = signed.courses[0].keys[0];
  for (const mutate of [
    c=>{c.members[firstKey].audit.auditInputHash="a".repeat(64);},
    c=>{c.members[firstKey].rights.body.sourceHash="b".repeat(64);},
    c=>{delete c.members[firstKey].specialist.scoring.reviewSha256;},
    c=>{c.members[firstKey].rights.figures.decision="unknown";},
    c=>{c.members[firstKey].rights.body.evidence="publication rights unconfirmed";},
    c=>{c.members[firstKey].specialist.scoring.reviewSha256="1".repeat(64);},
    c=>{c.members[firstKey].audit.checkerVersion="2";},
  ]) {
    const mutated = structuredClone(signed);
    delete mutated.release;
    mutate(mutated);
    const sig = Buffer.from(await crypto.subtle.sign("Ed25519",privateKey,canonicalBytes(releaseStatement(mutated)))).toString("hex");
    mutated.release = {purpose:"denken3-schema2-release-v1",signature:sig};
    const auth = await authorizeCatalog(mutated,pem);
    assert.equal(auth.ok,true);
    assert(!permitted(mutated,plan,auth));
    await assert.rejects(prepare(mutated,mutated.courses[0],"x",load,auth),/HOLD/);
  }
});


