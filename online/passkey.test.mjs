import {sessionToken} from "./owner-auth-fixture.mjs";
// Unit + Miniflare integration tests for WebAuthn passkey registration/login
// using a dedicated PASSKEY_DB D1 binding separated from DB (learning history).
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFile,readdir} from "node:fs/promises";
import {fileURLToPath} from "node:url";
import {resolve} from "node:path";
import {createHash,randomBytes,randomUUID} from "node:crypto";
import {Miniflare} from "miniflare";
import {canonicalBytes} from "./contracts.mjs";
import {
  coseToSpki,decodeBase64Url,decodeCbor,derToP1363,encodeBase64Url,parseAuthData,verifyClientData,
} from "./passkey.mjs";
import {runtimeModules} from "./personal-test-runtime.mjs";

const u = new URL("./", import.meta.url);
const root = fileURLToPath(u);
const host = "cbt.tshr-admin.com";
const origin = "https://" + host;
const shaBytes = x => new Uint8Array(createHash("sha256").update(x).digest());
const shaHex = x => createHash("sha256").update(x).digest("hex");
const secret = () => randomBytes(32).toString("hex");
const read = p => readFile(new URL(p, u), "utf8");

function concat(...parts) {
  const len = parts.reduce((a, p) => a + p.length, 0);
  const out = new Uint8Array(len);
  let off = 0;
  for (const p of parts) { out.set(p, off); off += p.length; }
  return out;
}

function uint16BE(n) {
  return new Uint8Array([(n >> 8) & 0xff, n & 0xff]);
}

function uint32BE(n) {
  return new Uint8Array([(n >>> 24) & 0xff, (n >>> 16) & 0xff, (n >>> 8) & 0xff, n & 0xff]);
}

// Minimal CBOR encoder for test fixtures (attestationObject and COSE keys).
function encodeCbor(val) {
  const head = (major, n) => {
    if (n < 24) return new Uint8Array([(major << 5) | n]);
    if (n < 0x100) return new Uint8Array([(major << 5) | 24, n]);
    if (n < 0x10000) return new Uint8Array([(major << 5) | 25, n >> 8, n & 0xff]);
    return concat(new Uint8Array([(major << 5) | 26]), uint32BE(n));
  };
  if (typeof val === "number") {
    return val >= 0 ? head(0, val) : head(1, -1 - val);
  }
  if (val instanceof Uint8Array) {
    return concat(head(2, val.length), val);
  }
  if (typeof val === "string") {
    const b = new TextEncoder().encode(val);
    return concat(head(3, b.length), b);
  }
  if (val instanceof Map) {
    const chunks = [head(5, val.size)];
    for (const [k, v] of val.entries()) chunks.push(encodeCbor(k), encodeCbor(v));
    return concat(...chunks);
  }
  throw new Error("unsupported test CBOR value");
}

function p1363ToDer(sig) {
  const toInt = part => {
    let s = 0;
    while (s < part.length - 1 && part[s] === 0) s++;
    let v = part.subarray(s);
    if (v[0] & 0x80) v = concat(new Uint8Array([0]), v);
    return concat(new Uint8Array([0x02, v.length]), v);
  };
  const r = toInt(sig.subarray(0, 32));
  const s = toInt(sig.subarray(32, 64));
  return concat(new Uint8Array([0x30, r.length + s.length]), r, s);
}

async function generateSyntheticPasskey(rpId = host) {
  const pair = await crypto.subtle.generateKey({name: "ECDSA", namedCurve: "P-256"}, true, ["sign", "verify"]);
  const jwk = await crypto.subtle.exportKey("jwk", pair.publicKey);
  const x = decodeBase64Url(jwk.x);
  const y = decodeBase64Url(jwk.y);
  const coseKey = new Map([[1, 2], [3, -7], [-1, 1], [-2, x], [-3, y]]);
  const credId = new Uint8Array(randomBytes(32));
  const buildAttestation = ({targetRpId = rpId, flags = 0x45, signCount = 1} = {}) => {
    const authData = concat(
      shaBytes(targetRpId),
      new Uint8Array([flags]),
      uint32BE(signCount),
      new Uint8Array(16),
      uint16BE(credId.length),
      credId,
      encodeCbor(coseKey),
    );
    return encodeBase64Url(encodeCbor(new Map([["fmt", "none"], ["attStmt", new Map()], ["authData", authData]])));
  };
  const signAssertion = async (challenge, {targetOrigin = origin, targetRpId = rpId, flags = 0x05, signCount = 2} = {}) => {
    const clientDataBytes = new TextEncoder().encode(JSON.stringify({
      type: "webauthn.get",
      challenge,
      origin: targetOrigin,
      crossOrigin: false,
    }));
    const authData = concat(shaBytes(targetRpId), new Uint8Array([flags]), uint32BE(signCount));
    const signedData = concat(authData, shaBytes(clientDataBytes));
    const rawSig = new Uint8Array(await crypto.subtle.sign({name: "ECDSA", hash: "SHA-256"}, pair.privateKey, signedData));
    return {
      clientDataJSON: encodeBase64Url(clientDataBytes),
      authenticatorData: encodeBase64Url(authData),
      signature: encodeBase64Url(p1363ToDer(rawSig)),
      userHandle: null,
    };
  };
  return {credId, credIdB64: encodeBase64Url(credId), coseKey, buildAttestation, signAssertion};
}

function getSetCookies(res) {
  if (typeof res.headers.getSetCookie === "function") return res.headers.getSetCookie();
  const single = res.headers.get("set-cookie");
  return single ? [single] : [];
}

function cookiePair(setCookies, name) {
  const found = setCookies.find(c => c.startsWith(name + "="));
  assert(found, `missing cookie ${name} in ${JSON.stringify(setCookies)}`);
  return found.split(";")[0];
}

test("passkey unit helpers: CBOR, COSE P-256, DER-to-P1363, authData, clientData checks", async () => {
  const pk = await generateSyntheticPasskey();
  const {spki, alg} = coseToSpki(pk.coseKey);
  assert.equal(alg, -7);
  assert.equal(spki.length, 91);
  const imported = await crypto.subtle.importKey("spki", spki, {name: "ECDSA", namedCurve: "P-256"}, false, ["verify"]);
  assert(imported);

  const cborBytes = encodeCbor(new Map([["a", -7], ["b", new Uint8Array([1, 2, 3])], ["c", "hello"]]));
  const decoded = decodeCbor(cborBytes).value;
  assert.equal(decoded.get("a"), -7);
  assert.deepEqual(decoded.get("b"), new Uint8Array([1, 2, 3]));
  assert.equal(decoded.get("c"), "hello");
  assert.throws(() => decodeCbor(concat(cborBytes, new Uint8Array([0]))));

  const att = decodeBase64Url(pk.buildAttestation());
  const attObj = decodeCbor(att).value;
  const parsed = await parseAuthData(attObj.get("authData"), host, {requireAttested: true});
  assert.equal(parsed.up, true);
  assert.equal(parsed.uv, true);
  assert.equal(parsed.at, true);
  await assert.rejects(() => parseAuthData(attObj.get("authData"), "wrong.example", {requireAttested: true}));
  const noUv = decodeCbor(decodeBase64Url(pk.buildAttestation({flags: 0x41}))).value;
  await assert.rejects(() => parseAuthData(noUv.get("authData"), host, {requireAttested: true}));

  const sig = new Uint8Array(64);
  sig[0] = 0x80; sig[31] = 0x05; sig[32] = 0x01; sig[63] = 0x7f;
  assert.deepEqual(derToP1363(p1363ToDer(sig), 32), sig);

  const cdBytes = new TextEncoder().encode(JSON.stringify({type: "webauthn.get", challenge: "abcDEF_123456789012345", origin}));
  assert.equal(verifyClientData(cdBytes, "webauthn.get", origin).challenge, "abcDEF_123456789012345");
  assert.throws(() => verifyClientData(cdBytes, "webauthn.create", origin));
  assert.throws(() => verifyClientData(cdBytes, "webauthn.get", "https://evil.example"));
});

test("Miniflare passkey flow: dedicated PASSKEY_DB isolation, unauth rejection, replay rejection, origin/rpId checks, and shared PERSONAL_HISTORY_KEY landing", {timeout: 90000}, async t => {
  const catalogObj = {
    schema: 2, personal: {purpose: "denken3-owner-only-v1"},
    members: {}, pools: [], enemies: [], retained: [], courses: [],
  };
  const catalogBytes = canonicalBytes(catalogObj);
  const catalog = shaHex(catalogBytes);

  const h = "1".repeat(64);
  const rules = JSON.parse(await read("theory-shape.json"));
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
  const guestPin = shaHex(guestBytes);

  const modNames = [...runtimeModules, "guest-entry", "unified-entry", "integrated-entry", "owner-past", "publication"];
  const moduleData = new Map(await Promise.all(modNames.map(async n => [n, await read(n + ".mjs")])));
  const entryCode = `import {integratedHandler} from "./integrated-entry.mjs";
import {publication} from "./publication.mjs";
export default integratedHandler({
  page: '<html lang="ja">GUEST</html>',
  ownerPage: '<html lang="ja">OWNER</html>',
  csp: "",
  ownerCsp: "",
  release: publication([], undefined, [])
});`;

  const key = secret();
  const historyKey = secret();
  const ownerCookie = "__Host-cbt_private=" + await sessionToken(key);

  const baseBindings = {
    HOST: host,
    CATALOG: catalog,
    PERSONAL_KEY: key,
    PERSONAL_HISTORY_KEY: historyKey,
    PERSONAL_OWNER: "yes",
    GUEST_READY: "yes",
    GUEST_CATALOG: guestPin,
  };
  const makeOpts = (withPasskeyDb = true) => ({
    cf: false,
    compatibilityDate: "2026-07-30",
    modulesRoot: root,
    modules: [
      {type: "ESModule", path: resolve(root, "entry.mjs"), contents: entryCode},
      ...modNames.map(n => ({type: "ESModule", path: resolve(root, n + ".mjs"), contents: moduleData.get(n)})),
    ],
    bindings: baseBindings,
    d1Databases: {
      DB: "passkey-test-history",
      GUEST_DB: "passkey-test-guest",
      ...(withPasskeyDb ? {PASSKEY_DB: "passkey-test-auth"} : {}),
    },
    r2Buckets: {BANK: "passkey-test-bank", GUEST_BANK: "passkey-test-guest-bank"},
    ratelimits: Object.fromEntries(
      ["API_LIMIT", "START_LIMIT", "GUEST_API_LIMIT", "GUEST_START_LIMIT", "GUEST_TOTAL_LIMIT"]
        .map((n, i) => [n, {simple: {limit: 800, period: 60}, namespace_id: String(99296201 + i)}])
    ),
    outboundService: () => { throw Error("unexpected egress"); },
  });

  const mf = new Miniflare(makeOpts(false));
  t.after(() => mf.dispose());

  // Apply existing migrations to DB/GUEST_DB ONLY.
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
  await (await mf.getR2Bucket("BANK")).put("cbt/v1/" + catalog, catalogBytes);
  await (await mf.getR2Bucket("GUEST_BANK")).put("cbt/v1/" + guestPin, guestBytes);

  const send = (path, doc = null, {method = doc ? "POST" : "GET", cookie = "", from = origin, extra = {}} = {}) =>
    mf.dispatchFetch(origin + path, {
      method,
      headers: {
        ...(cookie ? {Cookie: cookie} : {}),
        ...(doc ? {Origin: from, "Content-Type": "application/json"} : {}),
        ...extra,
      },
      ...(doc ? {body: JSON.stringify(doc)} : {}),
    });

  // 1. When PASSKEY_DB is unbound, passkey endpoints fail closed (503 / configured:false),
  //    while the existing login HTML and script remain accessible.
  const loginRes = await send("/private-login");
  assert.equal(loginRes.status, 200);
  const loginHtml = await loginRes.text();
  assert(loginHtml.includes("パスキーでログイン") && loginHtml.includes('src="/passkey/login.js"'));
  assert(loginHtml.includes("color-scheme:only light") && loginHtml.includes("background:#fff"));
  assert(loginRes.headers.get("content-security-policy").includes("script-src 'self'"));
  assert.equal((await send("/passkey/login.js")).status, 200);
  const uncfg = await (await send("/passkey/credentials", null, {cookie: ownerCookie})).json();
  assert.equal(uncfg.configured, false);
  assert.equal((await send("/passkey/register/options", {}, {cookie: ownerCookie})).status, 503);
  assert.equal((await send("/passkey/login/options", {})).status, 503);

  // 2. Bind dedicated PASSKEY_DB and apply ONLY passkey-migrations/0001_passkeys.sql.
  await mf.setOptions(makeOpts(true));
  const passkeyDb = await mf.getD1Database("PASSKEY_DB");
  const pkSql = await read("passkey-migrations/0001_passkeys.sql");
  await passkeyDb.batch(pkSql.split(/;(?!\s*END;)/).map(s => s.trim()).filter(Boolean).map(s => passkeyDb.prepare(s)));

  // Verify physical separation: history DB must NOT contain passkey tables.
  const histDb = await mf.getD1Database("DB");
  const histTables = await histDb.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'passkey_%'").all();
  assert.equal(histTables.results.length, 0);

  // 3. Unauthenticated registration & management MUST be rejected with 401.
  assert.equal((await send("/passkey/register/options", {})).status, 401);
  assert.equal((await send("/passkey/register/verify", {})).status, 401);
  assert.equal((await send("/passkey/credentials")).status, 401);
  assert.equal((await send("/passkey/credentials/delete", {id: "aaaaaaaaaaaaaaaa"})).status, 401);
  // Cross-origin MUST be rejected with 403.
  assert.equal((await send("/passkey/register/options", {}, {cookie: ownerCookie, from: "https://evil.example"})).status, 403);
  assert.equal((await send("/passkey/login/options", {}, {from: "https://evil.example"})).status, 403);

  // 4. Register a real ES256 passkey while authenticated.
  const pk = await generateSyntheticPasskey();
  const regOptRes = await send("/passkey/register/options", {}, {cookie: ownerCookie});
  assert.equal(regOptRes.status, 200);
  const regOpt = await regOptRes.json();
  assert.equal(regOpt.publicKey.rp.id, host);
  assert.equal(regOpt.publicKey.authenticatorSelection.userVerification, "required");
  assert.equal(regOpt.publicKey.authenticatorSelection.residentKey, "required");

  const makeRegPayload = (challengeId, challenge, attOpts = {}) => ({
    challengeId,
    label: "AQUOS R6",
    id: pk.credIdB64,
    rawId: pk.credIdB64,
    type: "public-key",
    response: {
      clientDataJSON: encodeBase64Url(new TextEncoder().encode(JSON.stringify({
        type: "webauthn.create",
        challenge,
        origin: attOpts.origin ?? origin,
        crossOrigin: false,
      }))),
      attestationObject: pk.buildAttestation(attOpts),
      transports: ["internal"],
    },
  });

  // Wrong origin MUST be rejected and NOT store credential.
  assert.equal((await send("/passkey/register/verify", makeRegPayload(regOpt.challengeId, regOpt.publicKey.challenge, {origin: "https://evil.example"}), {cookie: ownerCookie})).status, 400);

  // Fresh options for rpId mismatch rejection.
  const regOpt2 = await (await send("/passkey/register/options", {}, {cookie: ownerCookie})).json();
  assert.equal((await send("/passkey/register/verify", makeRegPayload(regOpt2.challengeId, regOpt2.publicKey.challenge, {targetRpId: "wrong.example"}), {cookie: ownerCookie})).status, 400);

  // Valid registration succeeds.
  const regOpt3 = await (await send("/passkey/register/options", {}, {cookie: ownerCookie})).json();
  const regPayload = makeRegPayload(regOpt3.challengeId, regOpt3.publicKey.challenge, {signCount: 1});
  const regRes = await send("/passkey/register/verify", regPayload, {cookie: ownerCookie});
  assert.equal(regRes.status, 200);
  assert.equal((await regRes.json()).label, "AQUOS R6");

  // Replaying the same registration challenge MUST fail (400).
  assert.equal((await send("/passkey/register/verify", regPayload, {cookie: ownerCookie})).status, 400);

  // Verify credential is stored in PASSKEY_DB and visible via /passkey/credentials.
  const listRes = await (await send("/passkey/credentials", null, {cookie: ownerCookie})).json();
  assert.equal(listRes.configured, true);
  assert.equal(listRes.credentials.length, 1);
  assert.equal(listRes.credentials[0].label, "AQUOS R6");

  // 5. Seed a synthetic attempt under the owner's shared PERSONAL_HISTORY_KEY to verify cross-device sharing.
  const ownerHistHash = shaHex(historyKey);
  await histDb.prepare(
    `INSERT INTO attempts (id, owner, nonce, intent, plan, label, started, deadline, selected, answers, flags, version, result, snapshot)
     VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, '{}', '[]', 1, ?, ?)`
  ).bind(
    "shared-attempt-1",
    ownerHistHash,
    randomUUID(),
    "submit",
    JSON.stringify({archive: "a".repeat(64), maximum: 100, label: "理論 2024年度上期", edition: {mode: "A", rules: {subject: "theory", sitting: "theory:2024:first"}}}),
    "理論 2024年度上期",
    1700000000,
    1700005400,
    JSON.stringify({score: 75, maximum: 100, unanswered: 0}),
    JSON.stringify({schema: 1, subject: "theory", mode: "A", sitting: "theory:2024:first", score: 75, maximum: 100, finished: 1700001000, elapsed: 1000, parts: []}),
  ).run();

  // 6. Login with passkey from a fresh device (even with a stale/different __Host-cbt_session cookie).
  const loginOpt = await (await send("/passkey/login/options", {})).json();
  assert.equal(loginOpt.publicKey.rpId, host);
  assert.equal(loginOpt.publicKey.allowCredentials, undefined);

  // Origin mismatch on login MUST be rejected (401).
  const badLogin = {
    challengeId: loginOpt.challengeId,
    id: pk.credIdB64,
    rawId: pk.credIdB64,
    type: "public-key",
    response: await pk.signAssertion(loginOpt.publicKey.challenge, {targetOrigin: "https://evil.example", signCount: 2}),
  };
  assert.equal((await send("/passkey/login/verify", badLogin)).status, 401);

  // Valid login succeeds and lands on BOTH __Host-cbt_private AND shared __Host-cbt_session=PERSONAL_HISTORY_KEY.
  const loginOpt2 = await (await send("/passkey/login/options", {})).json();
  const validLoginPayload = {
    challengeId: loginOpt2.challengeId,
    id: pk.credIdB64,
    rawId: pk.credIdB64,
    type: "public-key",
    response: await pk.signAssertion(loginOpt2.publicKey.challenge, {signCount: 2}),
  };
  const authRes = await send("/passkey/login/verify", validLoginPayload, {cookie: "__Host-cbt_session=" + secret()});
  assert.equal(authRes.status, 200);
  const authBody = await authRes.json();
  assert.equal(authBody.ok, true);
  const setCookies = getSetCookies(authRes);
  const privPair = cookiePair(setCookies, "__Host-cbt_private");
  const sessPair = cookiePair(setCookies, "__Host-cbt_session");
  assert.equal(sessPair, "__Host-cbt_session=" + historyKey);

  // Verify the session returned by passkey login sees the shared owner history!
  const histRes = await send("/api/past-history", null, {cookie: `${privPair}; ${sessPair}`});
  assert.equal(histRes.status, 200);
  const histData = await histRes.json();
  assert.equal(histData.summary.totalAttempts, 1);
  assert.equal(histData.entries[0].score, 75);

  // 7. Replaying the used login challenge MUST be rejected (401).
  assert.equal((await send("/passkey/login/verify", validLoginPayload)).status, 401);

  // 8. Sign-count rollback/reuse (signCount=2 <= stored 2) MUST be rejected (401).
  const loginOpt3 = await (await send("/passkey/login/options", {})).json();
  const staleCountPayload = {
    challengeId: loginOpt3.challengeId,
    id: pk.credIdB64,
    rawId: pk.credIdB64,
    type: "public-key",
    response: await pk.signAssertion(loginOpt3.publicKey.challenge, {signCount: 2}),
  };
  assert.equal((await send("/passkey/login/verify", staleCountPayload)).status, 401);

  // 9. Deleting the credential prevents subsequent login.
  assert.equal((await send("/passkey/credentials/delete", {id: pk.credIdB64}, {cookie: `${privPair}; ${sessPair}`})).status, 200);
  const loginOpt4 = await (await send("/passkey/login/options", {})).json();
  const afterDelPayload = {
    challengeId: loginOpt4.challengeId,
    id: pk.credIdB64,
    rawId: pk.credIdB64,
    type: "public-key",
    response: await pk.signAssertion(loginOpt4.publicKey.challenge, {signCount: 3}),
  };
  assert.equal((await send("/passkey/login/verify", afterDelPayload)).status, 401);
});
