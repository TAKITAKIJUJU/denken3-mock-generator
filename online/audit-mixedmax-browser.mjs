import {sessionToken} from "./owner-auth-fixture.mjs";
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
  const mkArchive = (index, subject, year, term, title, count = 20, pointsEach = 5) => {
    const rows = makePaperRows(`${subject}-${year}-${term}`, count, pointsEach);
    if (year===2001 && subject==="theory") {
      // Synthetic examples exercise the preserved archive format, not answer data.
      const stem=String.raw`合成の比 $\frac{6}{2}$ を読む。`;
      rows[0].stem="DB原典（公式PDF未照合）　旧形式・演習配点（1欄5点）　B問題　"+stem;
      rows[0].parts[0].prompt=stem;
      rows[0].parts[0].choices[0].text=String.raw`値 $\sqrt{9}$`;
      rows[1].parts[0].prompt="二つ目だけの問い方。";
    }
    return {
      kind: "past", catalog, index, subject, year, term, title,
      numbers: rows.map(r => r.number), choices: [], partCounts: rows.map(() => 1),
      maximum: count * pointsEach, count, listed: count, graded: count, seconds: 5400, optional: 0,
      archive: store(gzipSync(canonicalBytes(rows))),
    };
  };
  const papers = [
    mkArchive(10001, "theory", 2024, "second", "理論 2024年度下期"),           // full (20問) 未受験
    mkArchive(10002, "theory", 2024, "first", "理論 2024年度上期"),            // full (20問) 50 → 70 → 85点
    mkArchive(10003, "theory", 2023, "second", "理論 2023年度下期"),           // full (20問) 50点 (60点未満)
    mkArchive(10006, "theory", 2001, "annual", "理論 2001年度", 12, 5),        // partial (12問のみ) 未受験
    mkArchive(10004, "power", 2023, "second", "電力 2023年度下期"),            // full (20問) 60点 (合格ライン)
    mkArchive(10007, "power", 2002, "annual", "電力 2002年度", 12, 5),         // partial (12問のみ) 未受験
    mkArchive(10005, "law", 2021, "annual", "法規 2021年度"),                  // full (20問) 40点 (60点未満)
    mkArchive(10008, "law", 2005, "annual", "法規 2005年度", 2, 10),           // partial (2問のみ) 20/20点 (合格してもフル集計に含めない)
  ];

  const modNames = [...runtimeModules, "guest-entry", "unified-entry", "owner-past", "publication"];
  const moduleData = new Map(await Promise.all(modNames.map(async n => [n, await read(n + ".mjs")])));
  const key = secret();
  const historyKey = secret();
  const ownerCookie = "__Host-cbt_private=" + await sessionToken(key);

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
    const submitPast = async (index, correct, count = 20) => {
      const p = await api("plans", {index, ...rn()});
      const s = await api("start", {planId: p.planId, ...rn()});
      const answers = Object.fromEntries(Array.from({length: count}, (_, i) => [`${i + 1}.1`, i < correct ? "1" : "2"]));
      await api("submit", {id: s.id, selected: null, answers, flags: [], write_version: s.write_version});
    };
    await submitPast(10002, 10);   // Theory R6上: 50
    await submitPast(10003, 10);   // Theory R5下: 50 (60点未満)
    await submitPast(10004, 12);   // Power R5下: 60 (合格ライン)
    await submitPast(10002, 14);   // Theory R6上: 70 (+20)
    await submitPast(10005, 8);    // Law R3: 40 (60点未満)
    await submitPast(10008, 2, 2); // Law H17 (partial 2問のみ): 20/20 (合格だがフル集計外)
    await submitPast(10002, 17);   // Theory R6上: 85 (+15)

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
        if (new URL(req.url()).origin !== origin) {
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
        const rows = [...document.querySelectorAll(".picker .past-sitting-list:not(.past-partial-list) .course-row")];
        const buttons = [...document.querySelectorAll(".picker button")].filter(b => b.offsetParent !== null);
        const partialDetails = document.querySelector(".picker details.past-partial-section");
        const partialSummary = partialDetails?.querySelector("summary");
        const countBadgeFull = document.querySelector(".picker .past-count-badge:not(.is-partial)");
        const countBadgePartial = document.querySelector(".picker .past-count-badge.is-partial");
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
          rowScopes: rows.map(r => r.dataset.pastScope),
          rowAccents: rows.map(r => getComputedStyle(r).borderLeftColor),
          rowTexts: rows.map(r => r.textContent),
          tickLefts: scoreTicks.map(t => t.style.left),
          partialOpen: partialDetails?.open ?? null,
          partialSummaryText: partialSummary?.textContent || "",
          partialSummaryHeight: partialSummary?.getBoundingClientRect().height ?? 0,
          fullBadgeText: countBadgeFull?.textContent || "",
          partialBadgeText: countBadgePartial?.textContent || "",
          partialBadgeContrast: contrast(getComputedStyle(countBadgePartial).color, getComputedStyle(countBadgePartial).backgroundColor),
          stockContrast: Math.min(...[...document.querySelectorAll(".mode-stock")].map(e=>contrast(getComputedStyle(e).color,getComputedStyle(e).backgroundColor))),
          unattemptedContrast: contrast(getComputedStyle(unattempted).color, getComputedStyle(unattempted).backgroundColor),
          passContrast: contrast(getComputedStyle(passBadge).color, getComputedStyle(passBadge).backgroundColor),
          failContrast: contrast(getComputedStyle(failBadge).color, getComputedStyle(failBadge).backgroundColor),
          deltaContrast: contrast(getComputedStyle(deltaUp).color, getComputedStyle(deltaUp).backgroundColor),
        };
      });
      assert.equal(listMetrics.scrollWidth, 360, "list overflow");
      assert.equal(listMetrics.bodyBg, "rgb(255, 255, 255)");
      assert(!/[★☆🏆🎯🔥]/.test(listMetrics.bodyText), "no stars or emojis allowed");
      assert(!listMetrics.bodyText.includes("年度別過去問改変模試"), "annual mock mode must be removed from UI");
      assert.deepEqual(
        await page.locator('.picker [aria-label="出題形式"] .mode-name').allInnerTexts(),
        ["過去問そのまま", "過去問傾向の自然再現模試", "分野別演習（計算分野特化）"],
      );
      assert.equal(await page.locator('.picker [data-kind="past"] .mode-stock').innerText(),"フル 3回 / 一部 1回");
      assert.equal(await page.locator('.picker [data-kind="original"] .mode-stock').innerText(),"配信中 0回");
      assert.equal(await page.locator('.picker [data-kind="topic"] .mode-stock').innerText(),"0分野 / 0セット");
      assert(listMetrics.stockContrast>=7);
      assert(listMetrics.minBtnHeight >= 44, `picker minBtnHeight=${listMetrics.minBtnHeight}`);
      assert.equal(listMetrics.allManipulation, true);
      assert.equal(listMetrics.summaryNow, "1");
      assert.equal(listMetrics.summaryMax, "3");
      assert(listMetrics.summaryText.includes("1 / 3回 合格") && listMetrics.summaryText.includes("2 / 3") && listMetrics.summaryText.includes("85点"));
      assert(listMetrics.summaryText.includes("フル収録回基準（一部収録 1回は別枠）"));
      assert.equal(listMetrics.partialOpen, false);
      assert(listMetrics.partialSummaryText.includes("一部収録回（古い年度・抜粋）") && listMetrics.partialSummaryText.includes("1件"));
      assert(listMetrics.partialSummaryHeight >= 44);
      assert.equal(listMetrics.fullBadgeText, "20問");
      assert.equal(listMetrics.partialBadgeText, "12問のみ");
      assert(listMetrics.partialBadgeContrast >= 7.0, `partialBadgeContrast=${listMetrics.partialBadgeContrast}`);
      assert(listMetrics.unattemptedContrast >= 7.0, `unattemptedContrast=${listMetrics.unattemptedContrast}`);
      assert(listMetrics.passContrast >= 7.0);
      assert(listMetrics.failContrast >= 7.0);
      assert(listMetrics.deltaContrast >= 7.0, `deltaContrast=${listMetrics.deltaContrast}`);
      assert.deepEqual(listMetrics.strongTitles, ["理論 2024年度下期", "理論 2024年度上期", "理論 2023年度下期"]);
      assert.deepEqual(listMetrics.rowStates, ["unattempted", "pass", "fail"]);
      assert.deepEqual(listMetrics.rowScopes, ["full", "full", "full"]);
      assert.equal(new Set(listMetrics.rowAccents).size, 3, "three distinct left accent colors");
      assert.deepEqual(listMetrics.tickLefts, ["60%", "60%"]);
      assert(listMetrics.rowTexts[0].includes("未受験") && !listMetrics.rowTexts[0].includes("履歴"));
      assert(listMetrics.rowTexts[1].includes("合格ライン") && listMetrics.rowTexts[1].includes("85") && listMetrics.rowTexts[1].includes("最高・3回") && listMetrics.rowTexts[1].includes("50 → 70 → 85点") && listMetrics.rowTexts[1].includes("前回比 +15点"));
      assert(listMetrics.rowTexts[2].includes("60点未満") && listMetrics.rowTexts[2].includes("50") && listMetrics.rowTexts[2].includes("最高・1回") && listMetrics.rowTexts[2].includes("50点"));

      // 1b. Switch to 法規 to verify partial 2問のみ sitting is excluded from full-sitting KPIs,
      //     yet still accessible when expanding 一部収録回（古い年度・抜粋）.
      await page.getByRole("button", {name: "法規", exact: true}).click();
      await page.waitForFunction(() => document.querySelector(".past-subject-summary")?.getAttribute("aria-label") === "法規の成績サマリー");
      const lawCheck = await page.evaluate(() => {
        const sumBox = document.querySelector(".past-subject-summary");
        const sumBar = sumBox.querySelector(".past-progress-track");
        const fullRows = [...document.querySelectorAll(".picker .past-sitting-list:not(.past-partial-list) .course-row")];
        const details = document.querySelector(".picker details.past-partial-section");
        return {
          summaryText: sumBox.textContent,
          summaryNow: sumBar.getAttribute("aria-valuenow"),
          summaryMax: sumBar.getAttribute("aria-valuemax"),
          fullCount: fullRows.length,
          partialOpen: details.open,
        };
      });
      assert.equal(lawCheck.summaryNow, "0");
      assert.equal(lawCheck.summaryMax, "1");
      assert(lawCheck.summaryText.includes("0 / 1回 合格") && lawCheck.summaryText.includes("40点"));
      assert.equal(lawCheck.fullCount, 1);
      assert.equal(lawCheck.partialOpen, false);
      await page.locator(".picker details.past-partial-section summary").click();
      await page.locator(".picker .past-partial-list .course-row").waitFor({state: "visible"});
      const lawPartial = await page.evaluate(() => {
        const card = document.querySelector(".picker .past-partial-list .course-row");
        return {
          scope: card.dataset.pastScope,
          text: card.textContent,
          scrollWidth: document.documentElement.scrollWidth,
        };
      });
      assert.equal(lawPartial.scope, "partial");
      assert(lawPartial.text.includes("法規 2005年度") && lawPartial.text.includes("2問のみ") && lawPartial.text.includes("合格ライン") && lawPartial.text.includes("20点"));
      assert.equal(lawPartial.scrollWidth, 360);

      // Switch back to 理論 for the detail history dialog check.
      await page.getByRole("button", {name: "理論", exact: true}).click();
      await page.waitForFunction(() => document.querySelector(".past-subject-summary")?.getAttribute("aria-label") === "理論の成績サマリー");

      // 2. 1-tap per-sitting detail history from the Theory R6上 row!
      await page.getByRole("button", {name: "理論 2024年度上期 点数履歴", exact: true}).click();
      const dialog = page.locator("dialog.past-history-dialog");
      await dialog.waitFor({state: "visible"});
      await page.locator(".past-sitting-banner").waitFor({state: "visible"});
      // Measure the hit targets after the sheet entrance transform has settled.
      await dialog.evaluate(node => Promise.allSettled(node.getAnimations().map(animation => animation.finished)));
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
          dlgBg: getComputedStyle(dlg).backgroundColor, btnInfo: buttons.map(b=>({text:b.textContent, h:b.getBoundingClientRect().height, cls:b.className})),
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
      assert(detailCheck.minBtnHeight >= 44, JSON.stringify(detailCheck.btnInfo));
      assert.equal(detailCheck.dlgBg, "rgb(255, 255, 255)");

      // 3. Return to full 年度回別 summary, test subject filters, and toggle 時系列!
      await dialog.getByRole("button", {name: "← すべての年度回に戻る", exact: true}).click();
      await page.locator(".past-sitting-card").first().waitFor({state: "visible"});
      assert.equal(await dialog.locator(".past-sitting-card").count(), 5);
      assert((await dialog.locator(".past-sitting-card").first().textContent()).includes("50 → 70 → 85点"));

      // Filter by subject in 年度回別 view (Law includes both full 2021 and partial 2005 in D1 history).
      for (const [label, expectedSittings] of [["理論", 2], ["電力", 1], ["法規", 2], ["すべて", 5]]) {
        await dialog.getByRole("button", {name: label, exact: true}).click();
        await page.waitForFunction(n => document.querySelectorAll(".past-sitting-card").length === n, expectedSittings);
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= 360));
      }

      // Switch to 時系列 view (7 chronological attempts).
      await dialog.getByRole("button", {name: "時系列", exact: true}).click();
      await page.waitForFunction(() => document.querySelectorAll(".past-history-card:not(.past-sitting-card)").length === 7);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= 360));

      await dialog.getByRole("button", {name: "閉じる", exact: true}).click();
      await dialog.waitFor({state: "detached"});
      assert.equal(externalRequests, 0);
      assert.deepEqual(errors, []);
      report.push({
        colorScheme,
        scrollWidth: listMetrics.scrollWidth,
        listMinBtnHeight: listMetrics.minBtnHeight,
        partialSummaryHeight: listMetrics.partialSummaryHeight,
        dialogMinBtnHeight: detailCheck.minBtnHeight,
        partialBadgeContrast: listMetrics.partialBadgeContrast,
        unattemptedContrast: listMetrics.unattemptedContrast,
        passContrast: listMetrics.passContrast,
        failContrast: listMetrics.failContrast,
        deltaContrast: listMetrics.deltaContrast,
      });
      await context.close();
    }

    // Enter from the course list, interrupt without answering, then discard only
    // after confirmation. All fixtures and writes are local and synthetic.
    const phone=await browser.newContext({viewport:{width:360,height:780},isMobile:true,hasTouch:true,
      colorScheme:"light",serviceWorkers:"block"});
    try {
      let blocked=0,errors=0;
      await phone.route("**/*", async route=>{
        const req=route.request(),url=new URL(req.url());
        if(url.origin!==origin){blocked++;return route.abort();}
        const h=new Headers(await req.allHeaders());h.set("cookie",ownerCookie);
        const r=await mf.dispatchFetch(req.url(),{headers:h,method:req.method(),body:req.postDataBuffer()||undefined,redirect:"manual"});
        const hh=Object.fromEntries(r.headers);
        for(const k of ["set-cookie","content-length","content-encoding","transfer-encoding","connection"])delete hh[k];
        await route.fulfill({status:r.status,headers:hh,body:Buffer.from(await r.arrayBuffer())});
      });
      const page=await phone.newPage();page.on("pageerror",()=>{errors++;});
      let lastId=null;
      page.on("response",async res=>{
        if(new URL(res.url()).pathname==="/api/start"&&res.status()===200)lastId=(await res.json()).id;
      });page.setDefaultTimeout(12000);
      const b=(name)=>page.getByRole("button",{name,exact:true});
      const start=async()=>{
        await page.locator(".picker .past-row-prog-val").first().waitFor();
        await page.locator(".picker details.past-partial-section summary").click();
        const card=page.locator(".past-partial-list .course-row").filter({hasText:"理論 2001年度"});
        await card.locator("button.primary").click();await b("開始する").click();
        await page.locator("article.practice-question").waitFor();
      };
      const leave=async()=>{await b("メニュー").click();await b("保存して中断").click();await b("保存して一覧へ").click();
        await page.locator(".picker .past-subject-summary").waitFor();};
      await page.goto(origin+"/");await start();
      const art=page.locator("article.practice-question");
      assert.equal(await art.locator(".question-meta").innerText(),"必須B · 5点");
      const visual=await art.innerText();
      assert.equal(visual.split("合成の比").length-1,1);
      assert(!/[★☆]|DB原典|旧形式・演習配点|\\frac/.test(visual));
      assert.equal(await art.locator("mfrac").count(),1);
      assert.equal(await art.locator("msqrt").count(),1);
      const adequate=await page.evaluate(()=>{
        const h=document.querySelector(".cbt-head");
        const nodes=[...h.querySelectorAll(".cbt-title,#remaining,.exam-menu,#unanswered,#save-status")].filter(e=>e.offsetWidth);
        const boxes=nodes.map(e=>e.getBoundingClientRect());
        return boxes.every((b,i)=>boxes.slice(i+1).every(c=>b.x>=c.right||b.y>=c.bottom||b.right<=c.x||b.bottom<=c.y))&&
          [...document.querySelectorAll("button")].filter(e=>e.offsetWidth).every(e=>e.getBoundingClientRect().height>=44)&&
          document.documentElement.scrollWidth===innerWidth;
      });assert(adequate,"Header controls at 360px, 44px targets");
      await b("見直し").click();assert.equal(await b("見直し").getAttribute("aria-pressed"),"true");
      await b("次へ").click();assert((await art.innerText()).includes("二つ目だけの問い方。"));
      await leave();
      const noResume=async()=>{
        assert.equal(await page.getByRole("heading",{name:"受験を再開"}).count(),0);
        assert.equal(await page.locator("details.empty-past-records").count(),0);
        assert.equal(await b("再開").count(),0);assert.equal(await b("中断記録を破棄").count(),0);
      };
      await noResume();const blankId=lastId;assert(blankId);
      await start();await art.locator('input[value="1"]').check();
      const answeredId=lastId;assert(!!answeredId&&blankId!==answeredId);
      await leave();await noResume();
      // Removing the public affordance must neither discard the row nor
      // silently change prior grades. Existing direct session API stays compatible.
      const stored=await db.prepare("SELECT id,result,answers,version FROM attempts WHERE id IN (?,?)")
        .bind(blankId,answeredId).all();
      assert.equal(stored.results.length,2);
      assert(stored.results.every(r=>r.result===null && r.version>=0));
      assert.deepEqual(JSON.parse(stored.results.find(r=>r.id===answeredId).answers),{"1.1":"1"});
      assert(await b("結果を表示").count()>0);
      assert.equal(blocked,0);assert.equal(errors,0);
      report.push({pastQuestionDisplay:"PASS",publishedResumeHidden:"PASS",untouchedHistory:"PASS",header360:"PASS",external:0});
    } finally {await phone.close();}


    // Synthetic historical lower-maximum edition. Add an independently identified
    // record after the complete existing browser regression; do not rewrite history.
    const beforeRows=await db.prepare("SELECT id,result,snapshot FROM attempts WHERE result IS NOT NULL ORDER BY rowid").all();
    const prior=await db.prepare("SELECT id,owner,nonce,plan,label,started,deadline FROM attempts WHERE label=? AND result IS NOT NULL ORDER BY rowid LIMIT 1").bind("理論 2024年度上期").first();
    assert(prior);
    const priorPlan=JSON.parse(prior.plan);
    priorPlan.maximum=50;priorPlan.archive="9".repeat(64);
    const result={score:45,maximum:50,unanswered:0};
    const snapshot={schema:1,subject:"theory",mode:"A",sitting:"theory:2024:first",score:45,maximum:50,finished:Math.floor(Date.now()/1000)+1,parts:Array.from({length:10},(_,i)=>({slot:(i+1)+".1",status:i<9?"correct":"wrong",points:5,earned:i<9?5:0}))};
    await db.prepare("INSERT INTO attempts(id,owner,nonce,intent,plan,label,started,deadline,result,snapshot) VALUES(?,?,?,?,?,?,?,?,?,?)")
      .bind(randomUUID(),prior.owner,randomUUID(),"{}",JSON.stringify(priorPlan),prior.label,prior.started,prior.deadline,JSON.stringify(result),JSON.stringify(snapshot)).run();
    const hist=await api("past-history");const st=hist.sittings.find(s=>s.sitting==="theory:2024:first");
    assert.equal(st.bestScore,45);assert.equal(st.maximum,50);assert.equal(st.latestDelta,null);assert(st.passed);
    const mixed=await browser.newContext({viewport:{width:360,height:780},isMobile:true,hasTouch:true,colorScheme:"light",serviceWorkers:"block"});
    try {
      let blocked=0;
      await mixed.route("**/*",async route=>{
        const req=route.request(),url=new URL(req.url());
        if(url.origin!==origin){blocked++;return route.abort();}
        const h=new Headers(await req.allHeaders());h.set("cookie",ownerCookie);
        const r=await mf.dispatchFetch(req.url(),{headers:h,method:req.method(),body:req.postDataBuffer()||undefined,redirect:"manual"});
        const hh=Object.fromEntries(r.headers);
        for(const k of ["set-cookie","content-length","content-encoding","transfer-encoding","connection"])delete hh[k];
        await route.fulfill({status:r.status,headers:hh,body:Buffer.from(await r.arrayBuffer())});
      });
      const page=await mixed.newPage();
      await page.goto(origin+"/");
      await page.getByRole("button",{name:"理論",exact:true}).click();
      const rr=page.locator(".course-row").filter({has:page.locator("strong",{hasText:"理論 2024年度上期"})});
      await rr.locator(".past-hero-score").waitFor();
      assert.equal(await rr.locator(".past-hero-score").innerText(),"45");
      assert.equal(await rr.locator(".past-hero-unit").innerText(),"/ 50点");
      assert.equal(await rr.locator(".past-delta-chip").innerText(),"満点が異なるため差分なし");
      assert((await rr.locator(".past-row-prog-val").innerText()).includes("85/100 → 45/50"));
      assert(await page.evaluate(()=>document.documentElement.scrollWidth===360));
      assert.equal(blocked,0);
      report.push({mixedMaximumVisible:"PASS",best:"45/50",noFalseFirst:true,external:blocked});
    }finally{await mixed.close();}
    const afterRows=await db.prepare("SELECT id,result,snapshot FROM attempts WHERE result IS NOT NULL AND id IN ("+beforeRows.results.map(()=>"?").join(",")+") ORDER BY rowid").bind(...beforeRows.results.map(x=>x.id)).all();
    assert.deepEqual(afterRows.results,beforeRows.results);
    assert(formalPage.includes("renderPastSubjectSummary") && formalPage.includes("renderPastSittingCard") && formalPage.includes("renderPastSittingGroups") && formalPage.includes("openPasskeyDialog") && formalCsp.includes("sha256-"));
    console.log(JSON.stringify({status: "PASS", viewport: "360x780", checks: report}));
  } finally {
    if (browser) await browser.close();
    await mf.dispose();
  }
}

await main();
