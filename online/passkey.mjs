// Dependency-free WebAuthn (Passkey) registration and authentication module
// for Cloudflare Workers using Web Crypto API and a dedicated PASSKEY_DB D1 binding.
import {ownerHash} from "./browser-owner.mjs";

const challengeTtlSeconds = 300;
const maxBodyBytes = 16384;
const maxLabelLength = 40;
const maxCredentialsPerOwner = 16;
const validTransports = new Set(["usb", "nfc", "ble", "hybrid", "internal", "smart-card"]);
const p256SpkiPrefix = new Uint8Array([
  0x30, 0x59, 0x30, 0x13, 0x06, 0x07, 0x2a, 0x86, 0x48, 0xce, 0x3d, 0x02, 0x01,
  0x06, 0x08, 0x2a, 0x86, 0x48, 0xce, 0x3d, 0x03, 0x01, 0x07, 0x03, 0x42, 0x00, 0x04,
]);
const rsaAlgorithmId = new Uint8Array([
  0x30, 0x0d, 0x06, 0x09, 0x2a, 0x86, 0x48, 0x86, 0xf7, 0x0d, 0x01, 0x01, 0x01, 0x05, 0x00,
]);
const hexIdPattern = /^[0-9a-f]{32}$/;
const b64uPattern = /^[A-Za-z0-9_-]+$/;
const textDecoderFatal = new TextDecoder("utf-8", {fatal: true});
const textEncoder = new TextEncoder();

export const passkeyLoginScript = `(() => {
  const btn = document.getElementById("passkey-login-btn");
  const status = document.getElementById("passkey-status");
  if (!btn || !status) return;
  const setStatus = (msg, isError = false) => {
    status.textContent = msg;
    status.dataset.state = isError ? "error" : "info";
    status.hidden = !msg;
  };
  if (!window.PublicKeyCredential || !navigator.credentials || !navigator.credentials.get) {
    btn.hidden = true;
    return;
  }
  btn.hidden = false;
  const b64uToBytes = s => {
    const pad = "=".repeat((4 - (s.length % 4)) % 4);
    const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/") + pad);
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  };
  const bytesToB64u = buf => {
    const bytes = new Uint8Array(buf);
    let bin = "";
    for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin).replace(/\\+/g, "-").replace(/\\//g, "_").replace(/=+$/, "");
  };
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    setStatus("パスキーを確認しています…");
    try {
      const optRes = await fetch("/passkey/login/options", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: "{}",
        credentials: "same-origin",
      });
      const optData = await optRes.json().catch(() => ({}));
      if (!optRes.ok || !optData.publicKey || !optData.challengeId) {
        setStatus(optData.error || "パスキーログインを開始できませんでした。", true);
        btn.disabled = false;
        return;
      }
      const pk = optData.publicKey;
      const cred = await navigator.credentials.get({
        publicKey: {
          challenge: b64uToBytes(pk.challenge),
          rpId: pk.rpId,
          timeout: pk.timeout || 60000,
          userVerification: pk.userVerification || "required",
        },
      });
      if (!cred || !cred.response) {
        setStatus("パスキー認証がキャンセルされました。", true);
        btn.disabled = false;
        return;
      }
      const res = await fetch("/passkey/login/verify", {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        credentials: "same-origin",
        body: JSON.stringify({
          challengeId: optData.challengeId,
          id: cred.id,
          rawId: bytesToB64u(cred.rawId),
          type: cred.type,
          response: {
            clientDataJSON: bytesToB64u(cred.response.clientDataJSON),
            authenticatorData: bytesToB64u(cred.response.authenticatorData),
            signature: bytesToB64u(cred.response.signature),
            userHandle: cred.response.userHandle ? bytesToB64u(cred.response.userHandle) : null,
          },
        }),
      });
      const out = await res.json().catch(() => ({}));
      if (!res.ok || !out.ok) {
        setStatus(out.error || "パスキー認証に失敗しました。アクセスキーでログインしてください。", true);
        btn.disabled = false;
        return;
      }
      location.replace(out.redirect || "/");
    } catch (err) {
      const msg = err && err.name === "NotAllowedError"
        ? "パスキー認証がキャンセルされたか、この端末に登録がありません。"
        : "パスキーログインに失敗しました。アクセスキーでログインしてください。";
      setStatus(msg, true);
      btn.disabled = false;
    }
  });
})();
`;

export function encodeBase64Url(bytes) {
  const arr = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  let bin = "";
  for (let i = 0; i < arr.length; i++) bin += String.fromCharCode(arr[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

export function decodeBase64Url(input) {
  if (typeof input !== "string" || !input.length || !b64uPattern.test(input)) {
    throw new RangeError("invalid base64url");
  }
  const pad = "=".repeat((4 - (input.length % 4)) % 4);
  const bin = atob(input.replace(/-/g, "+").replace(/_/g, "/") + pad);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function bytesEqualConst(a, b) {
  if (!(a instanceof Uint8Array) || !(b instanceof Uint8Array) || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a[i] ^ b[i];
  return diff === 0;
}

function readUint16BE(bytes, off) {
  if (off + 2 > bytes.length) throw new RangeError("buffer underrun");
  return (bytes[off] << 8) | bytes[off + 1];
}

function readUint32BE(bytes, off) {
  if (off + 4 > bytes.length) throw new RangeError("buffer underrun");
  return ((bytes[off] << 24) | (bytes[off + 1] << 16) | (bytes[off + 2] << 8) | bytes[off + 3]) >>> 0;
}

// Strict bounded CBOR decoder supporting definite-length major types 0..5.
export function decodeCbor(bytes, startOffset = 0, {allowTrailing = false} = {}) {
  if (!(bytes instanceof Uint8Array)) throw new RangeError("expected Uint8Array");
  let offset = startOffset;

  function readLength(ai) {
    if (ai < 24) return ai;
    if (ai === 24) {
      if (offset + 1 > bytes.length) throw new RangeError("cbor underrun");
      return bytes[offset++];
    }
    if (ai === 25) {
      const v = readUint16BE(bytes, offset);
      offset += 2;
      return v;
    }
    if (ai === 26) {
      const v = readUint32BE(bytes, offset);
      offset += 4;
      return v;
    }
    throw new RangeError("unsupported cbor length");
  }

  function decodeItem(depth) {
    if (depth > 8) throw new RangeError("cbor depth limit");
    if (offset >= bytes.length) throw new RangeError("cbor underrun");
    const initial = bytes[offset++];
    const major = initial >> 5;
    const ai = initial & 0x1f;
    if (major === 0) return readLength(ai);
    if (major === 1) return -1 - readLength(ai);
    if (major === 2) {
      const len = readLength(ai);
      if (offset + len > bytes.length) throw new RangeError("cbor bytes underrun");
      const out = bytes.slice(offset, offset + len);
      offset += len;
      return out;
    }
    if (major === 3) {
      const len = readLength(ai);
      if (offset + len > bytes.length) throw new RangeError("cbor text underrun");
      const out = textDecoderFatal.decode(bytes.subarray(offset, offset + len));
      offset += len;
      return out;
    }
    if (major === 4) {
      const len = readLength(ai);
      if (len > 128) throw new RangeError("cbor array too large");
      const arr = [];
      for (let i = 0; i < len; i++) arr.push(decodeItem(depth + 1));
      return arr;
    }
    if (major === 5) {
      const len = readLength(ai);
      if (len > 128) throw new RangeError("cbor map too large");
      const map = new Map();
      for (let i = 0; i < len; i++) {
        const k = decodeItem(depth + 1);
        const v = decodeItem(depth + 1);
        map.set(k, v);
      }
      return map;
    }
    throw new RangeError("unsupported cbor major type");
  }

  const value = decodeItem(0);
  if (!allowTrailing && offset !== bytes.length) throw new RangeError("trailing cbor bytes");
  return {value, bytesRead: offset - startOffset};
}

function derLength(len) {
  if (len < 0x80) return new Uint8Array([len]);
  if (len < 0x100) return new Uint8Array([0x81, len]);
  if (len < 0x10000) return new Uint8Array([0x82, len >> 8, len & 0xff]);
  throw new RangeError("der length overflow");
}

function derTag(tag, content) {
  const lenBytes = derLength(content.length);
  const out = new Uint8Array(1 + lenBytes.length + content.length);
  out[0] = tag;
  out.set(lenBytes, 1);
  out.set(content, 1 + lenBytes.length);
  return out;
}

function derIntegerUnsigned(raw) {
  let start = 0;
  while (start < raw.length - 1 && raw[start] === 0) start++;
  const trimmed = raw.subarray(start);
  if (trimmed[0] & 0x80) {
    const prefixed = new Uint8Array(trimmed.length + 1);
    prefixed.set(trimmed, 1);
    return derTag(0x02, prefixed);
  }
  return derTag(0x02, trimmed);
}

function concatBytes(...parts) {
  const total = parts.reduce((acc, p) => acc + p.length, 0);
  const out = new Uint8Array(total);
  let off = 0;
  for (const p of parts) {
    out.set(p, off);
    off += p.length;
  }
  return out;
}

export function coseToSpki(coseKey) {
  if (!(coseKey instanceof Map)) throw new RangeError("cose key must be a map");
  const kty = coseKey.get(1);
  const alg = coseKey.get(3);
  if (kty === 2 && alg === -7) {
    const crv = coseKey.get(-1);
    const x = coseKey.get(-2);
    const y = coseKey.get(-3);
    if (crv !== 1 || !(x instanceof Uint8Array) || !(y instanceof Uint8Array) || x.length !== 32 || y.length !== 32) {
      throw new RangeError("invalid P-256 COSE key");
    }
    return {alg: -7, spki: concatBytes(p256SpkiPrefix, x, y)};
  }
  if (kty === 3 && alg === -257) {
    const n = coseKey.get(-1);
    const e = coseKey.get(-2);
    if (!(n instanceof Uint8Array) || !(e instanceof Uint8Array) || n.length < 256 || n.length > 513 || e.length < 1 || e.length > 8) {
      throw new RangeError("invalid RSA COSE key");
    }
    const rsaPubKey = derTag(0x30, concatBytes(derIntegerUnsigned(n), derIntegerUnsigned(e)));
    const bitString = derTag(0x03, concatBytes(new Uint8Array([0x00]), rsaPubKey));
    return {alg: -257, spki: derTag(0x30, concatBytes(rsaAlgorithmId, bitString))};
  }
  throw new RangeError("unsupported COSE key algorithm");
}

async function importPublicKey(spki, alg) {
  if (alg === -7) {
    return crypto.subtle.importKey("spki", spki, {name: "ECDSA", namedCurve: "P-256"}, false, ["verify"]);
  }
  if (alg === -257) {
    return crypto.subtle.importKey("spki", spki, {name: "RSASSA-PKCS1-v1_5", hash: "SHA-256"}, false, ["verify"]);
  }
  throw new RangeError("unsupported algorithm");
}

// Convert ASN.1 DER ECDSA signature into fixed-length IEEE P1363 (r || s).
export function derToP1363(der, size = 32) {
  if (!(der instanceof Uint8Array) || der.length < 8 || der[0] !== 0x30) {
    throw new RangeError("invalid DER signature");
  }
  let off = 1;
  let seqLen = der[off++];
  if (seqLen & 0x80) {
    const n = seqLen & 0x7f;
    if (n !== 1 || off >= der.length) throw new RangeError("invalid DER seq length");
    seqLen = der[off++];
  }
  if (off + seqLen !== der.length) throw new RangeError("DER length mismatch");

  function readInt() {
    if (off + 2 > der.length || der[off++] !== 0x02) throw new RangeError("expected DER integer");
    const len = der[off++];
    if (len < 1 || off + len > der.length) throw new RangeError("invalid DER integer length");
    const val = der.subarray(off, off + len);
    off += len;
    if (val.length > 1 && val[0] === 0 && (val[1] & 0x80) === 0) throw new RangeError("non-minimal DER integer");
    const trimmed = val.length > 1 && val[0] === 0 ? val.subarray(1) : val;
    if (trimmed.length > size) throw new RangeError("DER integer exceeds coordinate size");
    const out = new Uint8Array(size);
    out.set(trimmed, size - trimmed.length);
    return out;
  }

  const r = readInt();
  const s = readInt();
  if (off !== der.length) throw new RangeError("trailing DER bytes");
  return concatBytes(r, s);
}

export async function parseAuthData(authData, expectedRpId, {requireAttested = false} = {}) {
  if (!(authData instanceof Uint8Array) || authData.length < 37) {
    throw new RangeError("invalid authData length");
  }
  const rpIdHash = authData.subarray(0, 32);
  const expectedHash = new Uint8Array(await crypto.subtle.digest("SHA-256", textEncoder.encode(expectedRpId)));
  if (!bytesEqualConst(rpIdHash, expectedHash)) {
    throw new RangeError("rpIdHash mismatch");
  }
  const flags = authData[32];
  const up = Boolean(flags & 0x01);
  const uv = Boolean(flags & 0x04);
  const at = Boolean(flags & 0x40);
  if (!up) throw new RangeError("user presence flag missing");
  if (!uv) throw new RangeError("user verification flag missing");
  const signCount = readUint32BE(authData, 33);

  if (!requireAttested) {
    return {rpIdHash, flags, up, uv, at, signCount};
  }
  if (!at || authData.length < 55) throw new RangeError("attested credential data missing");
  const credIdLen = readUint16BE(authData, 53);
  if (credIdLen < 16 || 55 + credIdLen >= authData.length) throw new RangeError("invalid credential id length");
  const credId = authData.slice(55, 55 + credIdLen);
  const keyStart = 55 + credIdLen;
  const {value: coseKey, bytesRead} = decodeCbor(authData, keyStart, {allowTrailing: true});
  return {
    rpIdHash, flags, up, uv, at, signCount,
    credId, coseKey, coseBytesRead: bytesRead,
    extensionStart: keyStart + bytesRead,
  };
}

export function verifyClientData(clientDataBytes, expectedType, expectedOrigin) {
  let obj;
  try {
    obj = JSON.parse(textDecoderFatal.decode(clientDataBytes));
  } catch {
    throw new RangeError("invalid clientDataJSON");
  }
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) {
    throw new RangeError("invalid clientDataJSON object");
  }
  if (obj.type !== expectedType) throw new RangeError("clientData type mismatch");
  if (obj.origin !== expectedOrigin) throw new RangeError("clientData origin mismatch");
  if (obj.crossOrigin === true) throw new RangeError("crossOrigin disallowed");
  if (typeof obj.challenge !== "string" || !b64uPattern.test(obj.challenge)) {
    throw new RangeError("invalid clientData challenge");
  }
  return obj;
}

function json(status, body, headers, extraHeaders = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      ...headers,
      "Content-Type": "application/json; charset=utf-8",
      ...extraHeaders,
    },
  });
}

async function readJsonBody(req) {
  const ct = (req.headers.get("content-type") || "").split(";")[0].trim().toLowerCase();
  if (ct !== "application/json" || !req.body) throw new RangeError("invalid content-type");
  const reader = req.body.getReader();
  const buf = new Uint8Array(maxBodyBytes);
  let used = 0;
  for (;;) {
    const {value, done} = await reader.read();
    if (done) break;
    if (used + value.length > buf.length) {
      await reader.cancel();
      throw new RangeError("body too large");
    }
    buf.set(value, used);
    used += value.length;
  }
  const obj = JSON.parse(textDecoderFatal.decode(buf.subarray(0, used)));
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) throw new RangeError("invalid json object");
  return obj;
}

function checkSameOrigin(req, origin) {
  return req.headers.get("origin") === origin && req.headers.get("sec-fetch-site") !== "cross-site";
}

function normalizeLabel(raw) {
  if (typeof raw !== "string") return "";
  return raw.replace(/[\u0000-\u001f\u007f]/g, "").trim().slice(0, maxLabelLength);
}

function normalizeTransports(raw) {
  if (!Array.isArray(raw)) return [];
  const out = [];
  for (const t of raw) {
    if (typeof t === "string" && validTransports.has(t) && !out.includes(t)) out.push(t);
  }
  return out;
}

function randomHex16() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), b => b.toString(16).padStart(2, "0")).join("");
}

function randomChallenge() {
  return encodeBase64Url(crypto.getRandomValues(new Uint8Array(32)));
}

async function consumeChallenge(db, {challengeId, challenge, kind, owner, rpId, origin, now}) {
  if (typeof challengeId !== "string" || !hexIdPattern.test(challengeId)) return false;
  let res;
  if (kind === "register") {
    res = await db.prepare(
      `UPDATE passkey_challenges
       SET used_at = ?
       WHERE id = ? AND challenge = ? AND kind = 'register' AND owner_hash = ?
         AND used_at IS NULL AND expires_at > ? AND rp_id = ? AND origin = ?`
    ).bind(now, challengeId, challenge, owner, now, rpId, origin).run();
  } else {
    res = await db.prepare(
      `UPDATE passkey_challenges
       SET used_at = ?
       WHERE id = ? AND challenge = ? AND kind = 'authenticate'
         AND used_at IS NULL AND expires_at > ? AND rp_id = ? AND origin = ?`
    ).bind(now, challengeId, challenge, now, rpId, origin).run();
  }
  return Number(res?.meta?.changes ?? 0) === 1;
}

export async function handlePasskeyRequest(req, env, {signedIn, headers, privateCookieName}) {
  const u = new URL(req.url);
  const path = u.pathname;
  const rpId = u.hostname;
  const origin = u.origin;
  const now = Math.floor(Date.now() / 1000);

  if (path === "/passkey/login.js" && req.method === "GET") {
    return new Response(passkeyLoginScript, {
      status: 200,
      headers: {...headers, "Content-Type": "text/javascript; charset=utf-8"},
    });
  }

  const db = env.PASSKEY_DB;
  if (path === "/passkey/credentials" && req.method === "GET") {
    if (!signedIn) return json(401, {error: "本人認証が必要です。"}, headers);
    if (!db) return json(200, {configured: false, credentials: []}, headers);
    const owner = await ownerHash(env.PERSONAL_HISTORY_KEY);
    const {results} = await db.prepare(
      `SELECT credential_id, label, alg, created_at, last_used_at
       FROM passkey_credentials WHERE owner_hash = ? ORDER BY created_at DESC`
    ).bind(owner).all();
    return json(200, {
      configured: true,
      credentials: results.map(r => ({
        id: r.credential_id,
        label: r.label || "パスキー端末",
        alg: r.alg,
        createdAt: r.created_at,
        lastUsedAt: r.last_used_at,
      })),
    }, headers);
  }

  if (req.method !== "POST") return json(404, {error: "対象の操作が見つかりません。"}, headers);
  if (!checkSameOrigin(req, origin)) return json(403, {error: "同一オリジンからのみ操作できます。"}, headers);

  if (path === "/passkey/register/options") {
    if (!signedIn) return json(401, {error: "本人認証が必要です。"}, headers);
    if (!db) return json(503, {error: "パスキー用データベースが未設定です。"}, headers);
    if (!(await env.START_LIMIT.limit({key: "passkey-reg-opt"})).success) {
      return json(429, {error: "時間をおいて操作してください。"}, headers);
    }
    const owner = await ownerHash(env.PERSONAL_HISTORY_KEY);
    const existing = await db.prepare(
      "SELECT credential_id, transports FROM passkey_credentials WHERE owner_hash = ?"
    ).bind(owner).all();
    if (existing.results.length >= maxCredentialsPerOwner) {
      return json(409, {error: "登録できるパスキーの上限に達しています。"}, headers);
    }
    const challengeId = randomHex16();
    const challenge = randomChallenge();
    await db.prepare("DELETE FROM passkey_challenges WHERE expires_at <= ?").bind(now).run();
    await db.prepare(
      `INSERT INTO passkey_challenges (id, challenge, kind, owner_hash, rp_id, origin, expires_at, used_at)
       VALUES (?, ?, 'register', ?, ?, ?, ?, NULL)`
    ).bind(challengeId, challenge, owner, rpId, origin, now + challengeTtlSeconds).run();
    return json(200, {
      challengeId,
      publicKey: {
        challenge,
        rp: {name: "電験三種 CBT", id: rpId},
        user: {
          id: encodeBase64Url(textEncoder.encode(owner.slice(0, 32))),
          name: "owner",
          displayName: "電験三種 CBT 本人",
        },
        pubKeyCredParams: [
          {type: "public-key", alg: -7},
          {type: "public-key", alg: -257},
        ],
        timeout: 60000,
        attestation: "none",
        authenticatorSelection: {
          residentKey: "required",
          requireResidentKey: true,
          userVerification: "required",
        },
        excludeCredentials: existing.results.map(r => {
          let transports = [];
          try { transports = normalizeTransports(JSON.parse(r.transports)); } catch {}
          return {type: "public-key", id: r.credential_id, ...(transports.length ? {transports} : {})};
        }),
      },
    }, headers);
  }

  if (path === "/passkey/register/verify") {
    if (!signedIn) return json(401, {error: "本人認証が必要です。"}, headers);
    if (!db) return json(503, {error: "パスキー用データベースが未設定です。"}, headers);
    if (!(await env.START_LIMIT.limit({key: "passkey-reg-ver"})).success) {
      return json(429, {error: "時間をおいて操作してください。"}, headers);
    }
    let body;
    try { body = await readJsonBody(req); } catch { return json(400, {error: "入力形式が不正です。"}, headers); }
    const owner = await ownerHash(env.PERSONAL_HISTORY_KEY);
    try {
      if (body.type !== "public-key" || !body.response) throw new RangeError("invalid credential");
      const rawId = decodeBase64Url(body.rawId);
      const expectedId = encodeBase64Url(rawId);
      if (body.id !== expectedId) throw new RangeError("credential id mismatch");
      const clientDataBytes = decodeBase64Url(body.response.clientDataJSON);
      const clientData = verifyClientData(clientDataBytes, "webauthn.create", origin);
      const consumed = await consumeChallenge(db, {
        challengeId: body.challengeId,
        challenge: clientData.challenge,
        kind: "register",
        owner,
        rpId,
        origin,
        now,
      });
      if (!consumed) return json(400, {error: "チャレンジが無効または期限切れです。"}, headers);

      const attestationBytes = decodeBase64Url(body.response.attestationObject);
      const {value: attObj} = decodeCbor(attestationBytes);
      if (!(attObj instanceof Map)) throw new RangeError("invalid attestationObject");
      const authDataBytes = attObj.get("authData");
      const parsed = await parseAuthData(authDataBytes, rpId, {requireAttested: true});
      if (!bytesEqualConst(parsed.credId, rawId)) throw new RangeError("attested credential id mismatch");

      const {alg, spki} = coseToSpki(parsed.coseKey);
      await importPublicKey(spki, alg);
      const label = normalizeLabel(body.label) || "パスキー端末";
      const transports = normalizeTransports(body.response.transports);
      const spkiB64 = encodeBase64Url(spki);

      await db.prepare(
        `INSERT INTO passkey_credentials
         (credential_id, owner_hash, public_key_spki, alg, sign_count, label, transports, created_at, last_used_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL)`
      ).bind(expectedId, owner, spkiB64, alg, parsed.signCount, label, JSON.stringify(transports), now).run();
      return json(200, {ok: true, credentialId: expectedId, label}, headers);
    } catch {
      return json(400, {error: "パスキー登録の検証に失敗しました。"}, headers);
    }
  }

  if (path === "/passkey/credentials/delete") {
    if (!signedIn) return json(401, {error: "本人認証が必要です。"}, headers);
    if (!db) return json(503, {error: "パスキー用データベースが未設定です。"}, headers);
    let body;
    try { body = await readJsonBody(req); } catch { return json(400, {error: "入力形式が不正です。"}, headers); }
    if (typeof body.id !== "string" || !b64uPattern.test(body.id) || body.id.length > 1024) {
      return json(400, {error: "パスキーIDが不正です。"}, headers);
    }
    const owner = await ownerHash(env.PERSONAL_HISTORY_KEY);
    const res = await db.prepare(
      "DELETE FROM passkey_credentials WHERE credential_id = ? AND owner_hash = ?"
    ).bind(body.id, owner).run();
    if (Number(res?.meta?.changes ?? 0) !== 1) return json(404, {error: "指定のパスキーが見つかりません。"}, headers);
    return json(200, {ok: true}, headers);
  }

  if (path === "/passkey/login/options") {
    if (!db) return json(503, {error: "パスキー用データベースが未設定です。"}, headers);
    if (!(await env.START_LIMIT.limit({key: "passkey-login-opt"})).success) {
      return json(429, {error: "時間をおいて操作してください。"}, headers);
    }
    const challengeId = randomHex16();
    const challenge = randomChallenge();
    await db.prepare("DELETE FROM passkey_challenges WHERE expires_at <= ?").bind(now).run();
    await db.prepare(
      `INSERT INTO passkey_challenges (id, challenge, kind, owner_hash, rp_id, origin, expires_at, used_at)
       VALUES (?, ?, 'authenticate', NULL, ?, ?, ?, NULL)`
    ).bind(challengeId, challenge, rpId, origin, now + challengeTtlSeconds).run();
    return json(200, {
      challengeId,
      publicKey: {
        challenge,
        rpId,
        timeout: 60000,
        userVerification: "required",
      },
    }, headers);
  }

  if (path === "/passkey/login/verify") {
    if (!db) return json(503, {error: "パスキー用データベースが未設定です。"}, headers);
    if (!(await env.START_LIMIT.limit({key: "passkey-login-ver"})).success) {
      return json(429, {error: "時間をおいて操作してください。"}, headers);
    }
    let body;
    try { body = await readJsonBody(req); } catch { return json(400, {error: "入力形式が不正です。"}, headers); }
    try {
      if (body.type !== "public-key" || !body.response) throw new RangeError("invalid assertion");
      const rawId = decodeBase64Url(body.rawId);
      const credId = encodeBase64Url(rawId);
      if (body.id !== credId) throw new RangeError("credential id mismatch");
      const clientDataBytes = decodeBase64Url(body.response.clientDataJSON);
      const clientData = verifyClientData(clientDataBytes, "webauthn.get", origin);

      // Consume the challenge atomically before verifying the signature so replays fail immediately.
      const consumed = await consumeChallenge(db, {
        challengeId: body.challengeId,
        challenge: clientData.challenge,
        kind: "authenticate",
        owner: null,
        rpId,
        origin,
        now,
      });
      if (!consumed) return json(401, {error: "チャレンジが無効または使用済みです。"}, headers);

      const expectedOwner = await ownerHash(env.PERSONAL_HISTORY_KEY);
      const cred = await db.prepare(
        `SELECT credential_id, owner_hash, public_key_spki, alg, sign_count
         FROM passkey_credentials WHERE credential_id = ? AND owner_hash = ?`
      ).bind(credId, expectedOwner).first();
      if (!cred) return json(401, {error: "登録済みのパスキーが見つかりません。"}, headers);

      const authDataBytes = decodeBase64Url(body.response.authenticatorData);
      const parsed = await parseAuthData(authDataBytes, rpId, {requireAttested: false});
      if ((cred.sign_count > 0 || parsed.signCount > 0) && parsed.signCount <= cred.sign_count) {
        return json(401, {error: "パスキーの署名カウンタ検証に失敗しました。"}, headers);
      }

      const spki = decodeBase64Url(cred.public_key_spki);
      const cryptoKey = await importPublicKey(spki, cred.alg);
      const clientHash = new Uint8Array(await crypto.subtle.digest("SHA-256", clientDataBytes));
      const signedData = concatBytes(authDataBytes, clientHash);
      const sigBytes = decodeBase64Url(body.response.signature);
      const verifyAlg = cred.alg === -7
        ? {name: "ECDSA", hash: "SHA-256"}
        : {name: "RSASSA-PKCS1-v1_5"};
      const normalizedSig = cred.alg === -7 ? derToP1363(sigBytes, 32) : sigBytes;
      const valid = await crypto.subtle.verify(verifyAlg, cryptoKey, normalizedSig, signedData);
      if (!valid) return json(401, {error: "パスキーの署名検証に失敗しました。"}, headers);

      await db.prepare(
        "UPDATE passkey_credentials SET sign_count = ?, last_used_at = ? WHERE credential_id = ? AND owner_hash = ?"
      ).bind(parsed.signCount, now, credId, expectedOwner).run();

      // Always land on the shared owner history identity (PERSONAL_HISTORY_KEY) across all devices.
      const outHeaders = new Headers({
        ...headers,
        "Content-Type": "application/json; charset=utf-8",
      });
      outHeaders.append("Set-Cookie", `${privateCookieName}=${env.PERSONAL_KEY}; Path=/; Max-Age=2592000; Secure; HttpOnly; SameSite=Strict`);
      outHeaders.append("Set-Cookie", `__Host-cbt_session=${env.PERSONAL_HISTORY_KEY}; Path=/; Max-Age=34560000; Secure; HttpOnly; SameSite=Strict`);
      return new Response(JSON.stringify({ok: true, redirect: "/"}), {status: 200, headers: outHeaders});
    } catch {
      return json(401, {error: "パスキー認証に失敗しました。"}, headers);
    }
  }

  return json(404, {error: "対象の操作が見つかりません。"}, headers);
}
