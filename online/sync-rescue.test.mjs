import assert from "node:assert/strict";
import {test} from "node:test";
import {randomBytes, createHash} from "node:crypto";
import {execFileSync} from "node:child_process";
import {readFile} from "node:fs/promises";
import {gzipSync} from "node:zlib";
import {privateRuntime, runtimeModules} from "./personal-test-runtime.mjs";
import {canonicalBytes} from "./contracts.mjs";
import {
  reconcileBackupWithCanonical,
  planOwnerConsolidation,
  buildConsolidationSql,
} from "./history-rescue.mjs";

const sha256 = raw => createHash("sha256").update(raw).digest("hex");
const secret = () => randomBytes(32).toString("hex");
const readOnline = name => readFile(new URL("./" + name, import.meta.url), "utf8");

async function makeProductionStyleFixture() {
  const objects = [];
  const store = buf => { const k = sha256(buf); objects.push([k, buf]); return k; };
  const catalog = store(canonicalBytes({
    schema: 2,
    personal: {purpose: "denken3-owner-only-v1"},
    courses: [],
    pools: [],
    enemies: [],
    retained: [],
    members: {},
  }));
  const rows = Array.from({length: 2}, (_, i) => ({
    number: String(i + 1),
    stem: `秘匿問題文 ${i + 1} SECRET_STEM_MARKER`,
    figure: "",
    solution_figure: "",
    parts: [{
      number: "",
      prompt: `設問 ${i + 1}`,
      columns: [],
      points: 50,
      correct: 2,
      lines: [`秘匿解説 ${i + 1} SECRET_EXPLANATION_MARKER`],
      rationales: ["r1", "r2", "r3", "r4", "r5"],
      formula: "",
      choices: Array.from({length: 5}, (_, j) => ({
        id: String(j + 1),
        text: `選択肢${j + 1}`,
        cells: [],
        math: "",
      })),
    }],
  }));
  const papers = [{
    kind: "past",
    catalog,
    index: 10001,
    subject: "theory",
    year: 2026,
    term: "first",
    title: "理論 2026年度上期",
    numbers: rows.map(r => r.number),
    choices: [],
    partCounts: [1, 1],
    maximum: 100,
    count: 2,
    listed: 2,
    graded: 2,
    seconds: 5400,
    optional: 0,
    archive: store(gzipSync(canonicalBytes(rows))),
  }];
  const productionModules = {
    "entry.mjs": `import {personalHandler, hasPrivateSession} from "./personal-entry.mjs";
import {unifiedHandler} from "./unified-entry.mjs";
import {publication} from "./publication.mjs";
export default unifiedHandler(
  personalHandler('<html lang="ja">OWNER</html>', "", {retireSource: false, retireAuthored: false, release: publication(${JSON.stringify(papers)}, undefined, [])}),
  hasPrivateSession
);`,
  };
  for (const name of [...runtimeModules, "unified-entry", "owner-past", "publication"]) {
    productionModules[name + ".mjs"] = await readOnline(name + ".mjs");
  }
  return {pin: catalog, objects, productionModules};
}

test("CP31 sync diagnosis & fix: two-device split, PIN alignment, detached export, non-destructive align, and lost-ACK/double-tap idempotency", {timeout: 90000}, async t => {
  const {pin, objects, productionModules} = await makeProductionStyleFixture();
  const app = await privateRuntime({pin, objects, productionModules});
  t.after(() => app.close());

  const staleCode = secret();
  const deviceACookie = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${staleCode}`;
  const deviceBCookie = `__Host-cbt_private=${app.sessionToken}`; // no session cookie -> defaults to canonical PERSONAL_HISTORY_KEY

  // 1. Device B loads /api/courses with no __Host-cbt_session -> persists canonical __Host-cbt_session via Set-Cookie.
  const bCoursesRes = await app.request("/api/courses", null, {cookie: deviceBCookie});
  assert.equal(bCoursesRes.status, 200);
  const bSetCookie = bCoursesRes.headers.getSetCookie().find(c => c.startsWith("__Host-cbt_session="));
  assert.equal(bSetCookie, `__Host-cbt_session=${app.history}; Path=/; Max-Age=34560000; Secure; HttpOnly; SameSite=Strict`);
  const deviceBAligned = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${app.history}`;

  // 2. Device B completes an exam (score 100).
  const planBRes = await app.request("/api/plans", {index: 10001, request: "cp31-device-b-plan-0001"}, {cookie: deviceBAligned});
  assert.equal(planBRes.status, 200);
  const planB = await planBRes.json();
  const startBRes = await app.request("/api/start", {planId: planB.planId, request: "cp31-device-b-start-001"}, {cookie: deviceBAligned});
  assert.equal(startBRes.status, 200);
  const startB = await startBRes.json();
  const savePayloadB = {id: startB.id, answers: {"1.1": "2", "2.1": "2"}, selected: null, flags: [], write_version: startB.write_version};
  // Save succeeds on server (simulating lost ACK on mobile client) -> server advances write_version to 1.
  const saveBRes = await app.request("/api/save", savePayloadB, {cookie: deviceBAligned});
  assert.equal(saveBRes.status, 200);
  const saveB = await saveBRes.json();
  assert.equal(saveB.write_version, 1);
  // Client retries /api/submit with stale write_version=0 and identical answers after lost save ACK -> succeeds atomically!
  const [sub1, sub2] = await Promise.all([
    app.request("/api/submit", savePayloadB, {cookie: deviceBAligned}),
    app.request("/api/submit", savePayloadB, {cookie: deviceBAligned}),
  ]);
  assert.equal(sub1.status, 200);
  assert.equal(sub2.status, 200);
  const gradedB1 = await sub1.json();
  const gradedB2 = await sub2.json();
  assert.equal(gradedB1.result.score, 100);
  assert.equal(gradedB2.result.score, 100);
  assert.equal(gradedB1.id, startB.id);

  // 3. Device A (stale browser cookie) takes a separate attempt (score 50) in its detached partition.
  const planA = await (await app.request("/api/plans", {index: 10001, request: "cp31-device-a-plan-0001"}, {cookie: deviceACookie})).json();
  const startA = await (await app.request("/api/start", {planId: planA.planId, request: "cp31-device-a-start-001"}, {cookie: deviceACookie})).json();
  const gradedA = await (await app.request("/api/submit", {
    id: startA.id, answers: {"1.1": "2", "2.1": "1"}, selected: null, flags: [], write_version: startA.write_version,
  }, {cookie: deviceACookie})).json();
  assert.equal(gradedA.result.score, 50);

  // 4. Reproduce the cross-device split: Device A cannot see Device B's 100-point attempt, and sync-status flags it!
  const histA = await (await app.request("/api/past-history", null, {cookie: deviceACookie})).json();
  assert.equal(histA.summary.totalAttempts, 1);
  assert.equal(histA.entries[0].score, 50);
  const statusA = await (await app.request("/api/sync-status", null, {cookie: deviceACookie})).json();
  assert.equal(statusA.syncedToSharedOwner, false);
  assert.equal(statusA.canAlignToSharedOwner, true);
  assert.equal(statusA.current.total, 1);
  assert.equal(statusA.current.graded, 1);
  assert.equal(statusA.shared.total, 1);
  assert.equal(statusA.shared.graded, 1);
  assert.notEqual(statusA.currentOwnerPrefix, statusA.sharedOwnerPrefix);

  const statusB = await (await app.request("/api/sync-status", null, {cookie: deviceBAligned})).json();
  assert.equal(statusB.syncedToSharedOwner, true);
  assert.equal(statusB.canAlignToSharedOwner, false);

  // 5. Device A exports sanitized JSON backup BEFORE switching (must contain zero stems, explanations, cookies, or secrets).
  const exportRes = await app.request("/api/history-export", null, {cookie: deviceACookie});
  assert.equal(exportRes.status, 200);
  const exported = await exportRes.json();
  const exportedText = JSON.stringify(exported);
  assert.equal(exported.schema, "denken3-history-backup-v1");
  assert.equal(exported.summary.total, 1);
  assert.equal(exported.summary.graded, 1);
  assert.equal(exported.attempts[0].id, startA.id);
  assert.equal(exported.attempts[0].result.score, 50);
  assert(!exportedText.includes("SECRET_STEM_MARKER"), "export must never leak question stems");
  assert(!exportedText.includes("SECRET_EXPLANATION_MARKER"), "export must never leak explanations");
  assert(!exportedText.includes(staleCode), "export must never leak raw session cookies");
  assert(!exportedText.includes(app.history), "export must never leak PERSONAL_HISTORY_KEY");

  // 6. Cross-origin / missing-confirm / unauth checks on /api/sync-align.
  assert.equal((await app.request("/api/sync-align", {confirm: true}, {cookie: ""})).status, 401);
  assert.equal((await app.request("/api/sync-align", {confirm: true}, {cookie: deviceACookie, site: "https://evil.invalid"})).status, 403);
  assert.equal((await app.request("/api/sync-align", {confirm: false}, {cookie: deviceACookie})).status, 400);

  // 7. Device A aligns to shared owner via POST /api/sync-align -> sets canonical cookie, NEVER deletes D1 rows!
  const alignRes = await app.request("/api/sync-align", {confirm: true}, {cookie: deviceACookie});
  assert.equal(alignRes.status, 200);
  const alignedSetCookie = alignRes.headers.getSetCookie().find(c => c.startsWith("__Host-cbt_session="));
  assert.equal(alignedSetCookie, `__Host-cbt_session=${app.history}; Path=/; Max-Age=34560000; Secure; HttpOnly; SameSite=Strict`);
  const deviceANow = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${app.history}`;

  // Device A now sees Device B's 100-point attempt in /api/courses, /api/past-history, /api/analysis, and /api/session!
  const coursesAfter = await (await app.request("/api/courses", null, {cookie: deviceANow})).json();
  assert(coursesAfter.history.some(h => h.id === startB.id && h.result.score === 100));
  const pastAfter = await (await app.request("/api/past-history", null, {cookie: deviceANow})).json();
  assert.equal(pastAfter.entries[0].id, startB.id);
  assert.equal(pastAfter.entries[0].score, 100);
  const analysisAfter = await (await app.request("/api/analysis?subject=theory", null, {cookie: deviceANow})).json();
  assert.equal(analysisAfter.totals.attempts, 1);
  const reviewAfter = await (await app.request("/api/session", {id: startB.id}, {cookie: deviceANow})).json();
  assert.equal(reviewAfter.result.score, 100);

  // Detached D1 row from Device A was NOT deleted!
  const staleOwnerHash = sha256(staleCode);
  const stillInD1 = await app.db.prepare("SELECT id FROM attempts WHERE owner = ? AND id = ?").bind(staleOwnerHash, startA.id).first();
  assert.equal(stillInD1?.id, startA.id);

  // 8. PIN login from a browser carrying a stale __Host-cbt_session overwrites it to PERSONAL_HISTORY_KEY.
  const pinLoginRes = await app.instance.dispatchFetch(app.origin + "/private-login", {
    method: "POST",
    redirect: "manual",
    headers: {
      Origin: app.origin,
      "Content-Type": "application/x-www-form-urlencoded",
      Cookie: `__Host-cbt_session=${staleCode}`,
    },
    body: new URLSearchParams({pin: app.loginPin}),
  });
  assert.equal(pinLoginRes.status, 303);
  const pinCookies = pinLoginRes.headers.getSetCookie();
  assert(pinCookies.some(c => c.startsWith("__Host-cbt_private=")));
  assert(pinCookies.some(c => c === `__Host-cbt_session=${app.history}; Path=/; Max-Age=34560000; Secure; HttpOnly; SameSite=Strict`));
});

test("CP31 history rescue reconciliation: deduplicates exact IDs, preserves same-score distinct retakes, quarantines divergent same-ID conflicts, never re-grades", () => {
  const canonical = [
    {id: "att-1", label: "理論 R8上", started: 1000, version: 10, selected: null, answers: {"1.1": "2"}, flags: [], result: {score: 65, maximum: 100, unanswered: 0}, snapshot: {score: 65, finished: 1500}},
    {id: "att-2", label: "理論 R7下", started: 2000, version: 12, selected: null, answers: {"1.1": "3"}, flags: [], result: {score: 40, maximum: 100, unanswered: 0}, snapshot: {score: 40, finished: 2500}},
  ];
  const source = [
    // Exact duplicate of att-1 -> deduplicate
    {...canonical[0]},
    // Divergent state for att-2 (same id, different score/answers!) -> quarantine conflict
    {...canonical[1], answers: {"1.1": "4"}, result: {score: 70, maximum: 100, unanswered: 0}},
    // Separate retake with IDENTICAL label and IDENTICAL score (65) as att-1, but distinct ID -> keep as separate rescuable record!
    {id: "att-3", label: "理論 R8上", started: 3000, version: 8, selected: null, answers: {"1.1": "2"}, flags: [], result: {score: 65, maximum: 100, unanswered: 0}, snapshot: {score: 65, finished: 3500}},
  ];

  const plan = reconcileBackupWithCanonical(source, canonical);
  assert.equal(plan.summary.duplicateCount, 1);
  assert.equal(plan.summary.conflictCount, 1);
  assert.equal(plan.summary.rescuableCount, 1);
  assert.equal(plan.summary.safeToApplyWithoutManualResolution, false);
  assert.equal(plan.duplicates[0].id, "att-1");
  assert.equal(plan.conflicts[0].id, "att-2");
  assert.equal(plan.conflicts[0].reason, "same_id_divergent_state");
  assert.equal(plan.rescuable[0].id, "att-3");
  assert.equal(plan.rescuable[0].score, 65);
  assert.equal(plan.rescuable[0].regrade, false);
});

test("CP31 owner consolidation planning & isolated SQLite FK/integrity rehearsal", {timeout: 90000}, async t => {
  const {pin, objects, productionModules} = await makeProductionStyleFixture();
  const app = await privateRuntime({pin, objects, productionModules});
  t.after(() => app.close());

  const staleCode = secret();
  const staleOwner = sha256(staleCode);
  const canonicalOwner = sha256(app.history);

  const cStale = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${staleCode}`;
  const cCanon = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${app.history}`;

  // Seed attempts on both partitions (same sitting, same score on one pair to verify distinct preservation).
  for (const [tag, cookie, ans] of [
    ["s1", cStale, {"1.1": "2", "2.1": "1"}],
    ["s2", cStale, {"1.1": "2", "2.1": "2"}],
    ["c1", cCanon, {"1.1": "2", "2.1": "2"}],
  ]) {
    const p = await (await app.request("/api/plans", {index: 10001, request: `cons-plan-${tag}-00000001`}, {cookie})).json();
    const s = await (await app.request("/api/start", {planId: p.planId, request: `cons-start-${tag}-0000001`}, {cookie})).json();
    const r = await app.request("/api/submit", {id: s.id, answers: ans, selected: null, flags: [], write_version: s.write_version}, {cookie});
    assert.equal(r.status, 200);
  }

  const plan = await planOwnerConsolidation(app.db, staleOwner, canonicalOwner);
  assert.equal(plan.safeToConsolidate, true);
  assert.equal(plan.conflicts.length, 0);
  assert.equal(plan.sourceCounts.attempts, 2);
  assert.equal(plan.targetCounts.attempts, 1);
  assert.equal(plan.regradesExistingAttempts, false);

  const sql = buildConsolidationSql(staleOwner, canonicalOwner, plan.tablesToMove);
  assert(sql.includes("PRAGMA foreign_keys = ON;"));
  assert(sql.includes('CREATE TEMP TABLE "_cp31_attempts"'));
  assert(sql.includes(`'${canonicalOwner}' AS owner`));

  // Rehearse the exact SQL against an isolated Python sqlite3 copy containing the same schema + rows!
  const beforeRows = (await app.db.prepare("SELECT id, owner, result, snapshot FROM attempts ORDER BY id").all()).results;
  const schemaRows = (await app.db.prepare("SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY rowid").all()).results;
  const tablesDump = {};
  for (const tbl of ["plans", "generation_jobs", "attempts", "question_exposures"]) {
    tablesDump[tbl] = (await app.db.prepare(`SELECT * FROM ${tbl}`).all()).results;
  }
  const pyOut = execFileSync("python3", ["-c", `
import json, sqlite3, sys
data = json.loads(sys.stdin.read())
con = sqlite3.connect(":memory:")
con.execute("PRAGMA foreign_keys = ON;")
for s in data["schema"]:
    con.execute(s)
for tbl, rows in data["tables"].items():
    if not rows: continue
    cols = list(rows[0].keys())
    ph = ",".join("?" for _ in cols)
    con.executemany(f'INSERT INTO "{tbl}" ({",".join(cols)}) VALUES ({ph})', [[r[c] for c in cols] for r in rows])
con.executescript(data["sql"])
fk = con.execute("PRAGMA foreign_key_check;").fetchall()
ic = con.execute("PRAGMA integrity_check;").fetchall()
after = con.execute("SELECT id, owner, result, snapshot FROM attempts ORDER BY id").fetchall()
print(json.dumps({"fk": fk, "ic": ic, "after": after}))
`], {input: JSON.stringify({schema: schemaRows.map(r => r.sql), tables: tablesDump, sql}), encoding: "utf8"});
  const parsed = JSON.parse(pyOut);
  assert.deepEqual(parsed.fk, []);
  assert.deepEqual(parsed.ic, [["ok"]]);
  assert.equal(parsed.after.length, 3);
  for (let i = 0; i < beforeRows.length; i++) {
    const [id, owner, result, snapshot] = parsed.after[i];
    assert.equal(id, beforeRows[i].id);
    assert.equal(owner, canonicalOwner);
    assert.equal(result, beforeRows[i].result, "graded result must remain byte-identical");
    assert.equal(snapshot, beforeRows[i].snapshot, "graded snapshot must remain byte-identical");
  }
});
