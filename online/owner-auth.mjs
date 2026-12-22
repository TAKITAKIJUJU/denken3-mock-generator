const hex256 = /^[a-f0-9]{64}$/;
const pinFormat = /^[0-9]{8}$/;
const cookieName = "__Host-cbt_private";
const sessionSeconds = 30 * 24 * 60 * 60;
export const pinLockSeconds = 15 * 60;
const encoder = new TextEncoder();

const hex = bytes => Array.from(new Uint8Array(bytes), b => b.toString(16).padStart(2, "0")).join("");
const bytes = value => Uint8Array.from(value.match(/../g), pair => parseInt(pair, 16));
const hmacKey = (secret, operation) => crypto.subtle.importKey(
  "raw", bytes(secret), {name: "HMAC", hash: "SHA-256"}, false, [operation]);

export async function ownerSessionCookie(env) {
  const expires = Math.floor(Date.now() / 1000) + sessionSeconds;
  const nonce = hex(crypto.getRandomValues(new Uint8Array(32)));
  const value = `${expires}.${nonce}`;
  const key = await hmacKey(env.PERSONAL_KEY, "sign");
  const signature = hex(await crypto.subtle.sign("HMAC", key, encoder.encode("denken3-owner-session/v1:" + value)));
  return `${cookieName}=${value}.${signature}; Path=/; Max-Age=${sessionSeconds}; Secure; HttpOnly; SameSite=Strict`;
}

export async function hasPrivateSession(req, env) {
  if (!hex256.test(env.PERSONAL_KEY ?? "")) return false;
  const cookies = (req.headers.get("Cookie") ?? "").split(";").map(part => part.trim());
  const matches = cookies.filter(part => part.startsWith(cookieName + "="));
  if (matches.length !== 1) return false;
  const token = /^(\d{1,12})\.([a-f0-9]{64})\.([a-f0-9]{64})$/.exec(matches[0].slice(cookieName.length + 1));
  if (!token || Number(token[1]) <= Math.floor(Date.now() / 1000)) return false;
  const [, expires, nonce, signature] = token;
  const key = await hmacKey(env.PERSONAL_KEY, "verify");
  return crypto.subtle.verify("HMAC", key, bytes(signature),
    encoder.encode(`denken3-owner-session/v1:${expires}.${nonce}`));
}

export function ownerPinConfigured(env) {
  return Boolean(env.PASSKEY_DB && hex256.test(env.OWNER_PIN_HASH ?? "") &&
    hex256.test(env.OWNER_PIN_PEPPER ?? ""));
}

export async function verifyOwnerPin(env, pin) {
  // Reserve one global attempt before checking any guess. The primary D1
  // writer serializes reservations across requests, clients and Worker isolates.
  const db = env.PASSKEY_DB;
  const attempt = await db.prepare(`
    UPDATE owner_pin_limit
    SET attempts = CASE WHEN retry_at <= unixepoch() THEN 1 ELSE attempts + 1 END,
        generation = generation + CASE WHEN retry_at <= unixepoch() THEN 1 ELSE 0 END,
        retry_at = unixepoch() + ?
    WHERE id = 1 AND (retry_at <= unixepoch() OR attempts < 5)
    RETURNING generation
  `).bind(pinLockSeconds).first();
  if (!attempt) return "locked";
  if (typeof pin !== "string" || !pinFormat.test(pin)) return "invalid";

  const key = await hmacKey(env.OWNER_PIN_PEPPER, "verify");
  const valid = await crypto.subtle.verify("HMAC", key, bytes(env.OWNER_PIN_HASH),
    encoder.encode("denken3-owner-pin/v1:" + pin));
  if (!valid) return "invalid";

  // Only a matching guess reserved in the current generation can open a
  // session and clear the counter. Expiration and a successful reset both
  // invalidate older in-flight reservations.
  const reset = await db.prepare(`
    UPDATE owner_pin_limit
    SET attempts = 0, retry_at = 0, generation = generation + 1
    WHERE id = 1 AND generation = ? AND retry_at > unixepoch()
    RETURNING id
  `).bind(attempt.generation).first();
  return reset ? "ok" : "invalid";
}
