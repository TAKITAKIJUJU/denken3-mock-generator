import {prepare,permitted,summary} from "./contracts.mjs";

const nonce = n=>typeof n==="string" && /^[\w-]{16,100}$/.test(n);
const seconds = ()=>Math.floor(Date.now()/1000);

export async function createPlan(db,catalog,hash,owner,doc,load,auth) {
  const {index,request} = doc;
  if (!Number.isInteger(index) || !nonce(request) || Object.keys(doc).length!==2) throw new RangeError();
  const find = ()=>db.prepare(`SELECT p.*,j.id job FROM plans p JOIN generation_jobs j
    ON j.owner=p.owner AND j.plan_id=p.id WHERE p.owner=? AND p.nonce=?`).bind(owner,request).first();
  let row = await find();
  if (!row) {
    const course = catalog.courses[index];
    const plan = await prepare(catalog,course,hash,load,auth);
    const id = crypto.randomUUID(), now = seconds();
    await db.batch([
      db.prepare(`INSERT OR IGNORE INTO plans(id,owner,nonce,course_index,created,frozen)
        SELECT ?,?,?,?,?,? WHERE (SELECT count(*) FROM plans WHERE owner=? AND created>?)<24`)
        .bind(id,owner,request,index,now,JSON.stringify(plan),owner,now-3600),
      db.prepare(`INSERT INTO generation_jobs(id,owner,dedupe,kind,stage,plan_id,updated)
        SELECT ?,owner,nonce,?,'ready',id,created FROM plans WHERE id=? AND owner=?`)
        .bind(crypto.randomUUID(),course.mode==="A"?"source":course.mode==="C"?"variant":"assembly",id,owner),
    ]);
    row = await find();
  }
  if (!row || row.course_index!==index) throw new RangeError();
  const plan = JSON.parse(row.frozen);
  if (!permitted(catalog,plan,auth)) throw new RangeError();
  return {planId:row.id,jobId:row.job,stage:"ready",...summary(plan.edition)};
}

// D1 serializes the attempt and every prior-exposure lookup in the same batch.
// A losing concurrent request cannot insert events for its discarded UUID.
export async function startPlan(db,catalog,owner,doc,auth,load) {
  const {planId,request} = doc;
  if (!nonce(request) || typeof planId!=="string" || planId.length!==36 || Object.keys(doc).length!==2)
    throw new RangeError();
  const row = await db.prepare("SELECT frozen FROM plans WHERE owner=? AND id=?").bind(owner,planId).first();
  if (!row) throw new RangeError();
  const plan = JSON.parse(row.frozen);
  if (!permitted(catalog,plan,auth)) throw new RangeError();
  // Read once. A missing or damaged object must not consume a plan or its time.
  const questions = await load(plan);
  const id = crypto.randomUUID(), now = seconds();
  const [, ,read] = await db.batch([
    db.prepare(`INSERT OR IGNORE INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,plan_id)
      SELECT ?,owner,?,?,frozen,json_extract(frozen,'$.label'),?,?+json_extract(frozen,'$.seconds'),id
      FROM plans WHERE owner=? AND id=? AND (SELECT count(*) FROM attempts WHERE owner=? AND started>?)<24`)
      .bind(id,request,JSON.stringify({planId}),now,now,owner,planId,owner,now-3600),
    db.prepare(`WITH entries AS (
      SELECT a.owner,a.id,a.started,j.key+1 pos,j.value->>'$.id' mid,
        j.value->>'$.family' fam,j.value->>'$.source' src
      FROM attempts a,json_each(a.plan,'$.entries') j WHERE a.id=? AND a.owner=?)
      INSERT INTO question_exposures
      SELECT e.owner,e.id,pos,mid,fam,src,
        EXISTS(SELECT 1 FROM exposures WHERE owner=e.owner AND member=mid)
          OR EXISTS(SELECT 1 FROM question_exposures WHERE owner=e.owner AND member=mid AND attempt<>e.id),
        EXISTS(SELECT 1 FROM exposures WHERE owner=e.owner AND family=fam)
          OR EXISTS(SELECT 1 FROM question_exposures WHERE owner=e.owner AND family=fam AND attempt<>e.id),
        CASE WHEN src IS NULL THEN NULL
          WHEN EXISTS(SELECT 1 FROM question_exposures WHERE owner=e.owner AND source=src AND attempt<>e.id) THEN 1
          WHEN EXISTS(SELECT 1 FROM exposures WHERE owner=e.owner) THEN NULL
          ELSE 0 END,
        started,NULL FROM entries e`).bind(id,owner),
    db.prepare("SELECT * FROM attempts WHERE owner=? AND nonce=? AND plan_id=?").bind(owner,request,planId),
  ]);
  if (!read.results.length) throw new RangeError();
  return {row:read.results[0],questions};
}

export async function viewed(db,row,doc,now) {
  if (!row.plan_id || Object.keys(doc).length!==2 || !Number.isInteger(doc.position) ||
      doc.position<1 || doc.position>JSON.parse(row.plan).entries.length) throw new RangeError();
  await db.prepare(`UPDATE question_exposures SET viewed=? WHERE owner=? AND attempt=? AND position=?
    AND viewed IS NULL AND EXISTS(SELECT 1 FROM attempts WHERE id=? AND result IS NULL AND deadline>?)`)
    .bind(now,row.owner,row.id,doc.position,row.id,now).run();
}

export async function snapshot(db,row,plan,view,keys,answers,selected,result,now) {
  const {rules,mode} = plan.edition;
  const {results:events} = await db.prepare(`SELECT position,prior_member,prior_family,prior_source
    FROM question_exposures WHERE owner=? AND attempt=? ORDER BY position`).bind(row.owner,row.id).all();
  if (events.length!==view.questions.length) throw new RangeError();
  const parts = view.questions.flatMap((q,i)=>{
    const {binding:{meta},source,order} = plan.entries[i];
    const {prior_member:member,prior_family:family,prior_source:original} = events[i];
    return q.parts.map((p,j)=>{
      const chosen = answers[p.slot];
      const status = q.optional && selected!==q.number ? (selected===null?"unselected":"excluded")
        : !chosen?"unanswered":chosen===String(keys[p.slot].correct)?"correct":"wrong";
      return {slot:p.slot,id:meta.id,revision:meta.revision,family:meta.family,source,
        topic:meta.topic,secondary:meta.secondary,prior:{member,family,source:original},
        first:member||family||original ? false : source && original===null ? null : true,
        choice:chosen?order[j][Number(chosen)-1]:null,
        status,points:p.points,earned:status==="correct"?p.points:0};
    });
  });
  const finished = Math.min(now,row.deadline);
  return JSON.stringify({schema:1,planId:row.plan_id,subject:rules.profile.subject,mode,
    sitting:rules.sitting,ruleRevision:rules.profile.revision,selected,...result,parts,
    finished,elapsed:Math.max(0,finished-row.started),activity:null});
}
