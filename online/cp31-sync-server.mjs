// Isolated Miniflare HTTP bridge for CP31 Chromium multi-context browser verification.
// Synthetic local fixture only. Never touches production bindings or remote traffic.
import {createServer} from "node:https";
import {createHash, randomBytes} from "node:crypto";
import {execFileSync} from "node:child_process";
import {mkdtempSync, readFileSync, rmSync} from "node:fs";
import {readFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join, resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {gzipSync} from "node:zlib";
import {privateRuntime, runtimeModules} from "./personal-test-runtime.mjs";
import {canonicalBytes} from "./contracts.mjs";

const root = fileURLToPath(new URL("./", import.meta.url));
const repoRoot = resolve(root, "..");
const sha256 = raw => createHash("sha256").update(raw).digest("hex");
const readOnline = name => readFile(new URL("./" + name, import.meta.url), "utf8");

function ephemeralTls() {
  const dir = mkdtempSync(join(tmpdir(), "cp31-tls-"));
  try {
    const keyPath = join(dir, "key.pem");
    const certPath = join(dir, "cert.pem");
    execFileSync("openssl", [
      "req", "-x509", "-newkey", "rsa:2048", "-nodes",
      "-keyout", keyPath, "-out", certPath, "-days", "1",
      "-subj", "/CN=127.0.0.1",
      "-addext", "subjectAltName=IP:127.0.0.1,DNS:localhost",
    ], {stdio: "pipe"});
    return {key: readFileSync(keyPath), cert: readFileSync(certPath)};
  } finally {
    rmSync(dir, {recursive: true, force: true});
  }
}

const [page, csp] = JSON.parse(execFileSync("python3", [
  "-c",
  "from denken3.personal_web import _page; import json; p,c=_page(public_online=True, unified_entry=True, production=True, retire_topic=True); print(json.dumps([p.decode(),c]))",
], {cwd: repoRoot, encoding: "utf8", maxBuffer: 8 * 1024 * 1024}));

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

function makePaper(tag) {
  return Array.from({length: 2}, (_, i) => ({
    number: String(i + 1),
    stem: `合成過去問 ${tag} 問${i + 1}`,
    figure: "",
    solution_figure: "",
    parts: [{
      number: "",
      prompt: `設問 ${i + 1}`,
      columns: [],
      points: 50,
      correct: 2,
      lines: [`合成解説 ${i + 1}`],
      rationales: ["r1", "r2", "r3", "r4", "r5"],
      formula: "",
      choices: Array.from({length: 5}, (_, j) => ({
        id: String(j + 1),
        text: `選択肢 ${j + 1}`,
        cells: [],
        math: "",
      })),
    }],
  }));
}

const rows1 = makePaper("2026-first");
const rows2 = makePaper("2025-second");
const papers = [
  {
    kind: "past", catalog, index: 10001, subject: "theory", year: 2026, term: "first",
    title: "理論 2026年度上期", numbers: ["1", "2"], choices: [], partCounts: [1, 1],
    maximum: 100, count: 2, listed: 2, graded: 2, seconds: 5400, optional: 0,
    sourceComplete: true, archive: store(gzipSync(canonicalBytes(rows1))),
  },
  {
    kind: "past", catalog, index: 10002, subject: "theory", year: 2025, term: "second",
    title: "理論 2025年度下期", numbers: ["1", "2"], choices: [], partCounts: [1, 1],
    maximum: 100, count: 2, listed: 2, graded: 2, seconds: 5400, optional: 0,
    sourceComplete: true, archive: store(gzipSync(canonicalBytes(rows2))),
  },
];

const productionModules = {
  "entry.mjs": `import {personalHandler, hasPrivateSession} from "./personal-entry.mjs";
import {unifiedHandler} from "./unified-entry.mjs";
import {publication} from "./publication.mjs";
export default unifiedHandler(
  personalHandler(${JSON.stringify(page)}, ${JSON.stringify(csp)}, {
    retireSource: false, retireAuthored: false,
    release: {...publication(${JSON.stringify(papers)}, undefined, []), retireTopic: true}
  }),
  hasPrivateSession, {retireTopic: true}
);`,
};
for (const name of [...runtimeModules, "unified-entry", "owner-past", "publication"]) {
  productionModules[name + ".mjs"] = await readOnline(name + ".mjs");
}

const app = await privateRuntime({pin: catalog, objects, productionModules});
const staleCode = randomBytes(32).toString("hex");

// Pre-seed 1 detached attempt on staleCode so Device A has detached data to rescue.
const staleCookie = `__Host-cbt_private=${app.sessionToken}; __Host-cbt_session=${staleCode}`;
const p0 = await (await app.request("/api/plans", {index: 10002, request: "stale-seed-plan-000001"}, {cookie: staleCookie})).json();
const s0 = await (await app.request("/api/start", {planId: p0.planId, request: "stale-seed-start-00001"}, {cookie: staleCookie})).json();
await app.request("/api/submit", {id: s0.id, answers: {"1.1": "1", "2.1": "1"}, selected: null, flags: [], write_version: s0.write_version}, {cookie: staleCookie});

const tls = ephemeralTls();
const server = createServer(tls, async (req, res) => {
  try {
    const chunks = [];
    for await (const c of req) chunks.push(c);
    const body = chunks.length ? Buffer.concat(chunks) : undefined;
    const headers = new Headers();
    for (const [k, v] of Object.entries(req.headers)) {
      if (v === undefined || k.toLowerCase() === "host") continue;
      if (k.toLowerCase() === "origin") headers.set("origin", app.origin);
      else headers.set(k, Array.isArray(v) ? v.join("; ") : v);
    }
    const wfRes = await app.instance.dispatchFetch(app.origin + req.url, {
      method: req.method,
      headers,
      body: ["GET", "HEAD"].includes(req.method) ? undefined : body,
      redirect: "manual",
    });
    const outHeaders = {};
    for (const [k, v] of wfRes.headers.entries()) {
      if (k.toLowerCase() === "set-cookie") continue;
      outHeaders[k] = v;
    }
    const setCookies = wfRes.headers.getSetCookie ? wfRes.headers.getSetCookie() : [];
    if (setCookies.length) outHeaders["set-cookie"] = setCookies;
    res.writeHead(wfRes.status, outHeaders);
    res.end(Buffer.from(await wfRes.arrayBuffer()));
  } catch (err) {
    res.writeHead(500, {"content-type": "text/plain"});
    res.end(String(err));
  }
});

server.listen(0, "127.0.0.1", () => {
  const {port} = server.address();
  console.log(JSON.stringify({
    port,
    loginPin: app.loginPin,
    sessionToken: app.sessionToken,
    history: app.history,
    staleCode,
    staleAttemptId: s0.id,
  }));
});

process.on("SIGTERM", async () => {
  server.close();
  await app.close();
  process.exit(0);
});
