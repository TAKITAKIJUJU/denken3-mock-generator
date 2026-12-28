import {analysis} from "./analysis.mjs";
import {pastHistory,pastAttemptFields,discardPastAttempt,hasPastDiscardAudit} from "./past-history.mjs";
import {describePools} from "./assembly.mjs";
import {allowedMember,authorizeCatalog,internalMode,isRetiredMode,modeVersionHeader,permitted,prepare,validCPacket,requireTwoWay,validPastAcceptedOrdinals,answerMatches} from "./contracts.mjs";
import {createPlan,startPlan,viewed,snapshot,withdrawn} from "./plans.mjs";
import {browserCode, codeFormat, cookie, newCode, ownerHash} from "./browser-owner.mjs";
import {buildOfflinePastManifest,buildOfflinePastPack,offlineResultsMatch,pastSittingContentSha,validateOfflineSyncPayload} from "./offline-past.mjs";

const hex = b => Array.from(new Uint8Array(b), n => n.toString(16).padStart(2, "0")).join("");
const hash = /^[0-9a-f]{64}$/;
const maxBytes = 8192;
const nowSeconds = () => Math.floor(Date.now() / 1000);
const exposed = new Set(["label","note","seconds","maximum","count","listed","graded","optional"]);
const pick = (obj, keys) => Object.fromEntries([...keys].map(k => [k,obj[k]]));
const shuffle = a => {
  for (let i = a.length - 1; i > 0; i--) {
    const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
    [a[j], a[i]] = [a[i], a[j]];
  }
  return a;
};

async function objectBytes(env, key, limit = 524288, prefix="cbt/v1/") {
  if (!hash.test(key)) throw new Error("invalid object key");
  const blob = await env.BANK.get(prefix + key);
  if (!blob || blob.size > limit) throw new Error("missing or oversized bank object");
  const bytes = await blob.arrayBuffer();
  if (hex(await crypto.subtle.digest("SHA-256", bytes)) !== key) throw new Error("bank hash differs");
  return new Uint8Array(bytes);
}

async function object(env,key,limit) {
  return JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(await objectBytes(env,key,limit)));
}



function choose(catalog, intent, seen) {
  if (Number.isInteger(intent.index) && Object.keys(intent).length === 1) {
    const course = catalog.courses[intent.index];
    if (!course) throw new RangeError();
    const keys = [...course.keys];
    return {...course, keys:course.shuffled ? shuffle(keys) : keys};
  }
  const {subject, mode, size} = intent;
  if (Object.keys(intent).length !== 3 || !Object.hasOwn(catalog.drills,subject)
      || !["unseen","random"].includes(mode) || !Number.isInteger(size) || size < 1 || size > 8)
    throw new RangeError();
  const pool = catalog.drills[subject];
  const ids = new Set(seen.map(r => r.member));
  const groups = new Set(seen.map(r => r.family));
  const enemies = new Set(catalog.enemies.map(pair => pair.join(":")));
  const candidates = shuffle(pool.keys.filter(k => mode === "random" ||
    (!ids.has(catalog.members[k].id) && !groups.has(catalog.members[k].family))));
  let best = [], budget = 5000;
  function visit(offset, keys) {
    if (--budget < 0) return false;
    if (keys.length > best.length) best = keys;
    if (keys.length === size) return true;
    if (keys.length + candidates.length - offset <= best.length) return false;
    for (let i=offset; i<candidates.length && budget>0; i++) {
      const k = candidates[i];
      if (keys.every(j => catalog.members[j].family !== catalog.members[k].family &&
          !enemies.has([j,k].sort().join(":"))) && visit(i+1,[...keys,k])) return true;
    }
    return false;
  }
  visit(0,[]);
  return {keys:best, choices:[], shuffled:true, seconds:Math.max(10, 4 * best.length) * 60,
    label:pool.label + (mode === "unseen" ? " 初見優先部分演習" : " ランダム部分演習"),
    note:`${best.length}問。` + (best.length < size ? `希望より${size-best.length}問不足。` : "")};
}

async function orderedReads(keys, load) {
  const values=new Array(keys.length); let next=0;
  await Promise.all(Array.from({length:Math.min(5,keys.length)},async()=>{
    for(let i=next++;i<keys.length;i=next++) values[i]=await load(keys[i]);
  }));
  return values;
}

async function questions(env, plan) {
  return orderedReads(plan.objects,k=>object(env,k));
}

// Course preparation and pool verification also use many member reads.
// Limit concurrent reads per request, not global across owners/requests.
function boundedLoader(env) {
  const active=new Set(), values=new Map();
  return key=>{
    if(values.has(key))return values.get(key);
    const job=(async()=>{
      while(active.size>=5)await Promise.race(active).catch(()=>{});
      const item=object(env,key);active.add(item);
      try{return await item;}finally{active.delete(item);}
    })();
    values.set(key,job);return job;
  };
}

function projection(plan, rows) {
  const twoWayReview=!plan.archive && plan.edition?.mode!=="A" && plan.edition?.mode!=="F" &&
    plan.assembly?.kind!=="weakness_drill" && plan.generated?.mode!=="F";
  const keys = {};
  const questions = rows.map((q,i) => ({
    ...pick(q,["stem","figure"]), number:q.number || String(i+1), optional:plan.choices.includes(i),
    parts:q.parts.map((p,j) => {
      const slot = `${i+1}.${j+1}`;
      if(!validPastAcceptedOrdinals(plan,{...q,optional:plan.choices.includes(i)},p))throw new RangeError("unsupported alternate answer");
      keys[slot] = {...pick(p,["correct","lines","rationales","formula"]), figure:q.solution_figure,
        ...(Object.hasOwn(p,"accepted_ordinals")?{accepted_ordinals:[...p.accepted_ordinals]}:{}),
        ...(twoWayReview && Object.hasOwn(p,"explanation2way") ? {explanation2way:requireTwoWay(p.explanation2way,p.correct-1)} : {}),
        ...(Object.hasOwn(p,"teaching") ? {teaching:pick(p.teaching,["mathml","basis","referenceDay","afterIdea"])} : {})};
      // The display position (not a stable/private choice ID) is the radio value.
      return {...pick(p,["number","prompt","columns","points"]),
        choices:p.choices.map(c=>pick(c,["text","cells","math"])),slot};
    }),
  }));
  const points = q => q.parts.reduce((n,p) => n+p.points,0);
  const required = questions.filter(q => !q.optional);
  const options = questions.filter(q => q.optional);
  const maximum = required.reduce((n,q) => n+points(q),0) + (options.length ? points(options[0]) : 0);
  return {view:{...pick(plan,["label","note","seconds"]),questions,maximum},keys};
}

function active(view, selected) {
  return view.questions.filter(q => !q.optional || q.number === selected).flatMap(q => q.parts);
}

// Called only for a completed attempt. Historical archives (including old
// catalog-backed mode A) are verdict-only even when their source has imported
// HTML, figures, formulae or rich explanations. Never spread a past key.
export function completedReview(plan,parts,keys,answers) {
  const past=Boolean(plan.archive || plan.edition?.mode==="A");
  return Object.fromEntries(parts.map(p=>{
    const k=keys[p.slot], chosen=answers[p.slot];
    return [p.slot,past?{correct:k.correct,chosen,answerOnly:true,...(Object.hasOwn(k,"accepted_ordinals")?{accepted_ordinals:[...k.accepted_ordinals]}:{})}:{...k,chosen}];
  }));
}

// A finalization gate, not an authority bypass: validate the immutable plan's
// projected scoring shape before result/snapshot/version can be committed.
function hasChoiceDisplay(c, columns) {
  const shown=s=>typeof s==="string"&&s.replace(/[\s\p{Cf}]/gu,"").length>0;
  if(!c||!Array.isArray(c.cells)||c.cells.length!==columns.length||
     typeof c.text!=="string"||typeof c.math!=="string") return false;
  if(columns.length)return c.cells.every(shown);
  const m=c.math.trim();
  // Inline graphics in the approved typed overlay are real display content.
  // A nonempty alt, a lone tag, or a blank SVG is not required/sufficient
  // for a diagram-only choice. Renderability has already passed trusted
  // typed/hashed data admission; this check does not sanitize arbitrary HTML.
  const visual=m.startsWith("<svg ")
    ? /^<svg\s[^>]+>[\s\S]*<(?:(?:path|line|rect|circle|ellipse|polyline|polygon)\s[^>]+|text\s[^>]+>[^<]+)[\s\S]*<\/svg>$/u.test(m)
      && !/<(?:script|image|foreignObject|use|animate)\b|\b(?:href|on[a-z]+)\s*=/iu.test(m)
    : m.startsWith("<math ")
    ? /^<math\s[^>]+>[\s\S]*<m(?:i|n|o|text)(?:\s[^>]*)?>[^<\s][\s\S]*<\/math>$/u.test(m)
    : /^data:image\/webp;base64,[A-Za-z0-9+/]+={0,2}$/u.test(m);
  // In past mode textRuns can include checked native MathML placeholders.
  return shown(c.text)||visual;
}
function validateScoring(plan,view,keys,selected) {
  const fail=()=>{throw new RangeError("scoring contract");};
  const pos=n=>Number.isSafeInteger(n)&&n>0;
  if(!plan||!Array.isArray(plan.keys)||!Array.isArray(plan.choices)||
     !Array.isArray(view?.questions)||!view.questions.length||
     plan.keys.length!==view.questions.length||!keys||typeof keys!=="object"||
     !pos(view.maximum))fail();
  if(plan.entries && (!Array.isArray(plan.entries)||plan.entries.length!==view.questions.length)) fail();
  const options=plan.choices;
  if(new Set(options).size!==options.length||options.some(i=>!Number.isSafeInteger(i)||i<0||i>=view.questions.length)) fail();
  const slots=new Set(),questionNumbers=new Set(),optionalTotals=[];
  let required=0;
  for(const [i,q] of view.questions.entries()){
    if(typeof q.number!=="string"||!q.number||questionNumbers.has(q.number)||
       q.optional!==options.includes(i)||!Array.isArray(q.parts)||!q.parts.length)fail();
    questionNumbers.add(q.number);
    const order=plan.entries?.[i]?.order;
    if(plan.entries && (!Array.isArray(order)||order.length!==q.parts.length))fail();
    let total=0;
    for(const [j,p] of q.parts.entries()){
      const slot=(i+1)+"."+(j+1),a=keys[slot]?.correct;
      if(p.slot!==slot||slots.has(slot)||!pos(p.points)||!Number.isSafeInteger(a)||a<1||a>5||!validPastAcceptedOrdinals(plan,q,p,keys[slot])||
         (order && (!Array.isArray(order[j])||order[j].length!==5||new Set(order[j]).size!==5))||
         !Array.isArray(p.columns)||!Array.isArray(p.choices)||p.choices.length!==5||
         p.choices.some(c=>!hasChoiceDisplay(c,p.columns))) fail();
      slots.add(slot);total+=p.points;if(!pos(total))fail();
    }
    if(q.optional)optionalTotals.push(total);else required+=total;
  }
  if(Object.keys(keys).length!==slots.size||optionalTotals.some(n=>n!==optionalTotals[0])||
     required+(optionalTotals[0]??0)!==view.maximum||
     (plan.maximum!==undefined&&plan.maximum!==view.maximum)||
     (selected!==null&&!view.questions.some(q=>q.optional&&q.number===selected)))fail();
}
function grade(view, keys, answers, selected, plan) {
  validateScoring(plan,view,keys,selected);
  const chosen = active(view,selected);
  const result = {score:0,maximum:view.maximum,unanswered:0};
  for (const p of chosen) {
    if (!answers[p.slot]) result.unanswered++;
    if (answerMatches(keys[p.slot],answers[p.slot])) result.score += p.points;
  }
  const alternative = view.questions.find(q => q.optional);
  if (alternative && selected === null) result.unselected = alternative.parts.length;
  return result;
}

function edited(doc, current, view) {
  const {selected,answers,flags,write_version} = doc;
  const nums = new Set(view.questions.map(q => q.number));
  const options = view.questions.filter(q => q.optional);
  const allowed = new Set(active(view, selected).map(p => p.slot));
  if (current.version !== write_version || current.result || Object.keys(doc).length !== 5
      || (selected !== null && !options.some(q => q.number === selected))
      || !answers || typeof answers !== "object" || Array.isArray(answers)
      || Object.entries(answers).some(([slot,value]) => !allowed.has(slot) || typeof value !== "string" || !/^[1-5]$/.test(value))
      || !Array.isArray(flags) || flags.some(f => !nums.has(f)) || new Set(flags).size !== flags.length)
    throw new RangeError();
}

const headers = {"Cache-Control":"private, no-store", "X-Content-Type-Options":"nosniff",
  "Referrer-Policy":"no-referrer", "X-Frame-Options":"DENY", "X-Robots-Tag":"noindex, nofollow, noarchive"};

const reply = (status,data) => Response.json(data,{status,headers});

async function body(request) {
  if (request.headers.get("content-type") !== "application/json" || !request.body) throw new RangeError();
  const reader = request.body.getReader();
  const bytes = new Uint8Array(maxBytes);
  let size = 0;
  for (;;) {
    const {done,value} = await reader.read();
    if (done) break;
    if (size + value.length > maxBytes) { await reader.cancel(); throw new RangeError(); }
    bytes.set(value,size);
    size += value.length;
  }
  let doc;
  try { doc = JSON.parse(new TextDecoder().decode(bytes.subarray(0,size))); } catch { throw new RangeError(); }
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) throw new RangeError();
  return doc;
}

async function start(db, catalog, input, owner, load) {
  const {request:nonce,...intent} = input;
  if (typeof nonce !== "string" || !/^[\w-]{16,100}$/.test(nonce)) throw new RangeError();
  const intentJSON = JSON.stringify(Object.fromEntries(Object.entries(intent).sort()));
  for (let attempt=0; attempt<3; attempt++) {
    const existing = await db.prepare("SELECT * FROM attempts WHERE owner=? AND nonce=?").bind(owner,nonce).first();
    if (existing) {
      if (existing.intent !== intentJSON) throw new RangeError();
      return {row:existing};
    }
    const seen = (await db.prepare("SELECT member,family FROM exposures WHERE owner=?").bind(owner).all()).results;
    const plan = choose(catalog,intent,seen);
    if (!plan.keys.length) return {row:null};
    plan.objects = plan.keys.map(k => catalog.members[k].object);
    const prepared = await load(plan);
    const id = crypto.randomUUID(), now = nowSeconds();
    const entries = plan.keys.map(k => catalog.members[k]);
    const saved = await db.batch([
      db.prepare("INSERT OR IGNORE INTO attempts(id,owner,nonce,intent,plan,label,started,deadline) SELECT ?,?,?,?,?,?,?,? WHERE (SELECT count(*) FROM exposures WHERE owner=?)=? AND (SELECT count(*) FROM attempts WHERE owner=? AND started>?)<24")
        .bind(id,owner,nonce,intentJSON,JSON.stringify(plan),plan.label,now,now+plan.seconds,owner,seen.length,owner,now-3600),
      db.prepare("INSERT OR IGNORE INTO exposures SELECT ?,json_extract(value,'$.id'),json_extract(value,'$.family') FROM json_each(?) WHERE EXISTS(SELECT 1 FROM attempts WHERE id=?)")
        .bind(owner,JSON.stringify(entries),id),
    ]);
    if (saved[0].meta.changes) {
      const row = await db.prepare("SELECT * FROM attempts WHERE id=? AND owner=?").bind(id,owner).first();
      return {row,prepared};
    }
  }
  throw new RangeError();
}

const reads = ["/api/courses","/api/history","/api/analysis","/api/past-history","/api/offline-past/manifest","/api/offline-past/pack"];
const writes = ["/api/discard","/api/plans","/api/viewed","/api/start","/api/session","/api/save","/api/submit","/api/recovery-code","/api/recover","/api/offline-past/sync"];

// Read an immutable sidecar, not a replacement owner catalog. The D1 head
// grants NEW starts. Frozen attempts still reference their immutable practice
// version after stop/withdrawal. Old empirical pins stay valid for resume only.
async function mountOwnerStudy(db,env,auth,catalogPin,instant) {
  const pin=env.OWNER_OVERLAY;
  if(env.HOST!=="cbt.tshr-admin.com"||!hash.test(pin||"")||!auth.retireAuthored)return;
  try{
    const link=await object(env,pin);
    if(link.schema!=="personal-overlay-v1"||link.catalog!==catalogPin||
        !hash.test(link.practice)||!hash.test(link.editions))return;
    const archive=await object(env,link.practice,4*1024*1024);
    const study=archive.personal?.study;
    if(archive.personal?.purpose!=="denken3-owner-only-v1"||study?.version!==1||
        study.policy!=="personal_study_approved")return;
    const releases=instant.studyReleases(study,catalogPin);
    const combined={...auth.empirical};
    for(const [subject,release] of Object.entries(releases)){
      const prior=combined[subject];
      combined[subject]=prior?{...release,resumeOnly:[prior,...(prior.resumeOnly??[])]}:release;
    }
    auth.empirical=combined;
    const head=await db.prepare("SELECT * FROM private_study_head WHERE id=1").first();
    if(!head||head.catalog!==catalogPin||head.cpin!==pin||
        !Number.isSafeInteger(head.generation)||head.generation<1)return;
    const blocked=JSON.parse(head.withdrawals);
    if(!Array.isArray(blocked)||!blocked.every(k=>typeof k==="string"&&hash.test(k)))return;
    const editions=await instant.readCAddendum(archive,link.practice,()=>object(env,link.editions));
    if(!editions.length)return;
    auth.studyBlocked=new Set(blocked);
    auth.studyHead=head;
    auth.cEditions=editions.filter(e=>!auth.studyBlocked.has(e.object)&&!auth.studyBlocked.has(e.key));
  }catch{/* Missing or malformed optional sidecar must never remove the base catalog. */}
}

async function api(request, env, path, extension, verifyRelease) {
  const jobs = env.ISOLATED === "yes" ? extension?.jobs : null;
  const study = env.ISOLATED === "yes" ? extension?.study : null;
  const personal=extension?.personal && env.ISOLATED==="yes";
  const read = request.method === "GET" && (reads.includes(path) || (jobs && path === "/api/jobs") || (study && path === "/api/mistakes"));
  const life=extension?.personal && env.ISOLATED==="yes" ? extension.life : null;
  const write = request.method === "POST" && (writes.includes(path) || (life && path==="/api/material-life") || (personal && (path === "/api/instant" || (path === "/api/past-explanation" && extension?.release?.pastExplanation))) || (jobs && path === "/api/jobs") || (study && ["/api/reinforce","/api/activity"].includes(path)));
  const release=extension?.release;
  const integrated=Boolean(release&&personal&&extension.integratedOwner);
  const retireTopic=release?.retireTopic===true;
  const personalForms=Boolean(release&&personal&&!integrated&&extension.ownerNatural&&(env.OWNER_NATURAL_MOCK_RELEASES||env.OWNER_NATURAL_V26_RELEASES));
  const personalPractice=Boolean(personal&&extension.ownerNatural&&release?.practice&&!integrated&&!extension.formalModes&&env.HOST==="cbt.tshr-admin.com");
  const formReader=prefix=>async key=>JSON.parse(new TextDecoder("utf-8",{fatal:true}).decode(
    await objectBytes(env,key,524288,prefix)));
  const formLoad=formReader("cbt/route1-owner/v1/"), v26Load=formReader("cbt/v26-owner/v1/");
  // Keep Stage 1 exact by default. The integrated private entry extends only
  // these explicit capabilities and never changes the guest/legacy path.
  if(release && ![...reads,...writes,...(personal&&release.pastExplanation?["/api/past-explanation"]:[]),...(integrated?["/api/instant","/api/material-life","/api/mistakes","/api/activity"]:personalForms||personalPractice?["/api/instant"]:[])].includes(path)) return reply(404,{error:"対象外"});
  if((path==="/api/discard" || path.startsWith("/api/offline-past/")) && (!extension?.ownerAttemptActions||!personal))return reply(401,{error:"本人認証が必要です。"});
  if (!read && !write) return reply(404,{error:"対象の操作が見つかりません。"});
  if ((write && request.headers.get("origin") !== "https://" + env.HOST)
      || request.headers.get("sec-fetch-site") === "cross-site")
    return reply(403,{error:"この接続元からの操作はできません。"});
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const {success} = await env.API_LIMIT.limit({key:ip});
  if (!success || ((write && ["/api/plans","/api/start","/api/recover","/api/jobs","/api/reinforce","/api/instant","/api/offline-past/sync"].includes(path)) && !(await env.START_LIMIT.limit({key:ip})).success)) return reply(429,{error:"時間をおいて操作してください。"});
  const doc = write ? await body(request) : null;
  const formal=extension?.formalModes===true;
  const modern=formal&&request.headers.get(modeVersionHeader)==="2";
  const params=new URL(request.url).searchParams;
  if(modern){
    const mode=params.get("mode");
    if(mode!==null&&mode!=="all"){
      const translated=internalMode(mode,{historical:true});
      if(!translated||params.getAll("mode").length!==1)throw new RangeError();
      params.set("mode",translated);
    }
    if(doc&&Object.hasOwn(doc,"mode")){
      const translated=internalMode(doc.mode);
      if(!translated)throw new RangeError();
      doc.mode=translated;
    }
  }
  if(formal&&doc&&["/api/instant","/api/plans","/api/jobs"].includes(path)&&isRetiredMode(doc.mode))
    throw new RangeError("supply retired");
  const existing = browserCode(request);
  const code = existing || (read ? newCode() : null);
  const db = env.DB.withSession("first-primary");
  if (path === "/api/recover") {
    if (Object.keys(doc).length !== 1 || typeof doc.code !== "string" || !codeFormat.test(doc.code))
      throw new RangeError();
    const hash = await ownerHash(doc.code);
    const hasAttempt = await db.prepare("SELECT 1 FROM attempts WHERE owner=? LIMIT 1").bind(hash).first();
    const hasPlansTable = !hasAttempt && await db.prepare("SELECT 1 FROM sqlite_master WHERE type='table' AND name='plans'").first();
    const hasPlan = hasPlansTable && await db.prepare("SELECT 1 FROM plans WHERE owner=? LIMIT 1").bind(hash).first();
    const hasJob = jobs && !hasAttempt && !hasPlan && await db.prepare("SELECT 1 FROM generation_jobs WHERE owner=? LIMIT 1").bind(hash).first();
    if (!hasAttempt && !hasPlan && !hasJob)
      return reply(404,{error:"復旧コードに対応する履歴が見つかりません。"});
    const response = reply(200,{restored:true});
    response.headers.set("Set-Cookie",cookie(doc.code));
    return response;
  }
  if (path === "/api/past-history" && !existing) return reply(401,{error:"本人認証が必要です。"});
  if (!code) return reply(409,{error:"受験入口を開き直してください。"});
  if (path === "/api/recovery-code") {
    if (Object.keys(doc).length) throw new RangeError();
    return reply(200,{code});
  }
  const owner = await ownerHash(code);
  if(path==="/api/discard"){
    const status=await discardPastAttempt(db,owner,doc);
    return status===200?reply(200,{discarded:true}):reply(status,{error:status===503?"安全な破棄機能がまだ準備されていません。":status===404?"指定された受験が見つかりません。":"状態が変わったか、破棄できない受験です。一覧を更新してください。"});
  }
  if (life && path==="/api/material-life")
    return reply(200,await life.change(db,env.BANK,owner,doc));
  if (path === "/api/past-history") {
    return reply(200,await pastHistory(db,owner,params,personal&&extension?.ownerAttemptActions&&release?{release,env}:null));
  }
  if (path === "/api/analysis") {
    if (env.ISOLATED !== "yes") return reply(404,{error:"対象の操作が見つかりません。"});
    const response = reply(200,await analysis(db,owner,params,nowSeconds(),{activity:Boolean(study)}));
    if (!existing) response.headers.set("Set-Cookie",cookie(code));
    return response;
  }
  // Three-subject isolated manifests include gate records for every member.
  // Keep the legacy and per-question object ceilings unchanged.
  const boundary = jobs && env.RELEASE_TRUST!==undefined ? extension?.admission : null;
  const readHead = async () => {
    try { return await boundary.readAuthority(env.DB,env.BANK,env.RELEASE_TRUST,
      boundary.checkpointFrom(env.ADMISSION_CHECKPOINT)); }
    catch { return null; }
  };
  const head = boundary ? await readHead() : null;
  const catalogPin = head?.receipt.statement.catalog ?? env.CATALOG;
  let catalog;
  const emptySigned = {schema:2,courses:[],pools:[],retained:[],members:{},enemies:[],drills:{}};
  if (boundary) {
    const s=head?.receipt.statement;
    if (!s || s.state!=="prepared" || s.expires<=nowSeconds()) catalog=emptySigned;
    else {
      try {
        catalog = await object(env,catalogPin,s.purpose===boundary.multiPurpose ? 2*1024*1024 : undefined);
        if (catalog.schema===3 && s.purpose===boundary.multiPurpose)
          catalog = await boundary.readShards(catalog,k=>objectBytes(env,k),s,env.BANK,head.digest,env.RELEASE_TRUST);
      } catch (error) {
        // Existing grades remain accessible even if release material is unavailable.
        if (path!=="/api/history") throw error;
        catalog=emptySigned;
      }
    }
  } else if(personal) {
    // Cache only the immutable, byte-verified object, keyed by the exact
    // mounted bucket and pin. An environment pin change always reloads.
    try {catalog=await extension.readPersonal(env,e=>object(e,catalogPin,4*1024*1024));}
    catch(error) {if(!["/api/history","/api/courses","/api/mistakes"].includes(path))throw error;catalog=emptySigned;}
  } else catalog = await object(env,catalogPin,jobs || study ? 2*1024*1024 : undefined);
  const versioned = catalog.schema === 2;
  if (versioned ? env.ISOLATED !== "yes" : catalog.schema !== 1) throw new Error("unsupported bank");
  if (!versioned && (catalog.release !== undefined || env.RELEASE_TRUST !== undefined ||
      Object.values(catalog.members).some(m=>m.binding || m.audit)))
    throw new Error("incompatible legacy catalog");
  const auth = versioned ? await verifyRelease(catalog,env.RELEASE_TRUST,
    catalog!==emptySigned && head?.receipt.statement.purpose===boundary?.multiPurpose ? head : null) : null;
  // Static code policy, not a binding, cookie or request parameter. Only
  // pre-cutover Miniflare fixtures opt out. Preserve all trust pins for review.
  if(personal && auth?.ok && catalog.personal){auth.retireAuthored=extension.retireAuthored!==false;if(retireTopic)auth.retireTopic=true;}
  if(formal&&auth?.ok)auth.formalModes=true;
  if(integrated&&auth?.ok){
    auth.integratedOwner=true;
    auth.v25SupplyEnabled=env.OWNER_V25_SUPPLY==="on";
  }
  if(personalPractice&&auth?.ok&&auth.mode==="owner-personal")
    auth.ownerPractice=extension.ownerNatural.practiceRegistry(catalog,catalogPin,release.practice);
  if(personalForms&&auth?.ok&&auth.mode==="owner-personal"){
    auth.ownerNatural=extension.ownerNatural.ownerNaturalMockReleases(catalog,catalogPin,env.OWNER_NATURAL_MOCK_RELEASES);
    auth.ownerNaturalV26=extension.ownerNatural.ownerNaturalV26Releases(catalog,catalogPin,env.OWNER_NATURAL_V26_RELEASES);
  }
  // Owner-only extension. Guest requests never receive trusted pins.
  if(personal&&auth?.ok&&extension.instant?.releaseFor)
    auth.empirical=extension.instant.releaseFor(catalog,catalogPin);
  const studyIndex=catalog.personal?.study;
  if(personal&&auth?.ok&&!studyIndex&&catalog.personal?.purpose==="denken3-owner-only-v1"&&env.OWNER_OVERLAY)
    await mountOwnerStudy(db,env,auth,catalogPin,extension.instant);
  if(personal && auth?.ok && studyIndex){
    const ownerStudy=env.HOST==="denken3-final.test" && env.LOCAL_STUDY_OWNER===code &&
      catalog.personal.purpose==="denken3-owner-only-v1" && studyIndex.version===1 &&
      studyIndex.policy==="personal_study_approved";
    // The owner's cookie is necessary but not sufficient: an unrelated
    // history identity cannot use these packets before a successful recovery.
    if(!ownerStudy)auth.ok=false;
    else{
      const head=await db.prepare("SELECT * FROM private_study_head WHERE id=1").first();
      auth.studyHead=head?.catalog===catalogPin?head:null;
      auth.studyBlocked=new Set(JSON.parse(auth.studyHead?.withdrawals??"[]"));
      auth.empirical=extension.instant.studyReleases(studyIndex,catalogPin);
    }
  }
  if(personal && auth?.ok && (!studyIndex||auth.studyHead?.cpin===env.PERSONAL_C_PIN) && env.PERSONAL_C_PIN && extension.instant?.readCAddendum &&
      ["/api/courses","/api/instant","/api/start"].includes(path)){
    // Fail closed on this optional addendum only. Preserve the base catalog
    // and all started attempts if the isolated addendum is absent or broken.
    auth.cEditions=(await extension.instant.readCAddendum(catalog,catalogPin,()=>object(env,env.PERSONAL_C_PIN)))
      .filter(e=>!auth.studyBlocked?.has(e.object)&&!auth.studyBlocked?.has(e.key));
  }
  if(formal&&personal&&auth?.ok&&catalog.personal?.purpose==="denken3-owner-only-v1")
    auth.originalMock=await extension.instant.originalMockReleases?.(catalog,catalogPin,env.ORIGINAL_MOCK_RELEASES);
  // An isolated signed package must still be the current, unexpired
  // admission. A withdrawal stops new starts/review, not past scores.
  let checkAdmission, guard;
  if (jobs && auth?.ok && (auth.mode==="signed" || (extension?.ownerHold && auth.mode==="owner-hold"))) {
    if (!head || !await boundary.matches(head.receipt.statement,catalog,catalogPin)) auth.ok=false;
    else {
      auth.multi=head.receipt.statement.purpose===boundary.multiPurpose;
      auth.admission=head.digest;
      if (auth.multi) auth.admittedPin=catalogPin;
      checkAdmission = async () => {
        const latest = await readHead();
        if (latest?.digest!==head.digest || latest.receipt.statement.expires<=nowSeconds())
          throw new RangeError("HOLD");
      };
      guard = {sql:boundary.activeAdmissionSQL,args:boundary.admissionBindings(head)};
    }
  }
  if (personal && path === "/api/instant") {
    if (!auth?.ok) throw new RangeError("HOLD");
    if(retireTopic && (doc.mode!=="D" || !["original-mock-v1","natural-mock-v26"].includes(doc.variant)))throw new RangeError("supply retired");
    if(personalPractice&&doc.variant===extension.ownerNatural.practiceVariant){
      const n=extension.ownerNatural;
      const set=[...auth.ownerPractice.values()].find(x=>x.form===doc.form&&x.subject===doc.subject);
      if(!set||doc.mode!=="E"||Object.keys(doc).length!==5||typeof doc.request!=="string")
        throw new RangeError("practice selector");
      const index=1200000+set.form;
      if(catalog.courses[index]||release.offers(catalogPin,catalog,auth).some(x=>x.index===index))
        throw new RangeError("practice index");
      const {plan}=await n.readPractice(set,formReader(n.practicePrefix));
      return reply(200,await createPlan(db,catalog,catalogPin,owner,{index,request:doc.request},null,auth,null,false,plan));
    }
    if(personalForms){
      // Stage 1 opens only this finite fixed-form selector; never generic generation.
      const {subject,form,request:nonce,mode,variant}=doc;
      const n=extension.ownerNatural,v26=variant===n.v26Variant;
      const validSubject=(v26?["theory","power","law"]:["theory","power"]).includes(subject), offset=v26?n.ownerNaturalV26Offset(subject):0;
      if(Object.keys(doc).length!==5||mode!=="D"||(!v26&&variant!=="original-mock-v1")||
        !validSubject||!Number.isSafeInteger(form)||form<=offset||form>offset+(v26?12:3)||
        typeof nonce!=="string"||!/^[-\w]{16,100}$/.test(nonce))throw new RangeError("owner form request");
      const pin=(v26?auth.ownerNaturalV26:auth.ownerNatural)?.[subject];
      const replacement=!v26&&auth.ownerNaturalV26?.[subject]?.replacesRoute1===true&&
        (await n.ownerNaturalV26Offers({catalog,releases:{[subject]:auth.ownerNaturalV26[subject]},load:v26Load})).length>0;
      if(!pin||replacement||(v26&&form>offset+pin.forms))
        return reply(200,{stage:"hold",planId:null,reasonCode:"personal_form_unavailable"});
      const rules=v26?n.ownerNaturalV26Rules(catalog,subject):catalog.courses.find(c=>c.mode==="D"&&c.rules.profile.subject===subject)?.rules;
      const plan=await (v26?n.makeOwnerNaturalV26Plan:n.makeOwnerNaturalPlan)({load:v26?v26Load:formLoad,release:pin,subject,form,rules});
      const index=v26?1100000+["theory","power","law"].indexOf(subject)*100+form:1000000+(subject==="theory"?0:3)+form;
      if(catalog.courses[index]||release.offers(catalogPin,catalog,auth).some(r=>r.index===index))
        throw new RangeError("owner form index");
      // Immutable CAS rows only. No generated R2 body, retention sweeps or DB migration.
      return reply(200,await createPlan(db,catalog,catalogPin,owner,{index,request:nonce},null,auth,null,false,plan));
    }
    if(personalPractice)throw new RangeError("practice only");
    if(integrated&&(!modern||!auth.v25SupplyEnabled||
        !((doc.mode==="D"&&doc.variant==="original-mock-v1")||(doc.mode==="E"&&doc.variant==="bank-practice"&&auth.studyHead))))
      return reply(200,{stage:"hold",planId:null,reasonCode:"supply_retired",error:"新B・新Cの教材は現在開始できません。開始済みの受験は履歴から開けます。"});
    if(formal&&doc.mode==="D"&&doc.variant!=="original-mock-v1")
      return reply(200,{stage:"hold",reasonCode:"supply_retired",error:"完全オリジナル模試は教材の供給準備中です。"});
    return reply(200,await extension.instant.createInstant(db,catalog,catalogPin,owner,doc,auth,env.BANK,k=>object(env,k)));
  }
  const objectLoader=personal ? boundedLoader(env) : k=>object(env,k);
  if(personal && auth?.ok)auth.personalPin=catalogPin;
  if (jobs && path === "/api/jobs") {
    if (!versioned) return reply(404,{error:"隔離の生成台帳は利用できません。"});
    if (write) return reply(200,await jobs.requestJob(db,catalog,catalogPin,owner,doc,auth));
    if ([...params.keys()].some(k => k !== "before") || params.getAll("before").length > 1) throw new RangeError();
    const response = reply(200,await jobs.listJobs(db,catalog,owner,auth,params.get("before"),catalogPin));
    if (!existing) response.headers.set("Set-Cookie",cookie(code));
    return response;
  }
  if (study && ["/api/reinforce","/api/mistakes","/api/activity"].includes(path)) {
    if (!versioned) return reply(404,{error:"隔離の学習機能は利用できません。"});
    if (path === "/api/reinforce")
      return reply(200,await study.reinforce(db,catalog,catalogPin,owner,doc,objectLoader,auth));
    if (path === "/api/activity")
      return reply(200,await study.recordActivity(db,owner,doc,nowSeconds(),catalog,auth));
    const response = reply(200,await study.mistakes(db,catalog,owner,params,nowSeconds(),auth,life));
    if (!existing) response.headers.set("Set-Cookie",cookie(code));
    return response;
  }
  if(release && auth?.ok && auth.mode==="owner-personal")
    auth.papers=release.registry(catalogPin,auth);
  const offers=release && versioned && auth.ok ? release.offers(catalogPin,catalog,auth).filter(r=>!retireTopic||r.kind==="past"||r.kind==="original") : [];
  if(integrated&&auth?.ok){
    // The legacy Past index is still an exact allow-listed route. It is not
    // the formal mode A wire ID and cannot be invoked by a renamed mode.
    const past=offers.filter(r=>r.kind==="past");
    auth.publishedPast=item=>Boolean(item&&(item.edition?
      release.match(item,past):past.some(r=>!r.archive&&catalog.courses[r.index]===item)));
  }
  if (path === "/api/plans") {
    if(release && !offers.some(r=>r.index===doc.index&&(!integrated||r.kind==="past"))) throw new RangeError("supply retired");
    if (!versioned) throw new RangeError();
    if (!auth.ok) throw new RangeError("HOLD");
    const paper=offers.find(r=>r.archive && r.index===doc.index);
    return reply(200,await createPlan(db,catalog,catalogPin,owner,doc,objectLoader,auth,null,extension?.retireSource,
      paper ? release.planPaper(paper,auth) : null));
  }
  if (request.method === "GET" && ["/api/courses","/api/history"].includes(path)) {
    const cursor = new URL(request.url).searchParams.get("before");
    if (cursor !== null && !/^[\w-]{1,36}$/.test(cursor))
      throw new RangeError();
    const columns = extension?.ownerAttemptActions ? "id,label,started,result,plan,answers,version" : "id,label,started,result,plan";
    const recent = cursor === null
      ? db.prepare(`SELECT ${columns} FROM attempts WHERE owner=? AND version>=0 ORDER BY rowid DESC LIMIT 101`).bind(owner)
      : db.prepare(`SELECT ${columns} FROM attempts WHERE owner=? AND version>=0 AND rowid<(SELECT rowid FROM attempts WHERE owner=? AND id=?) ORDER BY rowid DESC LIMIT 101`).bind(owner,owner,cursor);
    const rows = (await recent.all()).results;
    const page = rows.slice(0,100);
    const discardReady=extension?.ownerAttemptActions && page.some(r=>r.result===null) && await hasPastDiscardAudit(db);
    const plans=page.map(r=>JSON.parse(r.plan));
    const retentionStates=life && await life.states(db,owner,plans);
    const history = page.map((r,i) => {
      const plan = plans[i];
      const retention=plan.generated && retentionStates?.get(plan.generated.id);
      const mode = plan.assembly?.kind === "weakness_drill" ? "F" : plan.edition?.mode ?? null;
      const result = JSON.parse(r.result);
      return {...pick(r,["id","label","started"]),result,
        ...(personal&&release?{historyKind:plan.ownerNatural||mode==="D"?"original":!plan.generated&&!plan.assembly&&!plan.ownerPractice&&(plan.archive||mode==="A")?"past":"legacy",
          historySubject:plan.edition?.rules?.profile?.subject??plan.edition?.rules?.subject??null}:{}),
        ...(extension?.ownerAttemptActions?pastAttemptFields(r,plan,!!discardReady):{}),
        ...(release&&!plan.ownerNatural&&!plan.ownerPractice&&(!integrated||!plan.generated) ? {label:release.title(plan,offers,auth)} : {}),
        ...(versioned ? {mode,...(formal&&mode==="D"&&plan.generated?.empirical?.originalMock!==true?{historicalMode:"legacy-mixed"}:{}),format:plan.assembly?.kind ?? (mode?"fixed":null),
          maximum:result?.maximum ?? plan.maximum ?? null} : {}),
        ...(retention ? {retention} : {}),
        available:(!plan.generated || Boolean(life?.readable(retention))) && permitted(catalog,plan,auth)};
    });
    const packet = {history,before:rows.length>page.length ? page.at(-1).id : null};
    if (path === "/api/history") return reply(200,packet);
    let courses = auth && !auth.ok ? [] : catalog.courses.flatMap((c,index) => (formal&&isRetiredMode(c.mode)&&!(integrated&&auth.publishedPast(c))) || (extension?.retireSource && c.mode === "A") || withdrawn(catalog,c,auth) ? [] : [{...pick(c,exposed),versioned,...((release || extension?.retireSource || auth?.retireAuthored) ? {courseIndex:index} : {}),...(versioned ? {mode:c.mode,format:"fixed",...(extension ? {subject:c.rules?.profile?.subject} : {}),
        available: Array.isArray(c.keys) && c.keys.length>0 &&
          (auth.mode!=="signed" || auth.multi || c.mode==="D") &&
          c.keys.every(k=>allowedMember(catalog.members[k],k,auth))} : {})}]);
    if(release){
      const visible=courses.flatMap(c=>{
        const r=offers.find(r=>r.index===c.courseIndex&&(!integrated||r.kind==="past"));
        return r && c.available ? [{...c,label:r.title,kind:r.kind,year:r.year,term:r.term,topic:r.topic,...(r.kind==="past"&&typeof r.sourceComplete==="boolean"?{sourceComplete:r.sourceComplete}:{})}] : [];
      });
      for(const r of offers)if(r.archive)visible.push({...pick(r,exposed),label:r.title,kind:"past",subject:r.subject,
        year:r.year,term:r.term,courseIndex:r.index,versioned:true,available:true,...(typeof r.sourceComplete==="boolean"?{sourceComplete:r.sourceComplete}:{})});
      if(!integrated||!modern){
        // Open tabs with the Stage 1 page must retain their archive screen
        // and protocol, not be asked to load the new UI on a stale script.
        const natural={};
        if(auth?.ownerPractice&&!retireTopic)natural.ownerPracticeSets=extension.ownerNatural.practiceOffers(auth.ownerPractice);
        if(personalForms&&auth?.ownerNatural){
          const n=extension.ownerNatural;
          const [legacy,v26]=await Promise.all([
            n.ownerNaturalOffers({catalog,releases:auth.ownerNatural,load:formLoad}),
            n.ownerNaturalV26Offers({catalog,releases:auth.ownerNaturalV26,load:v26Load}),
          ]);
          const replaced=new Set(v26.filter(x=>auth.ownerNaturalV26[x.subject].replacesRoute1===true).map(x=>x.subject));
          natural.ownerNaturalForms=[...legacy.filter(x=>!replaced.has(x.subject)),...v26];
        }
        const response=reply(200,{...packet,courses:visible,assembly:{},personal:true,...natural});
        if(!existing) response.headers.set("Set-Cookie",cookie(code));
        return response;
      }
      courses=visible;
    }
    const ready = personal && auth?.ok && new URL(request.url).pathname==="/api/courses" ?
      await extension.instant.readyPlans(db,owner,auth,catalog) : [];
    // Keep the full catalog and trust decisions intact for started attempts.
    // Suppress withdrawn offers, not their immutable records.
    const supply=integrated?{...catalog,pools:[]}:formal||auth?.retireAuthored?{...catalog,pools:catalog.pools.filter(p=>!(formal&&isRetiredMode(p.mode))&&!withdrawn(catalog,p,auth))}:catalog;
    let instant=personal&&auth?.ok?extension.instant.offerings(catalog,auth):[];
    if(auth?.retireAuthored)instant=instant.map(({empirical,bankTopics,bankF,bankSets,...rest})=>({...rest,D:formal&&Boolean(rest.originalMock),F:false,
      ...(auth.studyHead&&bankTopics?{bankTopics}:{}),...(auth.studyHead&&bankF?{bankF}:{}),
      ...(auth.studyHead&&bankSets?{bankSets}:{})}));
    if(integrated)instant=instant.map(({subject,label,D,originalMock,bankTopics})=>({subject,label,C:false,F:false,
      D:Boolean(auth.v25SupplyEnabled&&originalMock&&D),
      ...(auth.v25SupplyEnabled&&originalMock&&D?{originalMock:true}:{}),
      ...(auth.v25SupplyEnabled&&auth.studyHead&&bankTopics?.length?{bankTopics}:{})}));
    const authoredSupply=auth?.retireAuthored?{authoredSupply:{status:"preparing",modes:auth.studyHead?["D"]:["D","E","F"]}}:{};
    const response = reply(200,{...packet,...authoredSupply,courses,...(personal?{ready:formal?ready.filter(x=>!isRetiredMode(x.mode)):ready}:{}),
      ...(versioned ? {...describePools(supply,auth),study:true,hold:!auth.ok,...(personal ? {personal:true,instant} : {}),...(jobs && !extension?.ownerHold ? {jobs:true} : {}),...(study ? {completionStudy:true} : {})} : {}),
      assembly:versioned ? {} : Object.fromEntries(Object.entries(catalog.drills).map(([s,d]) => [s,{label:d.label,count:d.keys.length}]))});
    if (!existing) response.headers.set("Set-Cookie",cookie(code));
    return response;
  }
  let row, prepared;
  // Retired archives are only readable after D1 returned a started attempt.
  // startPlan's pre-insert loader is intentionally confined to active offers.
  const load = async (plan,started=false) => {
    if(plan.ownerPractice){
      if(!personalPractice||!permitted(catalog,plan,auth))throw new RangeError("practice revoked");
      const n=extension.ownerNatural;
      const frozen=await n.readPractice(auth.ownerPractice.get(plan.ownerPractice),formReader(n.practicePrefix));
      if(JSON.stringify(frozen.plan)!==JSON.stringify(plan))throw new RangeError("practice mismatch");
      return projection(plan,frozen.rows);
    }
    if(plan.ownerNatural){
      if(!personalForms||!permitted(catalog,plan,auth))throw new RangeError("owner form revoked");
      const rules=plan.edition.rules,subject=rules.profile.subject;
      const n=extension.ownerNatural,v26=plan.ownerNatural.version==="v26";
      const {rows,digests}=await (v26?n.readOwnerNaturalV26Form:n.readOwnerNaturalForm)({
        load:v26?v26Load:formLoad,release:(v26?auth.ownerNaturalV26:auth.ownerNatural)[subject],subject,rules,form:plan.ownerNatural.form});
      if(JSON.stringify(digests)!==JSON.stringify(plan.keys)||
        !rows.every(({meta,row},i)=>meta.id===plan.entries[i]?.id&&meta.family===plan.entries[i].family&&
          JSON.stringify(row.parts.map(p=>p.choices.map(c=>c.id)))===JSON.stringify(plan.entries[i].order)))
        throw new RangeError("owner form version");
      const data=projection(plan,rows.map(x=>x.row));
      if(v26&&subject==="law")rows.forEach(({meta,row},i)=>{
        const e=meta.evidence;
        if(!e||rules.slots[i].section!=="A")return;
        for(let j=0;j<row.parts.length;j++)
          data.keys[(i+1)+"."+(j+1)].legal={basis:e.publication+" "+e.locator,day:e.as_of};
      });
      return data;
    }
    const record=(started || path==="/api/offline-past/sync") ? release?.matchStarted(plan,offers,auth) : release?.match(plan,offers);
    if(release && path==="/api/start" && !record && !(integrated&&plan.generated)) throw new RangeError("supply retired");
    if(plan.archive){
      if(!record || !auth.papers?.has(plan.archive)) throw new RangeError("unavailable");
      const original=await release.readPaper(env,record);
      const rows=auth.ok&&auth.mode==="owner-personal"&&release.presentPast ?
        await release.presentPast(env,record,plan,original) : original;
      const data=projection(plan,rows);
      release.presentPaper?.(data.view.questions,rows,record);
      rows.forEach((q,i)=>q.parts.forEach((part,j)=>{
        const key=data.keys[(i+1)+"."+(j+1)];
        // Past-exam exact mode is answer-check/scoring only (no explanations).
        if(record.subject==="law")key.legal={basis:"現行法令未確認（改正注意）",day:part.day||"未確認"};
      }));
      if(data.view.maximum!==record.maximum) throw new RangeError("points");
      return data;
    }
    const original=plan.generated && personal ?
      await extension.life.loadBody(db,env.BANK,owner,plan) : await questions(env,plan);
    const rows=record?.kind==="past"&&auth?.ok&&auth.mode==="owner-personal"&&release.presentPast ?
      await release.presentPast(env,record,plan,original) : original;
    const data=projection(plan,rows);
    if(release&&(!integrated||!plan.generated)) data.view.label=release.title(plan,offers,auth);
    if(record) release.enrich(data,record);
    if(record?.kind==="past")release.presentPaper?.(data.view.questions,rows,record);
    return data;
  };
  if (path.startsWith("/api/offline-past/")) {
    if (!release || !versioned || !auth?.ok || auth.mode !== "owner-personal") {
      return reply(401, {error: "本人認証が必要です。", reasonCode: "auth_required"});
    }
    const pastOffers = offers.filter(r => r.kind === "past");
    if (path === "/api/offline-past/manifest") {
      return reply(200, await buildOfflinePastManifest(pastOffers, catalogPin, owner, release.presentationPin, release.offlineDisplayPin));
    }
    if (path === "/api/offline-past/pack") {
      const idxRaw = params.get("index");
      if (!idxRaw || !/^\d{1,7}$/.test(idxRaw)) return reply(400, {error: "教材番号が不正です。"});
      const index = Number(idxRaw);
      const record = pastOffers.find(r => r.index === index);
      if (!record) return reply(404, {error: "指定された過去問は現在オフライン取得できません。"});
      const manifest = await buildOfflinePastManifest(pastOffers, catalogPin, owner, release.presentationPin, release.offlineDisplayPin);
      const contentSha = await pastSittingContentSha(record, catalogPin, release.presentationPin);
      const plan = record.archive
        ? release.planPaper(record, auth)
        : await prepare(catalog, catalog.courses[record.index], catalogPin, objectLoader, auth);
      const {view, keys} = await load(plan, true);
      validateScoring(plan, view, keys, null);
      const pack=buildOfflinePastPack({
        record, contentSha, manifestVersion: manifest.manifestVersion,
        plan, view, keys, completedReview, ownerHex: owner,
      });
      pack.scoringContentSha=await pastSittingContentSha(record,catalogPin);
      pack.sourceComplete=record.sourceComplete;
      // CP34 compatibility: retain the same hash-checked, owner-authorized detail
      // already served online. One payload per whole major, never a new approval.
      if(release.pastExplanationSlots&&release.pastExplanation){
        const details={};
        const routes=view.questions.filter(q=>q.optional).map(q=>q.number);
        for(const selected of routes.length?routes:[null]){
          const slots=new Set(await release.pastExplanationSlots(env,plan,auth,view,keys,selected));
          for(const q of view.questions){
            if(details[q.number]||q.optional&&q.number!==selected)continue;
            const p=q.parts.find(p=>slots.has(p.slot)&&pack.reviewBySlot[p.slot]?.answerOnly===true);
            if(!p)continue;
            const data=await release.pastExplanation(env,plan,auth,view,keys,selected,p.slot);
            if(data?.tabs)details[q.number]=data.tabs;
          }
        }
        pack.pastExplanationByMajor=details;
      }
      return reply(200,pack);
    }
    if (path === "/api/offline-past/sync") {
      const payload = validateOfflineSyncPayload(doc);
      if(payload.ownerPrefix!==owner.slice(0,12))return reply(409,{
        error:"保存枠が異なるため同期しません。結果を端末に保持します。",reasonCode:"offline_owner_mismatch"});
      // Resolve exact pinned sitting edition: check active offers first, then historic
      // pinned archives (resumeOnly) so a sitting updated while offline still grades
      // identically against the exact edition the learner took offline.
      let record = pastOffers.find(r => r.index === payload.index) || null;
      if (record) {
        const activeSha = await pastSittingContentSha(record, catalogPin, release.presentationPin);
        const baseSha = await pastSittingContentSha(record, catalogPin);
        if (activeSha !== payload.contentSha && baseSha !== payload.contentSha) record = null;
      }
      if (!record && auth.papers?.has(payload.contentSha)) {
        const historic = auth.papers.get(payload.contentSha);
        if (historic && historic.kind === "past" && historic.catalog === catalogPin) {
          record = historic;
        }
      }
      if (!record) {
        return reply(409, {
          error: "オフライン受験した教材版が確認できません。自動上書きせず端末に保持しています。",
          reasonCode: "offline_edition_unavailable",
        });
      }
      const planObj = record.archive ? release.planPaper(record, auth) : null;
      const planned = await createPlan(
        db, catalog, catalogPin, owner,
        {index: record.index, request: payload.planNonce},
        objectLoader, auth, null, extension?.retireSource, planObj
      );
      const startedRes = await startPlan(
        db, catalog, owner,
        {planId: planned.planId, request: payload.startNonce},
        auth, load, checkAdmission, guard, extension?.retireSource
      );
      if (!startedRes?.row) throw new RangeError("offline sync start failed");
      const row = startedRes.row;
      if (row.version < 0) return reply(410, {error: "この受験は破棄済みです。"});
      const rowPlan = JSON.parse(row.plan);
      const {view, keys} = startedRes.prepared ?? await load(rowPlan, true);
      const existingResult = JSON.parse(row.result);
      if (existingResult !== null) {
        const samePayload = row.selected === payload.selected
          && row.answers === JSON.stringify(payload.answers)
          && row.flags === JSON.stringify(payload.flags);
        if (!samePayload) {
          return reply(409, {
            error: "同じ同期IDで別の回答が既に確定しています。上書きしません。",
            reasonCode: "offline_sync_conflict",
          });
        }
        return reply(200, {
          synced: true,
          replayed: true,
          id: row.id,
          result: existingResult,
          scoreMatch: payload.localResult ? offlineResultsMatch(existingResult, payload.localResult) : true,
          review: completedReview(rowPlan, active(view, payload.selected), keys, payload.answers),
        });
      }
      edited(
        {id: row.id, selected: payload.selected, answers: payload.answers, flags: payload.flags, write_version: row.version},
        row, view
      );
      const modern=payload.startedAt!==null;
      if (modern&&(payload.completedAt-payload.startedAt>view.seconds||payload.startedAt<1||
           payload.completedAt>nowSeconds()+60||
           (payload.expired&&payload.completedAt-payload.startedAt<view.seconds-1)))throw RangeError("offline timing");
      if (payload.selected === null && view.questions.some(q => q.optional) && !(modern&&payload.expired)) {
        throw new RangeError("optional B selection required");
      }
      const serverResult = grade(view, keys, payload.answers, payload.selected, rowPlan);
      if (payload.localResult && !offlineResultsMatch(serverResult, payload.localResult)) {
        return reply(409, {
          error: "オフライン採点とサーバー採点が一致しないため自動確定を保留しました。データは端末に保持されています。",
          reasonCode: "offline_score_mismatch",
          serverResult,
          localResult: payload.localResult,
        });
      }
      const now = modern?payload.completedAt:nowSeconds();
      const started = modern?payload.startedAt:row.started;
      const deadline = modern?started+view.seconds:row.deadline;
      const metrics = row.plan_id
        ? await snapshot(db, {...row,started,deadline}, rowPlan, view, keys, payload.answers, payload.selected, serverResult, now)
        : null;
      if (checkAdmission) await checkAdmission();
      const writeRes = await db.prepare(
        "UPDATE attempts SET answers=?,flags=?,selected=?,result=?,snapshot=?,started=?,deadline=?,version=version+1 WHERE id=? AND owner=? AND version=? AND result IS NULL" + (guard ? " AND " + guard.sql : "")
      ).bind(
        JSON.stringify(payload.answers), JSON.stringify(payload.flags), payload.selected,
        JSON.stringify(serverResult), metrics, started, deadline, row.id, owner, row.version, ...(guard?.args ?? [])
      ).run();
      if (!writeRes.meta.changes) {
        const winner = await db.prepare("SELECT * FROM attempts WHERE id=? AND owner=?").bind(row.id, owner).first();
        if (!winner || winner.result !== JSON.stringify(serverResult) ||
            winner.answers !== JSON.stringify(payload.answers) ||
            winner.selected !== payload.selected ||
            winner.flags !== JSON.stringify(payload.flags)) {
          return reply(409, {
            error: "同期中に別の更新と競合しました。データは端末に保持されています。",
            reasonCode: "offline_sync_conflict",
          });
        }
      }
      return reply(200, {
        synced: true,
        replayed: false,
        id: row.id,
        result: serverResult,
        scoreMatch: true,
        review: completedReview(rowPlan, active(view, payload.selected), keys, payload.answers),
      });
    }
  }
  if (path === "/api/start") {
    if(release && !integrated && !offers.length) throw new RangeError("supply retired");
    const checkFixedPacket=personal?async plan=>{
      const e=auth.cEditions?.find(e=>e.key===plan.generated.edition);
      try{
        if(e&&await validCPacket(await object(env,e.object),e))return;
      }catch{/* The unpublished object may have been revoked or damaged. */}
      throw new RangeError("supply retired");
    }:undefined;
    if (versioned && !auth.ok) throw new RangeError("HOLD");
    if (versioned) {
      ({row,prepared} = await startPlan(db,catalog,owner,doc,auth,load,checkAdmission,guard,extension?.retireSource,checkFixedPacket));
    } else {
      // Historical schema-1 sessions continue via /api/session rather than
      // permitting any fresh plan of unknown provenance in the new surface.
      if(formal)throw new RangeError("supply retired");
      ({row,prepared} = await start(db,catalog,doc,owner,load));
    }
    if (!row) return reply(200,{state:"insufficient",shortage:doc.size});
  } else {
    if (typeof doc.id !== "string" || doc.id.length !== 36 || (path === "/api/session" && Object.keys(doc).length !== 1))
      throw new RangeError();
    row = await db.prepare("SELECT * FROM attempts WHERE id=? AND owner=?").bind(doc.id,owner).first();
    if (!row) return reply(404,{error:"指定された受験が見つかりません。"});
  }
  if(row.version<0)return reply(410,{error:"この未提出の受験は破棄済みです。"});
  const plan = JSON.parse(row.plan);
  if (!permitted(catalog,plan,auth)) return reply(409,{error:"この受験の教材は現在利用できません。"});
  const retiredScoring=Boolean(plan.archive && auth?.papers?.get(plan.archive)?.scoringRetired===true);
  if(retiredScoring && !row.result)
    return reply(409,{error:"この版は採点を訂正しました。最新の回を開いてください。"});
  // Read-only owner-scoped detail lookup. Never fetch explanation assets
  // for an unsubmitted attempt (including a timeout not yet committed).
  if(path==="/api/past-explanation"){
    if(!personal||!auth?.ok||auth.mode!=="owner-personal"||!release?.pastExplanation||
       !row.result||!Number.isSafeInteger(JSON.parse(row.result)?.maximum)||retiredScoring||Object.keys(doc).length!==2||
       typeof doc.slot!=="string"||!/^\d{1,2}\.\d{1,2}$/.test(doc.slot))
      return reply(404,{error:"この解説は利用できません。"});
    const {view,keys}=await load(plan,true);
    const data=await release.pastExplanation(env,plan,auth,view,keys,row.selected,doc.slot);
    if(checkAdmission)await checkAdmission();
    return data?reply(200,data):reply(404,{error:"この解説は利用できません。"});
  }
  if (path === "/api/viewed") {
    if (checkAdmission) await checkAdmission();
    await viewed(db,row,doc,nowSeconds());
    return reply(200,{received:true});
  }
  const change = path === "/api/save" || path === "/api/submit";
  const now = nowSeconds();
  // An ordinary answer save needs the immutable slot structure, not the
  // original raster pages, explanations or answer key. Finalization still
  // reads and hashes the exact body before grading. Preserve the old API on
  // every non-personal route and for legacy (non-versioned) attempts.
  const compactSave=personal && path==="/api/save" && row.plan_id &&
    !row.result && now<row.deadline && plan.entries.every(e=>Array.isArray(e.order)&&e.order.length>0);
  const {view,keys} = compactSave ? {view:{questions:plan.entries.map((e,i)=>({
    number:plan.archive||plan.generated?.kind==="bank-practice"?e.binding.slot:String(i+1),optional:plan.choices.includes(i),
    parts:e.order.map((_,j)=>({slot:(i+1)+"."+(j+1)})),
  }))}} : prepared ?? await load(plan,true);
  let answers = JSON.parse(row.answers), flags = JSON.parse(row.flags), selected = row.selected;
  let result = JSON.parse(row.result);
  if (change && Object.keys(doc).length!==5) throw new RangeError();
  const same = change && selected === doc.selected && JSON.stringify(answers) === JSON.stringify(doc.answers)
    && JSON.stringify(flags) === JSON.stringify(doc.flags);
  const replay = same && (
    (doc.write_version === row.version - 1 && (path === "/api/save" || result !== null)) ||
    (doc.write_version === row.version - 2 && path === "/api/submit" && result !== null)
  );
  const lostSaveThenSubmit = same && (doc.write_version === row.version - 1) && result === null && path === "/api/submit";
  if (change && !replay && !lostSaveThenSubmit) edited(doc,row,view);
  if (!result && (now >= row.deadline || (!replay && (path === "/api/submit" || (change && !same))))) {
    if (change && now < row.deadline) ({answers,flags,selected} = doc);
    if (path === "/api/submit" && now < row.deadline && selected === null && view.questions.some(q => q.optional))
      throw new RangeError();
    if (now >= row.deadline || path === "/api/submit") result = grade(view,keys,answers,selected,plan);
    const metrics = result && row.plan_id ?
      await snapshot(db,row,plan,view,keys,answers,selected,result,now) : null;
    if (checkAdmission) await checkAdmission();
    const write = await db.prepare("UPDATE attempts SET answers=?,flags=?,selected=?,result=?,snapshot=?,version=version+1 WHERE id=? AND owner=? AND version=? AND result IS NULL"+(guard ? " AND "+guard.sql : ""))
      .bind(JSON.stringify(answers),JSON.stringify(flags),selected,result && JSON.stringify(result),metrics,row.id,owner,row.version,...(guard?.args ?? [])).run();
    if (!write.meta.changes) {
      const winner = await db.prepare("SELECT * FROM attempts WHERE id=? AND owner=?").bind(row.id,owner).first();
      if (!winner || winner.version!==row.version+1 || winner.answers!==JSON.stringify(answers) ||
          winner.flags!==JSON.stringify(flags) || winner.selected!==selected ||
          winner.result!==(result && JSON.stringify(result)))
        throw new RangeError();
    }
    row.version++;
  }
  // Do not deliver stale material after an intervening authority change.
  // A previously committed attempt/score remains valid history.
  if (checkAdmission) await checkAdmission();
  if(compactSave)return reply(200,{id:row.id,write_version:row.version});
  const pastOnly = Boolean(plan.archive || plan.edition?.mode === "A");
  if (retiredScoring) view.scoringRetired=true;
  if (pastOnly && view.note) view.note = view.note.replaceAll("解説は独自作成です。", "").trim();
  const response = {id:row.id,versioned:!!row.plan_id,view,answers,flags,selected,result,write_version:row.version,
    started:row.started*1000,remaining:Math.max(0,row.deadline-now)};
  if(formal){
    response.mode=plan.assembly?.kind==="weakness_drill"?"F":plan.edition?.mode??null;
    if(response.mode==="D"&&plan.generated?.empirical?.originalMock!==true) response.historicalMode="legacy-mixed";
  }
  if (study && row.plan_id) response.activityClock = now;
  if(result && plan.generated && life) {
    response.retention=(await life.states(db,owner,[plan])).get(row.plan_id);
    if(!life.readable(response.retention))throw new RangeError();
  }
  if(result&&plan.generated?.kind==="empirical")
    response.empirical=extension.instant.empiricalSummary(plan.generated.empirical,selected);
  if(result&&["theory","power","law"].includes(plan.edition?.rules?.profile?.subject))
    response.analysisSubject=plan.edition.rules.profile.subject;
  if (result) {
    response.review=completedReview(plan,active(view,selected),keys,answers);
    if(personal&&release?.pastExplanationSlots&&!retiredScoring){
      const slots=await release.pastExplanationSlots(env,plan,auth,view,keys,selected);
      if(checkAdmission)await checkAdmission();
      for(const slot of slots)if(response.review[slot]?.answerOnly===true)response.review[slot].pastExplanationAvailable=true;
    }
  }
  return reply(200,response);
}

export function handler(page, csp, extension = null) {
  // A single immutable signature success, never an authorization,
  // learner record, failed result, or outstanding request. Identical
  // raw SHA-256 pin (including all shard hash checks) + receipt + public key
  // imply identical signed data. Re-read all three and run current admission
  // checks on EACH request; history's missing-material fallback is excluded.
  let verified, personalBank, personalAuth;
  if(extension?.personal){
    extension={...extension,readPersonal:async(env,load)=>{
      if(personalBank?.bucket===env.BANK && personalBank?.pin===env.CATALOG)return personalBank.value;
      const value=await load(env);
      personalBank={bucket:env.BANK,pin:env.CATALOG,value};
      return value;
    }};
  }
  async function verifyRelease(catalog,pem,head) {
    if (extension?.ownerHold) return extension.ownerHold(catalog,pem,head);
    if (extension?.personal) {
      if(personalAuth?.catalog===catalog)return {...personalAuth.value};
      const value=await extension.personal(catalog);
      personalAuth={catalog,value};
      return {...value};
    }
    if (!head) return authorizeCatalog(catalog,pem);
    const pin=head.receipt.statement.catalog;
    if (verified && verified.digest===head.digest && verified.pin===pin && verified.pem===pem)
      return {mode:"signed",ok:true};
    const result=await authorizeCatalog(catalog,pem);
    if (result.mode==="signed" && result.ok) verified={digest:head.digest,pin,pem};
    return result;
  }
  return {async fetch(request, env) {
    const url = new URL(request.url);
    if (url.origin !== "https://" + env.HOST) return reply(404,{error:"対象外の接続先です。"});
    if (request.method === "GET" && url.pathname === "/robots.txt")
      return new Response("User-agent: *\nDisallow: /\n",{headers:{...headers,"Content-Type":"text/plain; charset=utf-8"}});
    if (request.method === "GET" && url.pathname === "/manifest.webmanifest")
      return reply(200,{name:"電験三種 CBT",short_name:"電験 CBT",start_url:"/",display:"standalone",scope:"/"});
    if (request.method === "GET" && (url.pathname === "/" ||
        (env.ISOLATED === "yes" && ["/mock","/practice","/analysis","/history"].includes(url.pathname)))) {
      return new Response(page,{headers:{...headers,"Content-Type":"text/html; charset=utf-8",
        "Content-Security-Policy":csp + "; frame-ancestors 'none'"}});
    }
    try {
      return await api(request,env,url.pathname,extension,verifyRelease);
    } catch (e) {
      if(e instanceof RangeError && e.message==="c set already started")
        return reply(409,{error:"この改変セットは既に開始されました。別の改変版を選び直してください。",reasonCode:"c_set_started"});
      if(e instanceof RangeError && e.message==="supply retired")
        return reply(409,{error:"この教材は新規受験を終了しました。開始済みの受験は履歴から開けます。",reasonCode:"supply_retired"});
      return e instanceof RangeError ? reply(409,{error:"操作を保存できません。状態を再読み込みしてください。"})
        : reply(503,{error:"教材または履歴を読み込めません。"});
    }
  }};
}
