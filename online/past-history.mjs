// Past-exam ("過去問そのまま") score history projection over existing D1 attempts.
// Read-only over immutable graded rows; never returns stems, choices, keys, or explanations.
const pastHistoryPageSize = 100;

export const subjectLabels = Object.freeze({
  theory: "理論",
  power: "電力",
  law: "法規",
});

const validSubjects = new Set(Object.keys(subjectLabels));
const sittingPattern = /^(theory|power|law):(\d{4}):(first|second|annual)$/;
const termSuffix = Object.freeze({first: "上", second: "下", annual: ""});
const pad2 = n => String(n).padStart(2, "0");

export function formatJst(epochSeconds) {
  if (!Number.isFinite(epochSeconds)) return "";
  const d = new Date((Math.floor(epochSeconds) + 9 * 3600) * 1000);
  return `${d.getUTCFullYear()}/${pad2(d.getUTCMonth() + 1)}/${pad2(d.getUTCDate())} ${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}`;
}

export function formatIsoJst(epochSeconds) {
  if (!Number.isFinite(epochSeconds)) return "";
  const d = new Date((Math.floor(epochSeconds) + 9 * 3600) * 1000);
  return `${d.getUTCFullYear()}-${pad2(d.getUTCMonth() + 1)}-${pad2(d.getUTCDate())}T${pad2(d.getUTCHours())}:${pad2(d.getUTCMinutes())}:${pad2(d.getUTCSeconds())}+09:00`;
}

export function formatSittingLabel(year, term, fallback = "") {
  if (Number.isInteger(year) && year >= 1900 && year <= 2200) {
    const era = year >= 2019 ? "R" + (year - 2018)
      : year >= 1989 ? "H" + (year - 1988)
      : year + "年";
    return era + (termSuffix[term] ?? "");
  }
  return fallback || "過去問";
}

function parseFilter(params) {
  let subject = "all";
  let seen = false;
  if (params) {
    for (const [key, value] of params) {
      if (key !== "subject" || seen) throw new RangeError("invalid past-history query");
      seen = true;
      subject = value;
    }
  }
  if (subject !== "all" && !validSubjects.has(subject))
    throw new RangeError("invalid past-history subject");
  return subject;
}

function parseJson(raw) {
  if (typeof raw !== "string") return null;
  try {
    const v = JSON.parse(raw);
    return v && typeof v === "object" && !Array.isArray(v) ? v : null;
  } catch {
    return null;
  }
}

function extractParts(snapshot) {
  if (!snapshot || !Array.isArray(snapshot.parts) || !snapshot.parts.length) {
    return {correctCount: null, questionCount: null};
  }
  let correctCount = 0;
  let activeCount = 0;
  for (const part of snapshot.parts) {
    if (!part || part.status === "excluded" || part.status === "unselected") continue;
    activeCount++;
    if (part.status === "correct") correctCount++;
  }
  const unselected = Number.isSafeInteger(snapshot.unselected) && snapshot.unselected > 0
    ? snapshot.unselected : 0;
  return {correctCount, questionCount: activeCount + unselected};
}

function extractPastRecord(row) {
  const result = parseJson(row.result);
  const plan = parseJson(row.plan);
  if (!result || !plan) return null;
  if (plan.generated || plan.assembly) return null;
  const snapshot = parseJson(row.snapshot);
  const isPast = Boolean(plan.archive) || plan.edition?.mode === "A" || snapshot?.mode === "A";
  if (!isPast) return null;

  const subject = snapshot?.subject
    ?? plan.edition?.rules?.subject
    ?? plan.edition?.rules?.profile?.subject
    ?? null;
  if (!validSubjects.has(subject)) return null;

  const score = Number.isSafeInteger(result.score) ? result.score
    : Number.isSafeInteger(snapshot?.score) ? snapshot.score : null;
  const maximum = Number.isSafeInteger(result.maximum) && result.maximum > 0 ? result.maximum
    : Number.isSafeInteger(snapshot?.maximum) && snapshot.maximum > 0 ? snapshot.maximum
    : Number.isSafeInteger(plan.maximum) && plan.maximum > 0 ? plan.maximum : null;
  if (score === null || maximum === null || score < 0 || score > maximum) return null;

  const rawSitting = snapshot?.sitting ?? plan.edition?.rules?.sitting ?? null;
  const match = typeof rawSitting === "string" ? sittingPattern.exec(rawSitting) : null;
  let year = match ? Number(match[2]) : null;
  let term = match ? match[3] : null;
  if (year === null && Number.isInteger(plan.edition?.rules?.year)) {
    year = plan.edition.rules.year;
    term = typeof plan.edition.rules.term === "string" ? plan.edition.rules.term : "annual";
  }
  const sitting = match ? rawSitting
    : year !== null ? `${subject}:${year}:${term ?? "annual"}` : null;

  const label = typeof row.label === "string" && row.label.trim()
    ? row.label
    : typeof plan.label === "string" && plan.label.trim()
      ? plan.label
      : `${subjectLabels[subject]} ${formatSittingLabel(year, term)}`;
  const sittingLabel = formatSittingLabel(year, term, label);
  const finished = Number.isFinite(snapshot?.finished) ? Math.floor(snapshot.finished)
    : Number.isFinite(row.started) ? Math.floor(row.started) : 0;

  const {correctCount, questionCount} = extractParts(snapshot);
  const accuracyPermille = questionCount !== null && questionCount > 0
    ? Math.round(correctCount * 1000 / questionCount)
    : Math.round(score * 1000 / maximum);
  const accuracyPercent = Number((accuracyPermille / 10).toFixed(1));
  const passLine = maximum === 100 ? 60 : Math.ceil(maximum * 3 / 5);
  const passed = score >= passLine;

  return {
    _rowid: Number(row.rowid ?? 0),
    _sittingKey: sitting ?? `${subject}:${label}`,
    id: row.id,
    subject,
    subjectLabel: subjectLabels[subject],
    sitting,
    year,
    term,
    sittingLabel,
    label,
    finished,
    finishedJst: formatJst(finished),
    finishedIsoJst: formatIsoJst(finished),
    score,
    maximum,
    correctCount,
    questionCount,
    accuracyPermille,
    accuracyPercent,
    passLine,
    passed,
  };
}

const compareScoreRate=(a,b)=>{
  const diff=BigInt(a.score)*BigInt(b.maximum)-BigInt(b.score)*BigInt(a.maximum);
  return diff===0n?0:diff>0n?1:-1;
};
const highest=items=>items.reduce((best,item)=>!best||compareScoreRate(item,best)>0?item:best,null);
const delta=(last,prev)=>prev&&last.maximum===prev.maximum?last.score-prev.score:null;
export function aggregatePastHistory(rows, subjectFilter = "all") {
  const subjectCounts = {all: 0, theory: 0, power: 0, law: 0};
  const filtered = [];
  for (const row of rows) {
    const rec = extractPastRecord(row);
    if (!rec) continue;
    subjectCounts.all++;
    subjectCounts[rec.subject]++;
    if (subjectFilter === "all" || rec.subject === subjectFilter) {
      filtered.push(rec);
    }
  }
  // Ensure deterministic ascending order before computing per-sitting sequence and deltas.
  filtered.sort((a, b) => (a.finished - b.finished) || (a._rowid - b._rowid));

  const bySitting = new Map();
  for (const rec of filtered) {
    let group = bySitting.get(rec._sittingKey);
    if (!group) {
      group = [];
      bySitting.set(rec._sittingKey, group);
    }
    group.push(rec);
  }

  const enriched = [];
  const sittingSummaries = [];
  for (const [sittingKey, group] of bySitting.entries()) {
    const sittingAttemptCount = group.length;
    const best=highest(group);
    const sittingBestScore=best.score;
    const scores = [];
    for (let i = 0; i < group.length; i++) {
      const item = group[i];
      scores.push(item.score);
      const deltaFromPrevious=delta(item,i===0?null:group[i-1]);
      enriched.push({
        ...item,
        attemptNumber: i + 1,
        sittingAttemptCount,
        sittingBestScore,
        sittingBestMaximum:best.maximum,
        deltaFromPrevious,
        isBest:compareScoreRate(item,best)===0,
      });
    }
    const latest = group[group.length - 1];
    const prev = group.length > 1 ? group[group.length - 2] : null;
    sittingSummaries.push({
      _latestRowid: latest._rowid,
      sitting: latest.sitting ?? sittingKey,
      subject: latest.subject,
      subjectLabel: latest.subjectLabel,
      year: latest.year,
      term: latest.term,
      sittingLabel: latest.sittingLabel,
      label: latest.label,
      attemptCount: sittingAttemptCount,
      bestScore: sittingBestScore,
      maximum:best.maximum,
      passLine:best.passLine,
      passed:group.some(item=>item.passed),
      latestScore: latest.score,
      latestFinished: latest.finished,
      latestFinishedJst: latest.finishedJst,
      latestDelta:delta(latest,prev),
      scores,
      progression:group.every(item=>item.maximum===latest.maximum)?scores.join(" → ")+"点":
        group.map(item=>item.score+"/"+item.maximum).join(" → ")+"点",
      latestAttemptId: latest.id,
    });
  }

  // Display order: newest first.
  enriched.sort((a, b) => (b.finished - a.finished) || (b._rowid - a._rowid));
  const entries = enriched.map(({_rowid, _sittingKey, ...pub}) => pub);

  sittingSummaries.sort((a, b) => (b.latestFinished - a.latestFinished) || (b._latestRowid - a._latestRowid));
  const sittings = sittingSummaries.map(({_latestRowid, ...pub}) => pub);

  let passedAttempts = 0;
  const best=highest(entries);
  for(const entry of entries) if(entry.passed) passedAttempts++;
  const passedSittings = sittings.filter(s => s.passed).length;

  return {
    kind: "past",
    subject: subjectFilter,
    summary: {
      totalAttempts: entries.length,
      passedAttempts,
      uniqueSittings: bySitting.size,
      passedSittings,
      bestScore:best?.score??null,
      bestMaximum:best?.maximum??null,
      latestScore: entries.length ? entries[0].score : null,
      subjectCounts,
    },
    sittings,
    entries,
  };
}

export async function pastHistory(db, owner, params) {
  const subjectFilter = parseFilter(params);
  // Owner-scoped descending rowid keyset paging. No offset drift or lost
  // oldest/newest records at an arbitrary 2,000-row limit.
  const rows=[]; let before=null;
  for(;;){
    const select=`SELECT rowid, id, label, started, result, plan, snapshot FROM attempts WHERE owner=? AND result IS NOT NULL`;
    const q=db.prepare(select+(before===null?"":" AND rowid<?")+" ORDER BY rowid DESC LIMIT ?");
    const {results}=await (before===null?q.bind(owner,pastHistoryPageSize):q.bind(owner,before,pastHistoryPageSize)).all();
    rows.push(...results);
    if(results.length<pastHistoryPageSize)break;
    const next=results.at(-1).rowid;
    if(!Number.isSafeInteger(next)||(before!==null&&next>=before))throw new RangeError("invalid history cursor");
    before=next;
  }
  return {...aggregatePastHistory(rows,subjectFilter),truncated:false};
}

// Past-only management. Old Workers do not recognize negative versions. Remove a
// confirmed unfinished session atomically and preserve its exposure/time evidence
// separately, so even the original Worker cannot resume or auto-score that id.
export function isPastAttempt(plan) {
  return !!plan && !plan.generated && !plan.assembly && !plan.ownerNatural && !plan.ownerPractice
    && plan.edition?.mode === "A";
}
export function pastAttemptFields(row, plan, discardReady=true) {
  if (!isPastAttempt(plan)) return {};
  const answers=parseJson(row.answers);
  const valid=answers && Object.entries(answers).every(([k,v])=>/^\d+\.\d+$/.test(k)&&typeof v==="string"&&/^[1-5]$/.test(v));
  return {pastAttempt:true, answeredCount:valid?Object.keys(answers).length:null,
    canDiscard:discardReady && !!valid && row.result===null && Number.isSafeInteger(row.version) && row.version>=0,
    ...(row.result===null && valid?{write_version:row.version}:{})};
}
export async function hasPastDiscardAudit(db) {
  // May run against a pre-migration DB. Never fall back to a less safe delete.
  const row=await db.prepare(`SELECT count(*) AS n FROM sqlite_master WHERE
    (type='table' AND name IN ('past_discard_receipts','past_discard_exposures','past_discard_intervals'))
    OR (type='view' AND name='past_all_exposures') OR (type='trigger' AND name='past_discard_no_restart')`).first();
  return row?.n===5;
}
export async function discardPastAttempt(db,owner,doc) {
  if(Object.keys(doc).length!==3||doc.confirm!==true||typeof doc.id!=="string"||
     !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(doc.id)||
     !Number.isSafeInteger(doc.write_version)||doc.write_version<0)throw new RangeError();
  if(!await hasPastDiscardAudit(db))return 503;
  const find=()=>db.prepare("SELECT plan,plan_id,result,snapshot,version,answers FROM attempts WHERE owner=? AND id=?").bind(owner,doc.id).first();
  const receipt=()=>db.prepare("SELECT revision FROM past_discard_receipts WHERE owner=? AND attempt=?").bind(owner,doc.id).first();
  const row=await find();
  if(!row){const prev=await receipt();return !prev?404:prev.revision===doc.write_version?200:409;}
  if(!row.plan_id||row.result!==null||row.snapshot!==null||row.version!==doc.write_version||
     !pastAttemptFields(row,parseJson(row.plan)).canDiscard)return 409;
  const op=crypto.randomUUID();
  const admitted="EXISTS(SELECT 1 FROM past_discard_receipts WHERE owner=? AND attempt=? AND operation=?)";
  const own=[owner,doc.id,op];
  // D1 batch runs as one DB transaction. Every destructive statement requires
  // THIS transaction's freshly minted receipt, not merely a previous receipt.
  const batch=await db.batch([
    db.prepare(`INSERT INTO past_discard_receipts(owner,attempt,plan_id,start_nonce,revision,operation,discarded)
      SELECT a.owner,a.id,a.plan_id,a.nonce,a.version,?,unixepoch() FROM attempts a JOIN plans p
        ON p.id=a.plan_id AND p.owner=a.owner AND p.frozen=a.plan
      WHERE a.owner=? AND a.id=? AND a.plan_id=? AND a.plan=? AND a.version=?
        AND a.result IS NULL AND a.snapshot IS NULL
        AND json_extract(a.plan,'$.edition.mode')='A'
        AND json_extract(a.plan,'$.generated') IS NULL AND json_extract(a.plan,'$.assembly') IS NULL
        AND json_extract(a.plan,'$.ownerNatural') IS NULL AND json_extract(a.plan,'$.ownerPractice') IS NULL
        AND NOT EXISTS(SELECT 1 FROM material_life WHERE owner=a.owner AND plan_id=a.plan_id)
        AND NOT EXISTS(SELECT 1 FROM instant_members WHERE owner=a.owner AND plan_id=a.plan_id)
      ON CONFLICT DO NOTHING`).bind(op,owner,doc.id,row.plan_id,row.plan,doc.write_version),
    db.prepare(`INSERT INTO past_discard_exposures(owner,attempt,position,member,family,source,prior_member,prior_family,prior_source,exposed,viewed)
      SELECT owner,attempt,position,member,family,source,prior_member,prior_family,prior_source,exposed,viewed FROM question_exposures
      WHERE owner=? AND attempt=? AND ${admitted}`).bind(owner,doc.id,...own),
    db.prepare(`INSERT INTO past_discard_intervals(owner,token,attempt,t0,t1,received)
      SELECT owner,token,attempt,t0,t1,received FROM study_intervals WHERE owner=? AND attempt=? AND ${admitted}`).bind(owner,doc.id,...own),
    db.prepare(`DELETE FROM question_exposures WHERE owner=? AND attempt=? AND ${admitted}`).bind(owner,doc.id,...own),
    db.prepare(`DELETE FROM study_intervals WHERE owner=? AND attempt=? AND ${admitted}`).bind(owner,doc.id,...own),
    db.prepare(`DELETE FROM attempts WHERE owner=? AND id=? AND plan_id=? AND plan=? AND version=?
      AND result IS NULL AND snapshot IS NULL AND ${admitted}`).bind(owner,doc.id,row.plan_id,row.plan,doc.write_version,...own),
    // Normal source-generation jobs can reference the original frozen plan.
    // Preserve them, and their plan. The schema-level no-restart guard applies
    // to those plans on the predecessor too. Only a proven orphan is removable.
    db.prepare(`DELETE FROM plans WHERE owner=? AND id=? AND frozen=? AND ${admitted}
      AND NOT EXISTS(SELECT 1 FROM attempts WHERE plan_id=plans.id)
      AND NOT EXISTS(SELECT 1 FROM generation_jobs WHERE plan_id=plans.id)
      AND NOT EXISTS(SELECT 1 FROM material_life WHERE plan_id=plans.id)
      AND NOT EXISTS(SELECT 1 FROM instant_members WHERE plan_id=plans.id)`).bind(owner,row.plan_id,row.plan,...own),
  ]);
  if(batch[0].meta.changes===1&&batch[5].meta.changes===1)return 200;
  const prev=await receipt();return prev?.revision===doc.write_version?200:409;
}
