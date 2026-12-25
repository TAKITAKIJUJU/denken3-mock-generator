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

export async function pastHistory(db, owner, params, dashboardContext=null) {
  const copy=new URLSearchParams(params);
  const detail=copy.getAll("dashboard");
  if(detail.length&&(detail.length!==1||detail[0]!=="1"||!dashboardContext))throw new RangeError("invalid dashboard query");
  copy.delete("dashboard");
  const subjectFilter=parseFilter(copy);
  // Owner-scoped descending rowid keyset paging. No offset drift or lost
  // oldest/newest records at an arbitrary 2,000-row limit.
  const rows=[]; let before=null;
  for(;;){
    const select=`SELECT rowid, id, label, started, result, plan, snapshot${detail.length?", answers":""} FROM attempts WHERE owner=? AND result IS NOT NULL`;
    const q=db.prepare(select+(before===null?"":" AND rowid<?")+" ORDER BY rowid DESC LIMIT ?");
    const {results}=await (before===null?q.bind(owner,pastHistoryPageSize):q.bind(owner,before,pastHistoryPageSize)).all();
    rows.push(...results);
    if(results.length<pastHistoryPageSize)break;
    const next=results.at(-1).rowid;
    if(!Number.isSafeInteger(next)||(before!==null&&next>=before))throw new RangeError("invalid history cursor");
    before=next;
  }
  if(!detail.length)return {...aggregatePastHistory(rows,subjectFilter),truncated:false};
  const seen=new Set();
  const past=rows.filter(row=>{
    if(seen.has(row.id))return false;seen.add(row.id);
    const p=parseJson(row.plan),snap=parseJson(row.snapshot);
    return p&&!p.generated&&!p.assembly&&!p.ownerNatural&&!p.ownerPractice&&
      (p.edition?.mode==="A"||p.archive)&&(!snap||snap.mode==="A");
  });
  const history=aggregatePastHistory(past,subjectFilter);
  return {...history,entries:await dashboardDetails(past,history,dashboardContext),dashboard:true,truncated:false};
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

// CP38 compact private join index: exact current archive SHA; source tags only on unambiguous audited links.
const cp38ArchiveIndex = {"278d87529198f2bea6a8f24628d47adde290385cc8ecaa4e78a131e992be3ec5":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[1],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[3],5]]],["7","A","送電",[["",[5],5]]],["8","A",null,[["",[1],5]]],["9","A",null,[["",[3],5]]],["10","A","送電",[["",[4],5]]],["11","A",null,[["",[3],5]]],["12","A",null,[["",[4],5]]],["13","A","送電",[["",[3],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[3],5],["(b)",[2],5]]],["16","B",null,[["(a)",[5],5],["(b)",[1],5]]],["17","B",null,[["(a)",[2],5],["(b)",[3],5]]]],"a8885d7a7bbe2d79198f44b62c92988e05d1b1d0aafd342f7c0e27b447d71732":[["1","A",null,[["",[4],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[3],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[3],5]]],["8","A",null,[["",[5],5]]],["9","A","送電",[["",[1],5]]],["10","A",null,[["",[1],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[3],5]]],["13","A","配電",[["",[3],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[1],5],["(b)",[2],5]]],["16","B",null,[["(a)",[3],5],["(b)",[3],5]]],["17","B",null,[["(a)",[2],5],["(b)",[4],5]]]],"4dc0ec0adffa07b584a36adc575baff195fdd2ce16e58f80d901c67589a7f1a5":[["1","A",null,[["",[1],5]]],["2","A",null,[["",[1],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[5],5]]],["6","A","変電設備",[["",[3],5]]],["7","A","配電",[["",[2],5]]],["8","A",null,[["",[5],5]]],["9","A",null,[["",[3],5]]],["10","A",null,[["",[4],5]]],["11","A",null,[["",[2],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[4],5],["(b)",[4],5]]],["16","B",null,[["(a)",[2],5],["(b)",[3],5]]],["17","B",null,[["(a)",[4],5],["(b)",[3],5]]]],"3b76b1e97970d50cf7efd1cdf9f5517c4f46fee44261c9ae436e64a960dbef37":[["1","A",null,[["",[5],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[4],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[1],5]]],["8","A",null,[["",[5],5]]],["9","A",null,[["",[3],5]]],["10","A",null,[["",[3],5]]],["11","A",null,[["",[1],5]]],["12","A",null,[["",[5],5]]],["13","A","配電",[["",[2],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[2],5],["(b)",[5],5]]],["16","B",null,[["(a)",[2],5],["(b)",[3],5]]],["17","B",null,[["(a)",[2],5],["(b)",[4],5]]]],"b3745ae3e723e85ae0faf74314856a363b84be5394cb89d1a744128f8de5f356":[["1","A","水力発電",[["",[5],5]]],["2","A",null,[["",[1],5]]],["3","A",null,[["",[2],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[4],5]]],["6","A","変電設備",[["",[2],5]]],["7","A",null,[["",[5],5]]],["8","A",null,[["",[1],5]]],["9","A","配電",[["",[3],5]]],["10","A",null,[["",[5],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[3],5]]],["13","A","配電",[["",[1],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[3],5],["(b)",[5],5]]],["16","B",null,[["(a)",[1],5],["(b)",[2],5]]],["17","B",null,[["(a)",[1],5],["(b)",[1],5]]]],"bc02350e88d08fa257352d2625e1fc807fa2a14e775e9c4b320910c74fa88208":[["1","A",null,[["",[4],5]]],["2","A",null,[["",[5],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[5],5]]],["5","A",null,[["",[3],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[3],5]]],["8","A","送電",[["",[2],5]]],["9","A",null,[["",[1],5]]],["10","A",null,[["",[4],5]]],["11","A","配電",[["",[1],5]]],["12","A",null,[["",[3],5]]],["13","A",null,[["",[3],5]]],["14","A",null,[["",[1],5]]],["15","B",null,[["(a)",[5],5],["(b)",[3],5]]],["16","B",null,[["(a)",[5],5],["(b)",[1],5]]],["17","B",null,[["(a)",[4],5],["(b)",[2],5]]]],"6b4dd56988e4712d9c047824799d1dd11e87cac8efc03ca6dce3eb1a3cf5277f":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[2],5]]],["5","A",null,[["",[4],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[4],5]]],["8","A","変電設備",[["",[3],5]]],["9","A",null,[["",[4],5]]],["10","A",null,[["",[5],5]]],["11","A",null,[["",[1],5]]],["12","A",null,[["",[2],5]]],["13","A","配電",[["",[5],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[2],5],["(b)",[5],5]]],["16","B",null,[["(a)",[2],5],["(b)",[3],5]]],["17","B",null,[["(a)",[3],5],["(b)",[3],5]]]],"38edf0ebf628f8c21841b6db5078368cd539dd0c15f1299643d30f8a7e7d7d80":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[1],5]]],["3","A",null,[["",[2],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[3],5]]],["8","A","変電設備",[["",[3],5]]],["9","A",null,[["",[3],5]]],["10","A",null,[["",[2],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[2],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[1],5]]],["15","B",null,[["(a)",[3],5],["(b)",[4],5]]],["16","B",null,[["(a)",[2],5],["(b)",[4],5]]],["17","B",null,[["(a)",[4],5],["(b)",[1],5]]]],"175bfa2b64a448576b5257099d355c8d4530a2f3a55f2bc014e243044708bf41":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[1],5]]],["4","A",null,[["",[2],5]]],["5","A",null,[["",[3],5]]],["6","A",null,[["",[1],5]]],["7","A",null,[["",[5],5]]],["8","A","変電設備",[["",[4],5]]],["9","A",null,[["",[2],5]]],["10","A","送電",[["",[1],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[1],5]]],["15","B",null,[["(a)",[4],5],["(b)",[4],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[4],5],["(b)",[2],5]]]],"f5b4bab8154cebb40c3e32f566458bb0ddd6b835e07af7c73da34b4278bda721":[["1","A",null,[["",[5],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[5],5]]],["8","A",null,[["",[4],5]]],["9","A",null,[["",[4],5]]],["10","A",null,[["",[1],5]]],["11","A",null,[["",[2],5]]],["12","A","配電",[["",[5],5]]],["13","A",null,[["",[2],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[2],5],["(b)",[4],5]]],["16","B",null,[["(a)",[4],5],["(b)",[2],5]]],["17","B",null,[["(a)",[2],5],["(b)",[3],5]]]],"cf4a6058a38cb4cd5f177a62815fb502183518944b69938d256979c3e5d2c4c3":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[4],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[2],5]]],["6","A","配電",[["",[3],5]]],["7","A",null,[["",[1],5]]],["8","A","送電",[["",[5],5]]],["9","A",null,[["",[3],5]]],["10","A",null,[["",[2],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[4],5]]],["13","A",null,[["",[4],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[5],5],["(b)",[3],5]]],["16","B",null,[["(a)",[5],5],["(b)",[3],5]]],["17","B",null,[["(a)",[4],5],["(b)",[2],5]]]],"8b8d3646d4b57bf508e783b747ec5614998f728eacb56057ba38e4b042fe1be3":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[5],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[5],5]]],["6","A","変電設備",[["",[3],5]]],["7","A",null,[["",[2],5]]],["8","A",null,[["",[2],5]]],["9","A",null,[["",[1],5]]],["10","A",null,[["",[3],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[3],5]]],["13","A",null,[["",[3],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[4],5],["(b)",[3],5]]],["16","B",null,[["(a)",[3],5],["(b)",[2],5]]],["17","B",null,[["(a)",[3],5],["(b)",[4],5]]]],"0d700fde98eb15c0b78c798b93f4ed381ebd249830625e3c2f425c989c945d47":[["1","A",null,[["",[4],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[3],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[4],5]]],["7","A",null,[["",[5],5]]],["8","A",null,[["",[3],5]]],["9","A",null,[["",[2],5]]],["10","A",null,[["",[2],5]]],["11","A","配電",[["",[2],5]]],["12","A","配電",[["",[2],5]]],["13","A","変電設備",[["",[2],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[3],5],["(b)",[4],5]]],["16","B",null,[["(a)",[4],5],["(b)",[2],5]]],["17","B",null,[["(a)",[5],5],["(b)",[2],5]]]],"4666e751189a9c7bb31ad63db319d33ad645120e38f5ba3dafa7583a4d883558":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[3],5]]],["4","A",null,[["",[3],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[3],5]]],["7","A",null,[["",[3],5]]],["8","A",null,[["",[2],5]]],["9","A",null,[["",[1],5]]],["10","A",null,[["",[3],5]]],["11","A",null,[["",[3],5]]],["12","A",null,[["",[2],5]]],["13","A","配電",[["",[4],5]]],["14","A",null,[["",[5],5]]],["15","B",null,[["(a)",[3],5],["(b)",[3],5]]],["16","B",null,[["(a)",[2],5],["(b)",[4],5]]],["17","B",null,[["(a)",[2],5],["(b)",[4],5]]]],"0f09d9f1f29b00cd232d77370498a606f5adb43571f6165ffcd1b8306ea1aeba":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[4],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[4],5]]],["8","A",null,[["",[3],5]]],["9","A",null,[["",[1],5]]],["10","A",null,[["",[4],5]]],["11","A","配電",[["",[2],5]]],["12","A","送電",[["",[4],5]]],["13","A","送電",[["",[4],5]]],["14","A",null,[["",[1],5]]],["15","B",null,[["(a)",[4],5],["(b)",[5],5]]],["16","B",null,[["(a)",[5],5],["(b)",[3],5]]],["17","B",null,[["(a)",[4],5],["(b)",[2],5]]]],"810ac1a1c78b95b6c5d104616b50842c4aa3fd8625987801297fba59e8d61a30":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[3],5]]],["6","A",null,[["",[1],5]]],["7","A",null,[["",[4],5]]],["8","A",null,[["",[4],5]]],["9","A",null,[["",[4],5]]],["10","A",null,[["",[3],5]]],["11","A",null,[["",[3],5]]],["12","A","送電",[["",[2],5]]],["13","A","送電",[["",[3],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[4],5],["(b)",[3],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[2],5],["(b)",[4],5]]]],"ab8f62192951a3d8a3a73edc31f1c4f0ac4ce1385d87b6226e35c084eba942fc":[["1","A","水力発電",[["",[2],5]]],["2","A",null,[["",[5],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[3],5]]],["7","A",null,[["",[3],5]]],["8","A",null,[["",[2],5]]],["9","A",null,[["",[3],5]]],["10","A",null,[["",[2],5]]],["11","A","配電",[["",[3],5]]],["12","A",null,[["",[4],5]]],["13","A","配電",[["",[2],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[5],5],["(b)",[5],5]]],["16","B",null,[["(a)",[3],5],["(b)",[3],5]]],["17","B",null,[["(a)",[4],5],["(b)",[4],5]]]],"2265293c449b9122bcff5d8e9ada7f7ebae2e3ba139a446f993dbb573289721c":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[5],5]]],["4","A","電磁気",[["",[1],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[4],5]]],["7","A","単相交流",[["",[3],5]]],["8","A",null,[["",[4],5]]],["9","A",null,[["",[3],5]]],["10","A","単相交流",[["",[1],5]]],["11","A","電子回路",[["",[3],5]]],["12","A",null,[["",[2],5]]],["13","A",null,[["",[5],5]]],["14","A","電気計測",[["",[2],5]]],["15","B",null,[["(a)",[5],5],["(b)",[4],5]]],["16","B",null,[["(a)",[4],5],["(b)",[5],5]]],["17","B",null,[["(a)",[3],5],["(b)",[2],5]]],["18","B",null,[["(a)",[4],5],["(b)",[1],5]]]],"ca64b396936dcafc31f2c42311ecb884e50d14025cece90323feed0058c1f79f":[["1","A",null,[["",[1],5]]],["2","A","静電気",[["",[3],5]]],["3","A","電磁気",[["",[3],5]]],["4","A","電磁気",[["",[2],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[1],5]]],["7","A","単相交流",[["",[3],5]]],["8","A",null,[["",[2],5]]],["9","A",null,[["",[5],5]]],["10","A","単相交流",[["",[4],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[4],5]]],["13","A","電子回路",[["",[5],5]]],["14","A","電気計測",[["",[5],5]]],["15","B",null,[["(a)",[4],5],["(b)",[1],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[1],5],["(b)",[3],5]]],["18","B",null,[["(a)",[5],5],["(b)",[2],5]]]],"4b047a26dd05d72ad94f4428038bc4ad01757e560f0d6c72c638801f8d29d1db":[["1","A",null,[["",[4],5]]],["2","A",null,[["",[5],5]]],["3","A","電磁気",[["",[5],5]]],["4","A","電磁気",[["",[1],5]]],["5","A",null,[["",[3],5]]],["6","A",null,[["",[3],5]]],["7","A",null,[["",[5],5]]],["8","A","単相交流",[["",[5],5]]],["9","A",null,[["",[5],5]]],["10","A","単相交流",[["",[5],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[4],5]]],["13","A",null,[["",[4],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[4],5],["(b)",[3],5]]],["16","B",null,[["(a)",[1],5],["(b)",[1],5]]],["17","B",null,[["(a)",[1],5],["(b)",[2],5]]],["18","B",null,[["(a)",[4],5],["(b)",[2],5]]]],"513f60708117f51d5e14b3dfcc49fbb1185fc0bcc917d1404440562b4491f780":[["1","A",null,[["",[2],5]]],["2","A","静電気",[["",[2],5]]],["3","A",null,[["",[1],5]]],["4","A",null,[["",[5],5]]],["5","A","電磁気",[["",[5],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[4],5]]],["8","A","単相交流",[["",[1],5]]],["9","A","単相交流",[["",[1],5]]],["10","A",null,[["",[2],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[5],5]]],["13","A","電子回路",[["",[1],5]]],["14","A","電気計測",[["",[2],5]]],["15","B",null,[["(a)",[4],5],["(b)",[5],5]]],["16","B",null,[["(a)",[5],5],["(b)",[3],5]]],["17","B",null,[["(a)",[2],5],["(b)",[2],5]]],["18","B",null,[["(a)",[1],5],["(b)",[5],5]]]],"b171d22571530c0ea812ceca9e71d66a30606d46081fdaf3970840ea3b5e756a":[["1","A","静電気",[["",[4],5]]],["2","A",null,[["",[4],5]]],["3","A","電磁気",[["",[2],5]]],["4","A",null,[["",[2],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[1],5]]],["7","A",null,[["",[3],5]]],["8","A",null,[["",[5],5]]],["9","A","単相交流",[["",[5],5]]],["10","A","過渡現象",[["",[5],5]]],["11","A",null,[["",[2],5]]],["12","A",null,[["",[2],5]]],["13","A","電子回路",[["",[3],5]]],["14","A","電気計測",[["",[2],5]]],["15","B",null,[["(a)",[1],5],["(b)",[3],5]]],["16","B",null,[["(a)",[2],5],["(b)",[3],5]]],["17","B",null,[["(a)",[3],5],["(b)",[2],5]]],["18","B",null,[["(a)",[2],5],["(b)",[2],5]]]],"1396bff3a5397834af5b712eef0ad9b003138669ad1c6b79894669027f9059e3":[["1","A",null,[["",[2],5]]],["2","A",null,[["",[2],5]]],["3","A",null,[["",[2],5]]],["4","A",null,[["",[5],5]]],["5","A",null,[["",[3],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[1],5]]],["8","A","単相交流",[["",[5],5]]],["9","A","単相交流",[["",[3],5]]],["10","A",null,[["",[1],5]]],["11","A",null,[["",[2],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[3],5]]],["14","A",null,[["",[5],5]]],["15","B",null,[["(a)",[3],5],["(b)",[4],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[2],5],["(b)",[2],5]]],["18","B",null,[["(a)",[4],5],["(b)",[2],5]]]],"b1858c66ffd807fdceb453e9eb7fd8f9037d18a4be631f907995fa8fed376db1":[["1","A","静電気",[["",[1],5]]],["2","A",null,[["",[1],5]]],["3","A","電磁気",[["",[4],5]]],["4","A","電磁気",[["",[4],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[1],5]]],["8","A","単相交流",[["",[1],5]]],["9","A","単相交流",[["",[3],5]]],["10","A","過渡現象",[["",[1],5]]],["11","A",null,[["",[3],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[3],5]]],["14","A",null,[["",[5],5]]],["15","B",null,[["(a)",[4],5],["(b)",[4],5]]],["16","B",null,[["(a)",[3],5],["(b)",[2],5]]],["17","B",null,[["(a)",[3],5],["(b)",[3],5]]],["18","B",null,[["(a)",[5],5],["(b)",[2],5]]]],"994d88e182e6e8e1431a558512811a370a13aef157e08275e8e11f0255132734":[["1","A","静電気",[["",[2],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[2],5]]],["4","A",null,[["",[5],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[4],5]]],["8","A","単相交流",[["",[3],5]]],["9","A","単相交流",[["",[3],5]]],["10","A","過渡現象",[["",[2],5]]],["11","A",null,[["",[1],5]]],["12","A",null,[["",[1],5]]],["13","A",null,[["",[5],5]]],["14","A","電気計測",[["",[2],5]]],["15","B",null,[["(a)",[5],5],["(b)",[3],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[5],5],["(b)",[2],5]]],["18","B",null,[["(a)",[1],5],["(b)",[4],5]]]],"390c7af4c5697982c33d683fa830264291840d11e9ae56a84b3fbc5d54bcf6aa":[["1","A","静電気",[["",[3],5]]],["2","A",null,[["",[2],5]]],["3","A","電磁気",[["",[3],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[4],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[1],5]]],["8","A","単相交流",[["",[4],5]]],["9","A","単相交流",[["",[2],5]]],["10","A",null,[["",[2],5]]],["11","A",null,[["",[1],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[1],5]]],["15","B",null,[["(a)",[2],5],["(b)",[3],5]]],["16","B",null,[["(a)",[4],5],["(b)",[2],5]]],["17","B",null,[["(a)",[5],5],["(b)",[2],5]]],["18","B",null,[["(a)",[3],5],["(b)",[3],5]]]],"2faf363b490fb87f59064b49b9b86681ed8bba2258804922223b1f2448c8a4ce":[["1","A",null,[["",[1],5]]],["2","A","静電気",[["",[3],5]]],["3","A",null,[["",[4],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[4],5]]],["8","A","単相交流",[["",[5],5]]],["9","A","単相交流",[["",[1],5]]],["10","A",null,[["",[4],5]]],["11","A",null,[["",[2],5]]],["12","A",null,[["",[3],5]]],["13","A","電子回路",[["",[1],5]]],["14","A","電気計測",[["",[5],5]]],["15","B",null,[["(a)",[2],5],["(b)",[1],5]]],["16","B",null,[["(a)",[4],5],["(b)",[5],5]]],["17","B",null,[["(a)",[4],5],["(b)",[2],5]]],["18","B",null,[["(a)",[4],5],["(b)",[4],5]]]],"cdc4d82b69e88aa47532cdacf0fc7dd9716e8594d0b675ce2cb26fab8e69bcea":[["1","A",null,[["",[3],5]]],["2","A","静電気",[["",[3],5]]],["3","A",null,[["",[2],5]]],["4","A","電磁気",[["",[3],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[3],5]]],["7","A",null,[["",[1],5]]],["8","A","単相交流",[["",[2],5]]],["9","A","単相交流",[["",[4],5]]],["10","A","静電気",[["",[3],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[2],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[1],5]]],["15","B",null,[["(a)",[4],5],["(b)",[2],5]]],["16","B",null,[["(a)",[2],5],["(b)",[1],5]]],["17","B",null,[["(a)",[4],5],["(b)",[2],5]]],["18","B",null,[["(a)",[3],5],["(b)",[4],5]]]],"95e00a0c55297c69859a010cf5fea2679dda961f116c58bc7efd6698a25ad6b9":[["1","A",null,[["",[4],5]]],["2","A",null,[["",[1],5]]],["3","A","電磁気",[["",[4],5]]],["4","A","電磁気",[["",[3],5]]],["5","A",null,[["",[3],5]]],["6","A",null,[["",[3],5]]],["7","A",null,[["",[2],5]]],["8","A","単相交流",[["",[1],5]]],["9","A",null,[["",[2],5]]],["10","A",null,[["",[5],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[1],5]]],["14","A","電気計測",[["",[5],5]]],["15","B",null,[["(a)",[4],5],["(b)",[4],5]]],["16","B",null,[["(a)",[5],5],["(b)",[3],5]]],["17","B",null,[["(a)",[4],5],["(b)",[4],5]]],["18","B",null,[["(a)",[4],5],["(b)",[4],5]]]],"aad3d9316f32d07e45b53fa5f2120d58efb00f48cf028c9fa6b2f9d53dd5b048":[["1","A",null,[["",[4],5]]],["2","A",null,[["",[5],5]]],["3","A","電磁気",[["",[2],5]]],["4","A","電磁気",[["",[3],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[3],5]]],["8","A","単相交流",[["",[3],5]]],["9","A",null,[["",[3],5]]],["10","A",null,[["",[4],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[3],5]]],["15","B",null,[["(a)",[2],5],["(b)",[4],5]]],["16","B",null,[["(a)",[5],5],["(b)",[2],5]]],["17","B",null,[["(a)",[4],5],["(b)",[2],5]]],["18","B",null,[["(a)",[2],5],["(b)",[2],5]]]],"5138a1ac743550d04fb3f6fd59ebfcf882e43d621b07a758a032fd802a0f8bee":[["1","A",null,[["",[1],5]]],["2","A","静電気",[["",[1],5]]],["3","A",null,[["",[4],5]]],["4","A","電磁気",[["",[2],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[4],5]]],["7","A",null,[["",[5],5]]],["8","A","単相交流",[["",[2],5]]],["9","A","単相交流",[["",[2],5]]],["10","A","過渡現象",[["",[5],5]]],["11","A",null,[["",[1],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[3],5]]],["14","A",null,[["",[5],5]]],["15","B",null,[["(a)",[3],5],["(b)",[4],5]]],["16","B",null,[["(a)",[4],5],["(b)",[5],5]]],["17","B",null,[["(a)",[5],5],["(b)",[3],5]]],["18","B",null,[["(a)",[4],5],["(b)",[1],5]]]],"d7aacc11b3ffb1724e22cca851ddc7d45892fa56e59012f041b83a2fe9d1481b":[["1","A",null,[["",[5],5]]],["2","A","静電気",[["",[4],5]]],["3","A",null,[["",[2],5]]],["4","A","電磁気",[["",[2],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[1],5]]],["7","A",null,[["",[3],5]]],["8","A","単相交流",[["",[3],5]]],["9","A","単相交流",[["",[2],5]]],["10","A",null,[["",[3],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[2],5]]],["13","A",null,[["",[3],5]]],["14","A","電気計測",[["",[3],5]]],["15","B",null,[["(a)",[4],5],["(b)",[3],5]]],["16","B",null,[["(a)",[4],5],["(b)",[5],5]]],["17","B",null,[["(a)",[5],5],["(b)",[3],5]]],["18","B",null,[["(a)",[2],5],["(b)",[5],5]]]],"183038d0c0717b1363454fd08ef90b1f2e43c7a0d324b51ad07a5a30c65e6726":[["1","A",null,[["",[1],5]]],["2","A","静電気",[["",[1],5]]],["3","A","電磁気",[["",[2],5]]],["4","A",null,[["",[2],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[4],5]]],["7","A",null,[["",[4],5]]],["8","A","単相交流",[["",[3],5]]],["9","A","単相交流",[["",[3],5]]],["10","A",null,[["",[4],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[4],5]]],["13","A",null,[["",[2],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[2],5],["(b)",[2],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[3],5],["(b)",[2],5]]],["18","B",null,[["(a)",[2],5],["(b)",[1],5]]]],"dbb0f4cb47d930c4d4a6cdbbaf71e4374392312845ff7673a0407f69c3f4bb7f":[["1","A",null,[["",[2],5]]],["2","A","静電気",[["",[5],5]]],["3","A",null,[["",[3],5]]],["4","A",null,[["",[5],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[1],5]]],["8","A",null,[["",[5],5]]],["9","A","単相交流",[["",[3],5]]],["10","A",null,[["",[3],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[2],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[2],5],["(b)",[2],5]]],["16","B",null,[["(a)",[1],5],["(b)",[4],5]]],["17","B",null,[["(a)",[3],5],["(b)",[5],5]]],["18","B",null,[["(a)",[3],5],["(b)",[1],5]]]],"433a3be532a0035d4abaa06afd30a70d82e0ca49e47e7f548cdb6a1794bf1375":[["1","A",null,[["",[5],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[2],6]]],["4","A",null,[["",[4],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[2],6]]],["7","A",null,[["",[1],6]]],["8","A",null,[["",[2],6]]],["9","A",null,[["",[5],6]]],["10","A",null,[["",[4],6]]],["11","B",null,[["(a)",[4],6],["(b)",[1],7]]],["12","B",null,[["(a)",[2],6],["(b)",[4],7]]],["13","B",null,[["(a)",[4],7],["(b)",[4],7]]]],"9dd2066ffeb641c99f2d3d148c75feac085d068a6f819ffd7644a7362cc88e2c":[["1","A",null,[["",[4],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[5],6]]],["4","A",null,[["",[2],6]]],["5","A",null,[["",[3],6]]],["6","A",null,[["",[3],6]]],["7","A",null,[["",[5],6]]],["8","A",null,[["",[2],6]]],["9","A",null,[["",[2],6]]],["10","A",null,[["",[1],6]]],["11","B",null,[["(a)",[1],6],["(b)",[2],7]]],["12","B",null,[["(a)",[2],6],["(b)",[3],7]]],["13","B",null,[["(a)",[5],7],["(b)",[4],7]]]],"24671e9e49cdd3e8fb431b88d9beb38c67c58d9f2d6b5c7dbf24453f8a661060":[["1","A",null,[["",[5],6]]],["2","A",null,[["",[5],6]]],["3","A",null,[["",[3],6]]],["4","A",null,[["",[3],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[2],6]]],["7","A",null,[["",[3],6]]],["8","A","変圧器・変流器",[["",[1],6]]],["9","A",null,[["",[2],6]]],["10","A",null,[["",[1],6]]],["11","B",null,[["(a)",[4],6],["(b)",[3],7]]],["12","B",null,[["(a)",[3],6],["(b)",[4],7]]],["13","B",null,[["(a)",[2],7],["(b)",[1],7]]]],"a77569b5c2fd5bace12a2dd464ebd1061951ba80b4340425c5bbd499273a5077":[["1","A",null,[["",[5],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[4],6]]],["4","A",null,[["",[2],6]]],["5","A",null,[["",[5],6]]],["6","A",null,[["",[1],6]]],["7","A",null,[["",[2],6]]],["8","A",null,[["",[3],6]]],["9","A",null,[["",[3],6]]],["10","A",null,[["",[4],6]]],["11","B",null,[["(a)",[4],6],["(b)",[2],7]]],["12","B",null,[["(a)",[2],6],["(b)",[3],7]]],["13","B",null,[["(a)",[4],7],["(b)",[2],7]]]],"f26cd20e6953e3431f39525ea87c450cb8612d2b188b1c890fe95a9aa7505bd5":[["1","A",null,[["",[2],6]]],["2","A",null,[["",[3],6]]],["3","A",null,[["",[3],6]]],["4","A",null,[["",[3],6]]],["5","A",null,[["",[1],6]]],["6","A",null,[["",[2],6]]],["7","A",null,[["",[5],6]]],["8","A",null,[["",[1],6]]],["9","A",null,[["",[4],6]]],["10","A",null,[["",[4],6]]],["11","B",null,[["(a)",[3],6],["(b)",[2],7]]],["12","B",null,[["(a)",[3],6],["(b)",[4],7]]],["13","B",null,[["(a)",[4],7],["(b)",[2],7]]]],"e25414bd1d04f6928a8a3256d99eaa7c0a7bc244d8b058b0b195180b8d7a3938":[["1","A",null,[["",[4],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[5],6]]],["4","A",null,[["",[1],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[5],6]]],["7","A",null,[["",[4],6]]],["8","A",null,[["",[3],6]]],["9","A",null,[["",[3],6]]],["10","A",null,[["",[4],6]]],["11","B",null,[["(a)",[5],6],["(b)",[4],7]]],["12","B",null,[["(a)",[5],6],["(b)",[4],7]]],["13","B",null,[["(a)",[2],7],["(b)",[5],7]]]],"203154cc5d97881805ed863f7b9986bd78cf79b601305dddc875a241d694bb35":[["1","A",null,[["",[2],6]]],["2","A",null,[["",[3],6]]],["3","A",null,[["",[2],6]]],["4","A",null,[["",[2],6]]],["5","A",null,[["",[1],6]]],["6","A",null,[["",[1],6]]],["7","A",null,[["",[5],6]]],["8","A",null,[["",[1],6]]],["9","A",null,[["",[5],6]]],["10","A","需給・運用管理",[["",[3],6]]],["11","B",null,[["(a)",[3],6],["(b)",[2],7]]],["12","B",null,[["(a)",[2],6],["(b)",[1],7]]],["13","B",null,[["(a)",[2],7],["(b)",[3],7]]]],"d163d0b045a48d5609e76836be3a5990cebe577806790228d4d3a4f31ec5135f":[["1","A",null,[["",[1],6]]],["2","A",null,[["",[3],6]]],["3","A",null,[["",[2],6]]],["4","A",null,[["",[3],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[4],6]]],["7","A",null,[["",[3],6]]],["8","A",null,[["",[5],6]]],["9","A",null,[["",[2],6]]],["10","A","需給・運用管理",[["",[3],6]]],["11","B",null,[["(a)",[3],6],["(b)",[2],7]]],["12","B",null,[["(a)",[5],6],["(b)",[3],7]]],["13","B",null,[["(a)",[4],7],["(b)",[1],7]]]],"2d70592513ffe81c59c17ead364a69377dd2d98643a56d9f75479591b2e4bf4a":[["1","A",null,[["",[4],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[5],6]]],["4","A",null,[["",[1],6]]],["5","A",null,[["",[2],6]]],["6","A",null,[["",[1],6]]],["7","A",null,[["",[3],6]]],["8","A",null,[["",[1],6]]],["9","A",null,[["",[5],6]]],["10","A",null,[["",[5],6]]],["11","B",null,[["(a)",[5],6],["(b)",[4],7]]],["12","B",null,[["(a)",[4],6],["(b)",[1],7]]],["13","B",null,[["(a)",[5],7],["(b)",[4],7]]]],"9e6e15b1b55f17c981404e8821987ad8c4af14b0186b84d5f5294ce47ab5f270":[["1","A",null,[["",[4],6]]],["2","A",null,[["",[1],6]]],["3","A",null,[["",[4],6]]],["4","A",null,[["",[2],6]]],["5","A",null,[["",[3],6]]],["6","A",null,[["",[2],6]]],["7","A",null,[["",[5],6]]],["8","A",null,[["",[2],6]]],["9","A",null,[["",[1],6]]],["10","A",null,[["",[1],6]]],["11","B",null,[["(a)",[4],6],["(b)",[3],7]]],["12","B",null,[["(a)",[4],6],["(b)",[4],7]]],["13","B",null,[["(a)",[2],7],["(b)",[4],7]]]],"e0316f0fcb436fd611299b84d96c8edb785f2f9406b4e1ea80d9a6be024a3131":[["1","A",null,[["",[4],6]]],["2","A",null,[["",[1],6]]],["3","A",null,[["",[3],6]]],["4","A",null,[["",[3],6]]],["5","A",null,[["",[2],6]]],["6","A",null,[["",[5],6]]],["7","A",null,[["",[5],6]]],["8","A",null,[["",[5],6]]],["9","A",null,[["",[5],6]]],["10","A","受電設備・事故対策",[["",[2],6]]],["11","B",null,[["(a)",[3],6],["(b)",[3],7]]],["12","B",null,[["(a)",[3],6],["(b)",[2],7]]],["13","B",null,[["(a)",[3],7],["(b)",[2],7]]]],"bbe234dbbec0e2b07d8578d4acabfe8e3290e655d1610d6c66c05ab899bdc13d":[["1","A",null,[["",[2],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[5],6]]],["4","A",null,[["",[2],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[1],6]]],["7","A",null,[["",[1],6]]],["8","A",null,[["",[4],6]]],["9","A",null,[["",[3],6]]],["10","A",null,[["",[3],6]]],["11","B",null,[["(a)",[4],6],["(b)",[1],7]]],["12","B",null,[["(a)",[5],6],["(b)",[3],7]]],["13","B",null,[["(a)",[1],7],["(b)",[1],7]]]],"ed78979d842171e501518fb71437e64b1a798ec1fdd8e727ce46f721fd6fbbb6":[["1","A",null,[["",[4],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[5],6]]],["4","A",null,[["",[1],6]]],["5","A",null,[["",[3],6]]],["6","A",null,[["",[1],6]]],["7","A",null,[["",[1],6]]],["8","A",null,[["",[5],6]]],["9","A",null,[["",[2],6]]],["10","A","需給・運用管理",[["",[3],6]]],["11","B",null,[["(a)",[3],6],["(b)",[4],7]]],["12","B",null,[["(a)",[4],6],["(b)",[1],7]]],["13","B",null,[["(a)",[3],7],["(b)",[2],7]]]],"d62d0392284a8f051b60c533c0ef9d61481b26fc2963759edaeee5139a6db882":[["1","A",null,[["",[4],6]]],["2","A",null,[["",[3],6]]],["3","A",null,[["",[4],6]]],["4","A",null,[["",[2],6]]],["5","A",null,[["",[2],6]]],["6","A",null,[["",[1],6]]],["7","A",null,[["",[2],6]]],["8","A",null,[["",[4],6]]],["9","A",null,[["",[1],6]]],["10","A",null,[["",[4],6]]],["11","B",null,[["(a)",[4],6],["(b)",[2],7]]],["12","B",null,[["(a)",[5],6],["(b)",[3],7]]],["13","B",null,[["(a)",[5],7],["(b)",[4],7]]]],"43ea0d846bfb9fa41359039661d465c82b40da67110557b843648104ae72761b":[["1","A",null,[["",[2],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[3],6]]],["4","A",null,[["",[3],6]]],["5","A",null,[["",[3],6]]],["6","A",null,[["",[4],6]]],["7","A",null,[["",[5],6]]],["8","A",null,[["",[3],6]]],["9","A",null,[["",[4],6]]],["10","A","受電設備・事故対策",[["",[1],6]]],["11","B",null,[["(a)",[3],6],["(b)",[2],7]]],["12","B",null,[["(a)",[5],6],["(b)",[3],7]]],["13","B",null,[["(a)",[4],7],["(b)",[5],7]]]],"8f7f58623398b5746c270664bfd772f02c9f0d88f14ccce324b4711c8bcccc88":[["1","A",null,[["",[5],6]]],["2","A",null,[["",[3],6]]],["3","A",null,[["",[3],6]]],["4","A",null,[["",[4],6]]],["5","A",null,[["",[5],6]]],["6","A",null,[["",[4],6]]],["7","A",null,[["",[3],6]]],["8","A",null,[["",[4],6]]],["9","A",null,[["",[3],6]]],["10","A","変圧器・変流器",[["",[5],6]]],["11","B",null,[["(a)",[3],6],["(b)",[1],7]]],["12","B",null,[["(a)",[4],6],["(b)",[1],7]]],["13","B",null,[["(a)",[4],7],["(b)",[3],7]]]],"7e9fac056d223d09ec80db5ed935562bd15957f7d0037b83133e36805896ee18":[["1","A",null,[["",[5],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[1],6]]],["4","A",null,[["",[3],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[2],6]]],["7","A",null,[["",[5],6]]],["8","A",null,[["",[4],6]]],["9","A",null,[["",[1],6]]],["10","A","受電設備・事故対策",[["",[5],6]]],["11","B",null,[["(a)",[3],6],["(b)",[5],7]]],["12","B",null,[["(a)",[2],6],["(b)",[2],7]]],["13","B",null,[["(a)",[2],7],["(b)",[3],7]]]],"45bf100b0af33d272c19eb02d55d2344c57528689145debb23fb2112bd0067d0":[["1","A",null,[["",[5],6]]],["2","A",null,[["",[3],6]]],["3","A",null,[["",[4],6]]],["4","A",null,[["",[4],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[2],6]]],["7","A",null,[["",[5],6]]],["8","A",null,[["",[1],6]]],["9","A",null,[["",[2],6]]],["10","A",null,[["",[5],6]]],["11","B",null,[["(a)",[4],6],["(b)",[4],7]]],["12","B",null,[["(a)",[2],6],["(b)",[3],7]]],["13","B",null,[["(a)",[4],7],["(b)",[3],7]]]],"086b8524ae335f8b7b55568e9766bf3cddbd17f828f1a99ee3a493a3abea5f0e":[["1","A",null,[["",[3],6]]],["2","A",null,[["",[3],6]]],["3","A",null,[["",[2],6]]],["4","A",null,[["",[3],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[2],6]]],["7","A",null,[["",[4],6]]],["8","A",null,[["",[2],6]]],["9","A",null,[["",[2],6]]],["10","A",null,[["",[2],6]]],["11","B",null,[["(a)",[4],6],["(b)",[2],7]]],["12","B",null,[["(a)",[5],6],["(b)",[1],7]]],["13","B",null,[["(a)",[1],7],["(b)",[2],7]]]],"1b22605a6e703b6f889c4545bf8d6c243585d4d1531a092303114ec9672fd58d":[["1","A",null,[["",[5],7]]],["2","A",null,[["",[3],7]]],["3","A",null,[["",[1],7]]],["4","A",null,[["",[2],7]]],["5","A",null,[["",[4],7]]],["6","A",null,[["",[5],7]]],["7","A","変電設備",[["",[2],7]]],["8","A",null,[["",[4],7]]],["9","A",null,[["",[3],7]]],["10","A",null,[["",[2],7]]],["11","B","水力発電",[["",[2],15]]],["12","B","配電",[["",[3],15]]]],"8e3701662da6e1a7483214937673c3988f170f222938cf6f948ee6e2ab105780":[["1","A",null,[["",[2],7]]],["2","A",null,[["",[3],7]]],["3","A",null,[["",[1],7]]],["4","A",null,[["",[1],7]]],["5","A",null,[["",[3],7]]],["6","A",null,[["",[4],7]]],["7","A",null,[["",[3],7]]],["8","A",null,[["",[1],7]]],["9","A",null,[["",[2],7]]],["10","A",null,[["",[5],7]]],["11","B","汽力発電",[["",[2],15]]],["12","B","変電設備",[["",[2],15]]]],"5f7c631a55fcf12dd3447884396c1d4fdc437b96e128d395599f5865a2d5b66d":[["1","A",null,[["",[3],7]]],["2","A",null,[["",[1],7]]],["3","A",null,[["",[5],7]]],["4","A",null,[["",[2],7]]],["5","A",null,[["",[1],7]]],["6","A","送電",[["",[4],7]]],["7","A",null,[["",[5],7]]],["8","A",null,[["",[2],7]]],["9","A",null,[["",[1],7]]],["10","A",null,[["",[2],7]]],["11","B","水力発電",[["",[3],15]]],["12","B","送電",[["",[5],15]]]],"c5da8f3f78bbeed9eeb734a316f9a5546807a8a2bd4c0bd9249a631011b6d712":[["1","A",null,[["",[5],7]]],["2","A","水力発電",[["",[4],7]]],["3","A","汽力発電",[["",[1],7]]],["4","A",null,[["",[3],7]]],["5","A",null,[["",[4],7]]],["6","A",null,[["",[1],7]]],["7","A",null,[["",[5],7]]],["8","A",null,[["",[3],7]]],["9","A",null,[["",[2],7]]],["10","A",null,[["",[3],7]]],["11","B",null,[["",[2],15]]],["12","B","配電",[["",[4],15]]]],"adab682ff41230abcced513d8a987c100b1dfad9042fb11b7f51b518d639512c":[["1","A","送電",[["",[5],7]]],["2","A",null,[["",[1],7]]],["3","A",null,[["",[2],7]]],["4","A",null,[["",[5],7]]],["5","A",null,[["",[4],7]]],["6","A",null,[["",[3],7]]],["7","A",null,[["",[4],7]]],["8","A",null,[["",[2],7]]],["9","A",null,[["",[5],7]]],["10","A","配電",[["",[1],7]]],["11","B",null,[["(a)",[4],7],["(b)",[1],8]]],["12","B",null,[["(a)",[2],7],["(b)",[1],8]]]],"8f11c78b7b37467c081867a53426943a9e60fcbcf438d64b77edd0356a531241":[["1","A",null,[["",[4],7]]],["2","A",null,[["",[5],7]]],["3","A",null,[["",[4],7]]],["4","A",null,[["",[1],7]]],["5","A",null,[["",[2],7]]],["6","A",null,[["",[1],7]]],["7","A",null,[["",[3],7]]],["8","A",null,[["",[3],7]]],["9","A",null,[["",[5],7]]],["10","A",null,[["",[1],7]]],["11","B",null,[["(a)",[3],7],["(b)",[2],8]]],["12","B",null,[["(a)",[4],7],["(b)",[2],8]]]],"2d21ff2e00b52feb017001dc57f52e39428c609eb0c7045cc0dbe8cb4f55f4d6":[["1","A","水力発電",[["",[2],7]]],["2","A",null,[["",[3],7]]],["3","A",null,[["",[1],7]]],["4","A",null,[["",[3],7]]],["5","A",null,[["",[2],7]]],["6","A",null,[["",[5],7]]],["7","A",null,[["",[3],7]]],["8","A",null,[["",[3],7]]],["9","A","配電",[["",[1],7]]],["10","A",null,[["",[3],7]]],["11","B",null,[["(a)",[4],7],["(b)",[2],8]]],["12","B",null,[["(a)",[2],7],["(b)",[4],8]]]],"2ecd1cc982746c9386c7fb2eac8088ffa11a9a549407d0c41292d0f8734ead4b":[["1","A",null,[["",[1],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[5],5]]],["4","A",null,[["",[3],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[2],5]]],["8","A",null,[["",[3],5]]],["9","A",null,[["",[1],5]]],["10","A",null,[["",[1],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[3],5]]],["13","A",null,[["",[4],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[2],5],["(b)",[5],5]]],["16","B",null,[["(a)",[1],5],["(b)",[3],5]]],["17","B",null,[["(a)",[4],5],["(b)",[3],5]]]],"4fc522ff3572abd3e00780bb1da9a468be3914bde14ad4899c10968072428724":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[1],5]]],["3","A","汽力発電",[["",[4],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[3],5]]],["7","A",null,[["",[1],5]]],["8","A",null,[["",[1],5]]],["9","A",null,[["",[3],5]]],["10","A",null,[["",[2],5]]],["11","A",null,[["",[2],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[5],5]]],["14","A","配電",[["",[3],5]]],["15","B",null,[["(a)",[4],5],["(b)",[2],5]]],["16","B",null,[["(a)",[4],5],["(b)",[2],5]]],["17","B",null,[["(a)",[3],5],["(b)",[4],5]]]],"c666915b72e8b3f5a3b49541605bb6de6834df08d49e0d6d2463cb8074292c5c":[["1","A",null,[["",[1],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[3],5]]],["4","A",null,[["",[2],5]]],["5","A",null,[["",[3],5]]],["6","A",null,[["",[5],5]]],["7","A","配電",[["",[2],5]]],["8","A",null,[["",[1],5]]],["9","A","送電",[["",[3],5]]],["10","A",null,[["",[5],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[2],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[4],5],["(b)",[3],5]]],["16","B",null,[["(a)",[4],5],["(b)",[1],5]]],["17","B",null,[["(a)",[3],5],["(b)",[2],5]]]],"08fe22374b6a55d8c1fb19fb53a315292eb581a3c59f8638c9ff7afc7d0d4b9c":[["1","A",null,[["",[5],5]]],["2","A",null,[["",[2],5]]],["3","A",null,[["",[3],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[1],5]]],["7","A",null,[["",[1],5]]],["8","A",null,[["",[2],5]]],["9","A",null,[["",[3],5]]],["10","A",null,[["",[5],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[4],5]]],["13","A","水力発電",[["",[3],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[4],5],["(b)",[3],5]]],["16","B",null,[["(a)",[4],5],["(b)",[2],5]]],["17","B",null,[["(a)",[2],5],["(b)",[4],5]]]],"fabf601e1f541adf3257bf061a26078bb141f15fde5dff62d1532a80011c56b9":[["1","A",null,[["",[3],5]]],["2","A","汽力発電",[["",[2],5]]],["3","A",null,[["",[3],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[4],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[5],5]]],["8","A",null,[["",[1],5]]],["9","A",null,[["",[4],5]]],["10","A",null,[["",[1],5]]],["11","A",null,[["",[2],5]]],["12","A","変電設備",[["",[3],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[5],5],["(b)",[1],5]]],["16","B",null,[["(a)",[2],5],["(b)",[3],5]]],["17","B",null,[["(a)",[2],5],["(b)",[4],5]]]],"0896d65619671ac598c3460675404d68b495be82ae4742a48ded50c8dcad193b":[["1","A",null,[["",[5],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[1],5]]],["4","A",null,[["",[3],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[5],5]]],["7","A","送電",[["",[2],5]]],["8","A","変電設備",[["",[3],5]]],["9","A",null,[["",[2],5]]],["10","A",null,[["",[5],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[4],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[4],5],["(b)",[2],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[2],5],["(b)",[3],5]]]],"07df45308014cf04818671d995ebd4f32ac597a29fd5c7b54d01bf70dfba597c":[["1","A","水力発電",[["",[2],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[2],5]]],["4","A",null,[["",[2],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[4],5]]],["7","A",null,[["",[3],5]]],["8","A","配電",[["",[2],5]]],["9","A","送電",[["",[4],5]]],["10","A","配電",[["",[5],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[3],5]]],["13","A",null,[["",[2],5]]],["14","A",null,[["",[5],5]]],["15","B",null,[["(a)",[3],5],["(b)",[4],5]]],["16","B",null,[["(a)",[2],5],["(b)",[5],5]]],["17","B",null,[["(a)",[4],5],["(b)",[2],5]]]],"696431344424fa2845bdffe6c8731629ce817fef3c7eb8eeac071afdac74851c":[["1","A",null,[["",[5],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[2],5]]],["4","A",null,[["",[3],5]]],["5","A",null,[["",[2],5]]],["6","A","配電",[["",[3],5]]],["7","A","変電設備",[["",[1],5]]],["8","A",null,[["",[3],5]]],["9","A",null,[["",[5],5]]],["10","A",null,[["",[1],5]]],["11","A",null,[["",[4],5]]],["12","A",null,[["",[4],5]]],["13","A",null,[["",[3],5]]],["14","A",null,[["",[2],5]]],["15","B",null,[["(a)",[3],5],["(b)",[4],5]]],["16","B",null,[["(a)",[5],5],["(b)",[3],5]]],["17","B",null,[["(a)",[2],5],["(b)",[4],5]]]],"fa3128e966e3daa586591f7f8655a2688c132b7f27ddd3bce7fca8fedf2488b3":[["1","A",null,[["",[2],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[4],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[1],5]]],["6","A",null,[["",[4],5]]],["7","A",null,[["",[1],5]]],["8","A",null,[["",[5],5]]],["9","A","配電",[["",[1],5]]],["10","A",null,[["",[1],5]]],["11","A",null,[["",[2],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[5],5]]],["14","A",null,[["",[3],5]]],["15","B",null,[["(a)",[5],5],["(b)",[4],5]]],["16","B",null,[["(a)",[5],5],["(b)",[2],5]]],["17","B",null,[["(a)",[3],5],["(b)",[4],5]]]],"67dae632799c52f3054a378f32d247394dba1ef37967196f0d18b740dd23e298":[["1","A","静電気",[["",[1],7]]],["2","A",null,[["",[5],7]]],["3","A","電磁気",[["",[2],7]]],["4","A",null,[["",[3],7]]],["5","A",null,[["",[3],7]]],["6","A","単相交流",[["",[1],7]]],["7","A","単相交流",[["",[3],7]]],["8","A","三相交流",[["",[4],7]]],["9","A","電子回路",[["",[3],7]]],["10","A","電気計測",[["",[5],7]]],["11","B","単相交流",[["",[2],15]]],["12","B","静電気",[["",[4],15]]],["13","B",null,[["",[2],15]]]],"29eab9598ed38833b1a7b0342a453980c39486eaa524e812a8263c21cf8add33":[["1","A","静電気",[["",[4],7]]],["2","A","電磁気",[["",[2],7]]],["3","A",null,[["",[5],7]]],["4","A",null,[["",[3],7]]],["5","A",null,[["",[5],7]]],["6","A","単相交流",[["",[5],7]]],["7","A","単相交流",[["",[1],7]]],["8","A","単相交流",[["",[2],7]]],["9","A",null,[["",[4],7]]],["10","A",null,[["",[2],7]]],["11","B","三相交流",[["",[1],15]]],["12","B",null,[["",[3],15]]],["13","B",null,[["",[2],15]]]],"1a530cd0d8adcf6e74ac1b086bd0333ba2c62d04ec9769b7b85d2edb2a2a66d9":[["1","A",null,[["",[1],7]]],["2","A","電磁気",[["",[2],7]]],["3","A","電磁気",[["",[2],7]]],["4","A",null,[["",[3],7]]],["5","A",null,[["",[5],7]]],["6","A","静電気",[["",[4],7]]],["7","A","単相交流",[["",[4],7]]],["8","A","三相交流",[["",[3],7]]],["9","A","単相交流",[["",[5],7]]],["10","A","電気計測",[["",[3],7]]],["11","B",null,[["",[4],15]]],["12","B","単相交流",[["",[5],15]]],["13","B",null,[["",[3],15]]]],"d6b354740c0d6c097391e66091b648bf7bf3f3af1ee4fe42919845fb01b81ae3":[["1","A",null,[["",[2],7]]],["2","A",null,[["",[5],7]]],["3","A",null,[["",[1],7]]],["4","A","電気計測",[["",[2],7]]],["5","A","静電気",[["",[4],7]]],["6","A",null,[["",[3],7]]],["7","A",null,[["",[2],7]]],["8","A","電子回路",[["",[2],7]]],["9","A","三相交流",[["",[3],7]]],["10","A","電気計測",[["",[4],7]]],["11","B",null,[["",[1,2],15]]],["12","B",null,[["",[5],15]]],["13","B",null,[["",[2],15]]]],"d21c5eaca07523544d0c4d761c555d6d1221455dd83f3908bf2494906b381cc3":[["1","A","電気計測",[["",[5],7]]],["2","A",null,[["",[2],7]]],["3","A","静電気",[["",[5],7]]],["4","A","電磁気",[["",[5],7]]],["5","A","単相交流",[["",[4],7]]],["6","A","三相交流",[["",[3],7]]],["7","A",null,[["",[3],7]]],["8","A",null,[["",[1],7]]],["9","A","単相交流",[["",[1],7]]],["10","A",null,[["",[4],7]]],["11","B",null,[["(a)",[2],7],["(b)",[4],8]]],["12","B",null,[["(a)",[4],7],["(b)",[1],8]]],["13","B",null,[["(a)",[3],7],["(b)",[2],8]]]],"5ec1079767673bbc5cefb45ccd06415445aaf8c9f174ec0ea144de933faed222":[["1","A","電磁気",[["",[4],7]]],["2","A",null,[["",[5],7]]],["3","A",null,[["",[2],7]]],["4","A","単相交流",[["",[3],7]]],["5","A",null,[["",[4],7]]],["6","A",null,[["",[5],7]]],["7","A",null,[["",[1],7]]],["8","A","静電気",[["",[3],7]]],["9","A","電気計測",[["",[2],7]]],["10","A",null,[["",[1],7]]],["11","B",null,[["(a)",[1],7],["(b)",[3],8]]],["12","B",null,[["(a)",[2],7],["(b)",[4],8]]],["13","B",null,[["(a)",[5],7],["(b)",[1],8]]]],"b5f74ef8bc448f478dc8dd397e2914541b65d2bcec67e8d567d044071d76f495":[["1","A",null,[["",[2],7]]],["2","A","静電気",[["",[4],7]]],["3","A","電磁気",[["",[1],7]]],["4","A","電磁気",[["",[5],7]]],["5","A",null,[["",[4],7]]],["6","A",null,[["",[3],7]]],["7","A","三相交流",[["",[5],7]]],["8","A","単相交流",[["",[3],7]]],["9","A",null,[["",[2],7]]],["10","A",null,[["",[5],7]]],["11","B",null,[["(a)",[2],7],["(b)",[3],8]]],["12","B",null,[["(a)",[2],7],["(b)",[1],8]]],["13","B",null,[["(a)",[3],7],["(b)",[4],8]]]],"5cf0768b02bd0f6d76c5296502556d697aa2ab5ee511b49b089c2c22807177ea":[["1","A",null,[["",[5],5]]],["2","A",null,[["",[3],5]]],["3","A","電磁気",[["",[2],5]]],["4","A",null,[["",[1],5]]],["5","A",null,[["",[4],5]]],["6","A",null,[["",[2],5]]],["7","A",null,[["",[4],5]]],["8","A","単相交流",[["",[3],5]]],["9","A",null,[["",[1],5]]],["10","A",null,[["",[2],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[1],5]]],["13","A",null,[["",[3],5]]],["14","A",null,[["",[4],5]]],["15","B",null,[["(a)",[5],5],["(b)",[1],5]]],["16","B",null,[["(a)",[4],5],["(b)",[2],5]]],["17","B",null,[["(a)",[3],5],["(b)",[2],5]]],["18","B",null,[["(a)",[1],5],["(b)",[5],5]]]],"fe73177554f9693cfddad91c408e3e5e6bb9ea660425ad779f9e4467eda3508e":[["1","A",null,[["",[1],5]]],["2","A",null,[["",[2],5]]],["3","A","電磁気",[["",[3],5]]],["4","A",null,[["",[4],5]]],["5","A",null,[["",[3],5]]],["6","A","単相交流",[["",[3],5]]],["7","A",null,[["",[2],5]]],["8","A","単相交流",[["",[2],5]]],["9","A",null,[["",[4],5]]],["10","A",null,[["",[4],5]]],["11","A",null,[["",[1],5]]],["12","A","電子回路",[["",[5],5]]],["13","A",null,[["",[2],5]]],["14","A","電気計測",[["",[5],5]]],["15","B",null,[["(a)",[3],5],["(b)",[5],5]]],["16","B",null,[["(a)",[4],5],["(b)",[4],5]]],["17","B",null,[["(a)",[2],5],["(b)",[1],5]]],["18","B",null,[["(a)",[1],5],["(b)",[5],5]]]],"9ac86a194d711b536bc2e6179c8b67e9bc6b1a348ba6ed64f512c533a170f285":[["1","A","静電気",[["",[1],5]]],["2","A","静電気",[["",[1],5]]],["3","A","電磁気",[["",[4],5]]],["4","A","電磁気",[["",[5],5]]],["5","A",null,[["",[3],5]]],["6","A","単相交流",[["",[3],5]]],["7","A","三相交流",[["",[4],5]]],["8","A","単相交流",[["",[5],5]]],["9","A","過渡現象",[["",[3],5]]],["10","A",null,[["",[4],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[2],5]]],["13","A","電気計測",[["",[5],5]]],["14","A",null,[["",[1],5]]],["15","B",null,[["(a)",[3],5],["(b)",[2],5]]],["16","B",null,[["(a)",[2],5],["(b)",[3],5]]],["17","B",null,[["(a)",[1],5],["(b)",[2],5]]],["18","B",null,[["(a)",[1],5],["(b)",[4],5]]]],"c234e6e4d6b6bb0e2e98f2a0c63a004e36ec89f1a6cc62e82d7efc56503ceed2":[["1","A","静電気",[["",[1],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[2],5]]],["4","A","電磁気",[["",[3],5]]],["5","A",null,[["",[4],5]]],["6","A",null,[["",[5],5]]],["7","A","単相交流",[["",[4],5]]],["8","A",null,[["",[5],5]]],["9","A","単相交流",[["",[5],5]]],["10","A",null,[["",[4],5]]],["11","A",null,[["",[2],5]]],["12","A",null,[["",[2],5]]],["13","A",null,[["",[1],5]]],["14","A",null,[["",[1],5]]],["15","B",null,[["(a)",[3],5],["(b)",[4],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[3],5],["(b)",[3],5]]],["18","B",null,[["(a)",[1],5],["(b)",[3],5]]]],"e87bfef2abca3fd452ac9ae9a0e07f0c2911d127f0b94438248e28842174a5ba":[["1","A","電磁気",[["",[2],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[4],5]]],["4","A","静電気",[["",[4],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[3],5]]],["7","A",null,[["",[2],5]]],["8","A","単相交流",[["",[3],5]]],["9","A","単相交流",[["",[2],5]]],["10","A",null,[["",[4],5]]],["11","A",null,[["",[5],5]]],["12","A","電子回路",[["",[5],5]]],["13","A",null,[["",[2],5]]],["14","A","電気計測",[["",[1],5]]],["15","B",null,[["(a)",[5],5],["(b)",[3],5]]],["16","B",null,[["(a)",[1],5],["(b)",[1],5]]],["17","B",null,[["(a)",[2],5],["(b)",[3],5]]],["18","B",null,[["(a)",[3],5],["(b)",[1],5]]]],"6666382b5022dcfb2720cd348243bd60112e9f8aa4b66a08cdcdf03713367059":[["1","A",null,[["",[5],5]]],["2","A",null,[["",[4],5]]],["3","A",null,[["",[4],5]]],["4","A",null,[["",[3],5]]],["5","A",null,[["",[3],5]]],["6","A",null,[["",[5],5]]],["7","A",null,[["",[3],5]]],["8","A","単相交流",[["",[1],5]]],["9","A",null,[["",[2],5]]],["10","A","過渡現象",[["",[5],5]]],["11","A",null,[["",[2],5]]],["12","A",null,[["",[2],5]]],["13","A",null,[["",[2],5]]],["14","A","電気計測",[["",[3],5]]],["15","B",null,[["(a)",[4],5],["(b)",[4],5]]],["16","B",null,[["(a)",[3],5],["(b)",[1],5]]],["17","B",null,[["(a)",[4],5],["(b)",[4],5]]],["18","B",null,[["(a)",[5],5],["(b)",[1],5]]]],"146db3062dc70e7c6b0493e3b042f85f03e2ee1e1872c299d348ee68b98ccfdf":[["1","A",null,[["",[4],5]]],["2","A",null,[["",[3],5]]],["3","A",null,[["",[2],5]]],["4","A","電磁気",[["",[2],5]]],["5","A",null,[["",[4],5]]],["6","A",null,[["",[4],5]]],["7","A",null,[["",[2],5]]],["8","A","単相交流",[["",[2],5]]],["9","A","単相交流",[["",[1],5]]],["10","A",null,[["",[5],5]]],["11","A",null,[["",[3],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[4],5]]],["14","A",null,[["",[3],5]]],["15","B",null,[["(a)",[1],5],["(b)",[1],5]]],["16","B",null,[["(a)",[3],5],["(b)",[2],5]]],["17","B",null,[["(a)",[5],5],["(b)",[2],5]]],["18","B",null,[["(a)",[5],5],["(b)",[4],5]]]],"33dfd8d5386b57765a1b85736abef6f00c79eae3db8c0722623e0cc1055ff058":[["1","A","静電気",[["",[2],5]]],["2","A","静電気",[["",[1],5]]],["3","A","電磁気",[["",[4],5]]],["4","A",null,[["",[2],5]]],["5","A",null,[["",[5],5]]],["6","A",null,[["",[4],5]]],["7","A",null,[["",[3],5]]],["8","A","単相交流",[["",[4],5]]],["9","A","三相交流",[["",[4],5]]],["10","A",null,[["",[5],5]]],["11","A",null,[["",[5],5]]],["12","A",null,[["",[1],5]]],["13","A","単相交流",[["",[4],5]]],["14","A",null,[["",[5],5]]],["15","B",null,[["(a)",[2],5],["(b)",[4],5]]],["16","B",null,[["(a)",[3],5],["(b)",[4],5]]],["17","B",null,[["(a)",[1],5],["(b)",[3],5]]],["18","B",null,[["(a)",[3],5],["(b)",[2],5]]]],"39cc658c5ae38f749bb8e7e91fb2b4cedc73f1266a057756cabbeb1a167edd6b":[["1","A",null,[["",[3],5]]],["2","A",null,[["",[2],5]]],["3","A","電磁気",[["",[5],5]]],["4","A","電磁気",[["",[2],5]]],["5","A",null,[["",[2],5]]],["6","A",null,[["",[4],5]]],["7","A",null,[["",[4],5]]],["8","A","単相交流",[["",[3],5]]],["9","A",null,[["",[2],5]]],["10","A",null,[["",[3],5]]],["11","A",null,[["",[1],5]]],["12","A",null,[["",[5],5]]],["13","A",null,[["",[1],5]]],["14","A",null,[["",[3],5]]],["15","B",null,[["(a)",[2],5],["(b)",[2],5]]],["16","B",null,[["(a)",[1],5],["(b)",[4],5]]],["17","B",null,[["(a)",[5],5],["(b)",[1],5]]],["18","B",null,[["(a)",[4],5],["(b)",[4],5]]]],"f672b3fd1f1b45665757890722eba234bcaef0bb758a6fa0f8eed33fc2a156d8":[["11","B","水力発電・系統連系",[["",[4],15]]],["12","B","需要率・不等率・負荷率",[["",[3],15]]]],"dd524b906937a2b1fa87771bd842cb40166e49dfc179ef1ba5015d333979fa26":[["11","B","漏えい電流",[["",[4],15]]],["12","B","力率改善",[["",[2],15]]]],"2ba7d2390da1111559168812ebe3829380ae0ec78deef50069fe3b45554bedf6":[["11","B","変圧器の損失・効率",[["",[2],15]]],["12","B","水力発電・系統連系",[["",[4],15]]]],"5396275a8e641521c36d77e8625300c8ee713d6f97dae9ef95bba1a080d1021b":[["11","B","接地工事・地絡電流",[["",[5],15]]],["12","B","力率改善",[["",[3],15]]]],"f7d95d752e74243e69de42c608422a21c2b1a242b1498cd6188ddf224352ecf7":[["11","B",null,[["(a)",[3],7],["(b)",[5],8]]],["12","B",null,[["(a)",[3],7],["(b)",[1],8]]]],"7ae2bee95dab3b90bf954889c0b948b00a93ecee91c3061f2897b1000adfa62e":[["11","B",null,[["(a)",[4],7],["(b)",[2],8]]],["12","B",null,[["(a)",[3],7],["(b)",[4],8]]]],"34a6a722174d7f2def70dd9e343493f8c449c8f50644b5c6951b4e014595880f":[["11","B",null,[["(a)",[5],7],["(b)",[4],8]]]],"f0b5150bdffe00d22d28cc1075455c48f814a04bd56c4c5b8e5e2ea27bfec3da":[["11","B",null,[["(a)",[4],6],["(b)",[2],7]]]],"020fcbba004b74487b59e5b0d662445e95fb043ac457ce040777d45f4f33d1bf":[["11","B",null,[["(a)",[3],6],["(b)",[2],7]]],["12","B",null,[["(a)",[3],6],["(b)",[4],7]]],["13","B",null,[["(a)",[4],7],["(b)",[5],7]]]],"8b3a700ebc710f607b5950c8fbfb48efffcf6973504a95a3c983fce5eec2f053":[["11","B",null,[["(a)",[2],6],["(b)",[5],7]]],["12","B",null,[["(a)",[1],6],["(b)",[3],7]]],["13","B",null,[["(a)",[4],7],["(b)",[4],7]]]],"340f5e57c44a99b0a06de9f616327f78f62a9fba9e68f4bfcd28dcfaf4093f35":[["11","B",null,[["(a)",[2],6],["(b)",[4],7]]],["12","B",null,[["(a)",[5],6],["(b)",[4],7]]]],"7c0602b85ac3fff4647e9e8b55925cb1fe9def615371898531b233a390d61e05":[["11","B",null,[["(a)",[2],6],["(b)",[3],7]]],["12","B",null,[["(a)",[3],6],["(b)",[3],7]]],["13","B",null,[["(a)",[3],7],["(b)",[4],7]]]],"59652887aabfc59dfc91b06f61e725aff06f8747d9c4465cc91e7f72b3ea754c":[["1","A",null,[["",[4],6]]],["2","A",null,[["",[1],6]]],["3","A",null,[["",[2],6]]],["4","A",null,[["",[2],6]]],["5","A",null,[["",[4],6]]],["6","A",null,[["",[4],6]]],["7","A",null,[["",[2],6]]],["8","A",null,[["",[5],6]]],["9","A",null,[["",[3],6]]],["10","A",null,[["",[1],6]]],["11","B",null,[["(a)",[2],6],["(b)",[2],7]]],["12","B",null,[["(a)",[3],6],["(b)",[4],7]]],["13","B",null,[["(a)",[3],7],["(b)",[4],7]]]],"df3a02d450671e7380110da7b273b8f34c006059092c640b2d19bd0e408daef8":[["1","A",null,[["",[3],6]]],["2","A",null,[["",[4],6]]],["3","A",null,[["",[1],6]]],["4","A",null,[["",[5],6]]],["5","A",null,[["",[3],6]]],["6","A",null,[["",[2],6]]],["7","A",null,[["",[4],6]]],["8","A",null,[["",[1],6]]],["9","A","需給・運用管理",[["",[4],6]]],["10","A",null,[["",[5],6]]],["11","B",null,[["(a)",[5],6],["(b)",[1],7]]],["12","B",null,[["(a)",[3],6],["(b)",[2],7]]],["13","B",null,[["(a)",[2],7],["(b)",[4],7]]]],"ec8789475f59413274e16d1d4a7fe68506a27f8284d81e35ef3bc87a037d6401":[["1","A",null,[["",[3],6]]],["2","A",null,[["",[1],6]]],["3","A",null,[["",[4],6]]],["4","A",null,[["",[5],6]]],["5","A",null,[["",[3],6]]],["6","A",null,[["",[3],6]]],["7","A",null,[["",[2],6]]],["8","A",null,[["",[5],6]]],["9","A",null,[["",[1],6]]],["10","A","高調波",[["",[4],6]]],["11","B",null,[["(a)",[4],6],["(b)",[2],7]]],["12","B",null,[["(a)",[4],6],["(b)",[5],7]]],["13","B",null,[["(a)",[5],7],["(b)",[2],7]]]],"372b8a3f36af3326618060741d4da57f863d642227e960580f64cdd7b9c09f84":[["1","A",null,[["",[2],6]]],["2","A",null,[["",[2],6]]],["3","A",null,[["",[4],6]]],["4","A",null,[["",[5],6]]],["5","A",null,[["",[2],6]]],["6","A",null,[["",[1],6]]],["7","A",null,[["",[3],6]]],["8","A",null,[["",[2],6]]],["9","A",null,[["",[1],6]]],["10","A","受電設備・事故対策",[["",[5],6]]],["11","B",null,[["(a)",[3],6],["(b)",[2],7]]],["12","B",null,[["(a)",[4],6],["(b)",[3],7]]],["13","B",null,[["(a)",[3],7],["(b)",[4],7]]]]};

// CP38 read-only export of stored scoring facts. No score is reconstructed.
function dashboardTopic(value){
  if(typeof value!=="string")return null;
  const topic=value.trim();
  return topic&&topic.length<=80&&!["過去問","未分類","その他","unknown"].includes(topic)?topic:null;
}
const safeOrdinals=values=>Array.isArray(values)&&values.length&&values.every(v=>Number.isInteger(v)&&v>=1&&v<=5)?[...new Set(values)].sort((a,b)=>a-b):null;
function archivedRowsProjection(rows){
  return rows.map(q=>[q.number,["A","B"].includes(q.section)?q.section:null,null,q.parts.map(p=>[
    typeof p.number==="string"?p.number:null,safeOrdinals(p.accepted_ordinals??[p.correct]),p.points])]);
}
async function dashboardDetails(rows,history,context){
  const {release,env}=context, byId=new Map(rows.map(r=>[r.id,r])), editions=new Map();
  let legacyReads=0;
  const result=[];
  for(const entry of [...history.entries].reverse()){
    const row=byId.get(entry.id), plan=parseJson(row?.plan), snapshot=parseJson(row?.snapshot);
    if(!plan)continue;
    const record=release.dashboardRecord?.(plan);
    const scope=typeof record?.sourceComplete==="boolean"?(record.sourceComplete?"full":"partial"):"unknown";
    let meta=null;
    if(record?.archive){
      meta=cp38ArchiveIndex[record.archive]||editions.get(record.archive)||null;
      // Older/updated pins: recover exact frozen edition, bounded per request.
      // Never infer rubric or section if unavailable.
      if(!meta&&!editions.has(record.archive)&&legacyReads<16){
        legacyReads++;
        try{meta=archivedRowsProjection(await release.readPaper(env,record));}catch{meta=null;}
        editions.set(record.archive,meta);
      }
    }
    const validSnapshot=snapshot?.schema===1&&snapshot.mode==="A"&&snapshot.subject===entry.subject&&
      snapshot.score===entry.score&&snapshot.maximum===entry.maximum&&Array.isArray(snapshot.parts);
    const parts=[];
    const answers=parseJson(row?.answers)||{};
    if(validSnapshot){
      const seen=new Set();
      for(const part of snapshot.parts){
        const match=/^(\d+)\.(\d+)$/.exec(part?.slot||"");
        if(!match||seen.has(part.slot)||!["correct","wrong","unanswered","excluded","unselected"].includes(part.status)||
          !Number.isSafeInteger(part.points)||part.points<0||part.earned!==(part.status==="correct"?part.points:0))continue;
        seen.add(part.slot);
        const qi=Number(match[1])-1,pi=Number(match[2])-1,frozen=plan.entries?.[qi];
        const active=!["excluded","unselected"].includes(part.status);
        const raw=meta?.[qi], rawPart=raw?.[3]?.[pi], rule=plan.edition?.rules?.slots?.[qi];
        const number=raw?.[0]??rule?.number??frozen?.binding?.slot??null;
        const samePoints=rawPart?.[2]===part.points;
        const section=record?.archive?(samePoints?raw?.[1]:null):
          (rule?.points?.[pi]===part.points&&["A","B"].includes(rule?.section)?rule.section:null);
        const numberString=typeof number==="string"&&/^\d{1,3}$/.test(number)?number:null;
        const sub=record?.archive?(samePoints?rawPart[0]:null):
          Array.isArray(rule?.points)?(rule.points.length===1?"":rule.points.length===2?(pi===0?"(a)":"(b)"):String(pi+1)):null;
        const chosen=typeof answers[part.slot]==="string"&&/^[1-5]$/.test(answers[part.slot])?answers[part.slot]:null;
        let correct=record?.archive?(samePoints?safeOrdinals(rawPart[1]):null):safeOrdinals(record?.slots?.[part.slot]?.accepted_ordinals??[record?.slots?.[part.slot]?.correct]);
        // A mismatch with the historical outcome is evidence of an unavailable old key, not grounds to regrade.
        if(correct&&active&&chosen&&correct.includes(+chosen)!==(part.status==="correct"))correct=null;
        const questionId=typeof part.id==="string"&&part.id.length<=150?part.id:null;
        parts.push({slot:part.slot,questionId,number:numberString,sub,topic:dashboardTopic(part.topic)??dashboardTopic(raw?.[2]),
          section,selected:active,status:part.status,chosen,correct,points:part.points,earned:active?part.earned:null});
      }
    }
    // B option not selected: its points contribute to the real exam maximum once,
    // but neither unused route is a graded response. Do not invent option denominators.
    const totals={A:{earned:0,maximum:0,count:0},B:{earned:0,maximum:0,count:0}};
    const active=parts.filter(p=>p.selected);
    let complete=Boolean(validSnapshot&&parts.length===snapshot.parts.length&&parts.length&&parts.every(p=>["A","B"].includes(p.section)));
    for(const p of active)if(p.section&&totals[p.section]){
      totals[p.section].earned+=p.earned;totals[p.section].maximum+=p.points;totals[p.section].count++;
    }
    const unselected=parts.filter(p=>p.status==="unselected");
    if(unselected.length){
      const grouped=new Map();for(const p of unselected){if(!p.number||p.section!=="B")complete=false;grouped.set(p.number,(grouped.get(p.number)||0)+p.points);}
      const maxima=[...grouped.values()];
      if(maxima.length>=2&&maxima.every(x=>x===maxima[0]))totals.B.maximum+=maxima[0];else complete=false;
    }
    if(totals.A.maximum+totals.B.maximum!==entry.maximum||totals.A.earned+totals.B.earned!==entry.score)complete=false;
    result.push({...entry,scope,started:Number.isFinite(row.started)?Math.floor(row.started):null,
      startedIsoJst:formatIsoJst(row.started),partCoverage:validSnapshot?parts.length===snapshot.parts.length?"complete":"partial":"unavailable",
      sections:complete?totals:null,parts});
  }
  // Same sitting history in chronological order; a delayed retry is a reference, not an unseen exam.
  const last=new Map();
  for(const e of [...result].sort((a,b)=>(a.started??a.finished)-(b.started??b.finished)||a.finished-b.finished)){
    const k=e.sitting;const prev=k?last.get(k):null;
    e.previousDays=prev&&Number.isFinite(e.started)&&Number.isFinite(prev.started)&&e.started>=prev.started
      ?Math.floor((e.started-prev.started)/86400):null;
    e.recordType=k?(prev?"再受験":"初回記録"):"";
    e.sameSittingCount=k?(prev?.sameSittingCount||0)+1:null;
    e.sameSittingDelta=prev&&prev.maximum===e.maximum&&prev.scope===e.scope?e.score-prev.score:null;
    if(k)last.set(k,e);
  }
  return result.reverse();
}
