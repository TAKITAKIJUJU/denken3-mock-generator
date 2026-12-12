import {owner} from "./auth.mjs";

const hex = b => Array.from(new Uint8Array(b), n => n.toString(16).padStart(2, "0")).join("");
const hash = /^[0-9a-f]{64}$/;
const maxBytes = 8192;
const nowSeconds = () => Math.floor(Date.now() / 1000);
const exposed = new Set(["label","note","seconds","maximum","count","listed","graded","optional"]);
const pick = (obj, keys) => Object.fromEntries([...keys].map(k => [k,obj[k]]));
const shuffle = a => {
  for (let i = a.length - 1; i > 0; i--) {
    const j = crypto.getRandomValues(new Uint32Array(1))[0] % (i + 1);
    [a[j], a[i]] = [a[i], a[j]];
  }
  return a;
};

async function object(env, key) {
  if (!hash.test(key)) throw new Error("invalid object key");
  const blob = await env.BANK.get("cbt/v1/" + key);
  if (!blob || blob.size > 524288) throw new Error("missing or oversized bank object");
  const bytes = await blob.arrayBuffer();
  if (hex(await crypto.subtle.digest("SHA-256", bytes)) !== key) throw new Error("bank hash differs");
  return JSON.parse(new TextDecoder().decode(bytes));
}

const permitted = (catalog, plan) => plan.keys.every(key => Object.hasOwn(catalog.members,key));

function choose(catalog, intent, seen) {
  if (Number.isInteger(intent.index) && Object.keys(intent).length === 1) {
    const course = catalog.courses[intent.index];
    if (!course) throw new RangeError();
    const keys = [...course.keys];
    return {...course, keys:course.shuffled ? shuffle(keys) : keys};
  }
  const {subject, mode, size} = intent;
  if (Object.keys(intent).length !== 3 || !Object.hasOwn(catalog.drills,subject)
      || !["unseen","random"].includes(mode) || !Number.isInteger(size) || size < 1 || size > 8)
    throw new RangeError();
  const pool = catalog.drills[subject];
  const ids = new Set(seen.map(r => r.member));
  const groups = new Set(seen.map(r => r.family));
  const enemies = new Set(catalog.enemies.map(pair => pair.join(":")));
  const candidates = shuffle(pool.keys.filter(k => mode === "random" ||
    (!ids.has(catalog.members[k].id) && !groups.has(catalog.members[k].family))));
  let best = [], budget = 5000;
  function visit(offset, keys) {
    if (--budget < 0) return false;
    if (keys.length > best.length) best = keys;
    if (keys.length === size) return true;
    if (keys.length + candidates.length - offset <= best.length) return false;
    for (let i=offset; i<candidates.length && budget>0; i++) {
      const k = candidates[i];
      if (keys.every(j => catalog.members[j].family !== catalog.members[k].family &&
          !enemies.has([j,k].sort().join(":"))) && visit(i+1,[...keys,k])) return true;
    }
    return false;
  }
  visit(0,[]);
  return {keys:best, choices:[], shuffled:true, seconds:Math.max(10, 4 * best.length) * 60,
    label:pool.label + (mode === "unseen" ? " 初見優先部分演習" : " ランダム部分演習"),
    note:`${best.length}問。` + (best.length < size ? `希望より${size-best.length}問不足。` : "")};
}

async function questions(env, plan) {
  return Promise.all(plan.objects.map(k => object(env,k)));
}

function projection(plan, rows) {
  const keys = {};
  const questions = rows.map((q,i) => ({
    ...pick(q,["stem","figure"]), number:q.number || String(i+1), optional:plan.choices.includes(i),
    parts:q.parts.map((p,j) => {
      const slot = `${i+1}.${j+1}`;
      keys[slot] = {...pick(p,["correct","lines","rationales","formula"]), figure:q.solution_figure};
      return {...pick(p,["number","prompt","columns","choices","points"]),slot};
    }),
  }));
  const points = q => q.parts.reduce((n,p) => n+p.points,0);
  const required = questions.filter(q => !q.optional);
  const options = questions.filter(q => q.optional);
  const maximum = required.reduce((n,q) => n+points(q),0) + (options.length ? points(options[0]) : 0);
  return {view:{...pick(plan,["label","note","seconds"]),questions,maximum},keys};
}

function active(view, selected) {
  return view.questions.filter(q => !q.optional || q.number === selected).flatMap(q => q.parts);
}

function grade(view, keys, answers, selected) {
  const chosen = active(view,selected);
  const result = {score:0,maximum:view.maximum,unanswered:0};
  for (const p of chosen) {
    if (!answers[p.slot]) result.unanswered++;
    if (answers[p.slot] === String(keys[p.slot].correct)) result.score += p.points;
  }
  const alternative = view.questions.find(q => q.optional);
  if (alternative && selected === null) result.unselected = alternative.parts.length;
  return result;
}

function edited(doc, current, view) {
  const {selected,answers,flags,write_version} = doc;
  const nums = new Set(view.questions.map(q => q.number));
  const options = view.questions.filter(q => q.optional);
  const allowed = new Set(active(view, selected).map(p => p.slot));
  if (current.version !== write_version || current.result || Object.keys(doc).length !== 5
      || (selected !== null && !options.some(q => q.number === selected))
      || !answers || typeof answers !== "object" || Array.isArray(answers)
      || Object.entries(answers).some(([slot,value]) => !allowed.has(slot) || typeof value !== "string" || !/^[1-5]$/.test(value))
      || !Array.isArray(flags) || flags.some(f => !nums.has(f)) || new Set(flags).size !== flags.length)
    throw new RangeError();
}

const headers = {"Cache-Control":"private, no-store", "X-Content-Type-Options":"nosniff",
  "Referrer-Policy":"no-referrer", "X-Frame-Options":"DENY"};

const reply = (status,data) => Response.json(data,{status,headers});

async function body(request) {
  if (request.headers.get("content-type") !== "application/json" || !request.body) throw new RangeError();
  const reader = request.body.getReader();
  const bytes = new Uint8Array(maxBytes);
  let size = 0;
  for (;;) {
    const {done,value} = await reader.read();
    if (done) break;
    if (size + value.length > maxBytes) { await reader.cancel(); throw new RangeError(); }
    bytes.set(value,size);
    size += value.length;
  }
  let doc;
  try { doc = JSON.parse(new TextDecoder().decode(bytes.subarray(0,size))); } catch { throw new RangeError(); }
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) throw new RangeError();
  return doc;
}

async function start(db, catalog, input) {
  const {request:nonce,...intent} = input;
  if (typeof nonce !== "string" || !/^[\w-]{16,100}$/.test(nonce)) throw new RangeError();
  const intentJSON = JSON.stringify(Object.fromEntries(Object.entries(intent).sort()));
  for (let attempt=0; attempt<3; attempt++) {
    const seen = (await db.prepare("SELECT member,family FROM exposures").all()).results;
    const existing = await db.prepare("SELECT * FROM attempts WHERE nonce=?").bind(nonce).first();
    if (existing) {
      if (existing.intent !== intentJSON) throw new RangeError();
      return existing;
    }
    const plan = choose(catalog,intent,seen);
    if (!plan.keys.length) return null;
    plan.objects = plan.keys.map(k => catalog.members[k].object);
    const id = crypto.randomUUID(), now = nowSeconds();
    const entries = plan.keys.map(k => catalog.members[k]);
    const saved = await db.batch([
      db.prepare("INSERT OR IGNORE INTO attempts(id,nonce,intent,plan,label,started,deadline) SELECT ?,?,?,?,?,?,? WHERE (SELECT count(*) FROM exposures)=?")
        .bind(id,nonce,intentJSON,JSON.stringify(plan),plan.label,now,now+plan.seconds,seen.length),
      db.prepare("INSERT OR IGNORE INTO exposures SELECT json_extract(value,'$.id'),json_extract(value,'$.family') FROM json_each(?) WHERE EXISTS(SELECT 1 FROM attempts WHERE id=?)")
        .bind(JSON.stringify(entries),id),
    ]);
    if (saved[0].meta.changes) return db.prepare("SELECT * FROM attempts WHERE id=?").bind(id).first();
  }
  throw new RangeError();
}

async function api(request, env, path) {
  const db = env.DB.withSession("first-primary");
  const catalog = await object(env,env.CATALOG);
  if (catalog.schema !== 1) throw new Error("unsupported bank");
  if (request.method === "GET" && ["/api/courses","/api/history"].includes(path)) {
    const cursor = new URL(request.url).searchParams.get("before");
    if (cursor !== null && (!/^[1-9]\d*$/.test(cursor) || !Number.isSafeInteger(Number(cursor))))
      throw new RangeError();
    const columns = "rowid AS position,id,label,started,result,plan";
    const recent = cursor === null
      ? db.prepare(`SELECT ${columns} FROM attempts ORDER BY rowid DESC LIMIT 101`)
      : db.prepare(`SELECT ${columns} FROM attempts WHERE rowid<? ORDER BY rowid DESC LIMIT 101`).bind(Number(cursor));
    const rows = (await recent.all()).results;
    const page = rows.slice(0,100);
    const history = page.map(r => ({...pick(r,["id","label","started"]),result:JSON.parse(r.result),
      available:permitted(catalog,JSON.parse(r.plan))}));
    const packet = {history,before:rows.length>page.length ? page.at(-1).position : null};
    if (path === "/api/history") return reply(200,packet);
    return reply(200,{...packet,courses:catalog.courses.map(c => pick(c,exposed)),
      assembly:Object.fromEntries(Object.entries(catalog.drills).map(([s,d]) => [s,{label:d.label,count:d.keys.length}]))});
  }
  if (request.method !== "POST" || !["/api/start","/api/session","/api/save","/api/submit"].includes(path))
    return reply(404,{error:"対象の操作が見つかりません。"});
  if (request.headers.get("origin") !== "https://" + env.HOST || request.headers.get("sec-fetch-site") === "cross-site")
    return reply(403,{error:"この接続元からの操作はできません。"});
  const doc = await body(request);
  let row;
  if (path === "/api/start") {
    row = await start(db,catalog,doc);
    if (!row) return reply(200,{state:"insufficient",shortage:doc.size});
  } else {
    if (typeof doc.id !== "string" || doc.id.length !== 36 || (path === "/api/session" && Object.keys(doc).length !== 1))
      throw new RangeError();
    row = await db.prepare("SELECT * FROM attempts WHERE id=?").bind(doc.id).first();
    if (!row) throw new RangeError();
  }
  const plan = JSON.parse(row.plan);
  if (!permitted(catalog,plan)) return reply(409,{error:"この受験の教材は現在利用できません。"});
  const {view,keys} = projection(plan,await questions(env,plan));
  const change = path === "/api/save" || path === "/api/submit";
  const now = nowSeconds();
  let answers = JSON.parse(row.answers), flags = JSON.parse(row.flags), selected = row.selected;
  let result = JSON.parse(row.result);
  if (change) edited(doc,row,view);
  if (!result && (change || now >= row.deadline)) {
    if (change && now < row.deadline) ({answers,flags,selected} = doc);
    if (path === "/api/submit" && now < row.deadline && selected === null && view.questions.some(q => q.optional))
      throw new RangeError();
    if (now >= row.deadline || path === "/api/submit") result = grade(view,keys,answers,selected);
    const write = await db.prepare("UPDATE attempts SET answers=?,flags=?,selected=?,result=?,version=version+1 WHERE id=? AND version=? AND result IS NULL")
      .bind(JSON.stringify(answers),JSON.stringify(flags),selected,result && JSON.stringify(result),row.id,row.version).run();
    if (!write.meta.changes) throw new RangeError();
    row.version++;
  }
  const response = {id:row.id,view,answers,flags,selected,result,write_version:row.version,
    started:row.started*1000,remaining:Math.max(0,row.deadline-now)};
  if (result) response.review = Object.fromEntries(active(view,selected).map(p =>
    [p.slot,{...keys[p.slot],chosen:answers[p.slot]}]));
  return reply(200,response);
}

export function handler(page, csp, getKeys = async url => {
  const res = await fetch(url,{cf:{cacheEverything:true,cacheTtl:60},redirect:"error"});
  if (!res.ok) throw new Error("Access verification unavailable");
  return (await res.json()).keys;
}) {
  return {async fetch(request, env) {
    const url = new URL(request.url);
    if (url.origin !== "https://" + env.HOST) return reply(404,{error:"対象外の接続先です。"});
    if (!await owner(request,env,getKeys)) return reply(401,{error:"本人認証が必要です。"});
    if (request.method === "GET" && url.pathname === "/") {
      return new Response(page,{headers:{...headers,"Content-Type":"text/html; charset=utf-8",
        "Content-Security-Policy":csp + "; frame-ancestors 'none'"}});
    }
    try {
      return await api(request,env,url.pathname);
    } catch (e) {
      return e instanceof RangeError ? reply(409,{error:"操作を保存できません。状態を再読み込みしてください。"})
        : reply(503,{error:"教材または履歴を読み込めません。"});
    }
  }};
}
