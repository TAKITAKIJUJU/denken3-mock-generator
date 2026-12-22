// Disposable credentials and a local D1 schema for isolation tests.
import {createHmac,randomBytes,randomInt} from "node:crypto";
import {readFile} from "node:fs/promises";
import {ownerSessionCookie} from "./owner-auth.mjs";

export async function sessionToken(key) {
  const header = await ownerSessionCookie({PERSONAL_KEY:key});
  return header.slice(header.indexOf("=") + 1, header.indexOf(";"));
}

export function pinFixture() {
  const pin = String(randomInt(100000000)).padStart(8, "0");
  const wrongPin = String((Number(pin) + 1) % 100000000).padStart(8, "0");
  const pepper = randomBytes(32);
  const hash = createHmac("sha256", pepper).update("denken3-owner-pin/v1:" + pin).digest("hex");
  return {pin,wrongPin,bindings:{OWNER_PIN_HASH:hash,OWNER_PIN_PEPPER:pepper.toString("hex")}};
}

export async function migrateLocalPinLimit(instance) {
  const db = await instance.getD1Database("PASSKEY_DB");
  const sql = await readFile(new URL("./passkey-migrations/0002_owner_pin_limit.sql", import.meta.url), "utf8");
  await db.batch(sql.split(";").filter(statement => statement.trim()).map(statement => db.prepare(statement)));
  return db;
}
