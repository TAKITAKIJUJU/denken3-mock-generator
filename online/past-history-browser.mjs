// Chromium 360x780 (AQUOS R6 portrait, white light mode) UI verification for
// "過去問そのまま" per-sitting score history & progression UI.
// Offline loopback + real Miniflare Worker.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {readFile,readdir} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {resolve} from "node:path";
import {gzipSync} from "node:zlib";
import {Miniflare} from "miniflare";
import {canonicalBytes} from "./contracts.mjs";
import {runtimeModules} from "./personal-test-runtime.mjs";

const u = new URL("./", import.meta.url);
const root = fileURLToPath(u);
const repoRoot = resolve(root, "..");
const origin = "https://cbt.tshr-admin.com";
const sha = x => createHash("sha256").update(x).digest("hex");
const secret = () => randomBytes(32).toString("hex");
const read = p => readFile(new URL(p, u), "utf8");
const rn = () => ({request: randomUUID()});

const python = process.env.PYTHON || "/home/antigravity/.venvs/v25/bin/python";
const playwrightPath = process.env.PLAYWRIGHT_MODULE || "/home/antigravity/.cache/pw-node/node_modules/playwright/index.mjs";
const chromiumPath = process.env.CHROMIUM || "/opt/ms-playwright/chromium-1255/chrome-linux64/chrome";

function buildPage(kind) {
  const expr = kind === "production"
    ? "from denken3.personal_web import _page; import json; p,c=_page(public_online=True, unified_entry=True, production=True); print(json.dumps([p.decode(),c]))"
    : "from denken3.personal_web import _page; import json; p,c=_page(public_online=True, unified_entry=True, formal_modes=True); print(json.dumps([p.decode(),c]))";
  return JSON.parse(execFileSync(python, ["-c", expr], {cwd: repoRoot, encoding: "utf8"}));
}

function makePaperRows(tag, count = 20, pointsEach = 5) {
  return Array.from({length: count}, (_, i) => ({
    number: String(i + 1),
    stem: `合成過去問 ${tag} ${i + 1}`,
    figure: "",
    solution_figure: "",
    parts: [{
      number: "",
      prompt: "合成設問",
      points: pointsEach,
      correct: 1,
      choices: Array.from({length: 5}, (_, j) => ({id: String(j + 1), text: `${j + 1} 番`, math: "", cells: []})),
      columns: [],
      lines: ["合成解説"],
      rationales: Array(5).fill("合成理由"),
      formula: "",
    }],
  }));
}

async function main() {
  const [prodPage, prodCsp] = buildPage("production");
  const [formalPage, formalCsp] = buildPage("formal");

  const bytes = new Map();
  const store = buf => { const k = sha(buf); bytes.set(k, buf); return k; };
  const putJson = obj => store(canonicalBytes(obj));

  const catalog = putJson({
    schema: 2, personal: {purpose: "denken3-owner-only-v1"},
    members: {}, pools: [], enemies: [], retained: [], courses: [],
  });
  const mkArchive = (index, subject, year, term, title) => {
    const rows = makePaperRows(`${subject}-${year}-${term}`, 20, 5);
    return {
      kind: "past", catalog, index, subject, year, term, title,
      numbers: rows.map(r => r.number), choices: [], partCounts: rows.map(() => 1),
      maximum: 100, count: 20, listed: 20, graded: 20, seconds: 5400, optional: 0,
      archive: store(gzipSync(canonicalBytes(rows))),
    };
  };
  const papers = [
    mkArchive(10001, "theory", 2024, "second", "理論 2024年度下期"), // 未受験
    mkArchive(10002, "theory", 2024, "first", "理論 2024年度上期"),  // 50 → 70 → 85点
    mkArchive(10003, "theory", 2023, "second", "理論 2023年度下期"), // 50点 (60点未満)
    mkArchive(10004, "power", 2023, "second", "電力 2023年度下期"),  // 60点 (合格ライン)
    mkArchive(10005, "law", 2021, "annual", "法規 2021年度"),        // 40点 (60点未満)
  ];

  const modNames = [...runtimeModules, "guest-entry", "unified-entry", "owner-past", "publication"];
  const moduleData = new Map(await Promise.all(modNames.map(async n => [n, await read(n + ".mjs")])));
  const key = secret();
  const historyKey = secret();
  const ownerCookie = "__Host-cbt_private=" + key;

  const mkEntry = (page, csp, formal) => `import {guestHandler} from "./guest-entry.mjs";
import {hasPrivateSession} from "./personal-entry.mjs";
import {unifiedHandler} from "./unified-entry.mjs";
import {publication} from "./publication.mjs";
export default unifiedHandler(guestHandler(${JSON.stringify(page)}, ${JSON.stringify(csp)}, {
  retireSource: false, retireAuthored: false, formalModes: ${formal},
  release: publication(${JSON.stringify(papers)}, undefined, [])
}), hasPrivateSession, {formalModes: ${formal}, ownerFormalOnly: ${formal}});`;

  const mf = new Miniflare({
    cf: false,
    compatibilityDate: "2026-07-30",
    modulesRoot: root,
    modules: [
      {type: "ESModule", path: resolve(root, "entry.mjs"), contents: mkEntry(prodPage, prodCsp, false)},
      ...modNames.map(n => ({type: "ESModule", path: resolve(root, n + ".mjs"), contents: moduleData.get(n)})),
    ],
    bindings: {
      HOST: "cbt.tshr-admin.com",
      CATALOG: catalog,
      PERSONAL_KEY: key,
      PERSONAL_HISTORY_KEY: historyKey,
      PERSONAL_OWNER: "yes",
    },
    d1Databases: {DB: "ui-past-hist"},
    r2Buckets: {BANK: "ui-past-bank"},
    ratelimits: {
      API_LIMIT: {simple: {limit: 800, period: 60}, namespace_id: "99195301"},
      START_LIMIT: {simple: {limit: 800, period: 60}, namespace_id: "99195302"},
    },
    outboundService: () => { throw Error("unexpected egress"); },
  });

  const {chromium} = await import(playwrightPath);
  let browser;
  try {
    const db = await mf.getD1Database("DB");
    for (const file of (await readdir(new URL("./migrations/", u))).filter(x => x.endsWith(".sql")).sort()) {
      await db.batch((await read("migrations/" + file)).split(/;(?!\s*END;)/).map(s => s.trim()).filter(Boolean).map(s => db.prepare(s)));
    }
    const bucket = await mf.getR2Bucket("BANK");
    for (const [k, b] of bytes) await bucket.put("cbt/v1/" + k, b);

    const api = async (path, doc = null) => {
      const res = await mf.dispatchFetch(origin + "/api/" + path, {
        method: doc ? "POST" : "GET",
        headers: {
          Cookie: ownerCookie,
          ...(doc ? {Origin: origin, "Content-Type": "application/json"} : {}),
        },
        ...(doc ? {body: JSON.stringify(doc)} : {}),
      });
      assert.equal(res.status, 200, path);
      return res.json();
    };
    const submitPast = async (index, correct) => {
      const p = await api("plans", {index, ...rn()});
      const s = await api("start", {planId: p.planId, ...rn()});
      const answers = Object.fromEntries(Array.from({length: 20}, (_, i) => [`${i + 1}.1`, i < correct ? "1" : "2"]));
      await api("submit", {id: s.id, selected: null, answers, flags: [], write_version: s.write_version});
    };
    await submitPast(10002, 10); // Theory R6上: 50
    await submitPast(10003, 10); // Theory R5下: 50 (60点未満)
    await submitPast(10004, 12); // Power R5下: 60 (合格ライン)
    await submitPast(10002, 14); // Theory R6上: 70 (+20)
    await submitPast(10005, 8);  // Law R3: 40 (60点未満)
    await submitPast(10002, 17); // Theory R6上: 85 (+15)

    browser = await chromium.launch({executablePath: chromiumPath});
    const report = [];

    for (const colorScheme of ["light", "dark"]) {
      const context = await browser.newContext({viewport: {width: 360, height: 780}, colorScheme});
      const page = await context.newPage();
      const errors = [];
      let externalRequests = 0;
      page.on("pageerror", e => errors.push(String(e)));
      await page.route("**/*", async route => {
        const req = route.request();
        if (!req.url().startsWith(origin)) {
          externalRequests++;
          return route.abort();
        }
        const headers = new Headers(req.headers());
        headers.set("cookie", ownerCookie);
        const body = req.postDataBuffer();
        const res = await mf.dispatchFetch(req.url(), {
          method: req.method(), headers, body: body ?? undefined,
        });
        const outHeaders = Object.fromEntries(res.headers.entries());
        delete outHeaders["set-cookie"];
        await route.fulfill({
          status: res.status,
          headers: outHeaders,
          body: Buffer.from(await res.arrayBuffer()),
        });
      });

      await page.goto(origin + "/");
      await page.locator(".past-row-prog-val").first().waitFor({state: "visible"});

      // 1. Verify per-sitting progression & 未受験 directly on the past-exam course list!
      const listMetrics = await page.evaluate(() => {
        const lum = rgb => {
          const [r, g, b] = rgb.match(/\d+/g).map(n => {
            const x = Number(n) / 255;
            return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4;
          });
          return 0.2126 * r + 0.7152 * g + 0.0722 * b;
        };
        const contrast = (fg, bg) => {
          const [l1, l2] = [lum(fg), lum(bg)].sort((a, b) => b - a);
          return Number(((l1 + 0.05) / (l2 + 0.05)).toFixed(2));
        };
        const rows = [...document.querySelectorAll(".picker .course-row")];
        const buttons = [...document.querySelectorAll(".picker button")];
        const unattempted = document.querySelector(".past-badge-unattempted");
        const passBadge = document.querySelector(".picker .past-badge-pass");
        const failBadge = document.querySelector(".picker .past-badge-fail");
        const deltaUp = document.querySelector(".picker .past-delta-chip.past-delta-up");
        const sumBox = document.querySelector(".past-subject-summary");
        const sumBar = sumBox?.querySelector(".past-progress-track");
        const scoreTicks = [...document.querySelectorAll(".picker .past-scorebar-tick")];
        return {
          scrollWidth: document.documentElement.scrollWidth,
          bodyBg: getComputedStyle(document.body).backgroundColor,
          bodyText: document.body.innerText,
          minBtnHeight: Math.min(...buttons.map(b => b.getBoundingClientRect().height)),
          allManipulation: buttons.every(b => getComputedStyle(b).touchAction === "manipulation"),
          summaryText: sumBox?.textContent || "",
          summaryNow: sumBar?.getAttribute("aria-valuenow"),
          summaryMax: sumBar?.getAttribute("aria-valuemax"),
          strongTitles: rows.map(r => r.querySelector("strong")?.textContent),
          rowStates: rows.map(r => r.dataset.pastState),
          rowAccents: rows.map(r => getComputedStyle(r).borderLeftColor),
          rowTexts: rows.map(r => r.textContent),
          tickLefts: scoreTicks.map(t => t.style.left),
          unattemptedContrast: contrast(getComputedStyle(unattempted).color, getComputedStyle(unattempted).backgroundColor),
          passContrast: contrast(getComputedStyle(passBadge).color, getComputedStyle(passBadge).backgroundColor),
          failContrast: contrast(getComputedStyle(failBadge).color, getComputedStyle(failBadge).backgroundColor),
          deltaContrast: contrast(getComputedStyle(deltaUp).color, getComputedStyle(deltaUp).backgroundColor),
        };
      });
      assert.equal(listMetrics.scrollWidth, 360, "list overflow");
      assert.equal(listMetrics.bodyBg, "rgb(255, 255, 255)");
      assert(!/[★☆🏆🎯🔥]/.test(listMetrics.bodyText), "no stars or emojis allowed");
      assert(listMetrics.minBtnHeight >= 44, `picker minBtnHeight=${listMetrics.minBtnHeight}`);
      assert.equal(listMetrics.allManipulation, true);
      assert.equal(listMetrics.summaryNow, "1");
      assert.equal(listMetrics.summaryMax, "3");
      assert(listMetrics.summaryText.includes("1 / 3回 合格") && listMetrics.summaryText.includes("2 / 3") && listMetrics.summaryText.includes("85点"));
      assert(listMetrics.unattemptedContrast >= 7.0, `unattemptedContrast=${listMetrics.unattemptedContrast}`);
      assert(listMetrics.passContrast >= 7.0);
      assert(listMetrics.failContrast >= 7.0);
      assert(listMetrics.deltaContrast >= 7.0, `deltaContrast=${listMetrics.deltaContrast}`);
      assert.deepEqual(listMetrics.strongTitles, ["理論 2024年度下期", "理論 2024年度上期", "理論 2023年度下期"]);
      assert.deepEqual(listMetrics.rowStates, ["unattempted", "pass", "fail"]);
      assert.equal(new Set(listMetrics.rowAccents).size, 3, "three distinct left accent colors");
      assert.deepEqual(listMetrics.tickLefts, ["60%", "60%"]);
      assert(listMetrics.rowTexts[0].includes("未受験") && !listMetrics.rowTexts[0].includes("履歴"));
      assert(listMetrics.rowTexts[1].includes("合格ライン") && listMetrics.rowTexts[1].includes("85") && listMetrics.rowTexts[1].includes("最高・3回") && listMetrics.rowTexts[1].includes("50 → 70 → 85点") && listMetrics.rowTexts[1].includes("前回比 +15点"));
      assert(listMetrics.rowTexts[2].includes("60点未満") && listMetrics.rowTexts[2].includes("50") && listMetrics.rowTexts[2].includes("最高・1回") && listMetrics.rowTexts[2].includes("50点"));

      // 2. 1-tap per-sitting detail history from the Theory R6上 row!
      await page.getByRole("button", {name: "理論 2024年度上期 点数履歴", exact: true}).click();
      const dialog = page.locator("dialog.past-history-dialog");
      await dialog.waitFor({state: "visible"});
      await page.locator(".past-sitting-banner").waitFor({state: "visible"});
      const detailCheck = await page.evaluate(() => {
        const dlg = document.querySelector("dialog.past-history-dialog");
        const buttons = [...dlg.querySelectorAll("button")].filter(b => !b.hidden && b.offsetParent !== null);
        return {
          title: dlg.querySelector("#dialog-title").textContent,
          banner: dlg.querySelector(".past-sitting-banner").textContent,
          cardCount: dlg.querySelectorAll(".past-history-card").length,
          cardsText: [...dlg.querySelectorAll(".past-history-card")].map(c => c.textContent),
          scoreBarCount: dlg.querySelectorAll(".past-scorebar-track").length,
          scrollWidth: document.documentElement.scrollWidth,
          dlgOverflow: dlg.scrollWidth - dlg.clientWidth,
          minBtnHeight: Math.min(...buttons.map(b => b.getBoundingClientRect().height)),
          dlgBg: getComputedStyle(dlg).backgroundColor,
        };
      });
      assert.equal(detailCheck.title, "理論 R6上 · 点数履歴");
      assert.equal(detailCheck.banner, "点数推移：50 → 70 → 85点");
      assert.equal(detailCheck.cardCount, 3);
      assert.equal(detailCheck.scoreBarCount, 3);
      assert(detailCheck.cardsText[0].includes("3回目") && detailCheck.cardsText[0].includes("85 / 100点") && detailCheck.cardsText[0].includes("前回比 +15点"));
      assert(detailCheck.cardsText[1].includes("2回目") && detailCheck.cardsText[1].includes("70 / 100点") && detailCheck.cardsText[1].includes("前回比 +20点"));
      assert(detailCheck.cardsText[2].includes("1回目") && detailCheck.cardsText[2].includes("50 / 100点") && detailCheck.cardsText[2].includes("初回"));
      assert(detailCheck.scrollWidth <= 360 && detailCheck.dlgOverflow <= 1);
      assert(detailCheck.minBtnHeight >= 44);
      assert.equal(detailCheck.dlgBg, "rgb(255, 255, 255)");

      // 3. Return to full 年度回別 summary, test subject filters, and toggle 時系列!
      await dialog.getByRole("button", {name: "← すべての年度回に戻る", exact: true}).click();
      await page.locator(".past-sitting-card").first().waitFor({state: "visible"});
      assert.equal(await dialog.locator(".past-sitting-card").count(), 4);
      assert((await dialog.locator(".past-sitting-card").first().textContent()).includes("50 → 70 → 85点"));

      // Filter by subject in 年度回別 view.
      for (const [label, expectedSittings] of [["理論", 2], ["電力", 1], ["法規", 1], ["すべて", 4]]) {
        await dialog.getByRole("button", {name: label, exact: true}).click();
        await page.waitForFunction(n => document.querySelectorAll(".past-sitting-card").length === n, expectedSittings);
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= 360));
      }

      // Switch to 時系列 view (6 chronological attempts).
      await dialog.getByRole("button", {name: "時系列", exact: true}).click();
      await page.waitForFunction(() => document.querySelectorAll(".past-history-card:not(.past-sitting-card)").length === 6);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= 360));

      await dialog.getByRole("button", {name: "閉じる", exact: true}).click();
      await dialog.waitFor({state: "detached"});
      assert.equal(externalRequests, 0);
      assert.deepEqual(errors, []);
      report.push({
        colorScheme,
        scrollWidth: listMetrics.scrollWidth,
        listMinBtnHeight: listMetrics.minBtnHeight,
        dialogMinBtnHeight: detailCheck.minBtnHeight,
        unattemptedContrast: listMetrics.unattemptedContrast,
        passContrast: listMetrics.passContrast,
        failContrast: listMetrics.failContrast,
        deltaContrast: listMetrics.deltaContrast,
      });
      await context.close();
    }

    assert(formalPage.includes("renderPastSubjectSummary") && formalPage.includes("renderPastSittingCard") && formalCsp.includes("sha256-"));
    console.log(JSON.stringify({status: "PASS", viewport: "360x780", checks: report}));
  } finally {
    if (browser) await browser.close();
    await mf.dispose();
  }
}

await main();
