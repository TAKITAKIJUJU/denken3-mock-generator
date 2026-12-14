// Deterministic bounded assembly for signed/synthetic Schema 2 pools (Modes D, B, E).
import {allowedMember,components,effectiveAuth,fingerprint,provenance,requireDisplay,summary,versions} from "./contracts.mjs";

const assert = (ok,reason) => { if (!ok) throw new RangeError(reason); };
const text = v => typeof v === "string" && v.trim().length > 0;
const nonNeg = v => Number.isSafeInteger(v) && v >= 0;
const positive = v => Number.isSafeInteger(v) && v > 0;
const same = (a,b) => JSON.stringify(a) === JSON.stringify(b);
const hex64 = v => typeof v === "string" && /^[0-9a-f]{64}$/.test(v);
const date = d => typeof d === "string" && /^\d{4}-\d\d-\d\d$/.test(d) &&
  Number.isFinite(Date.parse(d)) && new Date(d).toISOString().startsWith(d);
const SUBJECTS = ["theory","power","law"];
const LEVELS = ["foundation","standard","extended"];

export function rng32(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6D2B79F5) >>> 0;
    let t = Math.imul(state ^ (state >>> 15), 1 | state);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0);
  };
}

export function deterministicShuffle(items, seed) {
  const out = [...items];
  const next = rng32(seed);
  for (let i = out.length - 1; i > 0; i--) {
    const j = next() % (i + 1);
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
}

export function validDemand(demand) {
  return Boolean(demand && typeof demand === "object" && !Array.isArray(demand) &&
    same(Object.keys(demand).sort(),["level","skills","stages"]) &&
    LEVELS.includes(demand.level) && positive(demand.stages) && demand.stages <= 20 &&
    Array.isArray(demand.skills) && demand.skills.every(text) &&
    new Set(demand.skills).size === demand.skills.length);
}

export function validMemberRules(memberRules, subject, expectedLegalDay) {
  if (!memberRules || typeof memberRules !== "object" || Array.isArray(memberRules)) return false;
  if (!same(Object.keys(memberRules).sort(),["legal_reference_day","schema","subject"])) return false;
  if (memberRules.schema !== "pool-member-v1" || memberRules.subject !== subject) return false;
  if (expectedLegalDay !== null && expectedLegalDay !== undefined)
    return date(memberRules.legal_reference_day) && memberRules.legal_reference_day === expectedLegalDay;
  return memberRules.legal_reference_day === null;
}

function validBoundsMap(map, allowedKeys = null) {
  if (map === undefined) return true;
  if (!map || typeof map !== "object" || Array.isArray(map)) return false;
  return Object.entries(map).every(([k,v]) =>
    text(k) && (!allowedKeys || allowedKeys.includes(k)) &&
    v && typeof v === "object" && !Array.isArray(v) &&
    same(Object.keys(v).sort(),["max","min"]) &&
    nonNeg(v.min) && nonNeg(v.max) && v.min <= v.max);
}

export function validatePoolStructure(pool, auth) {
  assert(pool && typeof pool === "object" && !Array.isArray(pool),"pool");
  assert(pool.contractVersion === 1 && text(pool.id) && /^[\w-]{3,64}$/.test(pool.id) &&
    typeof pool.active === "boolean" && typeof pool.synthetic === "boolean" &&
    text(pool.label) && typeof pool.note === "string" &&
    SUBJECTS.includes(pool.subject) && Array.isArray(pool.keys) &&
    pool.keys.every(hex64) && new Set(pool.keys).size === pool.keys.length,"pool");
  if (auth?.mode === "signed") assert(pool.synthetic === false,"HOLD");
  if (pool.kind === "variable_mock") {
    assert(["D","B"].includes(pool.mode),"pool-mode");
    if (auth?.mode === "signed") assert(pool.mode === "D" || auth.multi===true,"HOLD");
    const slots = pool.rules?.slots;
    assert(Array.isArray(slots) && slots.length > 0 && pool.rules?.profile?.subject === pool.subject,"pool-rules");
    const required = pool.rules.profile.a.length + pool.rules.profile.required_b.length;
    const choices = pool.rules.profile.optional_b.map((_,i)=>required+i);
    const dummyKeys = slots.map((_,i)=>String(i).padStart(64,"0"));
    const facts = summary({rules:pool.rules,keys:dummyKeys,choices,shuffled:false});
    assert(validMemberRules(pool.memberRules,pool.subject,pool.rules.profile.legal_reference_day ?? null),"pool-member-rules");
    const c = pool.constraints ?? {};
    assert(c && typeof c === "object" && !Array.isArray(c),"constraints");
    const allowedConstraintKeys = new Set(["slotTopics","topicBounds","levelBounds","minTotalStages",
      "maxTotalStages","requiredSkills","requireDemand","searchBudget"]);
    assert(Object.keys(c).every(k=>allowedConstraintKeys.has(k)),"constraints");
    if (c.slotTopics !== undefined) {
      assert(Array.isArray(c.slotTopics) && c.slotTopics.length === slots.length &&
        c.slotTopics.every(list=>list===null || (Array.isArray(list) && list.length>0 && list.every(text))),"slotTopics");
    }
    assert(validBoundsMap(c.topicBounds) && validBoundsMap(c.levelBounds,LEVELS),"bounds");
    if (c.minTotalStages !== undefined) assert(nonNeg(c.minTotalStages),"stages");
    if (c.maxTotalStages !== undefined) assert(positive(c.maxTotalStages),"stages");
    if (c.minTotalStages !== undefined && c.maxTotalStages !== undefined)
      assert(c.minTotalStages <= c.maxTotalStages,"stages");
    if (c.requiredSkills !== undefined)
      assert(Array.isArray(c.requiredSkills) && c.requiredSkills.every(text),"skills");
    if (c.requireDemand !== undefined) assert(typeof c.requireDemand === "boolean","demand");
    if (c.searchBudget !== undefined) assert(positive(c.searchBudget) && c.searchBudget <= 10000,"budget");
    return {facts,choices};
  }
  if (pool.kind === "topic_drill") {
    assert(pool.mode === "E","pool-mode");
    const r = pool.rules;
    assert(r && typeof r === "object" && !Array.isArray(r) &&
      same(Object.keys(r).sort(),["legal_reference_day","maxQuestions","minSeconds","revision","schema","secondsPerQuestion","subject"]) &&
      r.schema === "topic-drill-v1" && positive(r.revision) && r.subject === pool.subject &&
      positive(r.secondsPerQuestion) && r.secondsPerQuestion <= 1800 &&
      positive(r.minSeconds) && r.minSeconds <= 5400 &&
      positive(r.maxQuestions) && r.maxQuestions <= 8 &&
      (r.legal_reference_day === null || date(r.legal_reference_day)),"drill-rules");
    assert(validMemberRules(pool.memberRules,pool.subject,r.legal_reference_day),"pool-member-rules");
    assert(Array.isArray(pool.topics) && pool.topics.every(t=>t && typeof t==="object" &&
      same(Object.keys(t).sort(),["id","label"]) && text(t.id) && text(t.label)) &&
      new Set(pool.topics.map(t=>t.id)).size === pool.topics.length,"drill-topics");
    return {facts:null,choices:[]};
  }
  throw new RangeError("pool-kind");
}

export function describePools(catalog, auth) {
  const resolved = effectiveAuth(catalog, auth);
  if (!resolved.ok || !Array.isArray(catalog.pools)) return {variableMocks:[],topicDrills:[]};
  const variableMocks = [], topicDrills = [];
  for (const pool of catalog.pools) {
    if (!pool?.active) continue;
    let info;
    try { info = validatePoolStructure(pool, resolved); } catch { continue; }
    const eligibleKeys = pool.keys.filter(k => allowedMember(catalog.members[k], k, resolved));
    const heldCount = pool.keys.length - eligibleKeys.length;
    if (pool.kind === "variable_mock") {
      variableMocks.push({
        poolId:pool.id,label:pool.label,note:pool.note,subject:pool.subject,mode:pool.mode,
        synthetic:pool.synthetic,versioned:true,candidateCount:eligibleKeys.length,
        heldCount,totalListedCandidates:pool.keys.length,...info.facts,
      });
    } else if (pool.kind === "topic_drill") {
      const byTopic = Object.fromEntries(pool.topics.map(t=>[t.id,0]));
      for (const k of eligibleKeys) {
        const topic = catalog.members[k]?.binding?.meta?.topic;
        if (Object.hasOwn(byTopic,topic)) byTopic[topic]++;
      }
      topicDrills.push({
        poolId:pool.id,label:pool.label,note:pool.note,subject:pool.subject,mode:"E",
        synthetic:pool.synthetic,versioned:true,maxQuestions:pool.rules.maxQuestions,
        secondsPerQuestion:pool.rules.secondsPerQuestion,minSeconds:pool.rules.minSeconds,
        candidateCount:eligibleKeys.length,heldCount,
        topics:pool.topics.map(t=>({id:t.id,label:t.label,count:byTopic[t.id] || 0})),
      });
    }
  }
  return {variableMocks,topicDrills};
}

function noveltyTier(meta, source, exposure) {
  if (exposure.members.has(meta.id) || exposure.families.has(meta.family) ||
      (source && exposure.sources.has(source)))
    return 2; // seen
  if (source && exposure.hasLegacy)
    return 1; // source exposure unknown in legacy 0001 history -> never assert as strictly unseen
  return 0; // strictly unseen in site history
}

async function inspectMetadata(catalog, key, pool, memberRulesHash, resolved) {
  const member = catalog.members[key];
  if (!member || !allowedMember(member, key, resolved))
    return {ok:false,key,reason:"unapproved",state:member?.state ?? "missing"};
  if (resolved.mode === "signed") {
    const expectedAudit = await fingerprint([member.audit.checkerVersion,
      member.audit.localHashes.body,member.audit.localHashes.figures]);
    if (member.audit.auditInputHash !== expectedAudit)
      return {ok:false,key,reason:"audit"};
  }
  const {binding} = member;
  const {meta} = binding;
  if (binding.rules !== memberRulesHash || await fingerprint(binding) !== key)
    return {ok:false,key,reason:"binding"};
  const m = /^([AB]):(\d+(?:\+\d+)?)$/.exec(binding.slot);
  if (!m) return {ok:false,key,reason:"slot"};
  const section = m[1], points = m[2].split("+").map(Number);
  if (!points.every(positive) || !positive(points.reduce((sum,point)=>sum+point,0)))
    return {ok:false,key,reason:"slot"};
  if (meta.demand !== undefined && !validDemand(meta.demand))
    return {ok:false,key,reason:"demand"};
  const slotStub = {section,number:"1",points};
  const rulesStub = pool.kind === "variable_mock" ? pool.rules : {
    sitting:`${pool.subject}:2025:first`,
    profile:{subject:pool.subject,legal_reference_day:pool.rules.legal_reference_day,session:"2099-12-31"},
  };
  const source = provenance(meta, rulesStub, slotStub, pool.mode, resolved);
  return {ok:true,key,member,meta,section,points,source,demand:meta.demand ?? null};
}

async function checkQuestion({member,section,points},pool,load,resolved) {
  const {binding:{object},versions:parts}=member;
  const q = await load(object);
  if (!text(q.stem) || q.number !== "" || q.parts.length !== (section==="A"?1:2) ||
      !same(q.parts.map(p=>p.points),points) ||
      !q.parts.every(p=>p.choices.length===5 && positive(p.correct) && p.correct<=5 &&
        p.choices.every(c=>text(c.id)) && new Set(p.choices.map(c=>c.id)).size===5))
    throw new RangeError("question");
  const computed = await versions(q, pool.memberRules);
  if (!components.every(k=>parts[k]===computed[k]))
    throw new RangeError("component");
  requireDisplay(q,member.binding.meta.origin.kind,resolved);
  return q.parts.map(p=>p.choices.map(c=>c.id));
}

// The operator always validates ALL objects on import and stored readback.
// Never select the lazy path here, even when the issuer signs a whole pool.
export async function inspectCandidate(catalog, key, pool, memberRulesHash, load, resolved) {
  const item=await inspectMetadata(catalog,key,pool,memberRulesHash,resolved);
  if (item.ok) item.order=await checkQuestion(item,pool,load,resolved);
  return item;
}

function verifyVariableSelection(chosen, pool, enemySet) {
  const slots = pool.rules.slots;
  const c = pool.constraints ?? {};
  assert(chosen.length === slots.length,"count");
  const ids = new Set(), families = new Set(), sources = new Set();
  const topicCounts = Object.create(null), levelCounts = {foundation:0,standard:0,extended:0};
  let stages = 0;
  chosen.forEach((cand,i)=>{
    const slot = slots[i];
    assert(cand.section === slot.section && same(cand.points,slot.points),"slot");
    if (pool.mode==="B" && cand.meta.origin.status==="official-written")
      assert(cand.meta.origin.position===slot.section+slot.number,"written position");
    if (c.slotTopics?.[i]) assert(c.slotTopics[i].includes(cand.meta.topic),"slotTopic");
    assert(!ids.has(cand.meta.id) && !families.has(cand.meta.family),"duplicate");
    ids.add(cand.meta.id);
    families.add(cand.meta.family);
    if (cand.source) {
      assert(!sources.has(cand.source),"duplicate-source");
      sources.add(cand.source);
    }
    for (let j=0;j<i;j++) {
      const pair = [chosen[j].key,cand.key].sort().join(":");
      assert(!enemySet.has(pair),"enemy");
    }
    topicCounts[cand.meta.topic] = (topicCounts[cand.meta.topic] || 0) + 1;
    if (c.requireDemand) assert(cand.demand !== null,"demand");
    if (cand.demand) {
      levelCounts[cand.demand.level]++;
      stages += cand.demand.stages;
    }
  });
  for (const [topic,b] of Object.entries(c.topicBounds ?? {})) {
    const n = topicCounts[topic] || 0;
    assert(n >= b.min && n <= b.max,"topicBounds");
  }
  for (const [lv,b] of Object.entries(c.levelBounds ?? {})) {
    const n = levelCounts[lv] || 0;
    assert(n >= b.min && n <= b.max,"levelBounds");
  }
  if (c.minTotalStages !== undefined) assert(stages >= c.minTotalStages,"minStages");
  if (c.maxTotalStages !== undefined) assert(stages <= c.maxTotalStages,"maxStages");
  if (c.requiredSkills?.length) {
    const reqCount = pool.rules.profile.a.length + pool.rules.profile.required_b.length;
    const optCount = pool.rules.profile.optional_b.length;
    const routes = optCount ? Array.from({length:optCount},(_,k)=>[...chosen.slice(0,reqCount),chosen[reqCount+k]])
      : [chosen];
    for (const route of routes) {
      const present = new Set(route.flatMap(x=>x.demand?.skills ?? []));
      assert(c.requiredSkills.every(s=>present.has(s)),"requiredSkills");
    }
  }
}

export async function assemblePoolPlan(catalog, pool, catalogHash, req, exposure, load, auth) {
  const resolved = effectiveAuth(catalog, auth);
  assert(catalog.schema === 2 && resolved.ok,"HOLD");
  assert(pool && catalog.pools?.includes(pool) && pool.active,"pool");
  const {facts,choices} = validatePoolStructure(pool, resolved);
  const poolDigest = await fingerprint(pool);
  const memberRulesHash = await fingerprint(pool.memberRules);
  const enemySet = new Set(catalog.enemies.map(pair=>[...pair].sort().join(":")));

  // Only the signed multi reader establishes this pin, after D1 authority,
  // receipt, all catalog bytes and admission checks. Use the entire ordered
  // candidate stream; storage availability must never change the selection.
  const selective = (resolved.mode==="signed" && resolved.multi===true &&
    hex64(resolved.admission) && hex64(catalogHash) && resolved.admittedPin===catalogHash) ||
    (resolved.mode==="owner-personal" && hex64(catalogHash) && resolved.personalPin===catalogHash);
  const inspected = await Promise.all(pool.keys.map(k => selective
    ? inspectMetadata(catalog,k,pool,memberRulesHash,resolved)
    : inspectCandidate(catalog,k,pool,memberRulesHash,load,resolved)));
  if (selective) assert(inspected.every(item=>item.ok),"HOLD");

  // No substitution or fallback on bad/missing bytes. Verify all four
  // components for every selected member BEFORE the plan can be persisted.
  // An unselected body's availability is not attested by a successful plan.
  const entriesFor = chosen => Promise.all(chosen.map(async item => ({
    binding:item.member.binding,versions:item.member.versions,source:item.source,
    id:item.meta.id,family:item.meta.family,
    order:selective ? await checkQuestion(item,pool,load,resolved) : item.order,
    ...(resolved.mode==="signed" ? {audit:item.member.audit} : {}),
  })));
  const approved = inspected.filter(x => x.ok);
  const unapproved = inspected.filter(x => !x.ok);
  const seed = req.seed;
  assert(Number.isSafeInteger(seed) && seed >= 0 && seed <= 0xFFFFFFFF,"seed");
  const policy = req.policy === "unseen_strict" ? "unseen_strict" : req.policy;

  if (pool.kind === "topic_drill") {
    assert(["unseen","random"].includes(policy),"policy");
    const size = req.size;
    assert(Number.isSafeInteger(size) && size >= 1 && size <= pool.rules.maxQuestions,"size");
    const topic = req.topic;
    assert(topic === "all" || pool.topics.some(t=>t.id===topic),"topic");

    const matchingAll = approved.filter(c => topic === "all" || c.meta.topic === topic);
    const matchingUnapproved = unapproved.filter(({key}) => {
      const m = catalog.members[key];
      return topic === "all" || m?.binding?.meta?.topic === topic;
    });
    if (!matchingAll.length) {
      return matchingUnapproved.length
        ? {ok:false,stage:"hold",reasonCode:"approval_insufficient",
           reason:"approval_insufficient: 対象分野の候補は承認保留または失効中です。"}
        : {ok:false,stage:"insufficient",reasonCode:"supply_insufficient",
           reason:"supply_insufficient: 対象分野の承認済み問題が登録されていません。"};
    }
    const filtered = policy === "unseen"
      ? matchingAll.filter(c => noveltyTier(c.meta, c.source, exposure) === 0)
      : matchingAll;
    if (!filtered.length) {
      return {ok:false,stage:"insufficient",reasonCode:"supply_insufficient",
        reason:"supply_insufficient: 条件に合う未見の承認済み問題が残っていません。既見問題での穴埋めは行いません。"};
    }
    const candidates = deterministicShuffle(filtered, seed);
    let best = [], budget = 4000, exhausted = false;
    function visitDrill(offset, picked) {
      if (picked.length > best.length) best = picked;
      if (picked.length === size) return true;
      if (picked.length + candidates.length - offset <= best.length) return false;
      for (let i = offset; i < candidates.length; i++) {
        if (budget-- === 0) { exhausted = true; return false; }
        const cand = candidates[i];
        const ok = picked.every(p =>
          p.meta.id !== cand.meta.id &&
          p.meta.family !== cand.meta.family &&
          (!cand.source || p.source !== cand.source) &&
          !enemySet.has([p.key,cand.key].sort().join(":")));
        if (ok && visitDrill(i + 1, [...picked, cand])) return true;
        if (exhausted) return false;
      }
      return false;
    }
    visitDrill(0, []);
    if (exhausted) {
      return {ok:false,stage:"failed",reasonCode:"search_exhausted",
        reason:"search_exhausted: 探索上限内に希望大問数の編成が完了しませんでした。"};
    }
    if (!best.length) {
      return {ok:false,stage:"insufficient",reasonCode:"supply_insufficient",
        reason:"supply_insufficient: 重複・敵対制約を満たす問題集合を構成できません。"};
    }
    const ordered = deterministicShuffle(best, (seed ^ 0x9E3779B9) >>> 0);
    const entries = await entriesFor(ordered);
    const listed = ordered.reduce((n,c)=>n+c.points.length,0);
    const maximum = ordered.reduce((n,c)=>n+c.points.reduce((a,b)=>a+b,0),0);
    const seconds = Math.max(pool.rules.minSeconds, pool.rules.secondsPerQuestion * ordered.length);
    const shortage = Math.max(0, size - ordered.length);
    const topicLabel = topic === "all" ? "全分野" : pool.topics.find(t=>t.id===topic).label;
    const modeText = policy === "unseen" ? "初見優先" : "ランダム（既見込み）";
    const label = `${pool.label}（${topicLabel}・${modeText}）`;
    const note = [
      `部分演習 · ${ordered.length}大問・${listed}解答欄・${maximum}点満点（本試験100点模試とは別集計）。`,
      shortage ? `希望${size}大問より${shortage}大問不足（供給不足）。` : "",
      pool.synthetic ? "隔離合成検証用の教材です。" : "",
    ].filter(Boolean).join(" ");
    const drillSummary = {
      seconds,maximum,count:ordered.length,listed,graded:listed,
      gradedQuestions:ordered.length,optional:0,select:0,
      requestedCount:size,shortage,
    };
    const plan = {
      authorization:resolved.mode,
      edition:{rules:pool.rules,mode:"E",poolId:pool.id},
      assembly:{
        contractVersion:1,poolId:pool.id,poolDigest,kind:"topic_drill",
        topic,policy,seed,requested:size,shortage,
        rulesVersion:pool.rules.revision,
        novelty:{
          unseen:ordered.filter(c=>noveltyTier(c.meta,c.source,exposure)===0).length,
          unknown:ordered.filter(c=>noveltyTier(c.meta,c.source,exposure)===1).length,
          seen:ordered.filter(c=>noveltyTier(c.meta,c.source,exposure)===2).length,
        },
        relaxedPreferences:[],
      },
      catalog:catalogHash,entries,objects:entries.map(e=>e.binding.object),
      keys:ordered.map(c=>c.key),choices:[],label,note,...drillSummary,
    };
    return {ok:true,stage:"ready",kind:"assembly",plan,summary:drillSummary};
  }

  // variable_mock (Modes D and B)
  assert(["unseen","unseen_strict","random"].includes(policy),"policy");
  const slots = pool.rules.slots;
  const c = pool.constraints ?? {};
  const slotPools = slots.map((slot,i) => {
    const base = approved.filter(cand =>
      cand.section === slot.section &&
      same(cand.points, slot.points) &&
      // The printed question and choices are one image. Keep its original
      // section, number and elective position when drawing across sittings.
      (pool.mode!=="B" || cand.meta.origin.status!=="official-written" ||
        cand.meta.origin.position===slot.section+slot.number) &&
      (!c.slotTopics?.[i] || c.slotTopics[i].includes(cand.meta.topic)) &&
      (!c.requireDemand || cand.demand !== null));
    const filtered = policy === "unseen_strict"
      ? base.filter(cand => noveltyTier(cand.meta, cand.source, exposure) === 0)
      : base;
    const shuffled = deterministicShuffle(filtered, (seed + Math.imul(i + 1, 0x9E3779B1)) >>> 0);
    if (policy === "unseen") {
      shuffled.sort((a,b) => noveltyTier(a.meta,a.source,exposure) - noveltyTier(b.meta,b.source,exposure));
    }
    return shuffled;
  });

  for (let i = 0; i < slots.length; i++) {
    if (!slotPools[i].length) {
      const slot = slots[i];
      const rawHasHeld = unapproved.some(({key}) => {
        const m = catalog.members[key];
        return m?.binding?.slot === `${slot.section}:${slot.points.join("+")}` &&
          (!c.slotTopics?.[i] || c.slotTopics[i].includes(m?.binding?.meta?.topic));
      });
      if (rawHasHeld && policy !== "unseen_strict") {
        return {ok:false,stage:"hold",reasonCode:"approval_insufficient",
          reason:`approval_insufficient: 問${slot.number}（${slot.section}）の候補が承認保留または失効中です。`};
      }
      return {ok:false,stage:"insufficient",reasonCode:"supply_insufficient",
        reason:`supply_insufficient: 問${slot.number}（${slot.section}）に適合する承認済み候補が不足しています。`};
    }
  }
  const distinctFamilies = new Set(slotPools.flat().map(x=>x.meta.family));
  if (distinctFamilies.size < slots.length) {
    return {ok:false,stage:"insufficient",reasonCode:"supply_insufficient",
      reason:`supply_insufficient: 承認済み独立ファミリー数（${distinctFamilies.size}）が必要枠数（${slots.length}）に不足しています。`};
  }

  if (c.requiredSkills?.length) {
    const fixed = pool.rules.profile.a.length + pool.rules.profile.required_b.length;
    const all = slotPools.map((_,i)=>i);
    const routes = choices.length ? choices.map(k=>[...all.slice(0,fixed),k]) : [all];
    if (routes.some(route=>{
      const skills = new Set(route.flatMap(i=>slotPools[i].flatMap(cand=>cand.demand?.skills ?? [])));
      return c.requiredSkills.some(skill=>!skills.has(skill));
    })) return {ok:false,stage:"failed",reasonCode:"constraint_unsatisfiable",
      reason:"constraint_unsatisfiable: 必須技能を含む候補が選択経路にありません。"};
  }

  const order = Array.from({length:slots.length},(_,i)=>i)
    .sort((a,b)=>slotPools[a].length - slotPools[b].length || a - b);
  const selected = new Array(slots.length).fill(null);
  const usedIds = new Set(), usedFamilies = new Set(), usedSources = new Set();
  const topicCounts = Object.create(null), levelCounts = {foundation:0,standard:0,extended:0};
  let totalStages = 0;
  const budget = c.searchBudget ?? 4000;
  let visited = 0, budgetExhausted = false, preferredTier = 2;

  const topicBounds = c.topicBounds ?? {};
  const levelBounds = c.levelBounds ?? {};

  function boundsFeasible(remaining) {
    if (c.maxTotalStages !== undefined && totalStages > c.maxTotalStages) return false;
    if (c.minTotalStages !== undefined && totalStages + remaining * 20 < c.minTotalStages) return false;
    let topicDeficit = 0;
    for (const [t,b] of Object.entries(topicBounds)) {
      const cur = topicCounts[t] || 0;
      if (cur > b.max) return false;
      if (cur < b.min) topicDeficit += (b.min - cur);
    }
    if (topicDeficit > remaining) return false;
    let levelDeficit = 0;
    for (const [lv,b] of Object.entries(levelBounds)) {
      const cur = levelCounts[lv] || 0;
      if (cur > b.max) return false;
      if (cur < b.min) levelDeficit += (b.min - cur);
    }
    if (levelDeficit > remaining) return false;
    return true;
  }

  function routesHaveSkills() {
    if (!c.requiredSkills?.length) return true;
    const reqCount = pool.rules.profile.a.length + pool.rules.profile.required_b.length;
    const optCount = pool.rules.profile.optional_b.length;
    const routes = optCount
      ? Array.from({length:optCount},(_,k)=>[...selected.slice(0,reqCount),selected[reqCount+k]])
      : [selected];
    return routes.every(route => {
      const present = new Set(route.flatMap(x=>x.demand?.skills ?? []));
      return c.requiredSkills.every(s=>present.has(s));
    });
  }

  function search(depth) {
    if (depth === order.length) {
      return boundsFeasible(0) && routesHaveSkills();
    }
    const slotIdx = order[depth];
    for (const cand of slotPools[slotIdx]) {
      if (policy === "unseen" && noveltyTier(cand.meta,cand.source,exposure) > preferredTier) continue;
      if (++visited > budget) {
        budgetExhausted = true;
        return false;
      }
      if (usedIds.has(cand.meta.id) || usedFamilies.has(cand.meta.family)) continue;
      if (cand.source && usedSources.has(cand.source)) continue;
      let enemyHit = false;
      for (let i = 0; i < slots.length; i++) {
        if (selected[i] && enemySet.has([selected[i].key,cand.key].sort().join(":"))) {
          enemyHit = true;
          break;
        }
      }
      if (enemyHit) continue;
      const t = cand.meta.topic;
      const lv = cand.demand?.level;
      const st = cand.demand?.stages ?? 0;
      selected[slotIdx] = cand;
      usedIds.add(cand.meta.id);
      usedFamilies.add(cand.meta.family);
      if (cand.source) usedSources.add(cand.source);
      topicCounts[t] = (topicCounts[t] || 0) + 1;
      if (lv) levelCounts[lv]++;
      totalStages += st;

      if (boundsFeasible(order.length - depth - 1) && search(depth + 1)) return true;

      totalStages -= st;
      if (lv) levelCounts[lv]--;
      topicCounts[t]--;
      if (cand.source) usedSources.delete(cand.source);
      usedFamilies.delete(cand.meta.family);
      usedIds.delete(cand.meta.id);
      selected[slotIdx] = null;
      if (budgetExhausted) return false;
    }
    return false;
  }

  // Exhaust the strictly unseen feasible space before using unknown or seen entries.
  // The same budget applies to all tiers, so an unresolved tier is never described as impossible.
  function tierFits(tier) {
    const familiesBySlot = slotPools.map(list=>new Set(list.filter(cand=>policy!=="unseen" ||
      noveltyTier(cand.meta,cand.source,exposure)<=tier).map(cand=>cand.meta.family)));
    // A maximum matching over families alone is a cheap necessary condition:
    // competing slots may all demand the same small group even if no slot is empty.
    const used = new Map();
    function match(i, seen) {
      for (const family of familiesBySlot[i]) {
        if (seen.has(family)) continue;
        seen.add(family);
        if (!used.has(family) || match(used.get(family),seen)) {
          used.set(family,i);return true;
        }
      }
      return false;
    }
    return familiesBySlot.every((_,i)=>match(i,new Set()));
  }
  let found = false;
  for (const tier of policy==="unseen" ? [0,1,2] : [2]) {
    if (budgetExhausted) break;
    preferredTier = tier;
    if (tierFits(tier) && search(0)) {found=true; break;}
  }
  if (!found) {
    return budgetExhausted
      ? {ok:false,stage:"failed",reasonCode:"search_exhausted",
         reason:`search_exhausted: 探索上限（${budget}ノード）内に制約充足編成が完了しませんでした。`}
      : {ok:false,stage:"failed",reasonCode:"constraint_unsatisfiable",
         reason:"constraint_unsatisfiable: 分野・配点・同型・敵対・要求技能の組み合わせ制約を同時に満たす編成が存在しません。"};
  }

  // Separate independent readback verification pass.
  verifyVariableSelection(selected, pool, enemySet);

  const novelty = {
    unseen:selected.filter(x=>noveltyTier(x.meta,x.source,exposure)===0).length,
    unknown:selected.filter(x=>noveltyTier(x.meta,x.source,exposure)===1).length,
    seen:selected.filter(x=>noveltyTier(x.meta,x.source,exposure)===2).length,
  };
  const relaxedPreferences = [];
  if (policy === "unseen" && (novelty.unknown > 0 || novelty.seen > 0))
    relaxedPreferences.push("unseen_fallback");

  const entries = await entriesFor(selected);
  const policyText = policy === "random" ? "ランダム" : "初見優先";
  const label = `${pool.label}（${policyText}・seed ${seed}）`;
  const note = [
    pool.note,
    `可変編成（規則版 r${pool.rules.profile.revision}・契約 v1・初見 ${novelty.unseen}/${selected.length}問）。`,
    relaxedPreferences.length ? "未見候補のみで全枠充足できない枠は承認済み既見/未知候補で編成しました。" : "",
    pool.synthetic ? "隔離合成検証用の教材です。" : "",
  ].filter(Boolean).join(" ");

  const plan = {
    authorization:resolved.mode,
    edition:{rules:pool.rules,mode:pool.mode,poolId:pool.id},
    assembly:{
      contractVersion:1,poolId:pool.id,poolDigest,kind:"variable_mock",
      policy,seed,requested:slots.length,shortage:0,
      rulesVersion:pool.rules.profile.revision,
      visitedNodes:visited,novelty,relaxedPreferences,
    },
    catalog:catalogHash,entries,objects:entries.map(e=>e.binding.object),
    keys:selected.map(x=>x.key),choices,label,note,...facts,
  };
  return {ok:true,stage:"ready",kind:pool.mode==="B"?"source":"assembly",plan,
    summary:{...facts,seed,novelty,relaxedPreferences}};
}
