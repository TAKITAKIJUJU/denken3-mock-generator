import {sessionToken} from "./owner-auth-fixture.mjs";
// Unit + Miniflare integration tests for "過去問そのまま" score history (/api/past-history).
// Synthetic papers and disposable Miniflare only. No network or real credentials.
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {resolve} from "node:path";
import {gzipSync} from "node:zlib";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {Miniflare} from "miniflare";
import {canonicalBytes} from "./contracts.mjs";
import {aggregatePastHistory,formatJst,formatSittingLabel} from "./past-history.mjs";
import {runtimeModules} from "./personal-test-runtime.mjs";

const u = new URL("./", import.meta.url);
const root = fileURLToPath(u);
const origin = "https://cbt.tshr-admin.com";
const sha = x => createHash("sha256").update(x).digest("hex");
const secret = () => randomBytes(32).toString("hex");
const read = p => readFile(new URL(p, u), "utf8");
const rn = () => ({request: randomUUID()});

test("past-history formatters: JST timestamp and Japanese era sitting labels", () => {
  // 2026-12-20T09:05:00Z == 2026/12/20 18:05 JST
  const ts = Date.UTC(2026, 11, 20, 9, 5, 0) / 1000;
  assert.equal(formatJst(ts), "2026/12/20 18:05");
  assert.equal(formatSittingLabel(2024, "first"), "R6上");
  assert.equal(formatSittingLabel(2023, "second"), "R5下");
  assert.equal(formatSittingLabel(2021, "annual"), "R3");
  assert.equal(formatSittingLabel(2019, "annual"), "R1");
  assert.equal(formatSittingLabel(2018, "annual"), "H30");
  assert.equal(formatSittingLabel(1995, "annual"), "H7");
});

test("aggregatePastHistory: pass line boundary, multi-attempt deltas, non-past exclusion, and zero text leak", () => {
  const mkRow = ({rowid, id, subject, year, term, score, maximum = 100, finished, mode = "A", archive = "a".repeat(64), parts, generated = null, assembly = null}) => ({
    rowid, id, label: `${subject} ${year}`, started: finished - 600,
    result: JSON.stringify({score, maximum, unanswered: 0}),
    plan: JSON.stringify({
      archive, generated, assembly, maximum, label: `${subject} ${year}`,
      edition: {mode, rules: {subject, sitting: `${subject}:${year}:${term}`}},
    }),
    snapshot: JSON.stringify({
      schema: 1, subject, mode, sitting: `${subject}:${year}:${term}`,
      score, maximum, finished, elapsed: 600,
      parts: parts ?? Array.from({length: 10}, (_, i) => ({
        slot: `${i + 1}.1`, status: i < Math.floor(score / 10) ? "correct" : "wrong",
        points: 10, earned: i < Math.floor(score / 10) ? 10 : 0,
      })),
    }),
  });

  const rows = [
    mkRow({rowid: 1, id: "t-1", subject: "theory", year: 2024, term: "first", score: 59, finished: 1700000100,
      parts: Array.from({length: 20}, (_, i) => ({slot: `${i + 1}.1`, status: i < 11 ? "correct" : "wrong", points: 5, earned: i < 11 ? 5 : 0}))}),
    mkRow({rowid: 2, id: "t-2", subject: "theory", year: 2024, term: "first", score: 60, finished: 1700000200,
      parts: Array.from({length: 20}, (_, i) => ({slot: `${i + 1}.1`, status: i < 12 ? "correct" : "wrong", points: 5, earned: i < 12 ? 5 : 0}))}),
    mkRow({rowid: 3, id: "t-3", subject: "theory", year: 2024, term: "first", score: 60, finished: 1700000300,
      parts: Array.from({length: 20}, (_, i) => ({slot: `${i + 1}.1`, status: i < 12 ? "correct" : "wrong", points: 5, earned: i < 12 ? 5 : 0}))}),
    // Non-past mode C and generated B must be excluded.
    mkRow({rowid: 4, id: "non-past-c", subject: "theory", year: 2024, term: "first", score: 90, finished: 1700000400, mode: "C", archive: null}),
    mkRow({rowid: 5, id: "non-past-d", subject: "power", year: 2024, term: "first", score: 100, finished: 1700000500, mode: "D", archive: null, generated: {id: "g1"}}),
  ];

  const all = aggregatePastHistory(rows, "all");
  assert.equal(all.entries.length, 3);
  assert.deepEqual(all.entries.map(e => e.id), ["t-3", "t-2", "t-1"]);
  assert.equal(all.entries[0].deltaFromPrevious, 0);
  assert.equal(all.entries[0].attemptNumber, 3);
  assert.equal(all.entries[0].sittingAttemptCount, 3);
  assert.equal(all.entries[0].sittingBestScore, 60);
  assert.equal(all.entries[0].passed, true);
  assert.equal(all.entries[1].deltaFromPrevious, 1);
  assert.equal(all.entries[1].passed, true);
  assert.equal(all.entries[2].deltaFromPrevious, null);
  assert.equal(all.entries[2].passed, false);
  assert.equal(all.entries[2].correctCount, 11);
  assert.equal(all.entries[2].questionCount, 20);
  assert.equal(all.entries[2].accuracyPercent, 55.0);
  assert.equal(all.summary.passedAttempts, 2);
  assert.equal(all.summary.passedSittings, 1);
  assert.equal(all.summary.bestScore, 60);
  assert.deepEqual(all.summary.subjectCounts, {all: 3, theory: 3, power: 0, law: 0});
  assert.equal(all.sittings.length, 1);
  assert.equal(all.sittings[0].sitting, "theory:2024:first");
  assert.equal(all.sittings[0].attemptCount, 3);
  assert.equal(all.sittings[0].bestScore, 60);
  assert.equal(all.sittings[0].passed, true);
  assert.deepEqual(all.sittings[0].scores, [59, 60, 60]);
  assert.equal(all.sittings[0].progression, "59 → 60 → 60点");
  assert.equal(all.sittings[0].latestDelta, 0);
});

function makePaperRows(tag, count, pointsEach = 10) {
  return Array.from({length: count}, (_, i) => ({
    number: String(i + 1),
    stem: `合成過去問テキスト ${tag} ${i + 1}`,
    figure: "",
    solution_figure: "",
    parts: [{
      number: "",
      prompt: "合成設問",
      points: pointsEach,
      correct: 1,
      choices: Array.from({length: 5}, (_, j) => ({id: String(j + 1), text: `${j + 1} 選択肢`, math: "", cells: []})),
      columns: [],
      lines: ["非公開解説ダミー"],
      rationales: Array(5).fill("非公開理由ダミー"),
      formula: "",
    }],
  }));
}

test("Miniflare Worker /api/past-history: recording, multi-attempt tracking, subject filter, owner isolation, and 401 unauth rejection", {timeout: 90000}, async t => {
  const bytes = new Map();
  const store = buf => { const k = sha(buf); bytes.set(k, buf); return k; };
  const putJson = obj => store(canonicalBytes(obj));

  const rules = JSON.parse(await read("theory-shape.json"));
  const ownerCatalog = {
    schema: 2, personal: {purpose: "denken3-owner-only-v1"},
    members: {}, pools: [], enemies: [], retained: [], courses: [],
  };
  const catalog = putJson(ownerCatalog);

  const mkArchive = (index, subject, year, term, title) => {
    const rows = makePaperRows(`${subject}-${year}-${term}`, 10, 10);
    return {
      kind: "past", catalog, index, subject, year, term, title,
      numbers: rows.map(r => r.number), choices: [], partCounts: rows.map(() => 1),
      maximum: 100, count: 10, listed: 10, graded: 10, seconds: 5400, optional: 0,
      archive: store(gzipSync(canonicalBytes(rows))),
    };
  };

  const papers = [
    mkArchive(10001, "theory", 2024, "first", "理論 2024年度上期"),
    mkArchive(10002, "power", 2023, "second", "電力 2023年度下期"),
    mkArchive(10003, "law", 2021, "annual", "法規 2021年度"),
  ];

  // Guest lane fixture (separate DB/bank) to verify 401 even when GUEST_READY="yes".
  const h = "1".repeat(64);
  const gp = {
    schema: 2, personal: {purpose: "denken3-guest-reference-v1"},
    members: {}, pools: Array.from({length: 7}, () => ({mode: "E"})),
    retained: [], enemies: [],
    courses: Array.from({length: 7}, () => ({mode: "A", keys: [], rules})),
  };
  for (let i = 0; i < 218; i++) {
    gp.members[String(i + 1).padStart(64, "0")] = {
      state: "owner-personal", scope: "public-official-reference",
      versions: Object.fromEntries(["body", "figures", "explanation", "scoring"].map(c => [c, h])),
      binding: {meta: {origin: {kind: "source", status: "official-written"}}},
    };
  }
  const guestBytes = canonicalBytes(gp);
  const guestPin = sha(guestBytes);

  const modNames = [...runtimeModules, "guest-entry", "unified-entry", "integrated-entry", "owner-past", "publication"];
  const moduleData = new Map(await Promise.all(modNames.map(async n => [n, await read(n + ".mjs")])));
  const entryCode = `import {integratedHandler} from "./integrated-entry.mjs";
import {publication} from "./publication.mjs";
export default integratedHandler({
  page: '<html lang="ja">GUEST</html>',
  ownerPage: '<html lang="ja">OWNER</html>',
  csp: "",
  ownerCsp: "",
  release: publication(${JSON.stringify(papers)}, undefined, [])
});`;

  const key = secret();
  const historyKey = secret();
  const ownerCookie = "__Host-cbt_private=" + await sessionToken(key);
  const otherSessionCookie = ownerCookie + "; __Host-cbt_session=" + secret();

  const mf = new Miniflare({
    cf: false,
    compatibilityDate: "2026-07-30",
    modulesRoot: root,
    modules: [
      {type: "ESModule", path: resolve(root, "entry.mjs"), contents: entryCode},
      ...modNames.map(n => ({type: "ESModule", path: resolve(root, n + ".mjs"), contents: moduleData.get(n)})),
    ],
    bindings: {
      HOST: "cbt.tshr-admin.com",
      CATALOG: catalog,
      PERSONAL_KEY: key,
      PERSONAL_HISTORY_KEY: historyKey,
      PERSONAL_OWNER: "yes",
      GUEST_READY: "yes",
      GUEST_CATALOG: guestPin,
    },
    d1Databases: {DB: "owner-past-hist", GUEST_DB: "guest-past-hist"},
    r2Buckets: {BANK: "owner-past-bank", GUEST_BANK: "guest-past-bank"},
    ratelimits: Object.fromEntries(
      ["API_LIMIT", "START_LIMIT", "GUEST_API_LIMIT", "GUEST_START_LIMIT", "GUEST_TOTAL_LIMIT"]
        .map((n, i) => [n, {simple: {limit: 800, period: 60}, namespace_id: String(99195201 + i)}])
    ),
    outboundService: () => { throw Error("unexpected egress"); },
  });
  t.after(() => mf.dispose());

  for (const dbname of ["DB", "GUEST_DB"]) {
    const db = await mf.getD1Database(dbname);
    for (const file of (await readdir(new URL("./migrations/", u))).filter(x => x.endsWith(".sql")).sort()) {
      await db.batch((await read("migrations/" + file)).split(/;(?!\s*END;)/).map(s => s.trim()).filter(Boolean).map(s => db.prepare(s)));
    }
    if (dbname === "GUEST_DB") {
      await db.prepare("CREATE TABLE guest_scope (name TEXT)").run();
      await db.prepare("INSERT INTO guest_scope VALUES('denken3-guest-reference-v1')").run();
    }
  }
  const bucket = await mf.getR2Bucket("BANK");
  for (const [k, b] of bytes) await bucket.put("cbt/v1/" + k, b);
  await (await mf.getR2Bucket("GUEST_BANK")).put("cbt/v1/" + guestPin, guestBytes);

  const send = (path, doc = null, {cookie = ownerCookie, mode = "2", extra = {}} = {}) =>
    mf.dispatchFetch(origin + path, {
      method: doc ? "POST" : "GET",
      headers: {
        ...(cookie ? {Cookie: cookie} : {}),
        ...(mode ? {"X-CBT-Mode-Version": mode} : {}),
        ...(doc ? {Origin: origin, "Content-Type": "application/json"} : {}),
        ...extra,
      },
      ...(doc ? {body: JSON.stringify(doc)} : {}),
    });

  const api = async (path, doc = null, status = 200, opts = {}) => {
    const res = await send("/api/" + path, doc, opts);
    const body = await res.json();
    assert.equal(res.status, status, `${path} expected ${status} got ${res.status}: ${JSON.stringify(body)}`);
    return body;
  };

  // 1. Unauthenticated / invalid-auth access MUST return 401.
  await api("past-history", null, 401, {cookie: ""});
  await api("past-history?subject=theory", null, 401, {cookie: ""});
  await api("past-history", null, 401, {cookie: "__Host-cbt_private=" + secret()});
  assert.equal((await send("/api/past-history", null, {extra: {"Sec-Fetch-Site": "cross-site"}})).status, 403);
  await api("past-history?subject=machine", null, 409);
  await api("past-history?extra=1", null, 409);

  // 2. Empty history initially.
  const empty = await api("past-history");
  assert.equal(empty.kind, "past");
  assert.equal(empty.subject, "all");
  assert.equal(empty.entries.length, 0);
  assert.equal(empty.summary.totalAttempts, 0);
  assert.equal(empty.summary.bestScore, null);

  // Helper to take a past paper and score `correctCount` out of 10 (each 10 pts).
  async function takePast(paperIndex, correctCount) {
    const plan = await api("plans", {index: paperIndex, ...rn()});
    const started = await api("start", {planId: plan.planId, ...rn()});
    assert.equal(started.review,undefined);
    const answers = {};
    for (let i = 1; i <= 10; i++) {
      answers[`${i}.1`] = i <= correctCount ? "1" : "2";
    }
    const graded = await api("submit", {
      id: started.id, selected: null, answers, flags: [], write_version: started.write_version,
    });
    assert.equal(graded.result.score, correctCount * 10);
    assert(Object.values(graded.review).every(v=>v.answerOnly===true&&
      Object.keys(v).sort().join(",")==="answerOnly,chosen,correct"));
    const reopened=await api("session",{id:started.id});
    assert.deepEqual(reopened.review,graded.review);
    return started.id;
  }

  // 3. Take multiple attempts across subjects + multiple retries of Theory R6上.
  const idTheory1 = await takePast(10001, 5); // 50 pts (fail, 1st)
  const idLaw1 = await takePast(10003, 4);    // 40 pts (fail, 1st)
  const idTheory2 = await takePast(10001, 8); // 80 pts (pass, 2nd, +30)
  const idPower1 = await takePast(10002, 6);  // 60 pts (pass boundary, 1st)
  const idTheory3 = await takePast(10001, 7); // 70 pts (pass, 3rd, -10)

  // Also create an unsubmitted in-progress attempt -> must NOT appear in graded score history.
  const unfinishedPlan = await api("plans", {index: 10002, ...rn()});
  await api("start", {planId: unfinishedPlan.planId, ...rn()});

  // 4. Verify full history (newest first, per-sitting progression, zero private text leak).
  const full = await api("past-history");
  assert.equal(full.entries.length, 5);
  assert.deepEqual(full.entries.map(e => e.id), [idTheory3, idPower1, idTheory2, idLaw1, idTheory1]);
  assert.equal(full.summary.totalAttempts, 5);
  assert.equal(full.summary.passedAttempts, 3);
  assert.equal(full.summary.uniqueSittings, 3);
  assert.equal(full.summary.passedSittings, 2);
  assert.equal(full.summary.bestScore, 80);
  assert.equal(full.summary.latestScore, 70);
  assert.deepEqual(full.summary.subjectCounts, {all: 5, theory: 3, power: 1, law: 1});
  assert.equal(full.sittings.length, 3);
  const sTheory = full.sittings.find(s => s.sitting === "theory:2024:first");
  assert.equal(sTheory.attemptCount, 3);
  assert.equal(sTheory.bestScore, 80);
  assert.equal(sTheory.passed, true);
  assert.deepEqual(sTheory.scores, [50, 80, 70]);
  assert.equal(sTheory.progression, "50 → 80 → 70点");
  assert.equal(sTheory.latestDelta, -10);
  const sLaw = full.sittings.find(s => s.sitting === "law:2021:annual");
  assert.equal(sLaw.passed, false);
  assert.equal(sLaw.progression, "40点");

  const [eT3, eP1, eT2, eL1, eT1] = full.entries;
  assert.equal(eT3.subjectLabel, "理論");
  assert.equal(eT3.sittingLabel, "R6上");
  assert.equal(eT3.score, 70);
  assert.equal(eT3.maximum, 100);
  assert.equal(eT3.correctCount, 7);
  assert.equal(eT3.questionCount, 10);
  assert.equal(eT3.accuracyPercent, 70.0);
  assert.equal(eT3.passed, true);
  assert.equal(eT3.attemptNumber, 3);
  assert.equal(eT3.sittingAttemptCount, 3);
  assert.equal(eT3.sittingBestScore, 80);
  assert.equal(eT3.deltaFromPrevious, -10);
  assert.match(eT3.finishedJst, /^\d{4}\/\d{2}\/\d{2} \d{2}:\d{2}$/);

  assert.equal(eP1.subjectLabel, "電力");
  assert.equal(eP1.sittingLabel, "R5下");
  assert.equal(eP1.score, 60);
  assert.equal(eP1.passed, true);
  assert.equal(eP1.attemptNumber, 1);
  assert.equal(eP1.sittingAttemptCount, 1);
  assert.equal(eP1.deltaFromPrevious, null);

  assert.equal(eT2.score, 80);
  assert.equal(eT2.attemptNumber, 2);
  assert.equal(eT2.sittingAttemptCount, 3);
  assert.equal(eT2.sittingBestScore, 80);
  assert.equal(eT2.deltaFromPrevious, 30);
  assert.equal(eT2.isBest, true);

  assert.equal(eL1.subjectLabel, "法規");
  assert.equal(eL1.sittingLabel, "R3");
  assert.equal(eL1.score, 40);
  assert.equal(eL1.passed, false);

  assert.equal(eT1.score, 50);
  assert.equal(eT1.passed, false);
  assert.equal(eT1.attemptNumber, 1);
  assert.equal(eT1.sittingAttemptCount, 3);
  assert.equal(eT1.sittingBestScore, 80);
  assert.equal(eT1.deltaFromPrevious, null);

  // Privacy check: no stems, choices, or explanations leak into /api/past-history.
  const serialized = JSON.stringify(full);
  assert(!serialized.includes("合成過去問テキスト"));
  assert(!serialized.includes("非公開解説ダミー"));
  assert(!serialized.includes("非公開理由ダミー"));

  // 5. Subject filter checks.
  const onlyTheory = await api("past-history?subject=theory");
  assert.equal(onlyTheory.subject, "theory");
  assert.equal(onlyTheory.entries.length, 3);
  assert(onlyTheory.entries.every(e => e.subject === "theory"));
  assert.equal(onlyTheory.summary.totalAttempts, 3);
  assert.equal(onlyTheory.summary.passedAttempts, 2);
  assert.equal(onlyTheory.summary.bestScore, 80);
  assert.deepEqual(onlyTheory.summary.subjectCounts, {all: 5, theory: 3, power: 1, law: 1});

  const onlyPower = await api("past-history?subject=power");
  assert.equal(onlyPower.entries.length, 1);
  assert.equal(onlyPower.entries[0].sittingLabel, "R5下");
  assert.equal(onlyPower.summary.passedAttempts, 1);

  const onlyLaw = await api("past-history?subject=law");
  assert.equal(onlyLaw.entries.length, 1);
  assert.equal(onlyLaw.entries[0].sittingLabel, "R3");
  assert.equal(onlyLaw.summary.passedAttempts, 0);

  // 6. Owner history isolation (different session identity sees 0 entries).
  const isolated = await api("past-history", null, 200, {cookie: otherSessionCookie});
  assert.equal(isolated.entries.length, 0);
  assert.equal(isolated.summary.totalAttempts, 0);
});
