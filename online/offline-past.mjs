// Owner-only offline past-exam pack, grading parity, and versioned Service Worker helpers.
// Private R2 remains strictly private; every pack and sync route requires owner authentication.
import {answerMatches} from "./contracts.mjs";

const hex64 = /^[a-f0-9]{64}$/;
const nonceRe = /^[\w-]{16,100}$/;

async function sha256Hex(text) {
  const bytes = new TextEncoder().encode(String(text));
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, "0")).join("");
}

export async function pastSittingContentSha(record, catalogPin, presentationPin = null) {
  const base = (record?.archive && hex64.test(record.archive))
    ? record.archive
    : await sha256Hex(`catalog-past:${catalogPin}:${record?.index}:${Array.isArray(record?.keys) ? record.keys.join(",") : ""}`);
  if (presentationPin && hex64.test(presentationPin)) {
    return sha256Hex(`past-presentation:${base}:${presentationPin}`);
  }
  return base;
}

export async function buildOfflinePastManifest(pastOffers, catalogPin, ownerHex, presentationPin = null, displayPin = null) {
  const sittings = [];
  for (const r of pastOffers) {
    if (r?.kind !== "past") continue;
    const contentSha = await pastSittingContentSha(r, catalogPin, presentationPin);
    sittings.push({
      index: r.index,
      subject: r.subject,
      year: r.year ?? null,
      term: r.term ?? null,
      title: r.title,
      count: r.count ?? r.keys?.length ?? 0,
      listed: r.listed ?? null,
      graded: r.graded ?? null,
      maximum: r.maximum ?? 100,
      seconds: r.seconds ?? (r.subject === "law" ? 3900 : 5400),
      optional: r.optional ?? (Array.isArray(r.choices) ? r.choices.length : 0),
      choices: Array.isArray(r.choices) ? [...r.choices] : [],
      sourceComplete: typeof r.sourceComplete === "boolean" ? r.sourceComplete : null,
      archive: Boolean(r.archive),
      contentSha,
    });
  }
  sittings.sort((a, b) => a.index - b.index);
  const manifestVersion = await sha256Hex(
    sittings.map(s => `${s.index}:${s.contentSha}`).join("|")+(displayPin?"|"+displayPin:"")
  );
  return {
    schema: "cp31-offline-past-manifest-v1",
    manifestVersion,
    ownerPrefix: String(ownerHex || "").slice(0, 12),
    count: sittings.length,
    sittings,
  };
}

export function offlineActiveParts(view, selected) {
  return view.questions
    .filter(q => !q.optional || q.number === selected)
    .flatMap(q => q.parts);
}

// Exact parity with worker.mjs grade(). Used both for server-side verification
// and for isolated parity unit tests against worker.mjs.
export function offlineGrade(view, keys, answers, selected) {
  const chosen = offlineActiveParts(view, selected);
  const result = {score: 0, maximum: view.maximum, unanswered: 0};
  for (const p of chosen) {
    if (!answers?.[p.slot]) result.unanswered++;
    if (answerMatches(keys[p.slot], answers?.[p.slot])) result.score += p.points;
  }
  const alternative = view.questions.find(q => q.optional);
  if (alternative && (selected === null || selected === undefined)) {
    result.unselected = alternative.parts.length;
  }
  return result;
}

export function offlineResultsMatch(a, b) {
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false;
  return (
    a.score === b.score &&
    a.maximum === b.maximum &&
    a.unanswered === b.unanswered &&
    (a.unselected ?? null) === (b.unselected ?? null)
  );
}

export function buildOfflinePastPack({record, contentSha, manifestVersion, plan, view, keys, completedReview, ownerHex}) {
  const allParts = view.questions.flatMap(q => q.parts);
  const cleanView = {
    ...view,
    note: typeof view.note === "string" ? view.note.replaceAll("解説は独自作成です。", "").trim() : "",
  };
  const rubric = {};
  for (const p of allParts) {
    const k = keys[p.slot];
    rubric[p.slot] = {
      correct: k.correct,
      ...(Object.hasOwn(k, "accepted_ordinals") ? {accepted_ordinals: [...k.accepted_ordinals]} : {}),
    };
  }
  // Pre-build the exact allowlisted review projection for every slot (no raw source leakage,
  // preserving existing approved explanations / 2WAY / legal warnings where permitted).
  const reviewBySlot = completedReview(plan, allParts, keys, {});
  for (const slot of Object.keys(reviewBySlot)) {
    delete reviewBySlot[slot].chosen;
  }
  return {
    schema: "cp31-offline-past-pack-v1",
    ownerPrefix: String(ownerHex || "").slice(0, 12),
    index: record.index,
    title: record.title,
    subject: record.subject,
    year: record.year ?? null,
    term: record.term ?? null,
    contentSha,
    manifestVersion,
    scoringVersion: "cp31-past-v1",
    seconds: cleanView.seconds ?? record.seconds ?? (record.subject === "law" ? 3900 : 5400),
    maximum: cleanView.maximum,
    view: cleanView,
    rubric,
    reviewBySlot,
  };
}

export function validateOfflineSyncPayload(doc) {
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) {
    throw new RangeError("invalid offline sync payload");
  }
  const {index, contentSha, planNonce, startNonce, answers, selected, flags, localResult, offlineAttemptId, ownerPrefix} = doc;
  if (typeof ownerPrefix !== "string" || !/^[a-f0-9]{12}$/.test(ownerPrefix)) throw new RangeError("invalid ownerPrefix");
  if (!Number.isSafeInteger(index) || index < 0) throw new RangeError("invalid index");
  if (typeof contentSha !== "string" || !hex64.test(contentSha)) throw new RangeError("invalid contentSha");
  if (typeof planNonce !== "string" || !nonceRe.test(planNonce)) throw new RangeError("invalid planNonce");
  if (typeof startNonce !== "string" || !nonceRe.test(startNonce)) throw new RangeError("invalid startNonce");
  if (!answers || typeof answers !== "object" || Array.isArray(answers)) throw new RangeError("invalid answers");
  if (selected !== null && typeof selected !== "string") throw new RangeError("invalid selected");
  if (!Array.isArray(flags)) throw new RangeError("invalid flags");
  if (offlineAttemptId !== undefined && (typeof offlineAttemptId !== "string" || !/^[\w-]{8,100}$/.test(offlineAttemptId))) {
    throw new RangeError("invalid offlineAttemptId");
  }
  if (localResult !== undefined && localResult !== null) {
    if (typeof localResult !== "object" || Array.isArray(localResult) ||
        !Number.isSafeInteger(localResult.score) || !Number.isSafeInteger(localResult.maximum) ||
        !Number.isSafeInteger(localResult.unanswered)) {
      throw new RangeError("invalid localResult");
    }
  }
  const modern = typeof offlineAttemptId==="string"&&offlineAttemptId.startsWith("cp60-");
  if(modern&&(!Number.isSafeInteger(doc.startedAt)||!Number.isSafeInteger(doc.completedAt)||
     doc.startedAt>doc.completedAt||typeof doc.expired!=="boolean"))throw RangeError("invalid offline timing");
  return {index, contentSha, planNonce, startNonce, answers, selected, flags, localResult: localResult ?? null,
    offlineAttemptId: offlineAttemptId ?? null, ownerPrefix,startedAt:modern?doc.startedAt:null,
    completedAt:modern?doc.completedAt:null,expired:modern&&doc.expired};
}

export function serviceWorkerScript(shellVersion) {
  const safeVersion = String(shellVersion || "v1").replace(/[^a-zA-Z0-9_-]/g, "").slice(0, 32) || "v1";
  const cacheName = `denken3-cbt-shell-v1-${safeVersion}`;
  return `// CP31 Owner-Scoped App Shell Service Worker (${cacheName})
// Caches ONLY the authenticated owner HTML shell for GET / (never /api/*, /private-login, or guest HTML).
const CACHE_NAME = ${JSON.stringify(cacheName)};
const CACHE_PREFIX = "denken3-cbt-shell-";

self.addEventListener("install", event => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    const names = await caches.keys();
    await Promise.all(names.filter(n => n.startsWith(CACHE_PREFIX) && n !== CACHE_NAME).map(n => caches.delete(n)));
    await self.clients.claim();
  })());
});

self.addEventListener("message", event => {
  const msg = event.data;
  if (!msg || typeof msg !== "object") return;
  if (msg.type === "PRIME_SHELL") {
    event.waitUntil((async()=>{
      try {
        const res=await fetch("/",{credentials:"same-origin",cache:"no-store"});
        if(res.ok&&res.headers.get("X-CBT-Offline-Shell")===${JSON.stringify(safeVersion)}&&Number(res.headers.get("X-CBT-Offline-Lease"))*1000>Date.now()){
          const cache=await caches.open(CACHE_NAME);await cache.put("/",res);
        }
      }catch{}
    })());
  } else if (msg.type === "PURGE_SHELL") {
    event.waitUntil((async () => {
      const names = await caches.keys();
      await Promise.all(names.filter(n => n.startsWith(CACHE_PREFIX)).map(n => caches.delete(n)));
      if (event.ports && event.ports[0]) event.ports[0].postMessage({purged: true, cacheName: CACHE_NAME});
    })());
  } else if (msg.type === "GET_VERSION") {
    if (event.ports && event.ports[0]) event.ports[0].postMessage({cacheName: CACHE_NAME});
  }
});

self.addEventListener("fetch", event => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname === "/private-login" || url.pathname.startsWith("/passkey/")) return;
  if (url.pathname !== "/" && url.pathname !== "/manifest.webmanifest") return;

  event.respondWith((async () => {
    try {
      const res = await fetch(req);
      if (res && res.ok) {
        if (url.pathname === "/manifest.webmanifest") {
          const cache = await caches.open(CACHE_NAME);
          await cache.put("/manifest.webmanifest", res.clone());
        } else {
          const ct = res.headers.get("content-type") || "";
          if (ct.includes("text/html")) {
            const text = await res.clone().text();
            // Never cache guest HTML or the login page as an owner shell.
            if (res.headers.get("X-CBT-Offline-Shell") === ${JSON.stringify(safeVersion)} &&
                !text.includes('data-cbt-channel="guest"') && !text.includes('action="/private-login"')) {
              const cache = await caches.open(CACHE_NAME);
              await cache.put("/", res.clone());
            } else {
              // An online guest/login/rollback response invalidates the old owner shell.
              // Never delete IndexedDB or the unsynced result queue.
              const names = await caches.keys();
              await Promise.all(names.filter(n => n.startsWith(CACHE_PREFIX)).map(n => caches.delete(n)));
            }
          }
        }
      } else if (url.pathname === "/" && res && [401,403,404].includes(res.status)) {
        const names = await caches.keys();
        await Promise.all(names.filter(n => n.startsWith(CACHE_PREFIX)).map(n => caches.delete(n)));
      }
      return res;
    } catch {
      const cache = await caches.open(CACHE_NAME);
      const cached = await cache.match(url.pathname === "/manifest.webmanifest" ? "/manifest.webmanifest" : "/");
      if (cached && (url.pathname === "/manifest.webmanifest" ||
          Number(cached.headers.get("X-CBT-Offline-Lease"))*1000>Date.now())) return cached;
      return new Response("オフラインのためページを読み込めません。オンライン状態で一度開いてください。", {
        status: 503,
        headers: {"Content-Type": "text/plain; charset=utf-8", "Cache-Control": "no-store"},
      });
    }
  })());
});
`;
}
