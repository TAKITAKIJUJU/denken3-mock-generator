// Test-only. Ephemeral keys, existing synthetic fixtures only. No issuer is
// linked into the Worker or the operator importer.
import {canonicalBytes,components,fingerprint,releaseStatement} from "./contracts.mjs";
import {multiIdentity,multiPurpose} from "./completion-multi.mjs";
import {createHash} from "node:crypto";
import {readFile,mkdtemp,rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {completionFixture} from "./completion-fixture.mjs";

export async function fixtureIssuer() {
  const pair=await crypto.subtle.generateKey("Ed25519",true,["sign","verify"]);
  const spki=Buffer.from(await crypto.subtle.exportKey("spki",pair.publicKey)).toString("base64");
  const trustPem="-----BEGIN PUBLIC KEY-----\n"+spki+"\n-----END PUBLIC KEY-----";
  const sign=async data=>Buffer.from(await crypto.subtle.sign("Ed25519",pair.privateKey,canonicalBytes(data))).toString("hex");
  return {trustPem,sign,seal:async statement=>({statement,signature:await sign(statement)})};
}

export async function multiFixture(input,{loadBytes,generation=1,expires=Math.floor(Date.now()/1000)+3600,
    previous=null,withdrawn=[],issuer,split,alter=()=>{}}={}) {
  issuer??=await fixtureIssuer();
  const bank=structuredClone(input);
  const keys=new Map(), objects=new Map();
  const entries=await Promise.all(Object.entries(bank.members).map(async ([old,m])=>{
    if (m.state!=="synthetic-ready" || m.audit || !components.every(c=>
        m.rights[c]?.decision==="synthetic-pass" && m.specialist[c]?.decision==="synthetic-pass"))
      throw new Error("only synthetic fixtures permitted");
    const {meta}=m.binding;
    if (meta.origin.kind!=="original") {
      if (meta.origin.status!=="synthetic-match") throw new Error("synthetic provenance required");
      meta.origin.status="registry-linked";
    }
    const k=await fingerprint(m.binding);
    keys.set(old,k);
    const h=m.versions;
    m.state="approved";
    m.audit={checkerVersion:"3",candidateRef:{id:meta.id,revision:meta.revision},
      candidateSha256:await fingerprint([k,"test"]),dependencySha256:await fingerprint([k,"dependencies"]),
      localHashes:h,auditInputHash:await fingerprint(["3",h.body,h.figures])};
    const reviewSha256=await fingerprint([k,"test-only-review"]);
    for (const c of components) {
      Object.assign(m.rights[c],{target:k,decision:"approved",sourceHash:h[c]});
      Object.assign(m.specialist[c],{target:k,decision:"approved",sourceHash:h[c],reviewSha256});
    }
    return [k,m];
  }));
  bank.members=Object.fromEntries(entries);
  for (const pool of bank.pools??[]) pool.synthetic=false;
  for (const route of [...bank.courses,...bank.retained,...bank.pools??[]])
    route.keys=route.keys.map(k=>keys.get(k));
  bank.enemies=bank.enemies.map(pair=>pair.map(k=>keys.get(k)));
  const {edition,registry}=await multiIdentity(bank);
  // Fixture Registry is frozen before intentional negative test edits.
  alter(bank);
  bank.release={purpose:"denken3-schema2-release-v1",signature:await issuer.sign(releaseStatement(bank))};
  const statement={purpose:multiPurpose,generation,expires,edition,registry:await fingerprint(registry),
    previous,state:"prepared",withdrawn};
  if (split) {
    const pack=await split(bank,statement);
    for (const [k,bytes] of pack.objects) objects.set(k,bytes);
    statement.catalog=pack.pin;
  } else {
    const bytes=canonicalBytes(bank);
    statement.catalog=createHash("sha256").update(bytes).digest("hex");
    objects.set(statement.catalog,bytes);
  }
  const receipt=await issuer.seal(statement);
  const checkpoint={generation,digest:await fingerprint(receipt)};
  return {isolated:true,receipt,registry,trustPem:issuer.trustPem,
    loadBytes:k=>objects.get(k)??loadBytes(k),issuer,bank,objects,checkpoint};
}

export async function signedTestBank() {
  const root=await mkdtemp(join(tmpdir(),"denken3-multi-"));
  try {
    const bank=await completionFixture(root);
    const objects=new Map();
    for (const m of Object.values(bank.members)) {
      const key=m.binding.object;
      objects.set(key,await readFile(join(root,"objects",key)));
    }
    return {bank,loadBytes:k=>objects.get(k)};
  } finally { await rm(root,{force:true,recursive:true}); }
}

export async function installSignedFixture(r) {
  const {importSignedEdition}=await import("./completion-import.mjs");
  const input=await signedTestBank();
  const pkg=await multiFixture(input.bank,input);
  const db=await r.db(), bucket=await r.bucket();
  const result=await importSignedEdition({...pkg,db,bucket});
  if (result.state!=="prepared" || result.catalog!==pkg.receipt.statement.catalog)
    throw new Error("fixture not installed");
  await r.replace(result.catalog,{releaseTrust:pkg.trustPem,admissionCheckpoint:pkg.checkpoint});
  return {...pkg,input};
}
