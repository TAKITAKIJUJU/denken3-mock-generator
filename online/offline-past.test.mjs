// CP31 STEP 4/5 isolated tests: owner-only offline past-exam packs, grading parity,
// versioned Service Worker, idempotent reconnect sync, conflict quarantine, and pinned editions.
import {test} from "node:test";
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {readFile} from "node:fs/promises";
import {gzipSync} from "node:zlib";
import {privateRuntime, runtimeModules} from "./personal-test-runtime.mjs";
import {canonicalBytes} from "./contracts.mjs";
import {offlineGrade, serviceWorkerScript, pastSittingContentSha} from "./offline-past.mjs";

const sha256 = raw => createHash("sha256").update(raw).digest("hex");
const readOnline = name => readFile(new URL("./" + name, import.meta.url), "utf8");

function makeTheoryWithChoiceB(tag, q1Correct = 2, b1Correct = 3, b2Correct = 4) {
  return [
    {
      number: "1",
      stem: `合成過去問 ${tag} 問1（必須A）`,
      figure: '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20"><line x1="2" y1="10" x2="38" y2="10"/></svg>',
      solution_figure: "",
      parts: [{
        number: "",
        prompt: "A設問1",
        columns: [],
        points: 60,
        correct: q1Correct,
        lines: ["公式参照"],
        rationales: ["r1", "r2", "r3", "r4", "r5"],
        formula: "",
        choices: Array.from({length: 5}, (_, j) => ({id: String(j + 1), text: `選択肢 ${j + 1}`, cells: [], math: ""})),
      }],
    },
    {
      number: "17",
      stem: `合成過去問 ${tag} 問17（選択B-1）`,
      figure: "",
      solution_figure: "",
      parts: [
        {
          number: "(a)", prompt: "B1-a", columns: [], points: 20, correct: b1Correct,
          lines: ["B1-a"], rationales: ["1","2","3","4","5"], formula: "",
          choices: Array.from({length: 5}, (_, j) => ({id: String(j + 1), text: `B1a-${j + 1}`, cells: [], math: ""})),
        },
        {
          number: "(b)", prompt: "B1-b", columns: [], points: 20, correct: b1Correct,
          lines: ["B1-b"], rationales: ["1","2","3","4","5"], formula: "",
          choices: Array.from({length: 5}, (_, j) => ({id: String(j + 1), text: `B1b-${j + 1}`, cells: [], math: ""})),
        },
      ],
    },
    {
      number: "18",
      stem: `合成過去問 ${tag} 問18（選択B-2）`,
      figure: "",
      solution_figure: "",
      parts: [
        {
          number: "(a)", prompt: "B2-a", columns: [], points: 20, correct: b2Correct,
          lines: ["B2-a"], rationales: ["1","2","3","4","5"], formula: "",
          choices: Array.from({length: 5}, (_, j) => ({id: String(j + 1), text: `B2a-${j + 1}`, cells: [], math: ""})),
        },
        {
          number: "(b)", prompt: "B2-b", columns: [], points: 20, correct: b2Correct,
          lines: ["B2-b"], rationales: ["1","2","3","4","5"], formula: "",
          choices: Array.from({length: 5}, (_, j) => ({id: String(j + 1), text: `B2b-${j + 1}`, cells: [], math: ""})),
        },
      ],
    },
  ];
}

async function offlineFixture({resumeOnlyExtra = [], presentationPin=null} = {}) {
  const objects = [];
  const store = buf => { const k = sha256(buf); objects.push([k, buf]); return k; };
  const catalog = store(canonicalBytes({
    schema: 2,
    personal: {purpose: "denken3-owner-only-v1"},
    courses: [], pools: [], enemies: [], retained: [], members: {},
  }));
  const rowsActive = makeTheoryWithChoiceB("2026-first", 2, 3, 4);
  const rowsHistoric = makeTheoryWithChoiceB("2026-first-old", 1, 2, 5);
  const activePaper = {
    kind: "past", catalog, index: 10001, subject: "theory", year: 2026, term: "first",
    title: "理論 2026年度上期", numbers: ["1", "17", "18"], choices: [1, 2], partCounts: [1, 2, 2],
    maximum: 100, count: 3, listed: 5, graded: 3, seconds: 5400, optional: 2,
    sourceComplete: true, archive: store(gzipSync(canonicalBytes(rowsActive))),
  };
  const historicPaper = {
    kind: "past", catalog, index: 10001, subject: "theory", year: 2026, term: "first",
    title: "理論 2026年度上期", numbers: ["1", "17", "18"], choices: [1, 2], partCounts: [1, 2, 2],
    maximum: 100, count: 3, listed: 5, graded: 3, seconds: 5400, optional: 2,
    sourceComplete: true, archive: store(gzipSync(canonicalBytes(rowsHistoric))),
  };
  const resumeOnly = resumeOnlyExtra.length ? resumeOnlyExtra : [historicPaper];
  const productionModules = {
    "entry.mjs": `import {personalHandler, hasPrivateSession} from "./personal-entry.mjs";
import {unifiedHandler} from "./unified-entry.mjs";
import {publication} from "./publication.mjs";
export default unifiedHandler(
  personalHandler("<html>ok</html>", "default-src 'none'; script-src 'sha256-AbCdEf1234567890='", {
    retireSource: false, retireAuthored: false,
    release: {...publication(${JSON.stringify([activePaper])}, undefined, ${JSON.stringify(resumeOnly)}), presentationPin: ${JSON.stringify(presentationPin)}, retireTopic: true}
  }),
  hasPrivateSession, {retireTopic: true}
);`,
  };
  for (const name of [...runtimeModules, "unified-entry", "owner-past", "publication"]) {
    productionModules[name + ".mjs"] = await readOnline(name + ".mjs");
  }
  const app = await privateRuntime({pin: catalog, objects, productionModules});
  return {app, activePaper, historicPaper};
}

test("CP31 offline past-exam auth boundary, Service Worker script, and private R2 isolation", async t => {
  const {app} = await offlineFixture();
  t.after(() => app.close());

  // Unauthenticated requests MUST be rejected (401 on API, 404 on SW).
  for (const path of ["/api/offline-past/manifest", "/api/offline-past/pack?index=10001"]) {
    const r = await app.request(path, undefined, {cookie: ""});
    assert.equal(r.status, 401, `${path} must require owner auth`);
  }
  const syncUnauth = await app.request("/api/offline-past/sync", {index: 10001}, {cookie: ""});
  assert.equal(syncUnauth.status, 401);
  const swUnauth = await app.request("/cp31-sw.js", undefined, {cookie: ""});
  assert.equal(swUnauth.status, 404);

  // Authenticated owner receives versioned Service Worker with strict owner-only cache rules.
  const ownerCookie = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${app.history}`;
  const swRes = await app.request("/cp31-sw.js", undefined, {cookie: ownerCookie});
  assert.equal(swRes.status, 200);
  assert.equal(swRes.headers.get("service-worker-allowed"), "/");
  assert.match(swRes.headers.get("cache-control") || "", /private, no-store/);
  const swText = await swRes.text();
  assert(swText.includes("denken3-cbt-shell-"));
  assert(swText.includes("registration.unregister"));
  assert(!swText.includes('addEventListener("fetch"'));
  assert.equal((await app.request("/api/offline-past/manifest",undefined,{cookie:ownerCookie})).status,410);
  assert.equal((await app.request("/api/offline-past/pack?index=10001",undefined,{cookie:ownerCookie})).status,410);
  const root=await app.request("/",undefined,{cookie:ownerCookie});
  assert.equal(root.headers.get("X-CBT-Offline-Shell"),null);
  assert(serviceWorkerScript("abc123").includes("denken3-cbt-shell-v1-abc123"));
});

test("CP31 offline past-exam pack parity, Choice B grading, idempotent reconnect sync, and conflict quarantine", async t => {
  const {app, activePaper} = await offlineFixture();
  t.after(() => app.close());
  const ownerCookie = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${app.history}`;

  // CP37 retirement: no new packs. Exercise the original, already-downloaded
  // fixture's immutable old data, plus the real recovery/sync route.
  assert.equal((await app.request("/api/offline-past/manifest",undefined,{cookie:ownerCookie})).status,410);
  assert.equal((await app.request("/api/offline-past/pack?index=10001",undefined,{cookie:ownerCookie})).status,410);
  const status=await (await app.request("/api/sync-status",undefined,{cookie:ownerCookie})).json();
  const rows=makeTheoryWithChoiceB("2026-first");
  const rubric={};const view={maximum:100,questions:rows.map((q,i)=>({number:q.number,optional:i>0,parts:q.parts.map((p,j)=>{const slot=(i+1)+"."+(j+1);rubric[slot]={correct:p.correct};return {slot,points:p.points};})}))};
  const pack={ownerPrefix:status.currentOwnerPrefix,contentSha:activePaper.archive,view,rubric};

  // 2. Grade locally with Choice B selected ("17": 2.1=3, 2.2=3, plus Q1 1.1=2 -> 100/100)
  const answers = {"1.1": "2", "2.1": "3", "2.2": "3"};
  const localResult = offlineGrade(pack.view, pack.rubric, answers, "17");
  assert.deepEqual(localResult, {score: 100, maximum: 100, unanswered: 0});

  // 3. Reconnect sync with stable nonces -> server grades identically & commits atomically
  const syncDoc = {
    ownerPrefix: pack.ownerPrefix,
    index: 10001,
    contentSha: pack.contentSha,
    planNonce: "cp31-offline-plan-nonce-0001",
    startNonce: "cp31-offline-start-nonce-001",
    answers,
    selected: "17",
    flags: ["1"],
    localResult,
    offlineAttemptId: "off-attempt-0001",
  };
  const wrongOwner = await app.request("/api/offline-past/sync", {...syncDoc,ownerPrefix:"ffffffffffff"}, {cookie:ownerCookie});
  assert.equal(wrongOwner.status,409);assert.equal((await wrongOwner.json()).reasonCode,"offline_owner_mismatch");
  const s1 = await app.request("/api/offline-past/sync", syncDoc, {cookie: ownerCookie});
  assert.equal(s1.status, 200);
  const b1 = await s1.json();
  assert.equal(b1.synced, true);
  assert.equal(b1.replayed, false);
  assert.equal(b1.scoreMatch, true);
  assert.deepEqual(b1.result, localResult);

  // 4. Replay identical sync (simulating lost ACK / repeated reconnect) -> 200 replayed, ZERO duplicates!
  const s2 = await app.request("/api/offline-past/sync", syncDoc, {cookie: ownerCookie});
  assert.equal(s2.status, 200);
  const b2 = await s2.json();
  assert.equal(b2.synced, true);
  assert.equal(b2.replayed, true);
  assert.equal(b2.id, b1.id);

  // 5. Same sync nonces with DIFFERENT answers -> 409 offline_sync_conflict (never silently overwrites!)
  const sConflict = await app.request("/api/offline-past/sync", {
    ...syncDoc,
    answers: {"1.1": "1", "2.1": "3", "2.2": "3"},
    localResult: {score: 40, maximum: 100, unanswered: 0},
  }, {cookie: ownerCookie});
  assert.equal(sConflict.status, 409);
  assert.equal((await sConflict.json()).reasonCode, "offline_sync_conflict");

  // 6. Forged/mismatched localResult on fresh nonces -> 409 offline_score_mismatch (never silently overwrites!)
  const sMismatch = await app.request("/api/offline-past/sync", {
    ...syncDoc,
    planNonce: "cp31-offline-plan-nonce-0002",
    startNonce: "cp31-offline-start-nonce-002",
    localResult: {score: 60, maximum: 100, unanswered: 0},
  }, {cookie: ownerCookie});
  assert.equal(sMismatch.status, 409);
  assert.equal((await sMismatch.json()).reasonCode, "offline_score_mismatch");

  // 7. Verify D1 history & past-history have ONLY 1 graded row (zero duplicates, mismatched attempt NOT graded!)
  const hist = await (await app.request("/api/past-history", undefined, {cookie: ownerCookie})).json();
  assert.equal(hist.summary.totalAttempts, 1);
  assert.equal(hist.entries[0].score, 100);
});

test("CP31 offline sync pins historic edition so later server updates never alter offline score", async t => {
  const {app, historicPaper} = await offlineFixture();
  t.after(() => app.close());
  const ownerCookie = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${app.history}`;

  // Learner downloaded historicPaper (where Q1=1, B2/18=5 -> 100 pts) before activePaper replaced it!
  const manifest=await (await app.request("/api/sync-status",undefined,{cookie:ownerCookie})).json();
  const syncHistoric = await app.request("/api/offline-past/sync", {
    ownerPrefix:manifest.currentOwnerPrefix,
    index: 10001,
    contentSha: historicPaper.archive,
    planNonce: "cp31-historic-plan-nonce-001",
    startNonce: "cp31-historic-start-nonce-01",
    answers: {"1.1": "1", "3.1": "5", "3.2": "5"},
    selected: "18",
    flags: [],
    localResult: {score: 100, maximum: 100, unanswered: 0},
    offlineAttemptId: "off-historic-001",
  }, {cookie: ownerCookie});
  assert.equal(syncHistoric.status, 200);
  const body = await syncHistoric.json();
  assert.equal(body.synced, true);
  assert.equal(body.scoreMatch, true);
  assert.equal(body.result.score, 100);
});

test("CP37 presentation update bumps offline contentSha while still syncing legacy CP36 base contentSha", async () => {
  const {pastSittingContentSha, buildOfflinePastManifest} = await import("./offline-past.mjs");
  const catalogPin = "a".repeat(64);
  const presPinA = "b".repeat(64);
  const presPinB = "c".repeat(64);
  const rec = {kind: "past", index: 10001, subject: "theory", year: 2025, term: "first", title: "理論 2025上", archive: "d".repeat(64), count: 18, maximum: 100};
  const legacySha = await pastSittingContentSha(rec, catalogPin);
  const v1Sha = await pastSittingContentSha(rec, catalogPin, presPinA);
  const v2Sha = await pastSittingContentSha(rec, catalogPin, presPinB);
  assert.equal(legacySha, rec.archive);
  assert.notEqual(v1Sha, legacySha);
  assert.notEqual(v2Sha, v1Sha);
  const m1 = await buildOfflinePastManifest([rec], catalogPin, "e".repeat(64), presPinA);
  const m2 = await buildOfflinePastManifest([rec], catalogPin, "e".repeat(64), presPinB);
  assert.notEqual(m1.manifestVersion, m2.manifestVersion);
  assert.equal(m2.sittings[0].contentSha, v2Sha);
});


test("CP38 retirement retains actual AG versioned and CP36 legacy pending result sync",async t=>{
 const presentationPin="b".repeat(64),{app,activePaper}=await offlineFixture({presentationPin});t.after(()=>app.close());
 const cookie=`__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${app.history}`;
 const status=await(await app.request("/api/sync-status",undefined,{cookie})).json();
 const currentSha=await pastSittingContentSha(activePaper,activePaper.catalog,presentationPin);
 for(const [i,contentSha] of [activePaper.archive,currentSha].entries()){
 const doc={ownerPrefix:status.currentOwnerPrefix,index:10001,contentSha,planNonce:"cp38-sync-plan-00000"+i,startNonce:"cp38-sync-start-0000"+i,answers:{"1.1":"2","2.1":"3","2.2":"3"},selected:"17",flags:[],localResult:{score:100,maximum:100,unanswered:0},offlineAttemptId:"cp38-sync-attempt-"+i};
 const r=await app.request("/api/offline-past/sync",doc,{cookie});assert.equal(r.status,200);assert.equal((await r.json()).result.score,100);
 }
 const h=await(await app.request("/api/past-history",undefined,{cookie})).json();assert.equal(h.summary.totalAttempts,2);
});
