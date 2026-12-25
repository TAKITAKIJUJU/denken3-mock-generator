// Read-only history sync diagnostics, sanitized backup export, and
// deterministic non-destructive reconciliation / consolidation planning.
// Never modifies live production rows, never re-grades completed snapshots,
// and never returns raw stems, choices, answer keys, explanations, or secrets.

const pageSize = 100;
const hex64 = /^[0-9a-f]{64}$/;

function parseJson(raw) {
  if (typeof raw !== "string") return null;
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function summarizePlan(plan) {
  if (!plan || typeof plan !== "object") return null;
  const rules = plan.edition?.rules;
  return {
    mode: plan.assembly?.kind === "weakness_drill" ? "F" : plan.edition?.mode ?? null,
    subject: rules?.subject ?? rules?.profile?.subject ?? null,
    sitting: rules?.sitting ?? null,
    year: Number.isInteger(rules?.year) ? rules.year : null,
    term: typeof rules?.term === "string" ? rules.term : null,
    maximum: Number.isSafeInteger(plan.maximum) ? plan.maximum : null,
    archive: typeof plan.archive === "string" ? plan.archive : null,
    ownerNatural: plan.ownerNatural ? {
      version: plan.ownerNatural.version ?? "v1",
      form: plan.ownerNatural.form ?? null,
      manifest: plan.ownerNatural.manifest ?? null,
    } : null,
    ownerPractice: typeof plan.ownerPractice === "string" ? plan.ownerPractice : null,
    generated: plan.generated ? {
      kind: plan.generated.kind ?? null,
      id: plan.generated.id ?? null,
    } : null,
  };
}

function answeredCountOf(answers) {
  if (!answers || typeof answers !== "object" || Array.isArray(answers)) return 0;
  return Object.keys(answers).length;
}

async function countPartition(db, owner) {
  const row = await db.prepare(`
    SELECT
      COUNT(*) AS total,
      SUM(CASE WHEN result IS NOT NULL THEN 1 ELSE 0 END) AS graded,
      SUM(CASE WHEN result IS NULL THEN 1 ELSE 0 END) AS unfinished,
      SUM(CASE WHEN answers IS NOT NULL AND answers <> '{}' THEN 1 ELSE 0 END) AS withAnswers
    FROM attempts
    WHERE owner = ? AND version >= 0
  `).bind(owner).first();
  return {
    total: Number(row?.total ?? 0),
    graded: Number(row?.graded ?? 0),
    unfinished: Number(row?.unfinished ?? 0),
    withAnswers: Number(row?.withAnswers ?? 0),
  };
}

export async function syncStatus(db, currentOwner, canonicalOwner) {
  if (!hex64.test(currentOwner || "") || !hex64.test(canonicalOwner || "")) {
    throw new RangeError("invalid owner digest");
  }
  const syncedToSharedOwner = currentOwner === canonicalOwner;
  const current = await countPartition(db, currentOwner);
  const shared = syncedToSharedOwner ? current : await countPartition(db, canonicalOwner);
  return {
    syncedToSharedOwner,
    currentOwnerPrefix: currentOwner.slice(0, 12),
    sharedOwnerPrefix: canonicalOwner.slice(0, 12),
    current,
    shared,
    canAlignToSharedOwner: !syncedToSharedOwner,
  };
}

export async function exportOwnerHistory(db, owner, nowSeconds = Math.floor(Date.now() / 1000)) {
  if (!hex64.test(owner || "")) throw new RangeError("invalid owner digest");
  const rows = [];
  let before = null;
  for (;;) {
    const sql = `SELECT rowid, id, nonce, label, started, deadline, selected, answers, flags, version, result, plan_id, plan, snapshot
      FROM attempts WHERE owner = ? AND version >= 0`
      + (before === null ? "" : " AND rowid < ?")
      + " ORDER BY rowid DESC LIMIT ?";
    const stmt = before === null
      ? db.prepare(sql).bind(owner, pageSize)
      : db.prepare(sql).bind(owner, before, pageSize);
    const {results} = await stmt.all();
    rows.push(...results);
    if (results.length < pageSize) break;
    const next = results.at(-1).rowid;
    if (!Number.isSafeInteger(next) || (before !== null && next >= before)) {
      throw new RangeError("invalid export cursor");
    }
    before = next;
  }

  let discardReceiptCount = 0;
  try {
    const rec = await db.prepare(
      "SELECT COUNT(*) AS cnt FROM past_discard_receipts WHERE owner = ?"
    ).bind(owner).first();
    discardReceiptCount = Number(rec?.cnt ?? 0);
  } catch {
    discardReceiptCount = 0;
  }

  const attempts = rows.map(r => {
    const answers = parseJson(r.answers) ?? {};
    const flags = parseJson(r.flags) ?? [];
    const result = parseJson(r.result);
    const snapshot = parseJson(r.snapshot);
    const plan = parseJson(r.plan);
    return {
      id: r.id,
      nonce: r.nonce,
      planId: r.plan_id ?? null,
      label: r.label,
      started: r.started,
      deadline: r.deadline,
      version: r.version,
      selected: r.selected ?? null,
      answers,
      flags,
      answeredCount: answeredCountOf(answers),
      result,
      snapshot,
      planSummary: summarizePlan(plan),
    };
  });

  const graded = attempts.filter(a => a.result !== null).length;
  const withAnswers = attempts.filter(a => a.answeredCount > 0).length;

  return {
    schema: "denken3-history-backup-v1",
    exportedAt: nowSeconds,
    ownerPrefix: owner.slice(0, 12),
    summary: {
      total: attempts.length,
      graded,
      unfinished: attempts.length - graded,
      withAnswers,
      discardReceiptCount,
    },
    attempts,
  };
}

function stableJson(value) {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return "[" + value.map(stableJson).join(",") + "]";
  const keys = Object.keys(value).sort();
  return "{" + keys.map(k => JSON.stringify(k) + ":" + stableJson(value[k])).join(",") + "}";
}

function sameAttemptState(a, b) {
  return a.started === b.started
    && (a.selected ?? null) === (b.selected ?? null)
    && stableJson(a.answers ?? {}) === stableJson(b.answers ?? {})
    && stableJson(a.flags ?? []) === stableJson(b.flags ?? [])
    && stableJson(a.result ?? null) === stableJson(b.result ?? null)
    && stableJson(a.snapshot ?? null) === stableJson(b.snapshot ?? null);
}

// Reconcile source/device attempts against canonical D1 attempts.
// Rules:
// 1. Exact same attempt id + identical state -> duplicate (safe deduplicate).
// 2. Exact same attempt id + divergent state -> conflict (quarantine for manual review; never overwrite).
// 3. Different attempt id (even same sitting/label/score) -> distinct attempt (rescuable, never collapsed).
// 4. Completed snapshots/results are preserved verbatim (regrade=false).
export function reconcileBackupWithCanonical(sourceAttempts, canonicalAttempts) {
  if (!Array.isArray(sourceAttempts) || !Array.isArray(canonicalAttempts)) {
    throw new RangeError("expected attempt arrays");
  }
  const canonicalById = new Map();
  for (const item of canonicalAttempts) {
    if (item && typeof item.id === "string" && item.id) canonicalById.set(item.id, item);
  }
  const seenSourceIds = new Set();
  const rescuable = [];
  const duplicates = [];
  const conflicts = [];

  for (const src of sourceAttempts) {
    if (!src || typeof src.id !== "string" || !src.id) {
      conflicts.push({reason: "missing_attempt_id", source: src ?? null, canonical: null});
      continue;
    }
    if (seenSourceIds.has(src.id)) {
      conflicts.push({reason: "duplicate_source_id", id: src.id, source: src, canonical: canonicalById.get(src.id) ?? null});
      continue;
    }
    seenSourceIds.add(src.id);
    const existing = canonicalById.get(src.id);
    if (!existing) {
      rescuable.push({
        id: src.id,
        label: src.label ?? "",
        started: src.started ?? null,
        graded: src.result !== null && src.result !== undefined,
        score: src.result?.score ?? null,
        maximum: src.result?.maximum ?? null,
        answeredCount: answeredCountOf(src.answers),
        regrade: false,
        attempt: src,
      });
      continue;
    }
    if (sameAttemptState(src, existing)) {
      duplicates.push({
        id: src.id,
        label: src.label ?? existing.label ?? "",
        graded: existing.result !== null && existing.result !== undefined,
        reason: "exact_id_and_state_match",
      });
    } else {
      conflicts.push({
        id: src.id,
        reason: "same_id_divergent_state",
        source: {
          started: src.started ?? null,
          version: src.version ?? null,
          result: src.result ?? null,
          answeredCount: answeredCountOf(src.answers),
        },
        canonical: {
          started: existing.started ?? null,
          version: existing.version ?? null,
          result: existing.result ?? null,
          answeredCount: answeredCountOf(existing.answers),
        },
      });
    }
  }

  return {
    schema: "denken3-rescue-plan-v1",
    summary: {
      sourceCount: sourceAttempts.length,
      canonicalCount: canonicalAttempts.length,
      rescuableCount: rescuable.length,
      rescuableGradedCount: rescuable.filter(x => x.graded).length,
      duplicateCount: duplicates.length,
      conflictCount: conflicts.length,
      safeToApplyWithoutManualResolution: conflicts.length === 0,
    },
    rescuable,
    duplicates,
    conflicts,
  };
}

async function tableExists(db, name) {
  const row = await db.prepare(
    "SELECT 1 AS ok FROM sqlite_master WHERE type = 'table' AND name = ?"
  ).bind(name).first();
  return Boolean(row?.ok);
}

// Read-only inspection for consolidating an orphaned owner hash into the
// canonical owner hash inside an audited D1 backup / staging DB.
// Never mutates the DB itself.
export async function planOwnerConsolidation(db, sourceOwner, targetOwner) {
  if (!hex64.test(sourceOwner || "") || !hex64.test(targetOwner || "") || sourceOwner === targetOwner) {
    throw new RangeError("distinct 64-hex source and target owners required");
  }
  const has = Object.fromEntries(await Promise.all(
    ["attempts", "plans", "generation_jobs", "generation_work", "generation_leases",
      "question_exposures", "study_intervals", "exposures", "material_life",
      "instant_members", "past_discard_receipts", "past_discard_exposures", "past_discard_intervals"]
      .map(async t => [t, await tableExists(db, t)])
  ));

  const count = async (table, owner) => has[table]
    ? Number((await db.prepare(`SELECT COUNT(*) AS c FROM ${table} WHERE owner = ?`).bind(owner).first())?.c ?? 0)
    : 0;

  const sourceCounts = {};
  const targetCounts = {};
  for (const t of Object.keys(has)) {
    sourceCounts[t] = await count(t, sourceOwner);
    targetCounts[t] = await count(t, targetOwner);
  }

  const conflicts = [];
  const checkOverlap = async (name, sql) => {
    const {results} = await db.prepare(sql).bind(sourceOwner, targetOwner).all();
    if (results.length) conflicts.push({constraint: name, count: results.length, sample: results.slice(0, 5)});
  };

  if (has.attempts) {
    await checkOverlap("attempts(owner,nonce)",
      "SELECT s.id, s.nonce FROM attempts s JOIN attempts t ON t.owner = ?2 AND t.nonce = s.nonce WHERE s.owner = ?1");
  }
  if (has.plans) {
    await checkOverlap("plans(owner,nonce)",
      "SELECT s.id, s.nonce FROM plans s JOIN plans t ON t.owner = ?2 AND t.nonce = s.nonce WHERE s.owner = ?1");
  }
  if (has.generation_jobs) {
    await checkOverlap("generation_jobs(owner,dedupe)",
      "SELECT s.id, s.dedupe FROM generation_jobs s JOIN generation_jobs t ON t.owner = ?2 AND t.dedupe = s.dedupe WHERE s.owner = ?1");
  }
  if (has.study_intervals) {
    await checkOverlap("study_intervals(owner,token)",
      "SELECT s.token FROM study_intervals s JOIN study_intervals t ON t.owner = ?2 AND t.token = s.token WHERE s.owner = ?1");
  }
  if (has.exposures) {
    await checkOverlap("exposures(owner,member)",
      "SELECT s.member FROM exposures s JOIN exposures t ON t.owner = ?2 AND t.member = s.member WHERE s.owner = ?1");
  }
  if (has.instant_members) {
    await checkOverlap("instant_members(owner,member)",
      "SELECT s.member FROM instant_members s JOIN instant_members t ON t.owner = ?2 AND t.member = s.member WHERE s.owner = ?1");
  }
  if (has.past_discard_receipts) {
    await checkOverlap("past_discard_receipts(owner,attempt/plan_id/start_nonce)",
      `SELECT s.attempt, s.plan_id, s.start_nonce FROM past_discard_receipts s
       JOIN past_discard_receipts t ON t.owner = ?2 AND (t.attempt = s.attempt OR t.plan_id = s.plan_id OR t.start_nonce = s.start_nonce)
       WHERE s.owner = ?1`);
  }
  if (has.material_life && sourceCounts.material_life > 0) {
    // material_transition trigger forbids changing owner in place.
    conflicts.push({constraint: "material_life_owner_immutable_trigger", count: sourceCounts.material_life, sample: []});
  }

  // Because child tables reference (owner, id) via composite FKs, consolidation
  // must copy parents under targetOwner (with temp-free new/same ids only if
  // PKs allow — note plans.id and attempts.id are global PRIMARY KEYs!),
  // OR run with PRAGMA defer_foreign_keys=ON in a single transaction.
  // D1 disables PRAGMA foreign_keys manipulation in HTTP queries, whereas
  // SQLite CLI / offline migration supports defer_foreign_keys=ON; alternatively
  // in D1, since attempts(id) / plans(id) are PRIMARY KEYs, direct UPDATE of
  // owner across FK-linked tables requires PRAGMA defer_foreign_keys = ON in the
  // same transaction or staging/copy. We explicitly report the FK graph and
  // generate an atomic SQL script for audited offline/staging rehearsal first.
  const tablesToMove = Object.entries(sourceCounts)
    .filter(([, n]) => n > 0)
    .map(([t]) => t);

  return {
    schema: "denken3-owner-consolidation-plan-v1",
    sourceOwnerPrefix: sourceOwner.slice(0, 12),
    targetOwnerPrefix: targetOwner.slice(0, 12),
    sourceCounts,
    targetCounts,
    tablesToMove,
    conflicts,
    safeToConsolidate: conflicts.length === 0,
    regradesExistingAttempts: false,
    note: "Run only after backup, independent audit, and explicit owner approval. Never run on live D1 without staging verification.",
  };
}

// Generate SQLite transactional statements for rehearsing owner consolidation
// in an isolated copy of D1. Respects immutable_plan / immutable_attempt_plan
// triggers (which forbid UPDATE OF owner) by atomically snapshotting into
// TEMP tables, deleting child-to-parent, and re-inserting parent-to-child with
// targetOwner while keeping all IDs, results, and snapshots byte-identical.
export function buildConsolidationSql(sourceOwner, targetOwner, tablesToMove) {
  if (!hex64.test(sourceOwner || "") || !hex64.test(targetOwner || "") || sourceOwner === targetOwner) {
    throw new RangeError("invalid owners");
  }
  const tableSpecs = [
    {name: "plans", cols: ["id", "owner", "nonce", "course_index", "created", "frozen"]},
    {name: "generation_jobs", cols: ["id", "owner", "dedupe", "kind", "stage", "reason", "retry_of", "plan_id", "updated"]},
    {name: "generation_work", cols: ["job", "owner", "subject", "catalog", "seed", "requested"]},
    {name: "generation_leases", cols: ["lease", "owner", "job", "claimed", "expires", "input_sha", "code_sha", "event", "output_sha", "checked", "finished"]},
    {name: "attempts", cols: ["id", "owner", "nonce", "intent", "plan", "label", "started", "deadline", "selected", "answers", "flags", "version", "result", "plan_id", "snapshot"]},
    {name: "question_exposures", cols: ["owner", "attempt", "position", "member", "family", "source", "prior_member", "prior_family", "prior_source", "exposed", "viewed"]},
    {name: "study_intervals", cols: ["owner", "token", "attempt", "t0", "t1", "received"]},
    {name: "exposures", cols: ["owner", "member", "family"]},
    {name: "instant_members", cols: ["owner", "member", "plan_id"]},
    {name: "past_discard_receipts", cols: ["owner", "attempt", "plan_id", "start_nonce", "revision", "operation", "discarded"]},
    {name: "past_discard_exposures", cols: ["owner", "attempt", "position", "member", "family", "source", "prior_member", "prior_family", "prior_source", "exposed", "viewed"]},
    {name: "past_discard_intervals", cols: ["owner", "token", "attempt", "t0", "t1", "received"]},
  ];
  const set = new Set(tablesToMove);
  const selected = tableSpecs.filter(s => set.has(s.name));
  if (selected.length !== set.size) {
    throw new RangeError("unsupported table in consolidation list");
  }
  const lines = [
    "PRAGMA foreign_keys = ON;",
    "BEGIN IMMEDIATE;",
  ];
  // 1. Snapshot rows into TEMP tables.
  for (const s of selected) {
    lines.push(`CREATE TEMP TABLE "_cp31_${s.name}" AS SELECT ${s.cols.join(", ")} FROM "${s.name}" WHERE owner = '${sourceOwner}';`);
  }
  // 2. Delete from child tables upward to satisfy foreign keys without disabling them.
  for (const s of [...selected].reverse()) {
    lines.push(`DELETE FROM "${s.name}" WHERE owner = '${sourceOwner}';`);
  }
  // 3. Re-insert from parent tables downward with targetOwner, preserving all other columns verbatim.
  for (const s of selected) {
    const selectExpr = s.cols.map(c => c === "owner" ? `'${targetOwner}' AS owner` : c).join(", ");
    lines.push(`INSERT INTO "${s.name}" (${s.cols.join(", ")}) SELECT ${selectExpr} FROM "_cp31_${s.name}";`);
  }
  // 4. Clean up TEMP tables.
  for (const s of selected) {
    lines.push(`DROP TABLE "_cp31_${s.name}";`);
  }
  lines.push("COMMIT;");
  lines.push("PRAGMA foreign_key_check;");
  lines.push("PRAGMA integrity_check;");
  return lines.join("\n") + "\n";
}
