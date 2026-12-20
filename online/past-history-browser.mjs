// Chromium 360x780 (AQUOS R6 portrait, white light mode) UI verification for
// "過去問そのまま" score history. Offline loopback + real Miniflare Worker.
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

function makePaperRows(tag, count, pointsEach = 10) {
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
      const answers = Object.fromEntries(Array.from({length: 10}, (_, i) => [`${i + 1}.1`, i < correct ? "1" : "2"]));
      await api("submit", {id: s.id, selected: null, answers, flags: [], write_version: s.write_version});
    };
    await submitPast(10001, 5); // Theory R6上: 50
    await submitPast(10003, 4); // Law R3: 40
    await submitPast(10001, 8); // Theory R6上: 80 (+30)
    await submitPast(10002, 6); // Power R5下: 60
    await submitPast(10001, 7); // Theory R6上: 70 (-10)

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
      const openBtn = page.getByRole("button", {name: "点数履歴", exact: true});
      await openBtn.waitFor({state: "visible"});

      // Verify home/past picker metrics before opening history.
      const pickerMetrics = await page.evaluate(() => {
        const btn = document.querySelector(".past-history-open");
        const rect = btn.getBoundingClientRect();
        const cs = getComputedStyle(btn);
        return {
          scrollWidth: document.documentElement.scrollWidth,
          bodyBg: getComputedStyle(document.body).backgroundColor,
          btnHeight: rect.height,
          touchAction: cs.touchAction,
        };
      });
      assert.equal(pickerMetrics.scrollWidth, 360, "picker overflow");
      assert.equal(pickerMetrics.bodyBg, "rgb(255, 255, 255)", "white background");
      assert(pickerMetrics.btnHeight >= 44, `open button height ${pickerMetrics.btnHeight} < 44`);
      assert.equal(pickerMetrics.touchAction, "manipulation");

      // 1-tap open 点数履歴.
      await openBtn.click();
      const dialog = page.locator("dialog.past-history-dialog");
      await dialog.waitFor({state: "visible"});
      await page.locator(".past-history-card").first().waitFor({state: "visible"});

      const uiCheck = await page.evaluate(() => {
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
        const dlg = document.querySelector("dialog.past-history-dialog");
        const inner = dlg.querySelector(".dialog-inner");
        const buttons = [...dlg.querySelectorAll("button")];
        const minBtnHeight = Math.min(...buttons.map(b => b.getBoundingClientRect().height));
        const allManipulation = buttons.every(b => getComputedStyle(b).touchAction === "manipulation");
        const activeFilter = dlg.querySelector(".past-history-filters button[aria-pressed='true']");
        const inactiveFilter = dlg.querySelector(".past-history-filters button[aria-pressed='false']");
        const passBadge = dlg.querySelector(".past-badge-pass");
        const failBadge = dlg.querySelector(".past-badge-fail");
        const titles = [...dlg.querySelectorAll(".past-card-title")].map(n => n.textContent);
        const cardsText = [...dlg.querySelectorAll(".past-history-card")].map(n => n.textContent);
        return {
          docScrollWidth: document.documentElement.scrollWidth,
          dlgScrollWidth: dlg.scrollWidth,
          dlgClientWidth: dlg.clientWidth,
          innerScrollWidth: inner.scrollWidth,
          innerClientWidth: inner.clientWidth,
          dlgBg: getComputedStyle(dlg).backgroundColor,
          minBtnHeight,
          allManipulation,
          activeContrast: contrast(getComputedStyle(activeFilter).color, getComputedStyle(activeFilter).backgroundColor),
          inactiveContrast: contrast(getComputedStyle(inactiveFilter).color, getComputedStyle(inactiveFilter).backgroundColor),
          passContrast: contrast(getComputedStyle(passBadge).color, getComputedStyle(passBadge).backgroundColor),
          failContrast: contrast(getComputedStyle(failBadge).color, getComputedStyle(failBadge).backgroundColor),
          titles,
          cardsText,
        };
      });

      assert(uiCheck.docScrollWidth <= 360, `doc overflow ${uiCheck.docScrollWidth}`);
      assert(uiCheck.dlgScrollWidth <= uiCheck.dlgClientWidth + 1, `dialog overflow ${uiCheck.dlgScrollWidth}>${uiCheck.dlgClientWidth}`);
      assert(uiCheck.innerScrollWidth <= uiCheck.innerClientWidth + 1, `inner overflow ${uiCheck.innerScrollWidth}>${uiCheck.innerClientWidth}`);
      assert.equal(uiCheck.dlgBg, "rgb(255, 255, 255)");
      assert(uiCheck.minBtnHeight >= 44, `min button height ${uiCheck.minBtnHeight} < 44`);
      assert.equal(uiCheck.allManipulation, true, "all buttons must use touch-action: manipulation");
      assert(uiCheck.activeContrast >= 7.0, `activeContrast=${uiCheck.activeContrast}`);
      assert(uiCheck.inactiveContrast >= 7.0, `inactiveContrast=${uiCheck.inactiveContrast}`);
      assert(uiCheck.passContrast >= 7.0, `passContrast=${uiCheck.passContrast}`);
      assert(uiCheck.failContrast >= 7.0, `failContrast=${uiCheck.failContrast}`);
      assert.deepEqual(uiCheck.titles, ["理論 R6上", "電力 R5下", "理論 R6上", "法規 R3", "理論 R6上"]);
      assert(uiCheck.cardsText[0].includes("JST") && uiCheck.cardsText[0].includes("70 / 100点") &&
        uiCheck.cardsText[0].includes("正答 7/10問（70.0%）") && uiCheck.cardsText[0].includes("合格ライン") &&
        uiCheck.cardsText[0].includes("3回目（計3回）") && uiCheck.cardsText[0].includes("最高 80点") &&
        uiCheck.cardsText[0].includes("前回比 -10点"));
      assert(uiCheck.cardsText[2].includes("前回比 +30点"));
      assert(uiCheck.cardsText[3].includes("60点未満"));
      assert(uiCheck.cardsText[4].includes("前回比 初回"));

      // Filter buttons: 理論 -> 3, 電力 -> 1, 法規 -> 1, すべて -> 5.
      for (const [label, expectedCount] of [["理論", 3], ["電力", 1], ["法規", 1], ["すべて", 5]]) {
        await dialog.getByRole("button", {name: label, exact: true}).click();
        await page.waitForFunction(n => document.querySelectorAll(".past-history-card").length === n, expectedCount);
        const sw = await page.evaluate(() => document.documentElement.scrollWidth);
        assert(sw <= 360, `overflow after filter ${label}: ${sw}`);
      }

      await dialog.getByRole("button", {name: "閉じる", exact: true}).click();
      await dialog.waitFor({state: "detached"});
      assert.equal(externalRequests, 0);
      assert.deepEqual(errors, []);
      report.push({
        colorScheme,
        scrollWidth: uiCheck.docScrollWidth,
        minBtnHeight: uiCheck.minBtnHeight,
        activeContrast: uiCheck.activeContrast,
        passContrast: uiCheck.passContrast,
        failContrast: uiCheck.failContrast,
      });
      await context.close();
    }

    // Also smoke-verify the formal owner shell (/mock -> studyPastArchive -> 点数履歴).
    assert(formalPage.includes("openPastScoreHistory") && formalCsp.includes("sha256-"));
    console.log(JSON.stringify({status: "PASS", viewport: "360x780", checks: report}));
  } finally {
    if (browser) await browser.close();
    await mf.dispose();
  }
}

await main();
