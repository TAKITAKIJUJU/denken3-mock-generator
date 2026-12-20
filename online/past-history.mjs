// Past-exam ("過去問そのまま") score history projection over existing D1 attempts.
// Read-only over immutable graded rows; never returns stems, choices, keys, or explanations.
export const pastHistoryLimit = 2000;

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
    let sittingBestScore = -1;
    for (const item of group) {
      if (item.score > sittingBestScore) sittingBestScore = item.score;
    }
    const scores = [];
    for (let i = 0; i < group.length; i++) {
      const item = group[i];
      scores.push(item.score);
      const deltaFromPrevious = i === 0 ? null : item.score - group[i - 1].score;
      enriched.push({
        ...item,
        attemptNumber: i + 1,
        sittingAttemptCount,
        sittingBestScore,
        deltaFromPrevious,
        isBest: item.score === sittingBestScore,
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
      maximum: latest.maximum,
      passLine: latest.passLine,
      passed: sittingBestScore >= latest.passLine,
      latestScore: latest.score,
      latestFinished: latest.finished,
      latestFinishedJst: latest.finishedJst,
      latestDelta: prev ? latest.score - prev.score : null,
      scores,
      progression: scores.join(" → ") + "点",
      latestAttemptId: latest.id,
    });
  }

  // Display order: newest first.
  enriched.sort((a, b) => (b.finished - a.finished) || (b._rowid - a._rowid));
  const entries = enriched.map(({_rowid, _sittingKey, ...pub}) => pub);

  sittingSummaries.sort((a, b) => (b.latestFinished - a.latestFinished) || (b._latestRowid - a._latestRowid));
  const sittings = sittingSummaries.map(({_latestRowid, ...pub}) => pub);

  let passedAttempts = 0;
  let bestScore = null;
  for (const entry of entries) {
    if (entry.passed) passedAttempts++;
    if (bestScore === null || entry.score > bestScore) bestScore = entry.score;
  }
  const passedSittings = sittings.filter(s => s.passed).length;

  return {
    kind: "past",
    subject: subjectFilter,
    summary: {
      totalAttempts: entries.length,
      passedAttempts,
      uniqueSittings: bySitting.size,
      passedSittings,
      bestScore,
      latestScore: entries.length ? entries[0].score : null,
      subjectCounts,
    },
    sittings,
    entries,
  };
}

export async function pastHistory(db, owner, params) {
  const subjectFilter = parseFilter(params);
  const {results} = await db.prepare(
    `SELECT rowid, id, label, started, result, plan, snapshot
     FROM attempts
     WHERE owner=? AND result IS NOT NULL
     ORDER BY coalesce(json_extract(snapshot,'$.finished'),started) ASC, rowid ASC
     LIMIT ?`
  ).bind(owner, pastHistoryLimit + 1).all();
  const truncated = results.length > pastHistoryLimit;
  const rows = truncated ? results.slice(0, pastHistoryLimit) : results;
  return {...aggregatePastHistory(rows, subjectFilter), truncated};
}
