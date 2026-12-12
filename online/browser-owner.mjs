const name = "__Host-cbt_session";
export const codeFormat = /^[0-9a-f]{64}$/;

export function browserCode(request) {
  const matches = (request.headers.get("Cookie") || "").split(";")
    .map(c => c.trim()).filter(c => c.startsWith(name + "="));
  const code = matches.length === 1 ? matches[0].slice(name.length + 1) : "";
  return codeFormat.test(code) ? code : null;
}

export function cookie(code) {
  return `${name}=${code}; Path=/; Max-Age=34560000; Secure; HttpOnly; SameSite=Strict`;
}

export function newCode() {
  return crypto.getRandomValues(new Uint8Array(32)).toHex();
}

export async function ownerHash(code) {
  return new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(code))).toHex();
}
