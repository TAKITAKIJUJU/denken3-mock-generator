// The immutable grading snapshot, not today's catalog, supplies all metrics.
// No item, answer, plan or attempt identifiers cross the projection below.
const limit = 250;
const day = 86400;
const modes = ["A","B","C","D","E"];
const rate = (n,d) => d ? Math.round(n * 1000 / d) : null;
const nonnegative = n => Number.isSafeInteger(n) && n >= 0;
const tag = s => typeof s === "string" && s.length > 0 && s.length <= 128 && !/[\u0000-\u001f\u007f]/u.test(s);
const validSitting = (code,subject) => typeof code === "string" &&
  /^(theory|power|law):\d{4}:(first|second|annual)$/.test(code) && code.startsWith(subject+":");

function filters(params) {
  const result = {subject:"theory",mode:"all",days:"all",sitting:"",topic:"",secondary:""};
  const seen = new Set();
  for (const [key,value] of params) {
    if (!Object.hasOwn(result,key) || seen.has(key)) throw new RangeError();
    result[key] = value;
    seen.add(key);
  }
  const {subject,mode,days,sitting,topic,secondary} = result;
  if (!["theory","power","law"].includes(subject) || !["all",...modes].includes(mode) ||
      !["all","30","90"].includes(days) || (sitting && !validSitting(sitting,subject)) ||
      (topic && !tag(topic)) || (secondary && !tag(secondary))) throw new RangeError();
  return result;
}

function counters() {
  return {attempts:0,gradedParts:0,answeredParts:0,correctParts:0,wrongParts:0,
    unansweredParts:0,excludedParts:0,unselectedCandidateParts:0,maxPoints:0,earnedPoints:0};
}

function group(map,topic) {
  if (!map.has(topic)) map.set(topic,counters());
  return map.get(topic);
}

// Count one attempt per bucket with at least one graded part. A part shown
// solely as an alternative cannot qualify a topic for the two-attempt gate.
function count(bucket,part,visited) {
  if (part.status === "excluded") { bucket.excludedParts++; return; }
  if (part.status === "unselected") { bucket.unselectedCandidateParts++; return; }
  if (!visited.has(bucket)) {
    bucket.attempts++;
    visited.add(bucket);
  }
  bucket.gradedParts++;
  bucket.maxPoints += part.points;
  bucket.earnedPoints += part.earned;
  if (part.status === "unanswered") bucket.unansweredParts++;
  else {
    bucket.answeredParts++;
    if (part.status === "correct") bucket.correctParts++;
    else bucket.wrongParts++;
  }
}

function metrics(c) {
  const pointRatePermille = rate(c.earnedPoints,c.maxPoints);
  return {...c,lostPoints:c.maxPoints-c.earnedPoints,
    accuracyPermille:rate(c.correctParts,c.gradedParts),pointRatePermille,
    lossRatePermille:pointRatePermille === null ? null : 1000-pointRatePermille};
}
const byTopic = (a,b) => a.topic < b.topic ? -1 : a.topic > b.topic ? 1 : 0;
const breakdown = map => Array.from(map,([topic,c])=>({topic,...metrics(c)})).sort(byTopic);

function weakness(c) {
  const {topic,attempts,gradedParts,pointRatePermille,lostPoints} = c;
  const weak = pointRatePermille < 600 || (pointRatePermille < 750 && lostPoints >= 15);
  const state = attempts < 2 || gradedParts < 10 ? "insufficient_data" : weak ? "weak" : "ok";
  return {...c,state,practiceUrl:state==="weak" ? "/practice?topic="+encodeURIComponent(topic) : null};
}

// The full attempt score includes the unchosen B slot at most once. Part
// filters change the breakdown, never the exam's points or reference value.
function exam(s,finished) {
  const {mode,score,maximum,sitting,subject,ruleRevision,elapsed} = s;
  const format = mode === "E" ? "topic_drill" :
    s.assembly?.kind === "variable_mock" ? "variable_mock" : "fixed";
  const benchmarkEligible = mode !== "E" && validSitting(sitting,subject) &&
    Number.isSafeInteger(ruleRevision) && ruleRevision > 0;
  const referencePoints = benchmarkEligible ? Math.ceil(maximum * 3 / 5) : null;
  return {mode,format,sitting:sitting ?? null,finished,score,maximum,
    pointRatePermille:rate(score,maximum),elapsedSeconds:elapsed,unselectedSlots:s.unselected ?? 0,
    // snapshot.unselected counts required answer fields, not B groups.
    unselectedGroups:s.unselected ? 1 : 0,benchmarkEligible,referencePoints,reachedReference:benchmarkEligible ? score >= referencePoints : null};
}

function validScore({score,maximum}) {
  return nonnegative(score) && nonnegative(maximum) && maximum > 0 && score <= maximum;
}

function checkedSnapshot(row,subject) {
  const s = JSON.parse(row.snapshot), r = JSON.parse(row.result);
  if (s.schema !== 1 || s.subject !== subject || !modes.includes(s.mode) ||
      !validScore(s) || s.score !== r.score || s.maximum !== r.maximum ||
      (s.sitting != null && !validSitting(s.sitting,subject)) || !nonnegative(s.elapsed) ||
      !nonnegative(s.unselected ?? 0) || !Array.isArray(s.parts) || !s.parts.length)
    throw new Error("invalid graded record");
  let maximum = 0, earned = 0, unselected = 0;
  for (const p of s.parts) {
    if (!tag(p.topic) || !Array.isArray(p.secondary) || !p.secondary.every(tag) ||
        !["correct","wrong","unanswered","excluded","unselected"].includes(p.status) ||
        ![true,false,null].includes(p.first) || !nonnegative(p.points) || !p.points ||
        p.earned !== (p.status === "correct" ? p.points : 0))
      throw new Error("invalid graded part");
    if (p.status === "unselected") unselected++;
    else if (p.status !== "excluded") maximum += p.points;
    earned += p.earned;
  }
  if (s.score !== earned || (unselected ? !s.unselected || s.unselected > unselected ||
      maximum >= s.maximum : s.unselected || maximum !== s.maximum))
    throw new Error("inconsistent totals");
  return s;
}

// Same expressions as 0003. INDEXED BY fails closed on an unmigrated DB.
// One extra row detects truncation. Legacy rows have their own limit so an
// unknown subject cannot crowd out a measured subject (or vice versa).
const query = `SELECT started,result,snapshot,coalesce(json_extract(snapshot,'$.finished'),started) AS finished
  FROM attempts INDEXED BY attempts_owner_graded
  WHERE owner=? AND result IS NOT NULL AND coalesce(json_extract(snapshot,'$.subject'),'')=?
    AND coalesce(json_extract(snapshot,'$.finished'),started) BETWEEN ? AND ?
  ORDER BY coalesce(json_extract(snapshot,'$.finished'),started) DESC,rowid DESC LIMIT ?`;

export async function analysis(db,owner,params,now) {
  const f = filters(params);
  const cutoff = f.days === "all" ? 0 : now-Number(f.days)*day;
  const since = now-90*day;
  const [current,old] = await db.batch([
    db.prepare(query).bind(owner,f.subject,Math.min(cutoff,since),now,limit+1),
    db.prepare(query).bind(owner,"",cutoff,now,limit+1),
  ]);
  const totals = counters(), byPrimary = new Map(), recent = new Map(), formats = new Map();
  const exposure = {firstSeen:counters(),repeat:counters(),unknown:counters()};
  const options = {sittings:new Set(),topics:new Set(),secondary:new Set()};
  const trend = [], benchmark = {eligible:0,reached:0};
  let elapsed = 0;
  for (const row of current.results.slice(0,limit)) {
    const s = checkedSnapshot(row,f.subject);
    const sample = exam(s,row.finished);
    const visited = new Set();
    const match = row.finished >= cutoff && (f.mode === "all" || s.mode === f.mode) &&
      (!f.sitting || f.sitting === s.sitting);
    if (s.sitting) options.sittings.add(s.sitting);
    for (const p of s.parts) {
      options.topics.add(p.topic);
      for (const secondary of p.secondary) options.secondary.add(secondary);
      if (row.finished >= since) count(group(recent,p.topic),p,visited);
      if (!match || (f.topic && p.topic !== f.topic) ||
          (f.secondary && !p.secondary.includes(f.secondary))) continue;
      count(totals,p,visited);
      count(group(formats,sample.format),p,visited);
      count(group(byPrimary,p.topic),p,visited);
      count(p.first === true ? exposure.firstSeen : p.first === false ? exposure.repeat : exposure.unknown,p,visited);
    }
    if (!visited.has(totals)) continue;
    trend.push(sample);
    elapsed += sample.elapsedSeconds;
    if (sample.benchmarkEligible) {
      benchmark.eligible++;
      if (sample.reachedReference) benchmark.reached++;
    }
  }
  // Keep pre-0002 scores separate: only the start and stored result are
  // known. Do not infer subjects, duration, classification or first exposure.
  const legacy = old.results.slice(0,limit).map(({started,result,snapshot})=>{
    const r = JSON.parse(result);
    if (snapshot !== null || !validScore(r)) throw new Error("invalid legacy record");
    return {started,score:r.score,maximum:r.maximum,first:null,elapsedSeconds:null,benchmarkEligible:false};
  });
  const overflow = current.results[limit]?.finished;
  const weaknessComplete = overflow === undefined || overflow < since;
  const weaknesses = weaknessComplete ? breakdown(recent).map(weakness).sort((a,b)=>
    (b.lossRatePermille ?? -1)-(a.lossRatePermille ?? -1) || b.lostPoints-a.lostPoints || byTopic(a,b)) : [];
  return {subject:f.subject,limit,truncated:overflow !== undefined || old.results.length > limit,weaknessComplete,
    totals:metrics(totals),topics:breakdown(byPrimary),trend,legacy,benchmark,
    formats:Array.from(formats,([format,c])=>({format,...metrics(c)})),
    exposure:Object.fromEntries(Object.entries(exposure).map(([k,c])=>[k,metrics(c)])),
    elapsedSeconds:trend.length ? elapsed : null,activitySeconds:null,weaknesses,
    options:Object.fromEntries(Object.entries(options).map(([k,values])=>[k,[...values].sort()]))};
}
