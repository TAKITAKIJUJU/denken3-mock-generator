// Isolated handlers. The Worker supplies the authenticated owner and
// authorized catalog; never accept a topic recommendation from the browser.
import {analysis,checkedSnapshot,limit,withPlan,primaryKey,weakSupply,canonicalTopic,describeTopic} from "./analysis.mjs";
import {allowedMember,permitted} from "./contracts.mjs";
import {validatePoolStructure} from "./assembly.mjs";
import {createPlan,studyMode} from "./plans.mjs";

const valid = ok => { if (!ok) throw new RangeError(); };
const token = s => typeof s==="string" && /^[\w-]{16,100}$/.test(s);
const days90 = 90*86400;

export function evidence(row,s,catalog,auth) {
  if (!row.plan_id || row.plan_id!==s.planId || !auth?.ok) return false;
  const plan = JSON.parse(row.plan);
  const rules = plan.edition?.rules;
  if (!rules || (rules.profile?.subject ?? rules.subject)!==s.subject ||
      studyMode(plan)!==s.mode || !permitted(catalog,plan,auth)) return false;
  // A stale member or a mismatched snapshot cannot authorize a review link
  // or provide evidence for F, even if the stored score is still readable.
  const expected = new Map();
  for (const [i,entry] of plan.entries.entries())
    for (const j of entry.order.keys()) expected.set((i+1)+"."+(j+1),entry.binding.meta);
  for (const p of s.parts) {
    const meta = expected.get(p.slot);
    if (!meta || meta.id!==p.id || meta.revision!==p.revision ||
        meta.family!==p.family || meta.topic!==p.topic) return false;
    expected.delete(p.slot);
  }
  return expected.size===0;
}

function failure(reasonCode,message,stage="insufficient") {
  return {ok:false,stage,reasonCode,reason:reasonCode+": "+message};
}

// The pool is a signed E supply contract. F changes only the choice of
// primary topic, never the membership, timing, score or permission rules.
export async function reinforce(db,catalog,hash,owner,doc,load,auth) {
  valid(catalog.schema===2 && auth?.ok && token(doc.request) && typeof doc.poolId==="string" &&
    Number.isInteger(doc.size) && doc.size>0 && ["random","unseen"].includes(doc.policy) &&
    Object.keys(doc).length===4);
  const candidate = catalog.pools?.find(p=>p.active && p.id===doc.poolId);
  valid(candidate?.kind==="topic_drill" && doc.size<=candidate.rules.maxQuestions);
  validatePoolStructure(candidate,auth);
  return createPlan(db,catalog,hash,owner,{...doc,topic:"all"},load,auth,async (pool,seen,now)=>{
    const args = new URLSearchParams({subject:pool.subject,days:"90"});
    const report = await analysis(db,owner,args,now,{eligible:(row,s)=>evidence(row,s,catalog,auth)});
    if (!report.weaknessComplete)
      return failure("incomplete_window","直近90日全体を確認できないため判定を保留しています。","hold");
    const graded = report.weaknesses.filter(w=>w.state!=="insufficient_data");
    if (!graded.length)
      return failure("insufficient_data","現在有効な採点履歴で、主分野ごとに90日以内・2受験・10欄以上が必要です。");
    const weak = graded.filter(w=>w.state==="weak");
    if (!weak.length) return failure("no_weakness","判定可能な分野に弱点候補はありません。");

    // Respect the existing ordering by point loss rate and lost points.
    // Skip a category without authorized/eligible stock. Never fall back
    // to an unrelated topic, include uncertain exposures as firsts or mix
    // answers from separate B questions. The assembler checks again below.
    const declared = new Set(pool.topics.map(t=>t.id));
    const supply = new Set();
    let held = false;
    for (const key of pool.keys) {
      const member = catalog.members[key], meta = member?.binding?.meta;
      if (!meta || !declared.has(meta.topic) || meta.topic==="all") continue;
      if (!allowedMember(member,key,auth)) {
        if (weak.some(w=>w.topic===primaryKey(pool.subject,meta.topic))) held=true;
        continue;
      }
      if (doc.policy==="unseen") {
        const {id,family,origin} = meta;
        if (seen.members.has(id) || seen.families.has(family)) continue;
        if (origin.kind!=="original" && (seen.hasLegacy ||
            seen.sources.has(origin.sitting+":"+origin.position))) continue;
      }
      supply.add(meta.topic);
    }
    const target = weakSupply(pool.subject,weak,supply);
    if (!target) return held
      ? failure("approval_insufficient","弱点候補に利用保留中の教材があります。","hold")
      : failure("supply_insufficient","弱点候補の条件に合う教材がありません。");
    const {topic,basis:{attempts,gradedParts,pointRatePermille,lostPoints,exposure}} = target;
    return {ok:true,topic,basis:{attempts,gradedParts,pointRatePermille,lostPoints,exposure},
      note:"直近90日の有効な採点履歴 "+attempts+"受験・"+gradedParts+"欄、失点"+lostPoints+"点から選んだ弱点補強。"};
  });
}

// Return only links into already-graded, owner-scoped sessions. The normal
// session endpoint checks eligibility again before it can supply any content.
export async function mistakes(db,catalog,owner,params,now,auth,life=null) {
  const f = {subject:"theory",mode:"all",topic:"",days:"90",status:"all"};
  const seen = new Set();
  for (const [key,value] of params) {
    valid(Object.hasOwn(f,key) && !seen.has(key));
    seen.add(key);
    f[key]=value;
  }
  valid(catalog.schema===2 && ["theory","power","law"].includes(f.subject) &&
    ["all","A","B","C","D","E","F"].includes(f.mode) && ["all","30","90"].includes(f.days) &&
    ["all","wrong","unanswered"].includes(f.status) && f.topic.length<=128 && !/[\u0000-\u001f\u007f]/u.test(f.topic));
  if (f.topic) f.topic=primaryKey(f.subject,f.topic);
  const since = f.days==="all" ? 0 : now-(f.days==="90" ? days90 : 30*86400);
  const {results} = await db.prepare(withPlan).bind(owner,f.subject,since,now,limit+1).all();
  const rows=[];
  const states=life && await life.states(db,owner,results.slice(0,limit).map(r=>JSON.parse(r.plan)));
  let partTruncated=false;
  outer: for (const row of results.slice(0,limit)) {
    const s=checkedSnapshot(row,f.subject);
    if (f.mode!=="all" && s.mode!==f.mode) continue;
    const generated=life && JSON.parse(row.plan).generated;
    const archived=Boolean(generated && !life.readable(states.get(row.plan_id)));
    const available=!archived && evidence(row,s,catalog,auth);
    for (const p of s.parts) {
      if (!["wrong","unanswered"].includes(p.status) ||
          (f.status!=="all" && p.status!==f.status) || (f.topic && primaryKey(f.subject,p.topic)!==f.topic)) continue;
      if (rows.length===limit) { partTruncated=true; break outer; }
      rows.push({id:available ? row.id : null,available,...(archived?{archived:true}:{}),finished:row.finished,mode:s.mode,
        topic:p.topic,primaryId:canonicalTopic(f.subject,p.topic),slot:available ? p.slot : null,position:available ? Number(p.slot.split(".")[0]) : null,
        status:p.status,first:p.first});
    }
  }
  const primaryTopics=[...new Set(rows.map(r=>r.primaryId??r.topic))].sort().map(k=>describeTopic(f.subject,k));
  return {rows,primaryTopics,limit,truncated:results.length>limit || partTruncated,attemptTruncated:results.length>limit,partTruncated};
}

// End is derived from the last server time and a monotonic client interval.
// These are bounded self-observations, not proof of attendance or a stopwatch.
export async function recordActivity(db,owner,doc,now,catalog,auth) {
  const {id,token:key,seconds,end} = doc;
  valid(catalog.schema===2 && auth?.ok && Object.keys(doc).length===4 &&
    token(id) && id.length===36 && token(key) && Number.isSafeInteger(seconds) && seconds>=1 &&
    seconds<=30 && Number.isSafeInteger(end) && end>=seconds && end<=now);
  const begin=end-seconds;
  const row=await db.prepare("SELECT plan FROM attempts WHERE owner=? AND id=? AND plan_id IS NOT NULL")
    .bind(owner,id).first();
  valid(row && permitted(catalog,JSON.parse(row.plan),auth));
  // Both state checks and quotas run inside the write. A retry after a lost
  // response may only read back its own exact, previously accepted interval.
  const [,read] = await db.batch([
    db.prepare(`INSERT INTO study_intervals(owner,token,attempt,t0,t1,received)
      SELECT owner,?,id,?,?,? FROM attempts
      WHERE owner=? AND id=? AND version>=0 AND plan_id IS NOT NULL AND result IS NULL
        AND started<=? AND deadline>? AND ? >= ?
        AND (SELECT count(*) FROM study_intervals WHERE owner=? AND attempt=?)<960
        AND (SELECT count(*) FROM study_intervals WHERE owner=? AND received>?)<720
      ON CONFLICT(owner,token) DO NOTHING`)
      .bind(key,begin,end,now,owner,id,begin,now,end,now-90,owner,id,owner,now-3600),
    db.prepare("SELECT attempt,t0,t1 FROM study_intervals WHERE owner=? AND token=?").bind(owner,key),
  ]);
  const saved = read.results[0];
  valid(saved?.attempt===id && saved.t0===begin && saved.t1===end);
  return {received:true};
}
