import {assemblePoolPlan} from "./assembly.mjs";
import {fingerprint,isRetiredMode,prepare,permitted,summary,startableC,empiricalPlanPin,answerMatches} from "./contracts.mjs";

const nonce = n=>typeof n==="string" && /^[\w-]{16,100}$/.test(n);
const seconds = ()=>Math.floor(Date.now()/1000);
const recentJobs = "(SELECT count(*) FROM generation_jobs WHERE owner=? AND updated>?)<48";

async function checkJobQuota(db, owner, now) {
  const {available} = await db.prepare(`SELECT ${recentJobs} AS available`).bind(owner,now-3600).first();
  if (!available) throw new RangeError("job quota");
}

async function storeReadyPlan(db, owner, request, index, plan, kind, now) {
  const id = crypto.randomUUID();
  await db.batch([
    db.prepare(`INSERT OR IGNORE INTO plans(id,owner,nonce,course_index,created,frozen)
      SELECT ?,?,?,?,?,? WHERE (SELECT count(*) FROM plans WHERE owner=? AND created>?)<24
        AND ${recentJobs} AND NOT EXISTS(SELECT 1 FROM generation_jobs WHERE owner=? AND dedupe=?)`)
      .bind(id,owner,request,index,now,JSON.stringify(plan),owner,now-3600,owner,now-3600,owner,request),
    db.prepare(`INSERT INTO generation_jobs(id,owner,dedupe,kind,stage,plan_id,updated)
      SELECT ?,owner,nonce,?,'ready',id,created FROM plans WHERE id=? AND owner=?`)
      .bind(crypto.randomUUID(),kind,id,owner),
  ]);
}

async function currentAssemblyContract(catalog, plan) {
  const pool = catalog.pools?.find(p => p.id === plan.assembly.poolId && p.active);
  return pool && await fingerprint(pool) === plan.assembly.poolDigest;
}

async function exposureEvidence(db) {
  // During a staged rollout the old DB still works normally. On a migrated DB
  // detached-but-audited exposures retain their prior/seen meaning.
  return (await db.prepare("SELECT 1 AS ok FROM sqlite_master WHERE type='view' AND name='past_all_exposures'").first())
    ? "past_all_exposures" : "question_exposures";
}
async function loadOwnerExposure(db, owner) {
  const evidence=await exposureEvidence(db);
  const [qe, leg] = await db.batch([
    db.prepare(`SELECT DISTINCT member,family,source FROM ${evidence} WHERE owner=?`).bind(owner),
    db.prepare("SELECT DISTINCT member,family FROM exposures WHERE owner=?").bind(owner),
  ]);
  const members = new Set(), families = new Set(), sources = new Set();
  for (const r of qe.results) {
    members.add(r.member);
    families.add(r.family);
    if (r.source) sources.add(r.source);
  }
  for (const r of leg.results) {
    members.add(r.member);
    families.add(r.family);
  }
  return {members,families,sources,hasLegacy:leg.results.length > 0};
}

function parsePoolIntent(catalog, doc) {
  const {request, poolId, policy = "unseen", seed, topic, size} = doc;
  if (!nonce(request) || typeof poolId !== "string" || !Array.isArray(catalog.pools))
    throw new RangeError();
  const poolIndex = catalog.pools.findIndex(p => p?.id === poolId && p?.active);
  if (poolIndex < 0) throw new RangeError();
  const pool = catalog.pools[poolIndex];
  const allowedKeys = pool.kind === "topic_drill"
    ? new Set(["request","poolId","policy","seed","topic","size"])
    : new Set(["request","poolId","policy","seed"]);
  if (!Object.keys(doc).every(k => allowedKeys.has(k))) throw new RangeError();
  if (seed !== undefined && (!Number.isSafeInteger(seed) || seed < 0 || seed > 0xFFFFFFFF))
    throw new RangeError();
  if (pool.kind === "topic_drill") {
    if (typeof topic !== "string" || !Number.isInteger(size)) throw new RangeError();
    return {
      pool, poolIndex,
      intentKey:{poolId,kind:"topic_drill",policy,topic,size,seed:seed ?? null},
      resolvedSeed:seed ?? crypto.getRandomValues(new Uint32Array(1))[0],
      policy, topic, size,
    };
  }
  return {
    pool, poolIndex,
    intentKey:{poolId,kind:"variable_mock",policy,seed:seed ?? null},
    resolvedSeed:seed ?? crypto.getRandomValues(new Uint32Array(1))[0],
    policy,
  };
}

// F consumes the same signed topic-drill contract; its distinct workflow
// is set only by the server's automatic selector, never an untrusted mode.
export function studyMode(plan) {
  return plan.assembly?.kind === "weakness_drill" ? "F" : plan.edition?.mode;
}

// New use only. Never apply this filter to permitted(), snapshots, review,
// recovery or existing attempts. D pins and old variant recipes are archival.
// E/F source drills are disjoint from the authored bank, also for guests.
// Unknown/mixed lineages are quarantined as a whole (no pool rewriting).
export function withdrawn(catalog,item,auth) {
  if(!auth?.retireAuthored)return false;
  const mode=item?.edition?.mode ?? item?.mode;
  if(mode==="C" || mode==="A")return false;
  const original=item.generated?.empirical;
  const current=auth.originalMock?.[item.edition?.rules?.profile?.subject];
  if(auth.formalModes&&mode==="D"&&original?.originalMock===true&&
    current?.manifest===original.manifest&&current?.admission===original.admission&&
    empiricalPlanPin(auth,item)&&original.items.every(k=>!auth.studyBlocked?.has(k)))return false;
  if(auth.studyHead&&["E","F"].includes(mode)&&item.generated?.kind==="bank-practice"&&
    item.generated.study==="personal_study_approved"&&empiricalPlanPin(auth,item)&&
    item.generated.empirical.items.every(k=>!auth.studyBlocked.has(k)))return false;
  if(!["B","E","F"].includes(mode) || item.generated)return true;
  return !Array.isArray(item.keys)||!item.keys.length||item.keys.some(key=>{
    const origin=catalog.members?.[key]?.binding?.meta?.origin;
    return origin?.kind!=="source"||origin.status!=="official-written";
  });
}
// Integrated supply uses only the native original-mock B and approved
// personal practice C contracts. Older generated runs remain readable via
// permitted(), but cannot expand this *new-start* allow-list.
function integratedCandidate(item) {
  const g=item?.generated, mode=item?.edition?.mode;
  return (mode==="D"&&g?.kind==="empirical"&&g.empirical?.originalMock===true) ||
    (mode==="E"&&g?.kind==="bank-practice"&&g.study==="personal_study_approved");
}

export function retiredForStart(catalog,item,auth){
  // CP23 stops new topic starts; never apply this predicate to review or
  // permitted(), where the original frozen archive and history stay readable.
  const mode=item?.edition?.mode??item?.mode;
  if(auth?.retireTopic && (item?.ownerPractice || ["E","F"].includes(mode) ||
      ["topic_drill","weakness_drill"].includes(item?.assembly?.kind??item?.kind) ||
      item?.generated?.kind==="bank-practice"))return true;
  if(auth?.integratedOwner){
    if(auth.publishedPast?.(item))return false;
    if(!auth.v25SupplyEnabled||!integratedCandidate(item))return true;
  }
  return (auth?.formalModes&&isRetiredMode((item?studyMode(item):null)??item?.mode))||withdrawn(catalog,item,auth);
}
const requireCurrent=(catalog,item,auth)=>{
  if(retiredForStart(catalog,item,auth))throw new RangeError("supply retired");
};

const currentPin = (plan,hash,auth) => !auth?.admission ||
  (plan.catalog===hash && plan.admission===auth.admission);

function planSummaryResponse(plan) {
  if (!plan.assembly) return summary(plan.edition);
  if (["topic_drill","weakness_drill"].includes(plan.assembly.kind)) {
    return {
      seconds:plan.seconds,maximum:plan.maximum,count:plan.count,listed:plan.listed,
      graded:plan.graded,gradedQuestions:plan.gradedQuestions,optional:0,select:0,
      requestedCount:plan.assembly.requested,shortage:plan.assembly.shortage,
      seed:plan.assembly.seed,topic:plan.assembly.topic,policy:plan.assembly.policy,
      novelty:plan.assembly.novelty,mode:studyMode(plan),label:plan.label,note:plan.note,
      ...(plan.assembly.basis ? {basis:plan.assembly.basis} : {}),
    };
  }
  return {
    ...summary({...plan.edition,keys:plan.keys,choices:plan.choices,shuffled:false}),
    seed:plan.assembly.seed,policy:plan.assembly.policy,
    novelty:plan.assembly.novelty,relaxedPreferences:plan.assembly.relaxedPreferences,
    mode:plan.edition.mode,label:plan.label,note:plan.note,
  };
}

export async function createPlan(db,catalog,hash,owner,doc,load,auth,autoSelect=null, retireSource=false, paper=null) {
  if (Object.hasOwn(doc,"index")) {
    const {index,request} = doc;
    if (!Number.isInteger(index) || index < 0 || !nonce(request) || Object.keys(doc).length!==2)
      throw new RangeError();
    if (retireSource && catalog.courses[index]?.mode === "A") throw new RangeError("source course retired");
    requireCurrent(catalog,paper??catalog.courses[index],auth);
    const find = ()=>db.prepare(`SELECT p.*,j.id job FROM plans p JOIN generation_jobs j
      ON j.owner=p.owner AND j.plan_id=p.id WHERE p.owner=? AND p.nonce=?`).bind(owner,request).first();
    let row = await find();
    if (!row) {
      const now = seconds();
      await checkJobQuota(db,owner,now);
      const course = paper?.edition ?? catalog.courses[index];
      const plan = paper ?? await prepare(catalog,course,hash,load,auth);
      if (auth?.admission) plan.admission=auth.admission;
      const kind = course.mode==="A" ? "source" : course.mode==="C" ? "variant" : "assembly";
      await storeReadyPlan(db,owner,request,index,plan,kind,seconds());
      row = await find();
    }
    if (!row || row.course_index!==index) throw new RangeError();
    const plan = JSON.parse(row.frozen);
    requireCurrent(catalog,plan,auth);
    if (!currentPin(plan,hash,auth) || !permitted(catalog,plan,auth)) throw new RangeError();
    if(paper){
      if(plan.ownerPractice!==paper.ownerPractice||plan.archive!==paper.archive||JSON.stringify(plan.ownerNatural)!==JSON.stringify(paper.ownerNatural))
        throw new RangeError();
      return {planId:row.id,jobId:row.job,stage:"ready"};
    }
    return {planId:row.id,jobId:row.job,stage:"ready",...summary(plan.edition)};
  }

  const parsed = parsePoolIntent(catalog, doc);
  requireCurrent(catalog,parsed.pool,auth);
  if (autoSelect) {
    if (parsed.pool.kind !== "topic_drill" || parsed.topic !== "all") throw new RangeError();
    parsed.intentKey.kind = "weakness_drill";
  }
  const {request} = doc;
  const intentSig = (await fingerprint(parsed.intentKey)).slice(0,16);
  const findJob = ()=>db.prepare(`SELECT j.*,p.frozen,p.course_index FROM generation_jobs j
    LEFT JOIN plans p ON p.owner=j.owner AND p.id=j.plan_id
    WHERE j.owner=? AND j.dedupe=?`).bind(owner,request).first();
  let existing = await findJob();
  if (!existing) {
    await checkJobQuota(db,owner,seconds());
    const exposure = await loadOwnerExposure(db, owner);
    // Resolve only once for a new nonce. A network replay must not
    // silently change the topic after the next exam has been graded.
    const target = autoSelect && await autoSelect(parsed.pool,exposure,seconds());
    const outcome = target && !target.ok ? target : await assemblePoolPlan(
      catalog, parsed.pool, hash,
      {seed:parsed.resolvedSeed,policy:parsed.policy,topic:target?.topic ?? parsed.topic,size:parsed.size},
      exposure, load, auth,
    );
    const now = seconds();
    const courseIdx = -(parsed.poolIndex + 1);
    if (outcome.ok) {
      if (target) {
        outcome.plan.assembly.kind = "weakness_drill";
        outcome.plan.assembly.basis = target.basis;
        outcome.plan.label = "弱点補強 · " + outcome.plan.label;
        outcome.plan.note = target.note + " " + outcome.plan.note;
      }
      outcome.plan.assembly.intentSig = intentSig;
      if (auth?.admission) outcome.plan.admission=auth.admission;
      // B uses source content, but the operation is constrained assembly.
      await storeReadyPlan(db,owner,request,courseIdx,outcome.plan,"assembly",now);
    } else {
      const jobId = crypto.randomUUID();
      const storedReason = `[${intentSig}] ${outcome.reason}`;
      await db.prepare(`INSERT OR IGNORE INTO generation_jobs(id,owner,dedupe,kind,stage,reason,plan_id,updated)
        SELECT ?,?,?,?, ?,?,NULL,? WHERE ${recentJobs}`)
        .bind(jobId,owner,request,"assembly",outcome.stage,storedReason,now,owner,now-3600).run();
    }
    existing = await findJob();
  }
  if (!existing) throw new RangeError();
  if (existing.stage === "ready") {
    if (existing.course_index !== -(parsed.poolIndex + 1) || !existing.frozen) throw new RangeError();
    const plan = JSON.parse(existing.frozen);
    requireCurrent(catalog,plan,auth);
    if (plan.assembly?.intentSig !== intentSig || !currentPin(plan,hash,auth) || !permitted(catalog,plan,auth) ||
        !await currentAssemblyContract(catalog,plan)) throw new RangeError();
    return {planId:existing.plan_id,jobId:existing.id,stage:"ready",...planSummaryResponse(plan)};
  }
  if (!existing.reason?.startsWith(`[${intentSig}] `)) throw new RangeError();
  const detail = existing.reason.slice(intentSig.length + 3);
  const reasonCode = detail.split(":")[0];
  return {planId:null,jobId:existing.id,stage:existing.stage,reasonCode,reason:detail};
}

// D1 serializes the attempt and every prior-exposure lookup in the same batch.
// A losing concurrent request cannot insert events for its discarded UUID.
export async function startPlan(db,catalog,owner,doc,auth,load,checkAdmission,guard,retireSource=false,checkFixedPacket) {
  const {planId,request} = doc;
  if (!nonce(request) || typeof planId!=="string" || planId.length!==36 || Object.keys(doc).length!==2)
    throw new RangeError();
  const row = await db.prepare("SELECT frozen FROM plans WHERE owner=? AND id=?").bind(owner,planId).first();
  if (!row) throw new RangeError();
  const plan = JSON.parse(row.frozen);
  if (!permitted(catalog,plan,auth)) throw new RangeError();
  const fixedC=plan.generated?.kind==="fixed-c",
    retired=retiredForStart(catalog,plan,auth);
  if(fixedC||retired||plan.archive){
    const fixedReplay=await db.prepare("SELECT * FROM attempts WHERE owner=? AND plan_id=? AND nonce=?")
      .bind(owner,planId,request).first();
    if(fixedReplay?.plan===row.frozen)return {row:fixedReplay};
  }
  if(retired||!startableC(auth,plan))
    throw new RangeError("supply retired");
  if ((retireSource && plan.edition?.mode === "A") ||
      (plan.assembly && !await currentAssemblyContract(catalog,plan))) {
    // An already-started attempt may be replayed while its members remain permitted.
    const started = await db.prepare("SELECT 1 FROM attempts WHERE owner=? AND plan_id=? AND nonce=?")
      .bind(owner,planId,request).first();
    if (!started) throw new RangeError("assembly contract changed");
  }
  if(plan.generated?.set_id && checkFixedPacket)await checkFixedPacket(plan);
  // Read once. A missing or damaged object must not consume a plan or its time.
  const prepared = await load(plan);
  if (checkAdmission) await checkAdmission();
  const id = crypto.randomUUID(), now = seconds();
  const fixedCUntil=fixedC?auth.cEditions.find(e=>e.key===plan.generated.edition&&
    e.approval===plan.generated.approval&&e.object===plan.generated.packet&&
    e.sitting===plan.edition.rules.sitting)?.until:null;
  if(fixedC&&(!Number.isSafeInteger(fixedCUntil)||fixedCUntil<=now))
    throw new RangeError("supply retired");
  const fresh=Boolean(fixedC&&plan.generated.fresh&&plan.generated.set_id);
  // The automatic path admits only one new start per set. An explicitly
  // selected replay is not restricted. Use D1's transaction, not an
  // in-memory lock, so separate tabs and isolates share the same guard.
  const freshGuard=fresh?` AND NOT EXISTS(SELECT 1 FROM attempts a WHERE a.owner=plans.owner
    AND json_extract(a.plan,'$.generated.kind')='fixed-c'
    AND json_extract(a.plan,'$.edition.rules.sitting')=?
    AND json_extract(a.plan,'$.generated.set_id')=?)`:"";
  // A study cutover must not interrupt a legacy course or an original pool.
  const studyHead=(fixedC||plan.generated?.study==="personal_study_approved")?auth?.studyHead:null;
  const studyGuard=studyHead?` AND EXISTS(SELECT 1 FROM private_study_head
    WHERE id=1 AND catalog=? AND cpin=? AND generation=?)`:"";
  const evidence=await exposureEvidence(db);
  const [, ,read] = await db.batch([
    db.prepare(`INSERT OR IGNORE INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,plan_id)
      SELECT ?,owner,?,?,frozen,json_extract(frozen,'$.label'),?,?+json_extract(frozen,'$.seconds'),id
      FROM plans WHERE owner=? AND id=? AND (SELECT count(*) FROM attempts WHERE owner=? AND started>?)<24${fixedC ? " AND unixepoch() < ?" : ""}${freshGuard}${studyGuard}${guard ? " AND json_extract(frozen,'$.catalog')=? AND json_extract(frozen,'$.admission')=? AND "+guard.sql : ""}`)
      .bind(id,request,JSON.stringify({planId}),now,now,owner,planId,owner,now-3600,...(fixedC?[fixedCUntil]:[]),...(fresh?[plan.edition.rules.sitting,plan.generated.set_id]:[]),
        ...(studyHead?[studyHead.catalog,studyHead.cpin,studyHead.generation]:[]),...(guard ? [guard.args[1],guard.args[0],...guard.args] : [])),
    db.prepare(`WITH entries AS (
      SELECT a.owner,a.id,a.started,j.key+1 pos,j.value->>'$.id' mid,
        j.value->>'$.family' fam,j.value->>'$.source' src
      FROM attempts a,json_each(a.plan,'$.entries') j WHERE a.id=? AND a.owner=?)
      INSERT INTO question_exposures
      SELECT e.owner,e.id,pos,mid,fam,src,
        EXISTS(SELECT 1 FROM exposures WHERE owner=e.owner AND member=mid)
          OR EXISTS(SELECT 1 FROM ${evidence} WHERE owner=e.owner AND member=mid AND attempt<>e.id),
        EXISTS(SELECT 1 FROM exposures WHERE owner=e.owner AND family=fam)
          OR EXISTS(SELECT 1 FROM ${evidence} WHERE owner=e.owner AND family=fam AND attempt<>e.id),
        CASE WHEN src IS NULL THEN NULL
          WHEN EXISTS(SELECT 1 FROM ${evidence} WHERE owner=e.owner AND source=src AND attempt<>e.id) THEN 1
          WHEN EXISTS(SELECT 1 FROM exposures WHERE owner=e.owner) THEN NULL
          ELSE 0 END,
        started,NULL FROM entries e`).bind(id,owner),
    db.prepare("SELECT * FROM attempts WHERE owner=? AND nonce=? AND plan_id=?").bind(owner,request,planId),
  ]);
  if (!read.results.length) {
    if(fresh&&await db.prepare(`SELECT 1 FROM attempts WHERE owner=?
      AND json_extract(plan,'$.edition.rules.sitting')=? AND json_extract(plan,'$.generated.set_id')=? LIMIT 1`)
      .bind(owner,plan.edition.rules.sitting,plan.generated.set_id).first())
      throw new RangeError("c set already started");
    throw new RangeError();
  }
  return {row:read.results[0],prepared};
}

export async function viewed(db,row,doc,now) {
  if (!row.plan_id || Object.keys(doc).length!==2 || !Number.isInteger(doc.position) ||
      doc.position<1 || doc.position>JSON.parse(row.plan).entries.length) throw new RangeError();
  await db.prepare(`UPDATE question_exposures SET viewed=? WHERE owner=? AND attempt=? AND position=?
    AND viewed IS NULL AND EXISTS(SELECT 1 FROM attempts WHERE id=? AND version>=0 AND result IS NULL AND deadline>?)`)
    .bind(now,row.owner,row.id,doc.position,row.id,now).run();
}

export async function snapshot(db,row,plan,view,keys,answers,selected,result,now) {
  const {rules} = plan.edition;
  const mode = studyMode(plan);
  const {results:events} = await db.prepare(`SELECT position,prior_member,prior_family,prior_source
    FROM question_exposures WHERE owner=? AND attempt=? ORDER BY position`).bind(row.owner,row.id).all();
  if (events.length!==view.questions.length) throw new RangeError();
  const parts = view.questions.flatMap((q,i)=>{
    const {binding:{meta},source,order} = plan.entries[i];
    const {prior_member:member,prior_family:family,prior_source:original} = events[i];
    // Newly approved C packages bind the designated skill without
    // requiring a calibrated difficulty or step count.
    const skills=meta.demand?.skills??((plan.generated?.set_id&&mode==="C")||
      plan.generated?.study==="personal_study_approved"?meta.secondary:[]);
    return q.parts.map((p,j)=>{
      const chosen = answers[p.slot];
      const status = q.optional && selected!==q.number ? (selected===null?"unselected":"excluded")
        : !chosen?"unanswered":answerMatches(keys[p.slot],chosen)?"correct":"wrong";
      return {slot:p.slot,id:meta.id,revision:meta.revision,family:meta.family,source,
        topic:meta.topic,secondary:meta.secondary,prior:{member,family,source:original},
        ...(skills?.length ? {skills:[...new Set(skills)]} : {}),
        first:member||family||original ? false : source && original===null ? null : true,
        choice:chosen?order[j][Number(chosen)-1]:null,
        status,points:p.points,earned:status==="correct"?p.points:0};
    });
  });
  const finished = Math.min(now,row.deadline);
  const subject = rules.profile?.subject ?? rules.subject;
  const sitting = rules.sitting ?? null;
  const ruleRevision = rules.profile?.revision ?? rules.revision;
  return JSON.stringify({schema:1,planId:row.plan_id,subject,mode,
    sitting,ruleRevision,selected,...result,parts,
    ...(plan.assembly ? {assembly:{poolId:plan.assembly.poolId,kind:plan.assembly.kind,
      seed:plan.assembly.seed,policy:plan.assembly.policy,topic:plan.assembly.topic ?? null,
      requested:plan.assembly.requested}} : {}),
    finished,elapsed:Math.max(0,finished-row.started),activity:null});
}
