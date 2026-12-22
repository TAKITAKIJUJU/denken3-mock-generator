import {migrateLocalPinLimit,pinFixture,sessionToken} from "./owner-auth-fixture.mjs";
// Chromium 360x780 E2E verification for WebAuthn passkey registration & login
// using CDP Virtual Authenticator and real Miniflare Worker (separate DB + PASSKEY_DB).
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

function buildPage() {
  const expr = "from denken3.personal_web import _page; import json; p,c=_page(public_online=True, unified_entry=True, production=True); print(json.dumps([p.decode(),c]))";
  return JSON.parse(execFileSync(python, ["-c", expr], {cwd: repoRoot, encoding: "utf8"}));
}

function makePaperRows(tag, count = 18) {
  return Array.from({length: count}, (_, i) => ({
    number: String(i + 1),
    stem: `合成過去問 ${tag} ${i + 1}`,
    figure: "",
    solution_figure: "",
    parts: [{
      number: "",
      prompt: "合成設問",
      points: 5,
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
  const [pageHtml, pageCsp] = buildPage();
  const bytes = new Map();
  const store = buf => { const k = sha(buf); bytes.set(k, buf); return k; };
  const catalog = store(canonicalBytes({
    schema: 2, personal: {purpose: "denken3-owner-only-v1"},
    members: {}, pools: [], enemies: [], retained: [], courses: [],
  }));
  const rows = makePaperRows("theory-2024", 18);
  const papers = [{
    kind: "past", catalog, index: 10001, subject: "theory", year: 2024, term: "first",
    title: "理論 2024年度上期", numbers: rows.map(r => r.number), choices: [],
    partCounts: rows.map(() => 1), maximum: 90, count: 18, listed: 18, graded: 18,
    seconds: 5400, optional: 0, archive: store(gzipSync(canonicalBytes(rows))),
  }];

  const modNames = [...runtimeModules, "guest-entry", "unified-entry", "owner-past", "publication"];
  const moduleData = new Map(await Promise.all(modNames.map(async n => [n, await read(n + ".mjs")])));
  const entry = `import {guestHandler} from "./guest-entry.mjs";
import {hasPrivateSession} from "./personal-entry.mjs";
import {unifiedHandler} from "./unified-entry.mjs";
import {publication} from "./publication.mjs";
export default unifiedHandler(guestHandler(${JSON.stringify(pageHtml)}, ${JSON.stringify(pageCsp)}, {
  retireSource: false, retireAuthored: false, formalModes: false,
  release: publication(${JSON.stringify(papers)}, undefined, [])
}), hasPrivateSession, {formalModes: false, ownerFormalOnly: false});`;

  const key = secret();
  const historyKey = secret();
  const pinAuth = pinFixture();

  const mf = new Miniflare({
    cf: false,
    compatibilityDate: "2026-07-30",
    modulesRoot: root,
    modules: [
      {type: "ESModule", path: resolve(root, "entry.mjs"), contents: entry},
      ...modNames.map(n => ({type: "ESModule", path: resolve(root, n + ".mjs"), contents: moduleData.get(n)})),
    ],
    bindings: {
      HOST: "cbt.tshr-admin.com",
      CATALOG: catalog,
      PERSONAL_KEY: key,
      PERSONAL_HISTORY_KEY: historyKey,
      PERSONAL_OWNER: "yes",
      ...pinAuth.bindings,
    },
    d1Databases: {DB: "pk-ui-history", PASSKEY_DB: "pk-ui-passkeys"},
    r2Buckets: {BANK: "pk-ui-bank"},
    ratelimits: {
      API_LIMIT: {simple: {limit: 800, period: 60}, namespace_id: "99297301"},
      START_LIMIT: {simple: {limit: 800, period: 60}, namespace_id: "99297302"},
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
    const passkeyDb = await migrateLocalPinLimit(mf);
    const pkSql = await read("passkey-migrations/0001_passkeys.sql");
    await passkeyDb.batch(pkSql.split(/;(?!\s*END;)/).map(s => s.trim()).filter(Boolean).map(s => passkeyDb.prepare(s)));

    const bucket = await mf.getR2Bucket("BANK");
    for (const [k, b] of bytes) await bucket.put("cbt/v1/" + k, b);

    // Seed one attempt for the shared owner history.
    const ownerCookie = "__Host-cbt_private=" + await sessionToken(key);
    const api = async (path, doc = null) => {
      const res = await mf.dispatchFetch(origin + "/api/" + path, {
        method: doc ? "POST" : "GET",
        headers: {Cookie: ownerCookie, ...(doc ? {Origin: origin, "Content-Type": "application/json"} : {})},
        ...(doc ? {body: JSON.stringify(doc)} : {}),
      });
      assert.equal(res.status, 200, path);
      return res.json();
    };
    const p = await api("plans", {index: 10001, ...rn()});
    const s = await api("start", {planId: p.planId, ...rn()});
    const answers = Object.fromEntries(Array.from({length: 18}, (_, i) => [`${i + 1}.1`, i < 14 ? "1" : "2"]));
    await api("submit", {id: s.id, selected: null, answers, flags: [], write_version: s.write_version});

    browser = await chromium.launch({
      executablePath: chromiumPath,
      args: ["--host-resolver-rules=MAP * ~NOTFOUND"],
    });
    const context = await browser.newContext({viewport: {width: 360, height: 780}, colorScheme: "dark"});
    const page = await context.newPage();
    const cdp = await context.newCDPSession(page);
    await cdp.send("WebAuthn.enable");
    await cdp.send("WebAuthn.addVirtualAuthenticator", {
      options: {
        protocol: "ctap2",
        transport: "internal",
        hasResidentKey: true,
        hasUserVerification: true,
        isUserVerified: true,
        automaticPresenceSimulation: true,
      },
    });

    // In-memory cookie jar keyed by cookie name so we test real Set-Cookie handoff on Chromium.
    const jar = new Map();
    const errors = [];
    page.on("pageerror", e => errors.push(String(e)));
    const recordCookies = res => {
      const setCookies = typeof res.headers.getSetCookie === "function"
        ? res.headers.getSetCookie()
        : (res.headers.get("set-cookie") ? [res.headers.get("set-cookie")] : []);
      for (const sc of setCookies) {
        const pair = sc.split(";")[0];
        const eq = pair.indexOf("=");
        if (eq > 0) jar.set(pair.slice(0, eq).trim(), pair.slice(eq + 1).trim());
      }
    };
    await page.route("**/*", async route => {
      const req = route.request();
      if (!req.url().startsWith(origin)) return route.abort();
      const buildHeaders = base => {
        const h = new Headers(base);
        if (jar.size) h.set("cookie", [...jar.entries()].map(([k, v]) => `${k}=${v}`).join("; "));
        return h;
      };
      const body = req.postDataBuffer();
      let res = await mf.dispatchFetch(req.url(), {
        method: req.method(), headers: buildHeaders(req.headers()), body: body ?? undefined, redirect: "manual",
      });
      recordCookies(res);
      if ([301, 302, 303, 307, 308].includes(res.status) && req.isNavigationRequest()) {
        const loc = res.headers.get("location");
        if (loc) {
          const nextUrl = new URL(loc, req.url()).toString();
          res = await mf.dispatchFetch(nextUrl, {
            method: "GET", headers: buildHeaders({}), redirect: "manual",
          });
          recordCookies(res);
        }
      }
      const outHeaders = Object.fromEntries(res.headers.entries());
      delete outHeaders["set-cookie"];
      await route.fulfill({
        status: res.status,
        headers: outHeaders,
        body: Buffer.from(await res.arrayBuffer()),
      });
    });

    // 1. Visit login screen unauthenticated (OS dark mode must still force white bg).
    await page.goto(origin + "/private-login");
    await page.locator("#passkey-login-btn").waitFor({state: "visible"});
    const loginMetrics = await page.evaluate(() => {
      const buttons = [...document.querySelectorAll("button")].filter(b => !b.hidden);
      return {
        scrollWidth: document.documentElement.scrollWidth,
        bodyBg: getComputedStyle(document.body).backgroundColor,
        bodyText: document.body.innerText,
        minBtnHeight: Math.min(...buttons.map(b => b.getBoundingClientRect().height)),
      };
    });
    assert.equal(loginMetrics.scrollWidth, 360);
    assert.equal(loginMetrics.bodyBg, "rgb(255, 255, 255)");
    assert(loginMetrics.minBtnHeight >= 44, `login minBtnHeight=${loginMetrics.minBtnHeight}`);
    assert(!/[★☆🏆🎯🔥]/.test(loginMetrics.bodyText));

    // 2. Log in via PIN before enrolling this authenticator.
    const submitPin = async pin => {
      await page.fill("#private", pin);
      const navigation = page.waitForNavigation({waitUntil:"domcontentloaded"});
      await page.getByRole("button", {name: "PINでログイン", exact:true}).click();
      return (await navigation).status();
    };
    assert.equal(await submitPin(pinAuth.pin), 200);
    await page.getByRole("button", {name: "パスキー管理"}).waitFor({state: "visible"});

    // 3. Open パスキー管理 dialog and register a passkey using WebAuthn virtual authenticator.
    await page.getByRole("button", {name: "パスキー管理"}).click();
    const dlg = page.locator("dialog.passkey-dialog");
    await dlg.waitFor({state: "visible"});
    await page.waitForFunction(() => document.querySelector(".passkey-status")?.textContent.includes("登録済みのパスキーはまだありません"));
    const dlgMetrics = await page.evaluate(() => {
      const d = document.querySelector("dialog.passkey-dialog");
      const btns = [...d.querySelectorAll("button")].filter(b => !b.hidden && b.offsetParent !== null);
      return {
        scrollWidth: document.documentElement.scrollWidth,
        dlgOverflow: d.scrollWidth - d.clientWidth,
        dlgBg: getComputedStyle(d).backgroundColor,
        minBtnHeight: Math.min(...btns.map(b => b.getBoundingClientRect().height)),
      };
    });
    assert(dlgMetrics.scrollWidth <= 360 && dlgMetrics.dlgOverflow <= 1);
    assert.equal(dlgMetrics.dlgBg, "rgb(255, 255, 255)");
    assert(dlgMetrics.minBtnHeight >= 44, `dialog minBtnHeight=${dlgMetrics.minBtnHeight}`);

    await page.fill("#passkey-label-input", "AQUOS R6");
    await dlg.getByRole("button", {name: "この端末のパスキーを登録"}).click();
    await page.waitForFunction(() => document.querySelector(".passkey-row-title")?.textContent === "AQUOS R6");

    // Verify PASSKEY_DB has 1 row and learning history DB has 0 passkey tables.
    const pkCount = await passkeyDb.prepare("SELECT COUNT(*) AS n FROM passkey_credentials").first();
    assert.equal(pkCount.n, 1);
    const dbLeak = await db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'passkey_%'").all();
    assert.equal(dbLeak.results.length, 0);

    // 4. Confirm the lock also rejects the right PIN, while passkey sign-in
    // remains available from the same locked login page.
    jar.clear();
    await page.goto(origin + "/private-login");
    for (let attempt=0; attempt<5; attempt++) assert.equal(await submitPin(pinAuth.wrongPin), 401);
    assert.equal(await submitPin(pinAuth.pin), 429);
    assert(!jar.has("__Host-cbt_private"));
    await page.getByRole("alert").filter({hasText:"一時停止中"}).waitFor();
    await page.locator("#passkey-login-btn").waitFor({state: "visible"});
    await page.getByRole("button", {name: "パスキーでログイン"}).click();
    await page.locator(".past-row-prog-val").first().waitFor({state: "visible"});

    // Verify session landed on the shared owner PERSONAL_HISTORY_KEY and sees 70/90 attempt!
    assert.equal(jar.get("__Host-cbt_session"), historyKey);
    const progText = await page.locator(".past-row-prog-val").first().textContent();
    assert.equal(progText, "70点");
    assert.deepEqual(errors, []);

    console.log(JSON.stringify({
      status: "PASS",
      viewport: "360x780",
      loginMetrics: {scrollWidth: loginMetrics.scrollWidth, bodyBg: loginMetrics.bodyBg, minBtnHeight: loginMetrics.minBtnHeight},
      dlgMetrics,
      pinLogin: true,
      pinFailuresBeforeLock: 5,
      passkeyDbCredentials: pkCount.n,
      historySharedProgression: progText,
    }));
    await context.close();
  } finally {
    if (browser) await browser.close();
    await mf.dispose();
  }
}

await main();
