"use strict";
const app = document.querySelector("#app");
const message = document.querySelector("#message");
const dataBlock = document.querySelector("#offline");
const offline = dataBlock ? JSON.parse(dataBlock.textContent) : null;
dataBlock?.remove();
const main = document.querySelector("main");
const formalModes = main.hasAttribute("data-cbt-formal-modes");
const unifiedEntry = main.hasAttribute("data-cbt-unified");
const heldView = document.querySelector("#view-scope-changed");
const entryAccess = document.querySelector("#study-access");
let entryScope = null;
let entryScopeLost = false;
const storageKey = offline && "denken3.personal." + offline.key;
let sessions = {};
let savedSessions = {};
let storageReadable = true;
let questionIndex = 0;
let viewMode = "exam";
let directPastReview = false;
let scrollPane = null;
let examContent = null;
let navigatorBar = null;
let modal = null;
let courseList = [];
let subjectTab = null;
let expiryBlocked = false;
let current = null;
let timer = null;
let busy = false;
let pending = Promise.resolve();
let saveError = false;
let authExpired = false;
let saving = false;
let startRequest = null;
let study = false;
let personalMode = false;
let lastHomeLoadedAt = 0;
let lastSyncStatus = null;
let syncQueueFlushing = false;
const syncQueueKey = "denken3.cbt.syncQueue.v1";
const studyNav = document.querySelector("#study-nav");
// CP60: owner-authorized past papers use the same exam shell with a durable
// local attempt. A grade is synchronized through the pinned CP31 contract.
const cp60Version = "cp60-auto-v1";
const cp60DraftKey = "denken3.cbt.cp60Draft.v1.";
const cp60OwnerKey = "denken3.cbt.cp60Owner.v1";
let cp60Lease = null, cp60WarmTask = null, cp60ManifestTask = null;
let cp60Connected = navigator.onLine !== false;
const cp60ReadsForCache = new Map();
let cp60CatalogWrite = Promise.resolve();
const cp60PackTasks = new Map();
const cp60Banner = element("div", "オフラインモード中");
cp60Banner.id = "cp60-offline-banner";
cp60Banner.setAttribute("role","status");
cp60Banner.hidden = cp60Connected;
main.prepend(cp60Banner);

function cp60Connection(connected) {
  cp60Connected = connected;
  cp60Banner.hidden = connected;
}
function cp60ReadLease() {
  try {return JSON.parse(localStorage.getItem(cp60OwnerKey)||"null");}
  catch {return null;}
}
function cp60Access() {
  const data=cp60ReadLease();
  return !offline && !entryScopeLost && entryScope!=="public" &&
    document.documentElement.dataset.cbtChannel!=="guest" &&
    data?.version===cp60Version && /^[a-f0-9]{12}$/.test(data.ownerPrefix||"") &&
    Number.isSafeInteger(data.expires) && Date.now()<data.expires*1000 ? data:null;
}
function cp60Invalidate() {
  cp60Lease=null; offlineManifest=null;cp60ReadsForCache.clear();
  try {localStorage.removeItem(cp60OwnerKey);} catch {}
  if(typeof purgeOfflineShellCache==="function")purgeOfflineShellCache().catch(()=>{});
}
function cp60StoreLease(data) {
  if(!/^[a-f0-9]{12}$/.test(data?.ownerPrefix||"")||
    !Number.isSafeInteger(data?.leaseExpires)||data.leaseExpires*1000<=Date.now()||
    !Array.isArray(data.sittings)||typeof data.manifestVersion!=="string")throw Error("offline authority");
  cp60Lease={version:cp60Version,ownerPrefix:data.ownerPrefix,expires:data.leaseExpires,manifestVersion:data.manifestVersion};
  localStorage.setItem(cp60OwnerKey,JSON.stringify(cp60Lease));
  offlineManifest=data;
}
async function cp60Manifest() {
  if (!cp60Connected || navigator.onLine===false) return null;
  if (entryScope!=="entitled" || !personalMode || !canUseOfflinePast()) return null;
  if(cp60ManifestTask)return cp60ManifestTask;
  cp60ManifestTask=(async()=>{
    try{
      const data=await api("offline-past/manifest");
      cp60StoreLease(data);
      for(const [route,entry] of cp60ReadsForCache)await cp60SaveRead(route,entry.data,entry.ownerPrefix);
      await idbOp("meta","readwrite",s=>s.put({key:"cp60-manifest",...cp60Lease,data}));
      return data;
    }finally{cp60ManifestTask=null;}
  })();
  return cp60ManifestTask;
}
async function cp60ReadManifest() {
  const a=cp60Access();if(!a)return null;
  if(offlineManifest?.ownerPrefix===a.ownerPrefix&&offlineManifest.manifestVersion===a.manifestVersion)return offlineManifest;
  const row=await idbOp("meta","readonly",s=>s.get("cp60-manifest"));
  if(row?.ownerPrefix!==a.ownerPrefix||row.manifestVersion!==a.manifestVersion||row.version!==cp60Version)return null;
  offlineManifest=row.data;return row.data;
}
function cp60ReadEligible(route,payload) {
  return payload===undefined && (route==="courses"||/^past-history(?:\?(?:dashboard=1|subject=(?:theory|power|law|all)))?$/.test(route));
}
async function cp60SaveRead(route,data,ownerPrefix) {
  const a=cp60Access();if(!a||a.ownerPrefix!==ownerPrefix||entryScope!=="entitled"||!cp60ReadEligible(route,undefined))return;
  // Do not cache mock courses, mock history, or owner form packets.
  if(route==="courses"){
    if(!data.personal||data.guest)return;
    data={personal:true,study:false,courses:(data.courses||[]).filter(c=>c.kind==="past"),
      history:(data.history||[]).filter(h=>h.result&&h.historyKind==="past"),before:null,assembly:null};
  }
  const key="cp60-read:"+a.ownerPrefix+":"+route;
  await idbOp("meta","readwrite",s=>s.put({key,version:cp60Version,ownerPrefix:a.ownerPrefix,data}));
}
async function cp60ReadFallback(route) {
  const a=cp60Access();if(!a)throw Error("offline without owner authorization");
  let row=await idbOp("meta","readonly",s=>s.get("cp60-read:"+a.ownerPrefix+":"+route));
  if(!row&&route.startsWith("past-history"))row=await idbOp("meta","readonly",s=>s.get("cp60-read:"+a.ownerPrefix+":past-history?dashboard=1"));
  if(row?.version!==cp60Version||row.ownerPrefix!==a.ownerPrefix)throw Error("offline data not loaded");
  entryScope="entitled";
  return cp60WithLocalHistory(route,row.data,a.ownerPrefix);
}
async function cp60GetPack(index,{onlineFirst=false}={}) {
  if(!Number.isSafeInteger(index))throw Error("invalid offline index");
  let manifest=await cp60ReadManifest();
  if(cp60Connected && navigator.onLine!==false && (onlineFirst||!manifest)){
    try{manifest=await cp60Manifest();}
    catch(err){if(cp60Connected||!manifest)throw err;} // only transport-loss fallback
  }
  const a=cp60Access();
  const record=manifest?.sittings?.find(r=>r.index===index);
  if(!a||!record)throw Error("offline edition not loaded");
  const cached=await getCachedOfflinePack(index);
  const valid=p=>p?.cp60Version===cp60Version && p.ownerPrefix===a.ownerPrefix &&
    p.manifestVersion===manifest.manifestVersion && p.contentSha===record.contentSha && p.index===index &&
    p.view?.questions?.length>0 && p.rubric && /^[a-f0-9]{64}$/.test(p.scoringContentSha||"");
  if(valid(cached))return cached;
  if(!cp60Connected||navigator.onLine===false)throw Error("offline edition not loaded");
  const key=a.ownerPrefix+":"+index+":"+manifest.manifestVersion;
  if(cp60PackTasks.has(key))return cp60PackTasks.get(key);
  const task=(async()=>{
    const pack={...await api("offline-past/pack?index="+index,undefined,{timeoutMs:60000}),cp60Version};
    // Worker pack is a read endpoint: use GET; no arbitrary route caching.
    if(!valid(pack)||cp60Access()?.ownerPrefix!==a.ownerPrefix)throw Error("offline pack mismatch");
    await saveOfflinePack(pack);
    return pack;
  })().finally(()=>cp60PackTasks.delete(key));
  cp60PackTasks.set(key,task);return task;
}
async function cp60InstallShell() {
  if(!cp60Access()||!cp60Connected||navigator.onLine===false||!navigator.serviceWorker)return;
  try {
    const reg=await navigator.serviceWorker.register("/cp31-sw.js",{scope:"/"});
    const ready=reg.active?reg:await navigator.serviceWorker.ready;
    ready.active?.postMessage({type:"PRIME_SHELL"});
  } catch {}
}
async function cp60Warm() {
  if(cp60WarmTask||!cp60Connected||navigator.onLine===false||!personalMode||entryScope!=="entitled")return;
  cp60WarmTask=(async()=>{
    try {
      const manifest=await cp60Manifest();if(!manifest)return;
      cp60InstallShell();
      // Store the owner catalog and dashboard silently. One low-priority pack
      // request at a time, never a mock/unapproved edition.
      for(const r of manifest.sittings){
        if(!cp60Connected||navigator.onLine===false||!cp60Access()||cp60Access().ownerPrefix!==manifest.ownerPrefix||busy||current)break;
        try{await cp60GetPack(r.index);}catch(err){if(err?.status===401||err?.status===429||entryScopeLost)break;}
        await new Promise(resolve=>setTimeout(resolve,800));
      }
    }catch{}finally{cp60WarmTask=null;}
  })();
  return cp60WarmTask;
}
function cp60ReadDrafts(){
  const map={};try{for(let i=0;i<localStorage.length;i++){const key=localStorage.key(i);
    if(!key?.startsWith(cp60DraftKey))continue;
    try{const d=JSON.parse(localStorage.getItem(key));if(d?.offlineAttemptId)map[d.offlineAttemptId]=d;}catch{}
  }}catch{}return map;
}
function cp60DraftRecord(s) {
  return {id:s.id,offlineAttemptId:s.offlineAttemptId,ownerPrefix:s.offlinePack.ownerPrefix,
    index:s.offlinePack.index,contentSha:s.offlinePack.contentSha,planNonce:s.planNonce,startNonce:s.startNonce,
    started:s.started,deadline:s.deadline,answers:{...s.answers},selected:s.selected,flags:[...(s.flags||[])],
    ...(s.result?{result:s.result,finished:s.finished}:{}),updatedAt:Date.now()};
}
function cp60SaveDraft(s) {
  try {
    const draft=cp60DraftRecord(s);
    localStorage.setItem(cp60DraftKey+s.offlineAttemptId,JSON.stringify(draft));return true;
  } catch {return false;}
}
async function cp60Begin(course) {
  const index=course.courseIndex;
  const pack=await cp60GetPack(index,{onlineFirst:cp60Connected&&navigator.onLine!==false});
  const id="cp60-"+makeClientOpId(), started=Date.now();
  const state={id,offlineAttemptId:id,offlinePack:pack,planNonce:makeClientOpId(),startNonce:makeClientOpId(),
    view:pack.view,versioned:true,analysisSubject:pack.subject,started,deadline:started+pack.seconds*1000,
    remaining:pack.seconds,answers:{},flags:[],selected:null,result:null};
  const stored=await idbOp("meta","readwrite",s=>s.put({key:"cp60-attempt:"+id,version:cp60Version,ownerPrefix:pack.ownerPrefix,pack}));
  if(stored!=="cp60-attempt:"+id||!cp60SaveDraft(state))throw Object.assign(Error("端末に保存できませんでした。"),{offlinePersistenceError:true});
  return state;
}
function cp60ReviewState(state,result,finished) {
  const pack=state.offlinePack,review={};
  for(const p of state.view.questions.filter(q=>!q.optional||q.number===state.selected).flatMap(q=>q.parts)){
    const base=pack.reviewBySlot?.[p.slot]||{correct:pack.rubric[p.slot]?.correct,answerOnly:true};
    review[p.slot]={...base,chosen:state.answers[p.slot]};
  }
  return {...state,result,finished,remaining:0,review};
}
async function cp60Restore(id) {
  const drafts=cp60ReadDrafts(), draft=drafts[id]||Object.values(drafts).find(d=>d?.syncedId===id),a=cp60Access();
  if(!draft||!a||draft.ownerPrefix!==a.ownerPrefix)throw Error("offline draft unavailable");
  const stored=await idbOp("meta","readonly",s=>s.get("cp60-attempt:"+draft.offlineAttemptId));
  const pack=stored?.pack;
  if(!pack||stored.version!==cp60Version||stored.ownerPrefix!==a.ownerPrefix||pack.contentSha!==draft.contentSha)throw Error("offline pinned edition unavailable");
  const state={...draft,id,offlinePack:pack,view:pack.view,versioned:true,analysisSubject:pack.subject,
    remaining:Math.max(0,Math.ceil((draft.deadline-Date.now())/1000)),result:draft.result||null};
  return draft.result?cp60ReviewState(state,draft.result,draft.finished):state;
}
async function cp60Finalize(s,expired) {
  const pack=s.offlinePack,finished=Math.min(Date.now(),s.deadline);
  const localResult=offlineGradeLocal(s.view,pack.rubric,s.answers,s.selected);
  const state=cp60ReviewState(s,localResult,finished);
  const pendingRecord={offlineAttemptId:s.offlineAttemptId,ownerPrefix:pack.ownerPrefix,index:pack.index,
    title:pack.title,contentSha:pack.scoringContentSha,scoringVersion:pack.scoringVersion||"cp31-past-v1",
    planNonce:s.planNonce,startNonce:s.startNonce,answers:{...s.answers},selected:s.selected,
    flags:[...(s.flags||[])],localResult,startedAt:Math.floor(s.started/1000),completedAt:Math.floor(finished/1000),
    expired:expired||finished===s.deadline,status:"pending"};
  await saveOfflinePendingItem(pendingRecord);
  if(!cp60SaveDraft(state))throw Object.assign(Error("端末に保存できませんでした。"),{offlinePersistenceError:true});
  return state;
}
function cp60Acknowledge(item,res) {
  if(!item.offlineAttemptId?.startsWith("cp60-"))return;
  const map=cp60ReadDrafts();const d=map[item.offlineAttemptId];
  if(d){map[item.offlineAttemptId]={...d,syncedId:res.id};
    const old=Object.values(map).filter(v=>v.ownerPrefix===d.ownerPrefix&&v.syncedId&&v.offlineAttemptId!==current?.offlineAttemptId)
      .sort((a,b)=>b.updatedAt-a.updatedAt).slice(12);
    for(const v of old){try{localStorage.removeItem(cp60DraftKey+v.offlineAttemptId);}catch{}idbOp("meta","readwrite",s=>s.delete("cp60-attempt:"+v.offlineAttemptId)).catch(()=>{});}
    try{localStorage.setItem(cp60DraftKey+item.offlineAttemptId,JSON.stringify(map[item.offlineAttemptId]));}catch{}
  }
  // Keep exact cached packet for reopening the offline result on this browser.
  if(current?.offlineAttemptId===item.offlineAttemptId)refreshSaveStatus();
}
async function cp60WithLocalHistory(route,data,ownerPrefix) {
  const completed=Object.values(cp60ReadDrafts()).filter(d=>d?.ownerPrefix===ownerPrefix&&d.result);
  if(route==="courses"){
    const history=data.history||[],missing=completed.filter(d=>!history.some(h=>h.id===(d.syncedId||d.offlineAttemptId)));
    return {...data,history:[...missing.map(d=>({id:d.syncedId||d.offlineAttemptId,label:(data.courses||[]).find(c=>c.courseIndex===d.index)?.label||"過去問",started:d.started/1000,result:d.result,historyKind:"past",available:true})),...history]};
  }
  const subjectFilter=route.includes("subject=")?route.split("subject=")[1]:"all";
  const entries=(data.entries||[]).filter(e=>subjectFilter==="all"||subjectFilter===e.subject);
  for(const d of completed.filter(d=>!entries.some(e=>e.id===(d.syncedId||d.offlineAttemptId)))){
    const s=await cp60Restore(d.offlineAttemptId).catch(()=>null);if(!s)continue;
    const p=s.offlinePack,r=s.result,score=r.score,maximum=r.maximum,finished=Math.floor(d.finished/1000),subject=p.subject;
    if(!Object.hasOwn({theory:1,power:1,law:1},subject))continue;
    if(route.includes("subject=")&&!route.endsWith("all")&&!route.endsWith(subject))continue;
    const correctCount=Object.values(s.review).filter(reviewMatches).length,questionCount=Object.keys(s.review).length+(r.unselected||0),passLine=Math.ceil(maximum*.6);
    const parts=s.view.questions.flatMap(q=>q.parts.map(part=>{
      const chosen=s.answers[part.slot]||null,active=!q.optional||q.number===s.selected;
      return {slot:part.slot,number:q.number,sub:part.number||"",topic:null,section:null,selected:active,chosen,
        points:part.points,earned:active?(offlineAnswerMatches(p.rubric[part.slot],chosen)?part.points:0):null,
        status:!active?(s.selected===null?"unselected":"excluded"):!chosen?"unanswered":offlineAnswerMatches(p.rubric[part.slot],chosen)?"correct":"wrong"};
    }));
    entries.push({id:d.syncedId||s.id,subject,subjectLabel:{theory:"理論",power:"電力",law:"法規"}[subject],sitting:[subject,p.year,p.term||"annual"].join(":"),
      year:p.year,term:p.term||"annual",sittingLabel:formatPastSitting(p.year,p.term,p.title),label:p.title,
      started:Math.floor(d.started/1000),startedIsoJst:formatPastJst(d.started/1000),finished,finishedJst:formatPastJst(finished),
      score,maximum,correctCount,questionCount,passLine,passed:score>=passLine,
      accuracyPermille:Math.round(correctCount*1000/Math.max(1,questionCount)),accuracyPercent:Number((correctCount*100/Math.max(1,questionCount)).toFixed(1)),
      parts,sections:null,scope:p.sourceComplete===true?"full":p.sourceComplete===false?"partial":"unknown",recordType:d.syncedId?"保存済み":"同期待ち"});
  }
  entries.sort((a,b)=>b.finished-a.finished);
  const sittings=deriveSittingsFromEntries(entries);
  return {...data,entries,sittings,summary:{...(data.summary||{}),totalAttempts:entries.length,
     passedAttempts:entries.filter(e=>e.passed).length,uniqueSittings:sittings.length,
     passedSittings:sittings.filter(e=>e.passed).length,bestScore:bestPast(entries)?.score??null,bestMaximum:bestPast(entries)?.maximum??null,
     latestScore:entries[0]?.score??null}};
}
function cp60HideHeld(){
  entryScopeLost=true;clearInterval(timer);timer=null;current=null;modal?.close();
  app.replaceChildren();main.classList.remove("is-cbt");if(entryAccess)entryAccess.hidden=true;
  if(studyNav)studyNav.hidden=true;if(heldView){heldView.hidden=false;focusHeading(heldView);}
}
window.addEventListener("storage",event=>{
  if(event.key!==cp60OwnerKey)return;
  const a=cp60Access();if(current?.offlinePack&&(!a||a.ownerPrefix!==current.offlinePack.ownerPrefix))cp60HideHeld();
});
async function cp60Reconnect() {
  cp60Connection(navigator.onLine!==false);
  if(!cp60Connected||offline||entryScopeLost||document.documentElement.dataset.cbtChannel==="guest")return;
  try {
    const a=cp60Access();
    if(!a) {if(!current&&!busy&&!modal?.open)home({syncRoute:false,keepMessage:true});return;}
    await api("view-scope"); if(entryScope!=="entitled"){cp60Invalidate();return;}
    const status=await api("sync-status");
    if(status.currentOwnerPrefix!==a.ownerPrefix){
      cp60Invalidate();
      // Old partition is preserved locally, never synced into another.
      if(current?.offlinePack)cp60HideHeld();
      else if(!busy&&!modal?.open)home({syncRoute:false,keepMessage:true});
      return;
    }
    lastSyncStatus=status;
    await flushOfflinePendingQueue({silent:true});
    retiredOfflinePending=await getAllOfflinePending();
    if(current?.offlinePack)refreshSaveStatus();
    if(!current&&!busy&&!modal?.open)home({syncRoute:false,keepMessage:true});
  }catch{}
}


function canUseOnlineSyncQueue() {
  return !offline && document.documentElement.dataset.cbtChannel !== "guest";
}

function readSyncQueue() {
  if (!canUseOnlineSyncQueue()) return {};
  try {
    const raw = localStorage.getItem(syncQueueKey);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
  } catch {
    return {};
  }
}

function writeSyncQueue(map) {
  if (!canUseOnlineSyncQueue()) return false;
  try {
    const entries = Object.entries(map || {});
    if (!entries.length) localStorage.removeItem(syncQueueKey);
    else localStorage.setItem(syncQueueKey, JSON.stringify(map));
    return true;
  } catch {
    return false;
  }
}

function makeClientOpId() {
  return (typeof crypto !== "undefined" && crypto.randomUUID)
    ? crypto.randomUUID()
    : "op-" + Date.now() + "-" + Math.random().toString(16).slice(2, 10);
}

function stagePendingOp(s, action) {
  if (!canUseOnlineSyncQueue() || !s || !s.id) return null;
  const opId = makeClientOpId();
  const q = readSyncQueue();
  q[s.id] = {
    id: s.id,
    label: s.view?.label || "",
    action,
    answers: {...(s.answers || {})},
    selected: s.selected ?? null,
    flags: [...(s.flags || [])],
    write_version: s.write_version,
    clientOpId: opId,
    updatedAt: Date.now(),
    status: "pending",
    error: "",
  };
  return writeSyncQueue(q) ? opId : null;
}

function clearPendingOp(id, clientOpId) {
  if (!canUseOnlineSyncQueue() || !id) return;
  const q = readSyncQueue();
  if (!q[id]) return;
  if (clientOpId && q[id].clientOpId !== clientOpId) return;
  delete q[id];
  writeSyncQueue(q);
}

function markPendingOp(id, clientOpId, status, errorMsg = "") {
  if (!canUseOnlineSyncQueue() || !id) return;
  const q = readSyncQueue();
  if (!q[id]) return;
  if (clientOpId && q[id].clientOpId !== clientOpId) return;
  q[id] = {...q[id], status, error: errorMsg, updatedAt: Date.now()};
  writeSyncQueue(q);
}

function downloadJsonFile(filename, payload) {
  const blob = new Blob([JSON.stringify(payload, null, 2)], {type: "application/json;charset=utf-8"});
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function detectOwnerAuthExpired(error) {
  if (error?.status === 401) return true;
  if (!personalMode || error?.status !== 404) return false;
  try {
    const res = await fetch("/api/sync-status", {cache: "no-store"});
    return res.status === 401;
  } catch {
    return false;
  }
}

function element(tag, text, parent) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (parent) parent.append(node);
  return node;
}

function button(parent, label, action, primary = false) {
  const node = element("button", label, parent);
  node.type = "button";
  if (primary) node.className = "primary";
  node.addEventListener("click", action);
  return node;
}

// CP53: presentation-only controls. Fixed paths; user data is always textContent.
function examHudIcon(parent, kind) {
  const ns = "http://www.w3.org/2000/svg";
  const paths = {
    menu:["M4 6h16M4 12h16M4 18h16"],
    prev:["M15 18l-6-6 6-6"], next:["M9 18l6-6-6-6"],
    list:["M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z"],
    save:["M4 3h13l4 4v14H3V3zM7 3v6h10V3M7 21v-8h10v8"],
    check:["M5 12l4 4L19 6"],
    end:["M6 21V4M6 5c5-3 7 3 12 0v10c-5 3-7-3-12 0"]
  };
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("focusable", "false");
  svg.setAttribute("class", "cp53-icon");
  for (const d of paths[kind] || []) {
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", d);
    svg.append(path);
  }
  parent.append(svg);
}
function examHudLabel(control, kind, label) {
  control.replaceChildren();
  examHudIcon(control, kind);
  const span = element("span", label, control);
  span.className = "cp53-control-label";
  return span;
}
function showMessage(text = "") {
  message.textContent = text;
}

function readStoredSessions() {
  const raw = localStorage.getItem(storageKey);
  const value = raw ? JSON.parse(raw) : {};
  if (!value || typeof value !== "object" || Array.isArray(value)) throw new Error("invalid history");
  return value;
}

function loadLocal() {
  try {
    sessions = Object.assign(Object.create(null), readStoredSessions());
    savedSessions = {...sessions};
  } catch {
    storageReadable = false;
    showMessage("保存済みの履歴を読み込めません。元の履歴は上書きせず、このタブ内で受験を続けられます。");
  }
}

function storeLocal(id) {
  try {
    if (!storageReadable) throw new Error("history unavailable");
    const latest = readStoredSessions();
    if (JSON.stringify(latest[id]) !== JSON.stringify(savedSessions[id])) throw new Error("conflicting history");
    const record = sessions[id];
    localStorage.setItem(storageKey, JSON.stringify({...latest, [id]: record}));
    savedSessions = {...latest, [id]: record};
    sessions = Object.assign(Object.create(null), latest, {[id]: record});
    saveError = false;
    return true;
  } catch {
    saveError = true;
    showMessage("回答を端末に保存できません。保存を再試行してください。このタブを閉じると変更が失われます。");
    return false;
  }
}

function validSession(session) {
  if (!session || !Number.isInteger(session.index) || !offline.courses[session.index]?.view
      || !Array.isArray(session.order) || !session.order.length
      || !session.answers || typeof session.answers !== "object" || Array.isArray(session.answers)
      || (session.flags !== undefined && !Array.isArray(session.flags))
      || !Number.isFinite(session.started) || !Number.isFinite(session.deadline)) return false;
  return new Set(session.order).size === session.order.length &&
    session.order.every(i => Number.isInteger(i) && offline.courses[session.index].view.questions[i]);
}

function rememberedIndex(id) {
  try { return Number(localStorage.getItem("denken3.cbt-position." + id)) || 0; }
  catch { return 0; }
}

function rememberPosition() {
  if (!current) return;
  try { localStorage.setItem("denken3.cbt-position." + current.id, String(questionIndex)); }
  catch { /* Position is a UI preference. Answers have their own save status. */ }
}

function setRoute(id, replace = false) {
  try {
    const state = id ? (directPastReview ? {practice: id, pastListReview: true} : {practice: id}) : {practiceHome: true};
    if (replace) window.history.replaceState(state, "");
    else window.history.pushState(state, "");
  } catch { /* The visible resume button also works in file viewers. */ }
}

function showScreen(isExam) {
  if (studyNav) studyNav.hidden = isExam || !study;
  main.classList.toggle("is-cbt", isExam);
  app.classList.toggle("home-layout", !isExam);
  if (entryAccess) entryAccess.hidden = entryScopeLost || isExam ||
    entryScope !== "public" || (typeof productionCourses!=="function" && location.pathname !== "/history");
}

function focusHeading(heading) {
  heading.tabIndex = -1;
  heading.focus({preventScroll: true});
}

async function api(route, payload, {timeoutMs} = {}) {
  if (entryScopeLost) throw new Error("view scope changed");
  const cp60Read=cp60ReadEligible(route,payload);
  if(cp60Read && navigator.onLine===false && cp60Access()){cp60Connection(false);return cp60ReadFallback(route);}
  if (formalModes) ({route,payload}=formalRequest(route,payload));
  const settings = payload === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)
  };
  if (unifiedEntry && entryScope) settings.headers = {...settings.headers, "X-CBT-View-Scope":entryScope};
  if (formalModes) settings.headers = {...settings.headers,"X-CBT-Mode-Version":"2"};
  const controller = typeof AbortController === "function" ? new AbortController() : null;
  const limitMs = timeoutMs ?? (payload === undefined ? 20000 : 15000);
  const timerId = controller ? setTimeout(() => controller.abort(), limitMs) : null;
  let response;
  try {
    response = await fetch("/api/" + route, {...settings, cache: "no-store", ...(controller ? {signal: controller.signal} : {})});
  } catch (err) {
    if(cp60Access() && (err?.name==="AbortError" || err instanceof TypeError)){
      cp60Connection(false);
      if(cp60Read)return cp60ReadFallback(route);
    }
    if (err && err.name === "AbortError") throw Object.assign(new Error("request timeout"), {timeout: true});
    throw err;
  } finally {
    if (timerId !== null) clearTimeout(timerId);
  }
  if (entryScopeLost) throw new Error("view scope changed");
  if (unifiedEntry) {
    const nextScope = response.headers.get("X-CBT-View-Scope");
    // An unmarked proxy/network error is retryable, not proof that the
    // session changed. An unmarked success is unsafe on a bound tab.
    if (entryScope && nextScope !== entryScope && (nextScope !== null || response.ok)) {
      entryScopeLost = true;
      cp60Invalidate();
      clearInterval(timer);
      timer = null;
      current = null;
      modal?.close();
      app.replaceChildren();
      main.classList.remove("is-cbt");
      if (entryAccess) entryAccess.hidden = true;
      if (studyNav) studyNav.hidden = true;
      if (heldView) {
        heldView.hidden = false;
        focusHeading(heldView);
      }
      throw new Error("view scope changed");
    }
    if (response.ok && (nextScope === "public" || nextScope === "entitled")) {
      entryScope = nextScope;
      if(nextScope==="public"&&cp60ReadLease())cp60Invalidate();
    }
  }
  if (!response.ok) {
    const rejection=await response.json().catch(()=>null);
    throw Object.assign(new Error("attempt operation rejected"), {status:response.status,reasonCode:rejection?.reasonCode});
  }
  // An older worker (for example after code rollback) must never be
  // interpreted as v2; old A and B refer to different exams.
  if (formalModes && response.headers.get("X-CBT-Mode-Version") !== "2")
    throw new Error("mode protocol mismatch");
  const result = await response.json();
  if (entryScopeLost) throw new Error("view scope changed");
  cp60Connection(true);
  if(cp60Read&&entryScope==="entitled"){
    const ownerPrefix=response.headers.get("X-CBT-Offline-Owner");
    if(/^[a-f0-9]{12}$/.test(ownerPrefix||"")){
      cp60ReadsForCache.set(route,{data:result,ownerPrefix});
      cp60SaveRead(route,result,ownerPrefix).catch(()=>{});
    }
  }
  return formalModes ? formalResponse(result) : result;
}

function localView(session) {
  const base = offline.courses[session.index];
  return {...base.view, label: session.label || base.label, maximum: session.maximum ?? base.view.maximum,
    seconds: session.seconds ?? base.view.seconds, note: session.note || "",
    questions: session.order.map((i, n) => ({...base.view.questions[i],
    number: base.shuffled ? String(n + 1) : base.view.questions[i].number}))};
}

function reviewMatches(key, chosen = key.chosen) {
  return typeof chosen === "string" && /^[1-5]$/.test(chosen) &&
    (Array.isArray(key.accepted_ordinals) ? key.accepted_ordinals.includes(Number(chosen)) : chosen === String(key.correct));
}

function localOutcome(session) {
  const base = offline.courses[session.index];
  const view = localView(session);
  const optional = view.questions.filter(q => q.optional);
  const route = session.selected ?? null;
  const questions = view.questions.filter(q => !q.optional || q.number === route);
  const review = {};
  let score = 0;
  let unanswered = 0;
  for (const q of questions) {
    for (const part of q.parts) {
      const key = base.keys[part.slot];
      const chosen = session.answers[part.slot];
      if (reviewMatches(key,chosen)) score += part.points;
      if (!chosen) unanswered++;
      review[part.slot] = {...key, chosen};
    }
  }
  const result = {score, maximum: view.maximum, unanswered};
  if (optional.length && route === null) result.unselected = optional[0].parts.length;
  return {result, review};
}

function localAssembly(request) {
  const catalog = offline.assembly.subjects[request.subject];
  const entries = offline.assembly.courses[catalog.index];
  const ids = new Set();
  const families = new Set();
  for (const previous of Object.values(sessions)) {
    const source = offline.assembly.courses[previous.index] || [];
    for (const i of previous.order) {
      if (!source[i]) continue;
      ids.add(source[i].id);
      families.add(source[i].family);
    }
  }
  let sets = [];
  for (let size = request.size; size > 0 && !sets.length; size--) {
    sets = (catalog.sets[size] || []).filter(order => request.mode === "random" || order.every(
      i => !ids.has(entries[i].id) && !families.has(entries[i].family)));
  }
  if (!sets.length) return null;
  const seed = crypto.getRandomValues(new Uint32Array(1))[0];
  const order = [...sets[seed % sets.length]];
  // Linear congruential shuffle for offline replay. The actual order is also saved.
  let rng = seed;
  for (let i = order.length - 1; i > 0; i--) {
    rng = (Math.imul(rng, 1664525) + 1013904223) >>> 0;
    const j = rng % (i + 1);
    [order[i], order[j]] = [order[j], order[i]];
  }
  const course = offline.courses[catalog.index];
  const maximum = order.reduce((total, i) => total + course.view.questions[i].parts.reduce(
    (sum, part) => sum + part.points, 0), 0);
  const modeLabel = request.mode === "unseen" ? "初見優先" : "ランダム";
  return {index: catalog.index, order, seed, version: offline.assembly.revision, maximum,
    seconds: Math.max(10, 4 * order.length) * 60, label: catalog.label + " " + modeLabel + "部分演習",
    note: "監査済み共同作問から " + order.length + "問。" +
      (order.length < request.size ? "希望より " + (request.size - order.length) + "問不足。" : "") +
      (request.mode === "random" ? "既に見た問題を含む場合があります。" : "")};
}


function localSession(id, finalize = false) {
  const s = sessions[id];
  if (!validSession(s)) throw new Error("unknown or incompatible session");
  const expired = Date.now() >= s.deadline;
  if (!s.final && expired && finalize) {
    sessions[id] = {...s, final: true, finished: s.deadline};
    storeLocal(id);
  }
  const graded = s.final || expired;
  return {id, view: localView(s), selected: s.selected ?? null, answers: {...s.answers},
    deadline: s.deadline, started: s.started, finished: s.finished,
    flags: [...(s.flags || [])], result: null, ...(graded ? localOutcome(s) : {})};
}

function courseMeta(course) {
  if (!course.view) return course;
  const {questions, seconds, maximum} = course.view;
  const listed = questions.reduce((n, q) => n + q.parts.length, 0);
  const optional = questions.filter(q => q.optional);
  const graded = listed - optional.slice(1).reduce((n, q) => n + q.parts.length, 0);
  return {...course, count: questions.length, listed, graded, optional: optional.length, seconds, maximum};
}

function courseMode(label, versioned = false) {
  if(typeof productionCourses==="function"){
    const fixed=courseList.find(c=>c.label===label);
    return fixed && courseKinds[fixed.kind] ? courseKinds[fixed.kind] : "過去の受験";
  }
  if (versioned && / [EF] 承認済みバンク · /.test(label)) return "承認済みバンク · 部分演習";
  if (versioned && main.hasAttribute("data-cbt-unified"))
    return /公式|公表過去問/.test(label) ? "公式過去問参照" : "学習教材";
  if (versioned) return "隔離検証用教材";
  if (label.includes("基礎練習")) return "基礎練習";
  if (label.includes("固定模試")) return "固定模試";
  if (label.includes("シャッフル")) return "シャッフル演習";
  return "部分演習";
}

function formatDuration(seconds) {
  const n = Math.max(0, Math.ceil(seconds));
  return Math.floor(n / 60) + "分" + (n % 60 ? n % 60 + "秒" : "");
}

function courseFacts(c) {
  if (!Number.isFinite(c.count)) return "";
  const targets = c.listed === c.graded ? c.graded + "解答欄" :
    "採点 " + c.graded + "欄 / 表示 " + c.listed + "欄";
  return c.count + "大問 · " + targets + " · " + c.maximum + "点 · " + formatDuration(c.seconds);
}

function createDialog(title, style, fill, onClose) {
  if (modal) return null;
  const invoker = document.activeElement;
  const dialog = element("dialog", undefined, document.body);
  if (style) dialog.className = style;
  modal = dialog;
  const bar = element("header", undefined, dialog);
  bar.className = "dialog-bar";
  element("h2", title, bar).id = "dialog-title";
  dialog.setAttribute("aria-labelledby", "dialog-title");
  const close = button(bar, "閉じる", () => dialog.close());
  const inner = element("div", undefined, dialog);
  inner.className = "dialog-inner";
  dialog.addEventListener("close", () => {
    if (modal === dialog) modal = null;
    dialog.remove();
    const moved = onClose?.();
    if (!moved && invoker?.isConnected) invoker.focus({preventScroll: true});
  }, {once: true});
  fill(inner, dialog);
  dialog.showModal();
  close.focus({preventScroll:true});
  return dialog;
}

const pastReviewNotice = "採点・正誤・正答を確認。収録された詳細解説は提出後の復習画面で閲覧できます。";

// CP60: preserve the confirmation sheet until the exam has been received.
// A network delay must not expose the home or previous-result screen again.
async function startFromDialog(dialog, control, value, question) {
  if (!dialog.open || busy || dialog.dataset.startPending === "true") return;
  const controls = Array.from(dialog.querySelectorAll("button:not([disabled])"));
  const cancel = event => event.preventDefault();
  const label = control.textContent;
  const inner = dialog.querySelector(".dialog-inner");
  let status = inner.querySelector("[data-start-status]");
  if (!status) {
    status = element("p", "", inner);
    status.dataset.startStatus = "true";
    status.className = "secondary";
    status.setAttribute("role", "status");
  }
  dialog.dataset.startPending = "true";
  dialog.setAttribute("aria-busy", "true");
  dialog.addEventListener("cancel", cancel);
  controls.forEach(node => {node.disabled = true;});
  control.textContent = "開始中…";
  status.textContent = "試験画面を準備しています。";
  try {
    await open(value, true, {question, startDialog:dialog});
  } finally {
    dialog.removeEventListener("cancel", cancel);
    dialog.removeAttribute("aria-busy");
    delete dialog.dataset.startPending;
    if (dialog.open) {
      controls.forEach(node => {node.disabled = false;});
      control.textContent = label;
      status.textContent = (message.textContent || "受験を開始できませんでした。通信状態を確認して再試行してください。")
        + (startRequest ? " 開始済みの場合は再送で同じ受験を開きます。" : "");
      control.focus({preventScroll:true});
    }
  }
}

function startConfirmation(value, {question = null} = {}) {
  if (busy) return;
  const fixed = typeof value === "number" ? courseList[value] : null;
  createDialog("受験を始める", "sheet", (inner, dialog) => {
    if (fixed) {
      element("h3", fixed.label, inner);
      element("p", courseMode(fixed.label, fixed.versioned) + " · " + courseFacts(fixed), inner);
      if (fixed.optional) element("p", "選択Bは表示された候補から1大問を選びます。", inner);
      if (question) element("p", "新しい受験を開始し、" + questionName({number:question}) + "を表示します。選択Bは受験画面で選べます。", inner);
    } else {
      element("p", ({theory:"理論", power:"電力", law:"法規"})[value.subject] + " · " +
        (value.mode === "unseen" ? "初見優先" : "ランダム") + "の部分演習", inner);
      element("p", "最大" + value.size + "大問。編成結果に応じた制限時間と配点で開始します。", inner);
    }
    element("p", "開始すると計時します。採点結果は提出または締切後に表示します。", inner);
    element("p", fixed?.kind === "past" ? pastReviewNotice : fixed?.versioned && main.hasAttribute("data-cbt-unified") ?
      (document.documentElement.dataset.cbtChannel==="guest" ? "問題は公式PDFで確認します。" : "法規は教材に表示された基準日を確認してください。") :
      fixed?.versioned ? (personalMode
      ? "本人専用の学習教材です。法規は表示された基準日を確認してください。"
      : "動作検証専用です。学習用の承認はありません。") : document.querySelector('link[rel="manifest"]')
      ? "AI生成の学習用問題です。" : "本人専用のAI生成練習です。正式承認前の教材です。", inner).className = "secondary";
    const start = button(inner, "開始する", () => startFromDialog(dialog, start, value, question), true);
    start.autofocus = true;
  });
}

let pastScoreCache = null;
let pastScoreLoaded = false;
let pastScorePromise = null;

function resetPastScoreCache() {
  pastScoreCache = null;
  pastScoreLoaded = false;
  pastScorePromise = null;
}

function formatPastJst(epochSeconds) {
  const d = new Date((Math.floor(epochSeconds) + 9 * 3600) * 1000);
  const p = n => String(n).padStart(2, "0");
  return d.getUTCFullYear() + "/" + p(d.getUTCMonth() + 1) + "/" + p(d.getUTCDate()) + " " + p(d.getUTCHours()) + ":" + p(d.getUTCMinutes());
}

function formatPastSitting(year, term, fallback) {
  if (Number.isInteger(year) && year >= 1900 && year <= 2200) {
    const era = year >= 2019 ? "R" + (year - 2018) : year >= 1989 ? "H" + (year - 1988) : year + "年";
    return era + ({first:"上", second:"下", annual:""}[term] || "");
  }
  return fallback || "過去問";
}

function courseSittingKey(course) {
  if (!course || !course.subject || !Number.isInteger(course.year)) return null;
  const term = course.term || (/下期/.test(course.label || "") ? "second" : /上期/.test(course.label || "") ? "first" : "annual");
  return course.subject + ":" + course.year + ":" + term;
}

function comparePastRate(a,b) {
  const diff=BigInt(a.score)*BigInt(b.maximum)-BigInt(b.score)*BigInt(a.maximum);
  return diff===0n?0:diff>0n?1:-1;
}
const bestPast=group=>group.reduce((best,item)=>!best||comparePastRate(item,best)>0?item:best,null);
const pastScoreLabel=(score,maximum)=>score==null?"—":maximum==null||maximum===100?score+"点":score+" / "+maximum+"点";
function previousPastDelta(item,prior){return prior&&item.maximum===prior.maximum?item.score-prior.score:null;}
function deriveSittingsFromEntries(entries) {
  const asc = [...entries].reverse();
  const bySitting = new Map();
  for (const e of asc) {
    const k = e.sitting || (e.subject + ":" + e.label);
    if (!bySitting.has(k)) bySitting.set(k, []);
    bySitting.get(k).push(e);
  }
  const list = [];
  for (const [k, group] of bySitting.entries()) {
    const scores = group.map(x => x.score);
    const best=bestPast(group);
    const latest = group[group.length - 1];
    const prev = group.length > 1 ? group[group.length - 2] : null;
    list.push({
      sitting: latest.sitting || k,
      subject: latest.subject,
      subjectLabel: latest.subjectLabel,
      year: latest.year ?? null,
      term: latest.term ?? null,
      sittingLabel: latest.sittingLabel,
      label: latest.label,
      attemptCount: group.length,
      bestScore:best.score,
      maximum:best.maximum,
      passLine:best.passLine,
      passed:group.some(x=>x.passed),
      latestScore: latest.score,
      latestFinished: latest.finished,
      latestFinishedJst: latest.finishedJst,
      latestDelta:previousPastDelta(latest,prev),
      scores,
      progression:group.every(x=>x.maximum===latest.maximum)?scores.join(" → ")+"点":
        group.map(x=>x.score+"/"+x.maximum).join(" → ")+"点",
      latestAttemptId: latest.id,
    });
  }
  list.sort((a, b) => b.latestFinished - a.latestFinished);
  return list;
}

function localPastScoreHistory(subjectFilter = "all") {
  const labels = {theory:"理論", power:"電力", law:"法規"};
  const subjectCounts = {all:0, theory:0, power:0, law:0};
  const rows = [];
  for (const [id, item] of Object.entries(sessions)) {
    if (!validSession(item)) continue;
    const s = localSession(id);
    if (!s.result) continue;
    const course = offline.courses[item.index];
    if (course.kind && course.kind !== "past") continue;
    const subject = course.subject || ({理論:"theory",電力:"power",法規:"law"})[s.view.label.match(/^(理論|電力|法規)/)?.[1]] || null;
    if (!subject || !labels[subject]) continue;
    subjectCounts.all++;
    subjectCounts[subject]++;
    if (subjectFilter !== "all" && subject !== subjectFilter) continue;
    const values = Object.values(s.review || {});
    const correctCount = values.filter(r => reviewMatches(r)).length;
    const questionCount = values.length + (s.result.unselected || 0);
    const finished = Math.floor((s.finished || s.started) / 1000);
    const maximum = s.result.maximum;
    const score = s.result.score;
    const passLine = maximum === 100 ? 60 : Math.ceil(maximum * 3 / 5);
    const accuracyPermille = questionCount > 0 ? Math.round(correctCount * 1000 / questionCount) : Math.round(score * 1000 / maximum);
    rows.push({
      id, subject, subjectLabel: labels[subject],
      sitting: course.year ? subject + ":" + course.year + ":" + (course.term || "annual") : subject + ":" + s.view.label,
      year: course.year || null, term: course.term || null,
      sittingLabel: formatPastSitting(course.year, course.term, s.view.label),
      label: s.view.label, finished, finishedJst: formatPastJst(finished),
      score, maximum, correctCount, questionCount, accuracyPermille,
      accuracyPercent: Number((accuracyPermille / 10).toFixed(1)),
      passLine, passed: score >= passLine,
    });
  }
  rows.sort((a, b) => a.finished - b.finished);
  const bySitting = new Map();
  for (const r of rows) {
    if (!bySitting.has(r.sitting)) bySitting.set(r.sitting, []);
    bySitting.get(r.sitting).push(r);
  }
  const entries = [];
  for (const group of bySitting.values()) {
    const best=bestPast(group);
    group.forEach((item, idx) => entries.push({
      ...item, attemptNumber: idx + 1, sittingAttemptCount: group.length,
      sittingBestScore:best.score,sittingBestMaximum:best.maximum,
      deltaFromPrevious:previousPastDelta(item,idx===0?null:group[idx-1]),
      isBest:comparePastRate(item,best)===0,
    }));
  }
  entries.sort((a, b) => b.finished - a.finished);
  const sittings = deriveSittingsFromEntries(entries);
  return {
    kind: "past", subject: subjectFilter, truncated: false,
    summary: {
      totalAttempts: entries.length,
      passedAttempts: entries.filter(x => x.passed).length,
      uniqueSittings: sittings.length,
      passedSittings: sittings.filter(x => x.passed).length,
      bestScore:bestPast(entries)?.score??null,
      bestMaximum:bestPast(entries)?.maximum??null,
      latestScore: entries.length ? entries[0].score : null,
      subjectCounts,
    },
    sittings,
    entries,
  };
}

function ensurePastScoreCache(onReady) {
  if (pastScoreLoaded) return;
  if (offline) {
    pastScoreCache = localPastScoreHistory("all");
    pastScoreLoaded = true;
    return;
  }
  if (document.documentElement.dataset.cbtChannel === "guest") {
    pastScoreLoaded = true;
    return;
  }
  if (!courseList.some(c => c.kind === "past")) return;
  if (!pastScorePromise) {
    pastScorePromise = api("past-history").then(data => {
      pastScoreCache = data;
      pastScoreLoaded = true;
      return data;
    }).catch(() => {
      pastScoreLoaded = true;
      return null;
    });
  }
  if (onReady) pastScorePromise.then(data => { if (data) onReady(); });
}

function findPastSittingSummary(course) {
  if (!pastScoreCache) return null;
  const sittings = pastScoreCache.sittings || deriveSittingsFromEntries(pastScoreCache.entries || []);
  const key = courseSittingKey(course);
  if (key) {
    const byKey = sittings.find(s => s.sitting === key);
    if (byKey) return byKey;
  }
  return sittings.find(s => s.subject === course.subject && s.label === course.label) || null;
}

function appendPastScoreBar(parent, score, maximum, passLine) {
  const max = maximum > 0 ? maximum : 100;
  const line = passLine > 0 ? passLine : 60;
  const pct = Math.max(0, Math.min(100, Math.round(score * 100 / max)));
  const passPct = Math.max(0, Math.min(100, Math.round(line * 100 / max)));
  const wrap = element("div", undefined, parent);
  wrap.className = "past-scorebar-wrap";
  const track = element("div", undefined, wrap);
  track.className = "past-scorebar-track";
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", "得点バー");
  track.setAttribute("aria-valuemin", "0");
  track.setAttribute("aria-valuemax", String(max));
  track.setAttribute("aria-valuenow", String(score));
  const fill = element("div", undefined, track);
  fill.className = "past-scorebar-fill" + (score < line ? " is-fail" : "");
  fill.style.width = pct + "%";
  const tick = element("span", undefined, track);
  tick.className = "past-scorebar-tick";
  tick.style.left = passPct + "%";
  tick.setAttribute("aria-hidden", "true");
  const label = element("span", line + "点", wrap);
  label.className = "past-scorebar-tick-label";
  label.style.left = passPct + "%";
  label.setAttribute("aria-hidden", "true");
  return wrap;
}

function appendPastDeltaChip(parent, delta, isFirst=true) {
  const text = delta === null ? (isFirst?"初回":"満点が異なるため差分なし") : delta > 0 ? "前回比 +" + delta + "点" : delta < 0 ? "前回比 " + delta + "点" : "前回比 ±0点";
  const node = element("span", text, parent);
  node.className = "past-delta-chip " + (delta === null || delta === 0 ? "past-delta-even" : delta > 0 ? "past-delta-up" : "past-delta-down");
  return node;
}

const pastFullThresholds = {theory: 15, power: 14, law: 9};

function isPastFullSitting(course) {
  // Source-verified completeness outranks the modern question-count heuristic.
  // Historical papers were often shorter; some incomplete law sets are longer.
  if (typeof course?.sourceComplete === "boolean") return course.sourceComplete;
  const min = pastFullThresholds[course && course.subject];
  if (!min || !Number.isFinite(course && course.count)) return true;
  return course.count >= min;
}

function pastQuestionCountBadgeText(course) {
  if (!Number.isFinite(course && course.count)) return "";
  return isPastFullSitting(course) ? (course.count + "問") : (course.count + "問のみ");
}

function renderPastSubjectSummary(parent, subjectName, fullCourses, partialCount = 0) {
  if ((!fullCourses || !fullCourses.length) && !partialCount) return null;
  const list = fullCourses || [];
  const total = list.length;
  let attempted = 0;
  let passed = 0;
  let best = null;
  for (const c of list) {
    const st = findPastSittingSummary(c);
    if (!st) continue;
    attempted++;
    if (st.passed) passed++;
    const candidate={score:st.bestScore,maximum:st.maximum};
    if(!best||comparePastRate(candidate,best)>0)best=candidate;
  }
  const box = element("section", undefined, parent);
  box.className = "past-subject-summary";
  box.setAttribute("aria-label", subjectName + "の成績サマリー");
  const head = element("div", undefined, box);
  head.className = "past-sum-head";
  element("span", subjectName + "の達成状況", head).className = "past-sum-title";
  const frac = element("span", undefined, head);
  frac.className = "past-sum-fraction";
  element("b", String(passed), frac);
  frac.append(" / " + total + "回 合格");
  const track = element("div", undefined, box);
  track.className = "past-progress-track";
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", subjectName + "の合格進捗");
  track.setAttribute("aria-valuemin", "0");
  track.setAttribute("aria-valuemax", String(total));
  track.setAttribute("aria-valuenow", String(passed));
  const fill = element("div", undefined, track);
  fill.className = "past-progress-fill";
  fill.style.width = (total > 0 ? Math.round(passed * 100 / total) : 0) + "%";
  const kpis = element("dl", undefined, box);
  kpis.className = "past-sum-kpis";
  for (const [k, v, cls] of [
    ["受験済み", attempted + " / " + total, ""],
    ["合格達成", passed + "回", passed > 0 ? "is-pass" : ""],
    ["最高得点",pastScoreLabel(best?.score,best?.maximum),""],
  ]) {
    const cell = element("div", undefined, kpis);
    cell.className = "past-sum-kpi";
    element("dt", k, cell);
    const dd = element("dd", v, cell);
    if (cls) dd.className = cls;
  }
  if (partialCount > 0) {
    const note = total > 0
      ? "フル収録回基準（一部収録 " + partialCount + "回は別枠）"
      : "フル収録回なし（一部収録 " + partialCount + "回は別枠）";
    element("p", note, box).className = "past-sum-note";
  }
  return box;
}

function renderPastSittingCard(parent, course, onStart) {
  const st = findPastSittingSummary(course);
  const isFull = isPastFullSitting(course);
  const state = !st ? "unattempted" : st.passed ? "pass" : "fail";
  const card = element("div", undefined, parent);
  card.className = "course-row past-sitting-item";
  card.dataset.pastState = state;
  card.dataset.pastScope = isFull ? "full" : "partial";
  const head = element("div", undefined, card);
  head.className = "past-item-head";
  const heading = element("div", undefined, head);
  heading.className = "past-item-heading";
  element("strong", course.label, heading);
  const countText = pastQuestionCountBadgeText(course);
  const metaLine = element("div", undefined, heading);
  metaLine.className = "past-item-meta-line";
  if (countText) {
    const countBadge = element("span", countText, metaLine);
    countBadge.className = "past-count-badge" + (isFull ? "" : " is-partial");
  }
  element("p", courseFacts(course), metaLine).className = "past-item-facts";
  const badgeText = !st ? "未受験" : st.passed ? "合格ライン" : (st.passLine === 60 ? "60点未満" : st.passLine + "点未満");
  const badge = element("span", badgeText, head);
  badge.className = "past-badge " + (!st ? "past-badge-unattempted" : st.passed ? "past-badge-pass" : "past-badge-fail");

  if (st) {
    const metrics = element("div", undefined, card);
    metrics.className = "past-item-metrics";
    const scoreLine = element("div", undefined, metrics);
    scoreLine.className = "past-item-scoreline";
    const hero = element("span", undefined, scoreLine);
    hero.className = "past-hero-wrap";
    element("span", String(st.bestScore), hero).className = "past-hero-score";
    element("span", "/ " + st.maximum + "点", hero).className = "past-hero-unit";
    element("span", "最高・" + st.attemptCount + "回", hero).className = "past-hero-sub";
    appendPastDeltaChip(scoreLine,st.latestDelta,st.attemptCount===1);
    appendPastScoreBar(metrics, st.bestScore, st.maximum, st.passLine);
    const prog = element("div", undefined, metrics);
    prog.className = "past-row-prog";
    const progMain = element("span", undefined, prog);
    progMain.className = "past-row-prog-main";
    element("span", "推移", progMain).className = "past-row-prog-label";
    element("span", st.progression, progMain).className = "past-row-prog-val";
  }

  const actions = element("div", undefined, card);
  actions.className = "past-row-actions" + (st ? "" : " is-single");
  if (st) {
    const histBtn = button(actions, "履歴", () => openPastScoreHistory({
      subject: course.subject, sitting: st.sitting, sittingTitle: course.label,
    }));
    histBtn.className = "past-row-history-btn";
    histBtn.setAttribute("aria-label", course.label + " 点数履歴");
  }
  button(actions, "開始", onStart, true).setAttribute("aria-label", course.label + " 開始");
  return card;
}

function renderPastSittingGroups(parent, subjectName, subjectAllRows, visibleRows, yearFiltered, onStart) {
  const fullAll = subjectAllRows.filter(isPastFullSitting);
  const partialAll = subjectAllRows.filter(r => !isPastFullSitting(r));
  const fullVisible = visibleRows.filter(isPastFullSitting);
  const partialVisible = visibleRows.filter(r => !isPastFullSitting(r));
  renderPastSubjectSummary(parent, subjectName, fullAll, partialAll.length);
  const listWrap = element("div", undefined, parent);
  listWrap.className = "past-sitting-list";
  for (const r of fullVisible) renderPastSittingCard(listWrap, r, () => onStart(r));
  if (!fullVisible.length && partialVisible.length) {
    element("p", "該当するフル収録回はありません。下の一覧から一部収録回を確認できます。", listWrap).className = "past-history-empty";
  }
  if (partialVisible.length) {
    const details = element("details", undefined, parent);
    details.className = "past-partial-section";
    if (yearFiltered && !fullVisible.length) details.open = true;
    const summary = element("summary", undefined, details);
    element("span", "一部収録回（古い年度・抜粋）", summary);
    element("span", partialVisible.length + "件", summary).className = "past-partial-count";
    const partialList = element("div", undefined, details);
    partialList.className = "past-sitting-list past-partial-list";
    for (const r of partialVisible) renderPastSittingCard(partialList, r, () => onStart(r));
  }
  return {fullAll, partialAll, fullVisible, partialVisible};
}

function openPastScoreHistory(options = "all") {
  const opts = typeof options === "string" ? {subject: options} : (options || {});
  let activeSubject = ["all","theory","power","law"].includes(opts.subject) ? opts.subject : "all";
  let activeView = opts.view === "timeline" ? "timeline" : "sittings";
  let activeSitting = opts.sitting || null;
  let activeSittingTitle = opts.sittingTitle || null;
  let requestSeq = 0;
  let reopenId = null;
  let latestData = null;

  createDialog("過去問そのまま · 点数履歴", "sheet past-history-dialog", (inner, dialog) => {
    const titleNode = dialog.querySelector("#dialog-title");
    const backBtn = button(inner, "← すべての年度回に戻る", () => {
      activeSitting = null;
      activeSittingTitle = null;
      activeView = "sittings";
      load("all");
    });
    backBtn.className = "past-history-back";
    backBtn.hidden = !activeSitting;

    const viewBar = element("div", undefined, inner);
    viewBar.className = "past-history-views";
    viewBar.setAttribute("role", "group");
    viewBar.setAttribute("aria-label", "点数履歴の表示切替");
    const viewButtons = new Map();

    const filters = element("div", undefined, inner);
    filters.className = "past-history-filters";
    filters.setAttribute("role", "group");
    filters.setAttribute("aria-label", "点数履歴の科目フィルタ");
    const filterButtons = new Map();

    const content = element("div", undefined, inner);
    content.setAttribute("aria-live", "polite");

    function renderAttemptCard(ol, item, showSittingHeading) {
      const card = element("li", undefined, ol);
      card.className = "past-history-card";
      card.dataset.attemptId = item.id;
      card.dataset.subject = item.subject;
      card.dataset.pastState = item.passed ? "pass" : "fail";
      if (item.sitting) card.dataset.sitting = item.sitting;
      const head = element("div", undefined, card);
      head.className = "past-card-head";
      const headText = element("div", undefined, head);
      element("p", showSittingHeading ? (item.subjectLabel + " " + item.sittingLabel) : (item.attemptNumber + "回目"), headText).className = "past-card-title";
      element("p", item.finishedJst + " JST", headText).className = "past-card-date";
      const badge = element("span", item.passed ? "合格ライン" : (item.passLine === 60 ? "60点未満" : item.passLine + "点未満"), head);
      badge.className = "past-badge " + (item.passed ? "past-badge-pass" : "past-badge-fail");
      const scoreRow = element("div", undefined, card);
      scoreRow.className = "past-card-score";
      element("span", item.score + " / " + item.maximum + "点", scoreRow).className = "past-score-main";
      const acc = item.questionCount != null && item.correctCount != null
        ? "正答 " + item.correctCount + "/" + item.questionCount + "問（" + Number(item.accuracyPercent).toFixed(1) + "%）"
        : "正答率 " + Number(item.accuracyPercent).toFixed(1) + "%";
      element("span", acc, scoreRow).className = "past-score-acc";
      appendPastScoreBar(card, item.score, item.maximum, item.passLine);
      const meta = element("div", undefined, card);
      meta.className = "past-card-meta";
      if (showSittingHeading) element("span", item.attemptNumber + "回目（計" + item.sittingAttemptCount + "回）", meta);
      element("span","最高 "+pastScoreLabel(item.sittingBestScore,item.sittingBestMaximum),meta);
      appendPastDeltaChip(meta,item.deltaFromPrevious,item.attemptNumber===1);
      const cardActions = element("div", undefined, card);
      cardActions.className = "past-card-actions";
      button(cardActions, "結果を見る", () => {
        reopenId = item.id;
        dialog.close();
      });
    }

    function syncControls() {
      const inDetail = Boolean(activeSitting);
      backBtn.hidden = !inDetail;
      viewBar.hidden = inDetail;
      filters.hidden = inDetail;
      for (const [k, btn] of viewButtons) btn.setAttribute("aria-pressed", String(k === activeView));
      for (const [k, btn] of filterButtons) btn.setAttribute("aria-pressed", String(k === activeSubject));
      if (!inDetail && titleNode) titleNode.textContent = "過去問そのまま · 点数履歴";
    }

    function renderData(data) {
      latestData = data;
      content.replaceChildren();
      syncControls();
      const allEntries = data.entries || [];
      const allSittings = data.sittings || deriveSittingsFromEntries(allEntries);

      if (activeSitting) {
        const sittingInfo = allSittings.find(s => s.sitting === activeSitting) || null;
        const sittingEntries = allEntries.filter(e => e.sitting === activeSitting);
        if (titleNode) {
          titleNode.textContent = (sittingInfo ? (sittingInfo.subjectLabel + " " + sittingInfo.sittingLabel) : (activeSittingTitle || "年度回")) + " · 点数履歴";
        }
        if (!sittingEntries.length) {
          element("p", "この年度回の採点済み履歴はまだありません。", content).className = "past-history-empty";
          return;
        }
        const summary = element("dl", undefined, content);
        summary.className = "past-history-summary";
        const best=sittingInfo?{score:sittingInfo.bestScore,maximum:sittingInfo.maximum}:bestPast(sittingEntries);
        const passed = sittingInfo ? sittingInfo.passed : sittingEntries.some(x => x.passed);
        for (const [k, v] of [
          ["受験回数", sittingEntries.length + "回"],
          ["最高点",pastScoreLabel(best.score,best.maximum)],
          ["判定", passed ? "合格ライン" : "合格ライン未満"],
        ]) {
          const box = element("div", undefined, summary);
          box.className = "past-history-stat";
          element("dt", k, box);
          element("dd", v, box);
        }
        if (sittingInfo) {
          const banner = element("div", undefined, content);
          banner.className = "past-sitting-banner";
          element("span", "点数推移：", banner);
          element("strong", sittingInfo.progression, banner);
        }
        const ol = element("ol", undefined, content);
        ol.className = "past-history-list";
        for (const item of sittingEntries) renderAttemptCard(ol, item, false);
        return;
      }

      const s = data.summary || {};
      const summary = element("dl", undefined, content);
      summary.className = "past-history-summary";
      const stats = activeView === "sittings"
        ? [
            ["受験年度回", (s.uniqueSittings ?? allSittings.length) + "回分"],
            ["合格ライン", (s.passedSittings ?? allSittings.filter(x => x.passed).length) + "回分"],
            ["最高点",pastScoreLabel(s.bestScore,s.bestMaximum)],
          ]
        : [
            ["受験数", (s.totalAttempts ?? 0) + "回"],
            ["合格ライン", (s.passedAttempts ?? 0) + "回"],
            ["最高点",pastScoreLabel(s.bestScore,s.bestMaximum)],
          ];
      for (const [k, v] of stats) {
        const box = element("div", undefined, summary);
        box.className = "past-history-stat";
        element("dt", k, box);
        element("dd", v, box);
      }

      if (activeView === "sittings") {
        if (!allSittings.length) {
          element("p", "この条件の採点済み履歴はまだありません。", content).className = "past-history-empty";
          return;
        }
        const ol = element("ol", undefined, content);
        ol.className = "past-history-list";
        for (const st of allSittings) {
          const card = element("li", undefined, ol);
          card.className = "past-history-card past-sitting-card";
          card.dataset.sitting = st.sitting;
          card.dataset.subject = st.subject;
          card.dataset.pastState = st.passed ? "pass" : "fail";
          const head = element("div", undefined, card);
          head.className = "past-card-head";
          const headText = element("div", undefined, head);
          element("p", st.subjectLabel + " " + st.sittingLabel, headText).className = "past-card-title";
          element("p", "最新 " + st.latestFinishedJst + " JST", headText).className = "past-card-date";
          const badge = element("span", st.passed ? "合格ライン" : (st.passLine === 60 ? "60点未満" : st.passLine + "点未満"), head);
          badge.className = "past-badge " + (st.passed ? "past-badge-pass" : "past-badge-fail");
          const scoreRow = element("div", undefined, card);
          scoreRow.className = "past-card-score";
          element("span", "最高 " + st.bestScore + " / " + st.maximum + "点", scoreRow).className = "past-score-main";
          element("span", "受験 " + st.attemptCount + "回", scoreRow).className = "past-score-acc";
          appendPastScoreBar(card, st.bestScore, st.maximum, st.passLine);
          const prog = element("div", undefined, card);
          prog.className = "past-row-prog";
          const progMain = element("span", undefined, prog);
          progMain.className = "past-row-prog-main";
          element("span", "推移", progMain).className = "past-row-prog-label";
          element("span", st.progression, progMain).className = "past-row-prog-val";
          appendPastDeltaChip(prog,st.latestDelta,st.attemptCount===1);
          const cardActions = element("div", undefined, card);
          cardActions.className = "past-card-actions";
          button(cardActions, "詳細履歴を見る", () => {
            activeSitting = st.sitting;
            activeSittingTitle = st.label;
            renderData(latestData);
          });
        }
        return;
      }

      if (!allEntries.length) {
        element("p", "この条件の採点済み履歴はまだありません。", content).className = "past-history-empty";
        return;
      }
      const ol = element("ol", undefined, content);
      ol.className = "past-history-list";
      for (const item of allEntries) renderAttemptCard(ol, item, true);
    }

    async function load(subject) {
      activeSubject = subject;
      syncControls();
      const seq = ++requestSeq;
      content.replaceChildren();
      element("p", "点数履歴を読み込んでいます…", content).className = "secondary";
      try {
        const data = offline
          ? localPastScoreHistory(activeSubject)
          : await api(activeSubject === "all" ? "past-history" : "past-history?subject=" + encodeURIComponent(activeSubject));
        if (seq !== requestSeq || !dialog.open) return;
        if (activeSubject === "all") {
          pastScoreCache = data;
          pastScoreLoaded = true;
        }
        renderData(data);
      } catch (err) {
        if (seq !== requestSeq || !dialog.open) return;
        content.replaceChildren();
        element("p", err?.status === 401
          ? "本人認証が必要です。ログインし直してください。"
          : "点数履歴を読み込めませんでした。通信状態を確認して再試行してください。", content).className = "message";
      }
    }

    for (const [key, label] of [["sittings","年度回別"],["timeline","時系列"]]) {
      const btn = button(viewBar, label, () => {
        activeView = key;
        if (latestData) renderData(latestData);
      });
      btn.dataset.view = key;
      viewButtons.set(key, btn);
    }
    for (const [key, label] of [["all","すべて"],["theory","理論"],["power","電力"],["law","法規"]]) {
      const btn = button(filters, label, () => load(key));
      btn.dataset.subject = key;
      filterButtons.set(key, btn);
    }
    load(activeSubject);
  }, () => {
    if (reopenId) {
      const id = reopenId;
      reopenId = null;
      open(id, false);
      return true;
    }
    return false;
  });
}

function emptyPastAttempt(item) {
  return item.pastAttempt === true && !item.result && item.answeredCount === 0;
}

// This is deliberately an explicit action on a single stored, unsubmitted attempt.
// The server rechecks the owner, submitted state and write version transactionally.
function confirmDiscardPast(item) {
  if (offline || item.pastAttempt !== true || item.result || item.canDiscard !== true ||
      !Number.isSafeInteger(item.write_version) || !Number.isSafeInteger(item.answeredCount)) return;
  createDialog("この中断記録を破棄しますか", "sheet", (inner, dialog) => {
    element("p", item.label, inner);
    element("p", "回答済み " + item.answeredCount + "欄。この受験の回答は元に戻せません。他の受験や提出済みの成績は変わりません。", inner);
    button(inner, "破棄せず戻る", () => dialog.close(), true);
    const discard = button(inner, "この1件を破棄する", async () => {
      if (!dialog.open || discard.disabled) return;
      discard.disabled = true;
      let message;
      try {
        const result=await api("discard", {id:item.id,write_version:item.write_version,confirm:true});
        if (result.discarded!==true) throw Error("discard not confirmed");
        message="指定した中断記録を破棄しました。";
      } catch (e) {
        message=e.status===409 ? "別の端末で回答・提出が更新されました。変更せず、最新の一覧を表示します。" :
          "破棄の完了を確認できません。一覧を更新します。";
      }
      dialog.close();
      showMessage(message);
      await home({keepMessage:true});
    });
  });
}

function emptyPastManagement(parent,rows) {
  if (!rows.length) return;
  const box=element("details",undefined,parent);
  box.className="home-section empty-past-records";
  element("summary","回答0件の中断記録（"+rows.length+"件）",box);
  historyRows(box,rows,"未回答の記録");
}

function historyRows(parent, rows, title) {
  const section = element("section", undefined, parent);
  const heading = element("h2", title, section);
  heading.tabIndex = -1;
  section.className = "home-section panel";
  if (!rows.length) element("p", "受験履歴はまだありません。", section).className = "secondary";
  for (const item of rows) {
    const line = element("div", undefined, section);
    line.className = "course-row";
    const description = element("div", undefined, line);
    element("h3", item.label, description);
    const date = new Date(item.started * 1000).toLocaleString();
    const status = item.result ? item.result.score + " / " + item.result.maximum + "点" : "中断中・時間は進みます";
    if (study) element("p", studyFormat(item) + (!item.result && item.maximum ? " · " + item.maximum + "点満点" : ""), description).className = "secondary";
    element("p", date + " · " + status, description).className = "course-facts";
    const state=item.retention?.state;
    const statusLabel=state==="removed" ? "復習完了・教材削除済み" : state==="retiring" ? "復習完了・削除処理中" :
      item.available===false ? "復習不可（配信停止）" : state==="pinned" ? "教材を保持中" : "復習可";
    if (study && item.result) element("p",statusLabel,description).className="secondary";
    if (typeof productionCourses!=="function" && state==="retiring") button(description,"削除処理を再試行",async () => {
      try {await api("material-life",{id:item.id,action:"finish",revision:item.retention.revision}); await home();}
      catch {showMessage("削除完了を確認できません。履歴は保持されています。");}
    });
    const managed=item.pastAttempt===true && !offline && !item.result && item.canDiscard===true &&
      Number.isSafeInteger(item.write_version) && Number.isSafeInteger(item.answeredCount);
    const controls=managed?element("div",undefined,line):line;
    if(managed) controls.className="record-actions";
    if (item.available === false) element("span", item.result ? state ? "成績保持" : "旧版の得点記録" : "再開不可", controls);
    else if (!emptyPastAttempt(item)) button(controls, item.result ? "結果を表示" : "再開", () => open(item.id, false), !item.result);
    if (managed) button(controls,"中断記録を破棄",()=>confirmDiscardPast(item));
  }
}

function stableStateJson(value) {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return "[" + value.map(stableStateJson).join(",") + "]";
  return "{" + Object.keys(value).sort().map(k => JSON.stringify(k) + ":" + stableStateJson(value[k])).join(",") + "}";
}

function sameQueuedState(remote, item) {
  return (remote.selected ?? null) === (item.selected ?? null)
    && stableStateJson(remote.answers || {}) === stableStateJson(item.answers || {})
    && stableStateJson(remote.flags || []) === stableStateJson(item.flags || []);
}

async function flushSyncQueue({silent = false} = {}) {
  if (!canUseOnlineSyncQueue() || syncQueueFlushing || entryScopeLost) return {synced: 0, remaining: 0, conflicts: 0, authRequired: false};
  const initial = readSyncQueue();
  const entries = Object.values(initial).filter(item => item && item.status !== "conflict");
  if (!entries.length) return {synced: 0, remaining: 0, conflicts: Object.values(initial).filter(x => x?.status === "conflict").length, authRequired: false};
  syncQueueFlushing = true;
  let synced = 0;
  let authRequired = false;
  try {
    entries.sort((a, b) => (a.updatedAt || 0) - (b.updatedAt || 0));
    for (const item of entries) {
      try {
        const remote = await api("session", {id: item.id});
        if (remote.result) {
          if (sameQueuedState(remote, item)) {
            clearPendingOp(item.id, item.clientOpId);
            synced++;
          } else {
            markPendingOp(item.id, item.clientOpId, "conflict", "サーバー側で既に確定済みの結果と内容が異なります。");
          }
          continue;
        }
        let targetVersion = item.write_version;
        if (remote.write_version !== item.write_version) {
          if (remote.write_version === item.write_version + 1 && sameQueuedState(remote, item)) {
            targetVersion = remote.write_version;
            if (item.action === "save") {
              clearPendingOp(item.id, item.clientOpId);
              synced++;
              continue;
            }
          } else {
            markPendingOp(item.id, item.clientOpId, "conflict", "別端末または別タブで先に更新されています。上書きせず保持しています。");
            continue;
          }
        }
        const payload = {
          id: item.id,
          answers: {...(item.answers || {})},
          selected: item.selected ?? null,
          flags: [...(item.flags || [])],
          write_version: targetVersion,
        };
        const endpoint = item.action === "submit" ? "submit" : "save";
        const res = await api(endpoint, payload);
        if (endpoint === "save" || res.result) {
          clearPendingOp(item.id, item.clientOpId);
          synced++;
        }
      } catch (error) {
        if (await detectOwnerAuthExpired(error)) {
          authExpired = true;
          authRequired = true;
          markPendingOp(item.id, item.clientOpId, "auth_expired", "ログイン期限切れのため送信待機中です。");
          break;
        }
        if (error?.status === 409) {
          markPendingOp(item.id, item.clientOpId, "conflict", "サーバー状態と競合したため上書きせず保持しています。");
        } else {
          markPendingOp(item.id, item.clientOpId, "pending", "通信エラーのため送信待機中です。");
          break;
        }
      }
    }
  } finally {
    syncQueueFlushing = false;
  }
  const after = Object.values(readSyncQueue());
  const conflicts = after.filter(x => x?.status === "conflict").length;
  const remaining = after.length;
  if (!silent && synced > 0 && remaining === 0) showMessage("未送信だった " + synced + " 件の受験データをサーバーへ同期しました。");
  return {synced, remaining, conflicts, authRequired};
}

async function exportCurrentPartitionBackup(statusEl = null) {
  try {
    if (statusEl) statusEl.textContent = "バックアップを取得しています…";
    const data = await api("history-export");
    const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
    downloadJsonFile("denken3-history-backup-" + (data.ownerPrefix || "owner") + "-" + stamp + ".json", data);
    if (statusEl) statusEl.textContent = "バックアップJSONを保存しました（" + (data.summary?.total ?? 0) + "件）。";
    else showMessage("履歴バックアップJSONを保存しました（" + (data.summary?.total ?? 0) + "件）。");
  } catch {
    if (statusEl) statusEl.textContent = "バックアップの取得に失敗しました。通信状態とログインを確認してください。";
    else showMessage("履歴バックアップの取得に失敗しました。");
  }
}

function openSyncAlignDialog(status) {
  createDialog("共有履歴へ切り替え", "sheet", (inner, dialog) => {
    element("p", "この端末は共有履歴（" + status.sharedOwnerPrefix + "…）とは別の保存枠（" + status.currentOwnerPrefix + "…）を表示しています。", inner);
    element("p", "この端末枠: " + status.current.total + "件（採点済 " + status.current.graded + "件） / 共有履歴: " + status.shared.total + "件（採点済 " + status.shared.graded + "件）。", inner);
    element("p", "切り替えても既存のサーバーデータは削除されません。念のため先にJSONバックアップを保存することをおすすめします。", inner);
    const note = element("p", "", inner);
    note.setAttribute("role", "status");
    const actions = element("div", undefined, inner);
    actions.className = "sync-banner-actions";
    button(actions, "先にJSONバックアップを保存", () => exportCurrentPartitionBackup(note));
    const apply = button(actions, "共有履歴に切り替える", async () => {
      apply.disabled = true;
      note.textContent = "共有履歴へ切り替えています…";
      try {
        await api("sync-align", {confirm: true});
        dialog.close();
        lastSyncStatus = null;
        await home();
        showMessage("共有履歴へ切り替えました。");
      } catch {
        note.textContent = "切り替えに失敗しました。通信状態とログインを確認してください。";
        apply.disabled = false;
      }
    }, true);
  });
}

// --- CP31 STEP 4/5: Owner-Scoped Offline Past-Exam Cache & Reconnect Sync ---
const OFFLINE_IDB_NAME = "denken3-offline-past-v1";
const OFFLINE_PENDING_KEY = "denken3.cbt.offlinePending.v1";
const OFFLINE_META_KEY = "denken3.cbt.offlineMeta.v1";
const OFFLINE_DRAFT_KEY = "denken3.cbt.offlineDraft.v1";
let offlineManifest = null;
let offlineCachedIndexMap = new Map();
let retiredOfflinePending = [];
let offlineSyncInFlight = false;

function canUseOfflinePast() {
  return !offline && document.documentElement.dataset.cbtChannel !== "guest";
}

function openOfflineDb() {
  return new Promise((resolve, reject) => {
    if (typeof indexedDB === "undefined") { resolve(null); return; }
    const req = indexedDB.open(OFFLINE_IDB_NAME, 1);
    req.onupgradeneeded = () => {
      const db = req.result;
      if (!db.objectStoreNames.contains("packs")) db.createObjectStore("packs", {keyPath: "index"});
      if (!db.objectStoreNames.contains("meta")) db.createObjectStore("meta", {keyPath: "key"});
      if (!db.objectStoreNames.contains("pending")) db.createObjectStore("pending", {keyPath: "offlineAttemptId"});
    };
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error || new Error("IndexedDB unavailable"));
  });
}

async function idbOp(storeName, mode, fn) {
  const db = await openOfflineDb();
  if (!db) return null;
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(storeName, mode);
      const store = tx.objectStore(storeName);
      const res = fn(store);
      tx.oncomplete = () => resolve(res?.result);
      tx.onerror = () => reject(tx.error || res?.error || new Error("IndexedDB transaction failed"));
      tx.onabort = () => reject(tx.error || new Error("IndexedDB transaction aborted"));
    });
  } finally {
    db.close();
  }
}

function readOfflinePendingMirror() {
  try {
    const raw = localStorage.getItem(OFFLINE_PENDING_KEY);
    if (!raw) return {};
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
  } catch {
    return {};
  }
}

function writeOfflinePendingMirror(map) {
  try {
    if (!map || !Object.keys(map).length) localStorage.removeItem(OFFLINE_PENDING_KEY);
    else localStorage.setItem(OFFLINE_PENDING_KEY, JSON.stringify(map));
    return true;
  } catch { return false; }
}

function readOfflineMetaMirror() {
  try {
    const raw = localStorage.getItem(OFFLINE_META_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function writeOfflineMetaMirror(meta) {
  try {
    if (meta) localStorage.setItem(OFFLINE_META_KEY, JSON.stringify(meta));
    else localStorage.removeItem(OFFLINE_META_KEY);
  } catch {}
}

async function getAllOfflinePending() {
  const map = {...readOfflinePendingMirror()};
  try {
    const rows = await idbOp("pending", "readonly", s => s.getAll());
    if (Array.isArray(rows)) {
      for (const r of rows) if (r?.offlineAttemptId) map[r.offlineAttemptId] = r;
    }
  } catch {}
  return Object.values(map).sort((a, b) => (a.completedAt || 0) - (b.completedAt || 0));
}

async function saveOfflinePendingItem(item) {
  const map = readOfflinePendingMirror();
  map[item.offlineAttemptId] = item;
  const mirrorSaved=writeOfflinePendingMirror(map);
  let idbSaved=false;
  try { idbSaved=(await idbOp("pending", "readwrite", s => s.put(item)))===item.offlineAttemptId; } catch {}
  if(!mirrorSaved&&!idbSaved)throw Object.assign(new Error("端末に結果を保存できませんでした。"),{offlinePersistenceError:true});
}

async function removeOfflinePendingItem(offlineAttemptId) {
  const map = readOfflinePendingMirror();
  delete map[offlineAttemptId];
  writeOfflinePendingMirror(map);
  try {
    await idbOp("pending", "readwrite", s => s.delete(offlineAttemptId));
  } catch {}
}

async function listCachedOfflinePacks() {
  try {
    const rows = await idbOp("packs", "readonly", s => s.getAll());
    const map = new Map();
    if (Array.isArray(rows)) {
      for (const p of rows) if (p && Number.isSafeInteger(p.index)) map.set(p.index, p);
    }
    offlineCachedIndexMap = map;
    return map;
  } catch {
    return offlineCachedIndexMap;
  }
}

async function getCachedOfflinePack(index) {
  try {
    const p = await idbOp("packs", "readonly", s => s.get(index));
    if (p) offlineCachedIndexMap.set(index, p);
    return p || null;
  } catch {
    return offlineCachedIndexMap.get(index) || null;
  }
}

async function saveOfflinePack(pack) {
  await idbOp("packs", "readwrite", s => s.put(pack));
  offlineCachedIndexMap.set(pack.index, pack);
}

async function purgeOfflineShellCache() {
  try {
    if ("serviceWorker" in navigator) {
      const reg = await navigator.serviceWorker.getRegistration("/");
      const sw = reg?.active || navigator.serviceWorker.controller;
      if (sw) {
        await new Promise(resolve => {
          const ch = new MessageChannel();
          const t = setTimeout(resolve, 1500);
          ch.port1.onmessage = () => { clearTimeout(t); resolve(); };
          sw.postMessage({type: "PURGE_SHELL"}, [ch.port2]);
        });
      }
    }
  } catch {}
  try {
    if (typeof caches !== "undefined") {
      const names = await caches.keys();
      await Promise.all(names.filter(n => n.startsWith("denken3-cbt-shell-")).map(n => caches.delete(n)));
    }
  } catch {}
}

async function clearOfflinePastPacks({keepPending = true} = {}) {
  try {
    await idbOp("packs", "readwrite", s => s.clear());
  } catch {}
  offlineCachedIndexMap = new Map();
  await purgeOfflineShellCache();
  if (!keepPending) {
    try { await idbOp("pending", "readwrite", s => s.clear()); } catch {}
    writeOfflinePendingMirror({});
  }
}

// Retire an existing CP31 registration; do not install a new Service Worker.
async function retireOfflineServiceWorker() {
  try {
    const reg = await navigator.serviceWorker?.getRegistration("/");
    if (reg && [reg.active, reg.waiting, reg.installing].some(w => w && new URL(w.scriptURL).pathname === "/cp31-sw.js")) {
      await reg.update();
    }
  } catch {}
  try {
    const names = await caches.keys();
    await Promise.all(names.filter(n => n.startsWith("denken3-cbt-shell-")).map(n => caches.delete(n)));
  } catch {}
}

function offlineAnswerMatches(rubricSlot, answer) {
  if (!rubricSlot || typeof answer !== "string" || !/^[1-5]$/.test(answer)) return false;
  const ord = Number(answer);
  if (Array.isArray(rubricSlot.accepted_ordinals) && rubricSlot.accepted_ordinals.length) {
    return rubricSlot.accepted_ordinals.includes(ord);
  }
  return rubricSlot.correct === ord;
}

// Exact local parity with worker.mjs grade() / offline-past.mjs offlineGrade().
function offlineGradeLocal(view, rubric, answers, selected) {
  const chosen = view.questions.filter(q => !q.optional || q.number === selected).flatMap(q => q.parts);
  const result = {score: 0, maximum: view.maximum, unanswered: 0};
  for (const p of chosen) {
    if (!answers?.[p.slot]) result.unanswered++;
    if (offlineAnswerMatches(rubric[p.slot], answers?.[p.slot])) result.score += p.points;
  }
  const alternative = view.questions.find(q => q.optional);
  if (alternative && (selected === null || selected === undefined)) {
    result.unselected = alternative.parts.length;
  }
  return result;
}

async function flushOfflinePendingQueue({silent = true} = {}) {
  if (!canUseOfflinePast() || offlineSyncInFlight || navigator.onLine === false) {
    return {synced: 0, remaining: (await getAllOfflinePending()).length};
  }
  const items = await getAllOfflinePending();
  if (!items.length) return {synced: 0, remaining: 0};
  offlineSyncInFlight = true;
  let synced = 0;
  try {
    for (const item of items) {
      if (item.status === "conflict") continue;
      if(!/^[a-f0-9]{12}$/.test(item.ownerPrefix||""))continue;
      if (lastSyncStatus?.currentOwnerPrefix && lastSyncStatus.currentOwnerPrefix !== item.ownerPrefix) continue;
      try {
        const res = await api("offline-past/sync", {
          index: item.index,
          contentSha: item.contentSha,
          planNonce: item.planNonce,
          startNonce: item.startNonce,
          answers: item.answers,
          selected: item.selected,
          flags: item.flags,
          localResult: item.localResult,
          offlineAttemptId: item.offlineAttemptId,
          ownerPrefix: item.ownerPrefix,
          ...(item.offlineAttemptId?.startsWith("cp60-")?{
            startedAt:item.startedAt,completedAt:item.completedAt,expired:item.expired===true
          }:{})
        });
        if (res?.synced === true && res.scoreMatch !== false) {
          cp60Acknowledge(item,res);
          await removeOfflinePendingItem(item.offlineAttemptId);
          synced++;
          authExpired = false;
        }
      } catch (err) {
        if (await detectOwnerAuthExpired(err)) {
          authExpired = true;
          await saveOfflinePendingItem({...item, status: "auth_expired", lastError: "ログイン期限切れのため保持中"});
          break;
        } else if (err?.status === 409 && err?.reasonCode === "offline_owner_mismatch") {
          // The pending result belongs to another preserved history partition.
          // Never discard it or auto-route across owners.
          await saveOfflinePendingItem({...item, status:"pending",lastError:"保存枠が異なるため保持中"});
        } else if (err?.status === 409) {
          await saveOfflinePendingItem({...item, status: "conflict", lastError: err.message || "サーバー採点または既存回答と競合したため保持中"});
        } else {
          await saveOfflinePendingItem({...item, status: "pending", lastError: "通信エラーのため保持中"});
          break;
        }
      }
    }
    const remaining = (await getAllOfflinePending()).length;
    if (!silent && synced > 0) {
      showMessage("オフライン受験結果 " + synced + "件をサーバーに確定・同期しました。");
    }
    return {synced, remaining};
  } finally {
    offlineSyncInFlight = false;
  }
}

function renderSyncBanners(container) {
  if (!container || !canUseOnlineSyncQueue()) return;
  container.replaceChildren();
  const queued = Object.values(readSyncQueue());
  const offlinePending = retiredOfflinePending.filter(x=>!x.offlineAttemptId?.startsWith("cp60-")||x.status==="conflict"||x.status==="auth_expired");
  if (offlinePending.length) {
    const conflicts = offlinePending.filter(x => x.status === "conflict");
    const authWait = offlinePending.some(x => x.status === "auth_expired") || authExpired;
    const banner = element("section", undefined, container);
    banner.className = "sync-banner";
    banner.dataset.state = conflicts.length || authWait ? "error" : "warn";
    banner.dataset.syncBanner = "offline-pending";
    element("p", authWait
      ? "再ログイン待ち：オフライン受験結果 " + offlinePending.length + "件を端末に保持中"
      : conflicts.length
        ? "オフライン同期競合あり：" + offlinePending.length + "件（競合 " + conflicts.length + "件）を保持中"
        : "未同期のオフライン受験結果が " + offlinePending.length + "件あります", banner).className = "sync-banner-title";
    element("p", "サーバー確定まで端末に保持します。通信復帰後に同期すると両端末の履歴に反映されます。", banner).className = "sync-banner-meta";
    const acts = element("div", undefined, banner);
    acts.className = "sync-banner-actions";
    if (authWait) {
      const link = element("a", "再ログインする", acts);
      link.href = "/private-login";
      link.className = "sync-link-btn";
    } else {
      button(acts, "未送信を同期", async () => {
        const res = await flushOfflinePendingQueue({silent: false});
        if (res.synced > 0) await home({keepMessage: true});
        else { retiredOfflinePending = await getAllOfflinePending(); renderSyncBanners(container); }
      }, true);
    }
    button(acts, "未同期結果をJSON保存", () => {
      const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
      downloadJsonFile("denken3-offline-pending-" + stamp + ".json", {schema: "denken3-offline-pending-v1", exportedAt: Math.floor(Date.now() / 1000), items: offlinePending});
    });
  }
  // Do not erase CP31's on-device draft or packs. Offer export only when a draft exists.
  let oldDraft = null;
  try { oldDraft = localStorage.getItem(OFFLINE_DRAFT_KEY); } catch {}
  if (oldDraft) {
    const banner = element("section", undefined, container);
    banner.className = "sync-banner";
    banner.dataset.state = "warn";
    banner.dataset.syncBanner = "offline-draft";
    element("p", "旧オフライン受験の未提出回答を端末に保持しています", banner).className = "sync-banner-title";
    button(banner, "旧回答をJSON保存", () => {
      downloadJsonFile("denken3-retired-offline-draft.json", {schema: "denken3-retired-offline-draft-v1", draft: oldDraft});
    });
  }
  if (queued.length) {
    const conflicts = queued.filter(x => x.status === "conflict");
    const authWait = queued.some(x => x.status === "auth_expired") || authExpired;
    const banner = element("section", undefined, container);
    banner.className = "sync-banner";
    banner.dataset.state = conflicts.length || authWait ? "error" : "warn";
    banner.dataset.syncBanner = "queue";
    element("p", authWait
      ? "ログイン期限切れ：未送信データ " + queued.length + "件を端末に保持中"
      : conflicts.length
        ? "同期競合あり：未送信データ " + queued.length + "件（競合 " + conflicts.length + "件）を保持中"
        : "未同期の受験データが " + queued.length + "件あります", banner).className = "sync-banner-title";
    element("p", authWait
      ? "再ログインすると未送信データをそのまま同期できます。ブラウザーのデータ消去は行わないでください。"
      : conflicts.length
        ? "別端末での更新と競合した記録は自動上書きせず保持しています。バックアップJSONを保存して確認してください。"
        : "サーバー確定前の回答・提出を端末に一時保存しています。通信確認後に同期してください。", banner).className = "sync-banner-meta";
    const acts = element("div", undefined, banner);
    acts.className = "sync-banner-actions";
    if (authWait) {
      const link = element("a", "再ログインする", acts);
      link.href = "/private-login";
      link.className = "sync-link-btn";
    } else {
      button(acts, "今すぐ同期を再試行", async () => {
        const res = await flushSyncQueue();
        if (res.synced > 0) await home({keepMessage: true});
        else renderSyncBanners(container);
      }, true);
    }
    button(acts, "未同期データをJSON保存", () => {
      const stamp = new Date().toISOString().replace(/[:.]/g, "-").slice(0, 19);
      downloadJsonFile("denken3-pending-queue-" + stamp + ".json", {schema: "denken3-pending-queue-v1", exportedAt: Math.floor(Date.now() / 1000), items: queued});
    });
  }
  if (lastSyncStatus && lastSyncStatus.syncedToSharedOwner === false) {
    const banner = element("section", undefined, container);
    banner.className = "sync-banner";
    banner.dataset.state = "warn";
    banner.dataset.syncBanner = "detached";
    element("p", "この端末は共有履歴と別の保存枠を表示しています", banner).className = "sync-banner-title";
    element("p", "この端末枠: " + lastSyncStatus.current.total + "件（採点済 " + lastSyncStatus.current.graded + "件） / 共有履歴: " + lastSyncStatus.shared.total + "件（採点済 " + lastSyncStatus.shared.graded + "件）。既存データは消去せず切り替えできます。", banner).className = "sync-banner-meta";
    const acts = element("div", undefined, banner);
    acts.className = "sync-banner-actions";
    button(acts, "端末枠の履歴をJSON保存", () => exportCurrentPartitionBackup());
    button(acts, "共有履歴に切り替える", () => openSyncAlignDialog(lastSyncStatus), true);
  }

}

async function home({syncRoute = true, keepMessage = false} = {}) {
  const leavingExam = Boolean(current);
  resetPastScoreCache();
  clearInterval(timer);
  timer = null;
  current = null;
  directPastReview = false;
  busy = false;
  if (syncRoute) setRoute(null, true);
  if (!keepMessage) showMessage();
  showScreen(false);
  app.replaceChildren();
  window.scrollTo(0, 0);
  const bannerHost = element("div", undefined, app);
  bannerHost.id = "sync-banners";
  try {
    let loaded;
    let history;
    let subjects;
    let before;
    if (offline) {
      courseList = offline.courses.map(courseMeta);
      const valid = Object.entries(sessions).filter(([, value]) => validSession(value));
      if (valid.length !== Object.keys(sessions).length) showMessage("一部の旧履歴は表示できません。記録は保存領域に残しています。");
      history = valid.reverse().map(([id, item]) => {
        const s = localSession(id);
        return {id, label: s.view.label, started: item.started / 1000, result: s.result};
      });
      subjects = offline.assembly?.subjects;
    } else {
      if (cp60Connected && canUseOnlineSyncQueue() && Object.keys(readSyncQueue()).length) {
        await flushSyncQueue({silent: false});
      }
      loaded = await api("courses");
      authExpired = false;
      lastHomeLoadedAt = Date.now();
      study = Boolean(studyNav && loaded.study);
      personalMode = loaded.personal === true;
      // Cross-site launches can omit a Strict cookie on the document request.
      // The same-origin catalog determines the mode shown to the user.
      if(loaded.guest===true) document.documentElement.dataset.cbtChannel="guest";
      else delete document.documentElement.dataset.cbtChannel;
      showScreen(false);
      courseList = typeof productionCatalogCourses==="function" ? productionCatalogCourses(loaded) : loaded.courses;
      history = loaded.history;
      subjects = loaded.assembly;
      before = loaded.before;
    }
    if (!offline && personalMode && document.documentElement.dataset.cbtChannel !== "guest") {
      if(cp60Connected&&navigator.onLine!==false)cp60Warm();
      retiredOfflinePending = await getAllOfflinePending();
      if (retiredOfflinePending.length && cp60Connected && navigator.onLine !== false) {
        await flushOfflinePendingQueue({silent: false});
        retiredOfflinePending = await getAllOfflinePending();
      }
      renderSyncBanners(bannerHost);
      api("sync-status").then(status => {
        lastSyncStatus = status;
        if (bannerHost.isConnected) renderSyncBanners(bannerHost);
        const line = document.querySelector("#sync-status-line");
        if (line && status) {
          line.textContent = status.syncedToSharedOwner
            ? "端末間同期: 共有履歴に接続済（" + status.sharedOwnerPrefix + "… / 採点済 " + status.shared.graded + "件）"
            : "端末間同期: 別保存枠を表示中（" + status.currentOwnerPrefix + "…）";
        }
      }).catch(() => {});

    }
    if (study) {
      await renderStudy(loaded);
    } else {
      resumeRows(history);
      fixedCourses(history, before);
      if (subjects && Object.keys(subjects).length) assemblyPanel(app, subjects);
      if(typeof cp38Enabled==="function"&&cp38Enabled()) {
        if(before!==undefined)historyRecovery();
      } else historyPanel(history, before);
    }
    if (leavingExam) focusHeading(document.querySelector(".site-head h1"));
  } catch (error) {
    renderSyncBanners(bannerHost);
    if (await detectOwnerAuthExpired(error)) {
      authExpired = true;
      renderSyncBanners(bannerHost);
      showMessage("ログイン期限が切れました。再ログインしてください（未送信データがあれば端末に保持されています）。");
      const link = element("a", "ログイン画面へ", app);
      link.href = "/private-login";
      link.className = "sync-link-btn";
    } else {
      showMessage("一覧を取得できません。通信状態を確認して再試行してください。");
      if (!offline) button(app, "一覧を再取得", () => home());
    }
  }
}

function publicExamShelf() {
  // Published owner CBT has no resume UI. Saved/graduated attempts and
  // immutable server-side session compatibility remain untouched.
  return typeof productionCourses==="function";
}
function resumeRows(history) {
  if(publicExamShelf())return;
  const interrupted = history.filter(s => !s.result && s.available !== false && !emptyPastAttempt(s));
  if (interrupted.length) historyRows(app, interrupted, "受験を再開");
}

function fixedCourses(history=[],before=null) {
  if(typeof productionCourses==="function") return productionCourses(history,before);
  const listing = element("section", undefined, app);
  listing.className = "home-section panel";
  element("h2", study ? "固定模試" : "受験コース", listing);
  if (!courseList.length) {
    element("p", study ? "現在、開始できる固定模試はありません。" : "現在、受験できる教材は登録されていません。", listing);
  }
  const tabs = element("div", undefined, listing);
  tabs.className = "actions filter-row";
  tabs.setAttribute("aria-label", "科目");
  const list = element("ul", undefined, listing);
  list.className = "course-list";
  tabs.hidden = list.hidden = !courseList.length;
  const subjectName = c => (study && studySubjects.get(c.subject)) || c.label.match(/^(理論|電力|法規)/)?.[1] || "操作確認";
  const subjectsInList = [...new Set(courseList.map(subjectName))];
  if (study && subjectTab === null) {
    try {subjectTab = sessionStorage.getItem("denken3.cbt-fixed-subject");} catch { /* storage may be blocked */ }
  }
  subjectTab = subjectsInList.includes(subjectTab) ? subjectTab : subjectsInList[0];
  const subjectButtons = new Map();
  function showCourses() {
    for (const [label, control] of subjectButtons) control.setAttribute("aria-pressed", subjectTab === label);
    list.replaceChildren();
    courseList.forEach((course, index) => {
      const subject = subjectName(course);
      if (subject !== subjectTab) return;
      const li = element("li", undefined, list);
      li.className = "course-row";
      const description = element("div", undefined, li);
      element("h3", course.label, description);
      element("p", (study ? studyFormat(course) : courseMode(course.label, course.versioned)) + " · " + courseFacts(course), description).className = "course-facts";
      if (course.note) element("p", course.note, description).className = "secondary";
      if (study && course.available === false) element("span", "保留・開始不可", li);
      else button(li, "開始", () => startConfirmation(index), true).setAttribute("aria-label", course.label + " 開始");
    });
  }
  for (const label of subjectsInList) {
    const control = button(tabs, label, () => {
      subjectTab = label;
      if (study) {
        try {sessionStorage.setItem("denken3.cbt-fixed-subject",label);} catch { /* this screen still works */ }
      }
      showCourses();
    });
    subjectButtons.set(label, control);
  }
  showCourses();
}

function historyPanel(history, before) {
  historyRows(app, history.filter(s => publicExamShelf() ? !!s.result :
    !emptyPastAttempt(s) && (s.result || s.available === false)), "受験履歴");
  if(!publicExamShelf())emptyPastManagement(app,history.filter(emptyPastAttempt));
  if (before) {
    const more = button(app, "以前の履歴を表示", async () => {
      more.disabled = true;
      try {
        const page = await api("history?before=" + encodeURIComponent(before));
        if (!more.isConnected) return;
        historyRows(app, page.history.filter(s=>publicExamShelf()?!!s.result:!emptyPastAttempt(s)), "以前の受験履歴");
        if(!publicExamShelf())emptyPastManagement(app,page.history.filter(emptyPastAttempt));
        before = page.before;
        if (before) app.append(more);
        else more.remove();
      } catch {
        showMessage("以前の履歴を読み込めません。");
      } finally {
        more.disabled = false;
      }
    });
  }
  if (!offline && before !== undefined && document.documentElement.dataset.cbtChannel!=="guest") historyRecovery();
}

function passkeyB64uToBytes(s) {
  const pad = "=".repeat((4 - (s.length % 4)) % 4);
  const bin = atob(s.replace(/-/g, "+").replace(/_/g, "/") + pad);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

function passkeyBytesToB64u(buf) {
  const bytes = new Uint8Array(buf);
  let bin = "";
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function openPasskeyDialog() {
  createDialog("パスキー管理", "sheet passkey-dialog", (inner) => {
    element("p", "この端末の生体認証や画面ロックを登録すると、次回からパスキーでログインできます。", inner).className = "secondary";
    const status = element("p", "登録状況を確認しています…", inner);
    status.className = "passkey-status";
    status.setAttribute("role", "status");

    const form = element("div", undefined, inner);
    form.className = "passkey-form";
    const labelEl = element("label", "端末名（任意）", form);
    labelEl.htmlFor = "passkey-label-input";
    const labelInput = element("input", undefined, form);
    labelInput.id = "passkey-label-input";
    labelInput.type = "text";
    labelInput.maxLength = 40;
    labelInput.placeholder = "例：スマホ / 自宅PC";
    const regBtn = button(form, "この端末のパスキーを登録", async () => {
      if (!window.PublicKeyCredential || !navigator.credentials || !navigator.credentials.create) {
        status.textContent = "このブラウザーはパスキー登録に対応していません。";
        return;
      }
      regBtn.disabled = true;
      status.textContent = "端末の認証画面を開いています…";
      try {
        const optRes = await fetch("/passkey/register/options", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          credentials: "same-origin",
          body: "{}",
        });
        const optData = await optRes.json().catch(() => ({}));
        if (!optRes.ok || !optData.publicKey || !optData.challengeId) {
          status.textContent = optData.error || "パスキー登録を開始できませんでした。";
          return;
        }
        const pk = optData.publicKey;
        const cred = await navigator.credentials.create({
          publicKey: {
            challenge: passkeyB64uToBytes(pk.challenge),
            rp: pk.rp,
            user: {
              id: passkeyB64uToBytes(pk.user.id),
              name: pk.user.name,
              displayName: pk.user.displayName,
            },
            pubKeyCredParams: pk.pubKeyCredParams,
            timeout: pk.timeout || 60000,
            attestation: pk.attestation || "none",
            authenticatorSelection: pk.authenticatorSelection,
            excludeCredentials: (pk.excludeCredentials || []).map(c => ({
              type: c.type,
              id: passkeyB64uToBytes(c.id),
              ...(c.transports ? {transports: c.transports} : {}),
            })),
          },
        });
        if (!cred || !cred.response) {
          status.textContent = "パスキー登録がキャンセルされました。";
          return;
        }
        const transports = typeof cred.response.getTransports === "function" ? cred.response.getTransports() : [];
        const verRes = await fetch("/passkey/register/verify", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          credentials: "same-origin",
          body: JSON.stringify({
            challengeId: optData.challengeId,
            label: labelInput.value.trim(),
            id: cred.id,
            rawId: passkeyBytesToB64u(cred.rawId),
            type: cred.type,
            response: {
              clientDataJSON: passkeyBytesToB64u(cred.response.clientDataJSON),
              attestationObject: passkeyBytesToB64u(cred.response.attestationObject),
              transports,
            },
          }),
        });
        const verData = await verRes.json().catch(() => ({}));
        if (!verRes.ok || !verData.ok) {
          status.textContent = verData.error || "パスキー登録の検証に失敗しました。";
          return;
        }
        labelInput.value = "";
        status.textContent = "パスキー「" + (verData.label || "パスキー端末") + "」を登録しました。";
        await refreshList(false);
      } catch (err) {
        status.textContent = err && err.name === "InvalidStateError"
          ? "この端末のパスキーは既に登録されています。"
          : err && err.name === "NotAllowedError"
            ? "パスキー登録がキャンセルされました。"
            : "パスキー登録に失敗しました。";
      } finally {
        regBtn.disabled = false;
      }
    }, true);

    const listWrap = element("div", undefined, inner);
    async function refreshList(updateStatus = true) {
      listWrap.replaceChildren();
      try {
        const res = await fetch("/passkey/credentials", {credentials: "same-origin"});
        const data = await res.json().catch(() => ({}));
        if (!res.ok) {
          if (updateStatus) status.textContent = data.error || "パスキー一覧を取得できませんでした。";
          regBtn.disabled = true;
          return;
        }
        if (!data.configured) {
          if (updateStatus) status.textContent = "パスキー機能は準備中です（専用DB未接続）。";
          regBtn.disabled = true;
          return;
        }
        regBtn.disabled = false;
        const creds = data.credentials || [];
        if (updateStatus) {
          status.textContent = creds.length
            ? "登録済みパスキー：" + creds.length + "件"
            : "登録済みのパスキーはまだありません。";
        }
        if (!creds.length) return;
        const ul = element("ul", undefined, listWrap);
        ul.className = "passkey-list";
        for (const item of creds) {
          const li = element("li", undefined, ul);
          li.className = "passkey-row";
          const meta = element("div", undefined, li);
          meta.className = "passkey-row-meta";
          element("p", item.label || "パスキー端末", meta).className = "passkey-row-title";
          const created = new Date(item.createdAt * 1000).toLocaleString();
          const used = item.lastUsedAt ? " · 最終利用 " + new Date(item.lastUsedAt * 1000).toLocaleString() : "";
          element("p", "登録 " + created + used, meta).className = "passkey-row-sub";
          const delBtn = button(li, "削除", async () => {
            delBtn.disabled = true;
            try {
              const dr = await fetch("/passkey/credentials/delete", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                credentials: "same-origin",
                body: JSON.stringify({id: item.id}),
              });
              const dd = await dr.json().catch(() => ({}));
              if (!dr.ok || !dd.ok) {
                status.textContent = dd.error || "パスキーを削除できませんでした。";
                delBtn.disabled = false;
                return;
              }
              status.textContent = "パスキーを削除しました。";
              await refreshList(false);
            } catch {
              status.textContent = "パスキーを削除できませんでした。";
              delBtn.disabled = false;
            }
          });
        }
      } catch {
        if (updateStatus) status.textContent = "パスキー一覧を取得できませんでした。";
      }
    }
    refreshList(true);
  });
}

function historyRecovery() {
  const actions = element("div", undefined, app);
  actions.className = "actions";
  if (personalMode) {
    const pkBtn = button(actions, "パスキー管理", () => openPasskeyDialog());
    pkBtn.className = "passkey-open";
    button(actions, "履歴バックアップをJSON保存", () => exportCurrentPartitionBackup());
  }
  button(actions, "履歴の復旧コード", () => createDialog("履歴の復旧コード", "sheet", (inner) => {
    element("p", "ブラウザーのデータを消す前にコードを安全な場所へ控えてください。コードを知っている人は答案と履歴を開けます。", inner);
    const code = element("input", undefined, inner);
    code.readOnly = true;
    code.setAttribute("aria-label", "復旧コード");
    const copy = button(inner, "コードをコピー", async () => {
      code.select();
      try { await navigator.clipboard.writeText(code.value); copy.textContent = "コピー済み"; }
      catch { code.focus(); }
    });
    copy.disabled = true;
    api("recovery-code", {}).then(data => {code.value = data.code; copy.disabled = false;})
      .catch(() => element("p", "コードを取得できません。", inner));
  }));
  button(actions, "復旧コードから履歴を開く", () => createDialog("履歴を復旧する", "sheet", (inner, dialog) => {
    element("p", "控えたコードの履歴に切り替えます。このブラウザーの現在の履歴に戻るには、先に現在のコードを控えてください。", inner);
    const input = element("input", undefined, inner);
    input.type = "password";
    input.autocomplete = "off";
    input.setAttribute("aria-label", "控えた復旧コード");
    const status = element("p", "", inner);
    status.setAttribute("role", "status");
    const restore = button(inner, "履歴を開く", async () => {
      restore.disabled = true;
      try {
        await api("recover", {code: input.value.trim()});
        dialog.close();
        lastSyncStatus = null;
        await home();
      } catch {
        status.textContent = "履歴を開けません。コードと通信状態を確認してください。";
        restore.disabled = false;
      }
    }, true);
  }));
  if (personalMode) {
    const line = element("p", lastSyncStatus
      ? (lastSyncStatus.syncedToSharedOwner
        ? "端末間同期: 共有履歴に接続済（" + lastSyncStatus.sharedOwnerPrefix + "… / 採点済 " + lastSyncStatus.shared.graded + "件）"
        : "端末間同期: 別保存枠を表示中（" + lastSyncStatus.currentOwnerPrefix + "…）")
      : "", app);
    line.id = "sync-status-line";
    line.className = "sync-meta-line";
  }
}

function assemblyPanel(parent, subjects) {
  const section = element("section", undefined, parent);
  section.className = "home-section panel";
  element("h2", "部分演習を組む", section);
  element("p", "初見優先は閲覧済みの問題・系列を除きます。不足時は対象数を減らし、既見問題で補いません。", section);
  const settings = element("div", undefined, section);
  settings.className = "actions";
  function select(label, values) {
    const wrap = element("label", label + " ", settings);
    const input = element("select", undefined, wrap);
    for (const [value, text] of values) element("option", text, input).value = value;
    return input;
  }
  const subject = select("編成する科目", Object.entries(subjects).map(([key, opt]) => [key, opt.label]));
  const mode = select("方式", [["unseen","初見優先"],["random","ランダム（既見を含む）"]]);
  const size = select("希望問題数", Array.from({length:8}, (_,i) => [i+1,String(i+1)]));
  size.value = "4";
  const supply = element("p", "", section);
  supply.className = "course-facts";
  function showSupply() {
    const available = subjects[subject.value]?.sets?.[1]?.length ?? subjects[subject.value]?.count;
    if (Number.isInteger(available)) supply.textContent = "この科目の編成供給数 " + available + "大問";
  }
  subject.addEventListener("change", showSupply);
  showSupply();
  button(settings, "編成へ", () => startConfirmation({subject:subject.value, mode:mode.value, size:Number(size.value)}), true);
}

async function open(value, start, {restoreRoute = false, question = null, pastListReview = false, startDialog = null} = {}) {
  if (busy) return;
  busy = true;
  saveError = false;
  expiryBlocked = false;
  showMessage();
  try {
    let state;
    if (offline) {
      if (start) {
        let selection;
        if (typeof value === "object") {
          selection = localAssembly(value);
          if (!selection) {
            showMessage("希望条件に合う問題が不足しています。既見の問題を追加せず、今回は開始しません。");
            return;
          }
        } else {
          const course = offline.courses[value];
          const order = course.view.questions.map((_, i) => i);
          if (course.shuffled) {
            for (let i = order.length - 1; i > 0; i--) {
              const j = Math.floor(Math.random() * (i + 1));
              [order[i], order[j]] = [order[j], order[i]];
            }
          }
          selection = {index: value, order, seconds: course.view.seconds};
        }
        const now = Date.now();
        value = String(now) + "-" + Math.random().toString(36).slice(2);
        sessions[value] = {...selection, started: now, deadline: now + selection.seconds * 1000,
          answers: {}, selected: null, flags: [], final: false};
        storeLocal(value);
      }
      state = localSession(value, true);
    } else if (!start && typeof value==="string" &&
        (value.startsWith("cp60-")||(!cp60Connected&&Object.values(cp60ReadDrafts()).some(d=>d?.syncedId===value)))) {
      state=await cp60Restore(value);
    } else if (start) {
      if(!startRequest&&personalMode&&entryScope==="entitled"&&typeof value==="number"&&
        courseList[value]?.kind==="past"&&Number.isSafeInteger(courseList[value].courseIndex)){
        // Offline-first only before any server attempt mutation. Existing
        // pending server start requests retain their original idempotency nonce.
        try{state=await cp60Begin(courseList[value]);}
        catch(error){
          if(!cp60Connected||navigator.onLine===false||entryScopeLost||[401,403,409].includes(error?.status))throw error;
          // Cache/storage failure while connected must not block normal CBT.
          showMessage("端末への教材保存ができないため、通常のオンライン受験を開始します。通信断時は結果確認に制限があります。");
        }
      }
      if(!state){
      const selection = typeof value === "object" ? value : {index: value};
      const course=Number.isInteger(selection.index)?courseList[selection.index]:null;
      const form=course?.ownerNaturalForm??course?.ownerPracticeForm;
      const variant = course?.ownerPracticeForm?"owner-calculation-v1":course?.ownerNaturalVariant??"original-mock-v1";
      const intent = form ? JSON.stringify(["owner-natural",variant,course.subject,form]) : JSON.stringify(selection);
      if (!startRequest || startRequest.intent !== intent) {
        const nonce = [...crypto.getRandomValues(new Uint8Array(16))]
          .map(byte => byte.toString(16).padStart(2, "0")).join("");
        startRequest = {intent, nonce};
      }
      let intentBody = selection;
      if (form) {
        // Keep creation and start independently idempotent across lost replies.
        startRequest.formNonce ??= crypto.randomUUID();
        if(!startRequest.plan){
          const plan=await api("instant",{mode:course.ownerPracticeForm?"E":"D",subject:course.subject,variant,form,request:startRequest.formNonce});
          if(plan.stage!=="ready" || !plan.planId){
            startRequest=null;
            showMessage("この回は現在開始できません。一覧を更新して配信状況を確認してください。");
            return;
          }
          startRequest.plan=plan;
        }
        intentBody={planId:startRequest.plan.planId};
      } else if (course?.versioned) {
        startRequest.plan ??= await api("plans", {...selection,
          index:courseList[selection.index].courseIndex ?? selection.index, request:startRequest.nonce});
        intentBody = {planId:startRequest.plan.planId};
      }
      const requestStarted = Date.now();
      state = await api("start", {...intentBody, request: startRequest.nonce});
      startRequest = null;
      if (state.state === "insufficient") {
        showMessage("希望条件に合う問題が不足しています。既見の問題を追加せず、今回は開始しません。");
        return;
      }
      state.deadline = requestStarted + state.remaining * 1000;
      }
    } else {
      const receivedAt = Date.now();
      state = await api("session", {id: value});
      state.deadline = receivedAt + state.remaining * 1000;
    }
    // A year-card review must open only the exact graded attempt, never resume an exam.
    if (pastListReview && (start || !state.result || state.id !== value)) {
      if (restoreRoute) await home();
      showMessage("採点済みの受験結果を確認できませんでした。一覧を更新してください。");
      return;
    }
    directPastReview = pastListReview === true;
    current = state;
    if (!state.result && !offline && !state.offlinePack && typeof startActivity === "function") startActivity(state);
    if (!state.result && offline && !storageReadable) saveError = true;
    if (!restoreRoute) setRoute(state.id);
    const remembered = rememberedIndex(state.id);
    questionIndex = Number.isInteger(remembered) ? Math.max(0, Math.min(remembered, state.view.questions.length - 1)) : 0;
    if (start && question && !state.result) {
      const target = state.view.questions.findIndex(q => q.optional && q.number === question);
      if (target >= 0) {
        questionIndex = target;
        rememberPosition();
      }
    }
    if (directPastReview) questionIndex = 0;
    if (start && startDialog?.open) startDialog.close();
    renderFrame(state.result ? (directPastReview ? "review" : "result") : "exam");
  } catch (e) {
    if (restoreRoute) await home();
    if(start&&!entryScopeLost&&personalMode&&courseList[value]?.kind==="past"&&(!cp60Connected||navigator.onLine===false)){
      showMessage("この年度の教材はまだ端末に取得できていません。通信が戻ってから開始してください。");
      return;
    }
    if(start&&["c_set_started","supply_retired"].includes(e?.reasonCode)){
      startRequest=null;
      showMessage(e.reasonCode==="c_set_started"?
        "この改変セットは既に開始されました。別の改変版を選び直してください。":
        "この教材は新規受験を終了しました。開始済みの受験は履歴から開けます。");
      return;
    }
    showMessage("受験を開始または再開できませんでした。通信状態と教材の利用可否を確認してください。");
    if (study && start && !startDialog?.open && !entryScopeLost && (value?.planId || (typeof value === "number" && courseList[value]?.versioned))) {
      // A lost response must replay the same plan and nonce, never start a second attempt.
      createDialog("受験状態を確認", "sheet", (inner, dialog) => {
        element("p", "開始済みの場合は時間が進んでいます。再送で同じ受験を開きます。", inner);
        const retry = button(inner, "開始を再送", () => startFromDialog(dialog, retry, value, question), true);
      });
    }
  } finally {
    busy = false;
    if (current && !current.result) updateCountdown();
  }
}

function refreshSaveStatus() {
  const status = document.querySelector("#save-status");
  if (status) {
    status.textContent = current?.offlinePack
      ? (saveError ? "端末保存失敗" : current.result && !cp60ReadDrafts()[current.offlineAttemptId]?.syncedId ? "端末保存済・同期待ち" : "保存済")
      : authExpired ? "再ログイン要" : expiryBlocked ? "結果未取得" : saving ? "保存中" : saveError ? "未保存" : "保存済";
    status.dataset.error = String(saveError || expiryBlocked || authExpired);
    status.dataset.saved = String(status.textContent === "保存済");
    const menuStatus = document.querySelector("#cp53-menu-save-status");
    if (menuStatus) {
      menuStatus.textContent = status.textContent;
      menuStatus.dataset.error = status.dataset.error;
      menuStatus.parentElement.dataset.saved = status.dataset.saved;
    }
  }
  const retry = document.querySelector("#retry-save");
  if (retry) {
    retry.hidden = !saveError && !expiryBlocked && !authExpired;
    retry.disabled = saving;
    if (retry.closest(".cbt-head")) retry.setAttribute("aria-label", expiryBlocked ? "結果を再取得" : "保存を再試行");
  }
}

function snapshot(s) {
  return {id: s.id, answers: {...s.answers}, selected: s.selected, flags: [...(s.flags || [])],
    write_version: s.write_version};
}

// An answer may have reached the server even if its acknowledgement was lost.
// Identical retries keep the original idempotency contract. For a subsequent
// edit or submit, only advance past a single confirmed, identical lost write.
async function reconcileSave(s, next) {
  const sent = s.unconfirmed;
  if (!sent || !Number.isInteger(s.write_version) ||
      (next && JSON.stringify(sent) === JSON.stringify(next))) return;
  const remote = await api("session", {id:s.id});
  if (remote.id !== s.id || remote.result || (remote.write_version !== sent.write_version &&
      (remote.write_version !== sent.write_version + 1 || remote.selected !== sent.selected ||
       JSON.stringify(remote.answers) !== JSON.stringify(sent.answers) ||
       JSON.stringify(remote.flags) !== JSON.stringify(sent.flags))))
    throw Object.assign(new Error("another revision is active"), {status:409});
  s.write_version = remote.write_version;
  delete s.unconfirmed;
}

function queueSave({finalizing = false} = {}) {
  const s = current;
  if (!s) return;
  if (s.offlinePack) {
    saveError=!cp60SaveDraft(s);
    if(saveError)showMessage("端末に回答を保存できません。画面を閉じず、空き容量を確保して保存を再試行してください。");
    refreshSaveStatus();
    return;
  }
  if (offline) {
    if (s.result && !finalizing) {
      storeLocal(s.id);
    } else {
      const {answers, selected, flags} = snapshot(s);
      sessions[s.id] = {...sessions[s.id], answers, selected, flags};
      storeLocal(s.id);
    }
    refreshSaveStatus();
    return;
  }
  if (s.result || Date.now() >= s.deadline) return;
  const payload = snapshot(s);
  const opId = stagePendingOp(s, "save");
  saving = true;
  refreshSaveStatus();
  const task = pending.then(async () => {
    try {
      payload.write_version = s.write_version;
      await reconcileSave(s, payload);
      payload.write_version = s.write_version;
      s.unconfirmed = payload;
      const saved = await api("save", payload);
      delete s.unconfirmed;
      if (saved.write_version !== undefined) s.write_version = saved.write_version;
      clearPendingOp(s.id, opId);
      authExpired = false;
      if (saveError && (message.textContent.startsWith("回答の保存に失敗") ||
          message.textContent.startsWith("未保存の回答") ||
          message.textContent.startsWith("ログイン期限"))) showMessage();
      saveError = false;
    } catch (error) {
      saveError = true;
      if(canUseOnlineSyncQueue()&&!opId){
        showMessage("回答をサーバーにも端末にも保存できませんでした。画面を閉じず再試行してください。");return;
      }
      if (await detectOwnerAuthExpired(error)) {
        authExpired = true;
        markPendingOp(s.id, opId, "auth_expired", "ログイン期限切れのため端末に保持しています。");
        showMessage("ログイン期限が切れました。未送信の回答は端末に保持しています。再ログイン後に同期できます。");
      } else if (error.status === 409) {
        markPendingOp(s.id, opId, "conflict", "別端末または別タブと競合したため保持しています。");
        showMessage("回答の保存に失敗しました。別タブの更新や受験状態を確認し、未保存の回答を控えてから再読み込みしてください。");
      } else {
        markPendingOp(s.id, opId, "pending", "通信エラーのため端末に保持しています。");
        showMessage("回答の保存に失敗しました。未送信の回答は端末に保持しています。通信が戻ったら「再試行」を押してください。");
      }
    }
  });
  pending = task;
  task.then(() => {
    if (pending === task) saving = false;
    refreshSaveStatus();
  });
}

function active(q) {
  return !q.optional || q.number === current.selected;
}

function progress() {
  const questions = current.view.questions;
  const graded = questions.filter(active).flatMap(q => q.parts);
  const answered = graded.filter(p => current.answers[p.slot]).length;
  const optional = questions.find(q => q.optional);
  return {answered, total: graded.length, unanswered: graded.length - answered,
    unselected: optional && !current.selected ? optional.parts.length : 0,
    flags: new Set(current.flags || []).size};
}

function updateProgress() {
  const text = document.querySelector("#unanswered");
  if (!text) return;
  const s = progress();
  text.replaceChildren();
  element("span", "問 " + (questionIndex + 1) + "/" + current.view.questions.length, text).className = "cbt-badge";
  element("span", "回答 " + s.answered + "/" + s.total + "欄", text).className = "cbt-badge";
  if (s.unselected) element("span", "B未選択", text).className = "cbt-badge";
  const track = document.querySelector(".cp53-progress-track");
  if (track) {
    track.setAttribute("aria-label", "回答 " + s.answered + " / " + s.total + "欄");
    track.setAttribute("aria-valuenow", String(s.answered));
    track.setAttribute("aria-valuemax", String(Math.max(1, s.total)));
    const qs = current.view.questions;
    track.style.gridTemplateColumns = "repeat(" + qs.length + ",minmax(0,1fr))";
    track.replaceChildren();
    qs.forEach((q, index) => {
      const seg = element("span", undefined, track);
      if (active(q)) {
        const n = q.parts.filter(p => current.answers[p.slot]).length;
        if (n && n === q.parts.length) seg.dataset.answered = "all";
        else if (n) seg.dataset.answered = "partial";
      }
      if (index === questionIndex) seg.dataset.current = "true";
    });
  }
  for (const badge of document.querySelectorAll("[data-part-slot]")) {
    const currentBlock = current.view.questions[questionIndex];
    badge.textContent = active(currentBlock) ? current.answers[badge.dataset.partSlot] ? "回答済み" : "未回答" : "採点対象外";
  }
}

function secondsLeft() {
  return Math.max(0, Math.ceil((current.deadline - Date.now()) / 1000));
}

function updateCountdown() {
  const node = document.querySelector("#remaining");
  if (!node || !current || current.result) return;
  const sec = secondsLeft();
  const clock = Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0");
  const clockValue = node.querySelector(".cp53-clock-value");
  if (clockValue) {
    if (clockValue.textContent !== clock) clockValue.textContent = clock;
  } else if (node.textContent !== "残り " + clock) node.textContent = "残り " + clock;
  node.dataset.warning = sec <= 60 ? "urgent" : sec <= 300 ? "soon" : "";
  if (!sec && !busy && !expiryBlocked) finish(true);
}

function canEdit() {
  if (!current || current.result || busy) return false;
  if (Date.now() < current.deadline) return true;
  updateCountdown();
  return false;
}

async function finish(expired) {
  if (!current || current.result || busy) return;
  if (!expired && progress().unselected) return;
  busy = true;
  if (modal?.open) modal.close();
  showMessage();
  let submitOpId = null;
  try {
    await pending;
    const s = current;
    if (s.offlinePack) {
      current=await cp60Finalize(s,expired);
      saveError=false;
      renderFrame("result");
      if(cp60Connected&&navigator.onLine!==false)
        flushOfflinePendingQueue({silent:true}).catch(()=>{});
      return;
    }
    if (!expired && !offline && typeof activitySample === "function")
      await Promise.race([activitySample(true),new Promise(resolve=>setTimeout(resolve,750))]);
    expired ||= Date.now() >= s.deadline;
    if (offline) {
      sessions[s.id] = {...sessions[s.id], final: true, finished: expired ? s.deadline : Date.now()};
      queueSave({finalizing:true});
      current = localSession(s.id);
    } else {
      if (!expired) submitOpId = stagePendingOp(s, "submit");
      const since = Date.now();
      let state;
      try {
        if (!expired && s.unconfirmed) {
          await reconcileSave(s);
          expired = Date.now() >= s.deadline;
        }
        state = await api(expired ? "session" : "submit", expired ? {id:s.id} : snapshot(s));
      } catch (error) {
        try {
          state = await api("session", {id:s.id});
          if (!state.result) throw error;
        } catch {
          throw error;
        }
      }
      if (state.result) {
        clearPendingOp(s.id, submitOpId);
        authExpired = false;
        if (saveError && expired) showMessage("締切までにサーバーに保存された回答で採点しました。");
        saveError = false;
      }
      current = {...state, deadline: since + state.remaining * 1000};
    }
    if (current.result) renderFrame("result");
    else showMessage("サーバーの締切前です。残り時間を同期しました。");
  } catch (error) {
    expiryBlocked = expired;
    if(error?.offlinePersistenceError){
      saveError=true;refreshSaveStatus();showMessage("端末への結果保存に失敗しました。画面を閉じず、空き容量を確保して提出を再試行してください。");return;
    }
    if(current&&!expired&&canUseOnlineSyncQueue()&&!submitOpId){
      saveError=true;refreshSaveStatus();showMessage("提出結果を確認できず、端末にも保存できませんでした。画面を閉じず再試行してください。");return;
    }
    if (current && submitOpId) {
      if (await detectOwnerAuthExpired(error)) {
        authExpired = true;
        markPendingOp(current.id, submitOpId, "auth_expired", "ログイン期限切れのため提出データを端末に保持しています。");
      } else if (error?.status === 409) {
        markPendingOp(current.id, submitOpId, "conflict", "サーバー状態と競合したため提出データを保持しています。");
      } else {
        markPendingOp(current.id, submitOpId, "pending", "通信エラーのため提出データを端末に保持しています。");
      }
    }
    refreshSaveStatus();
    showMessage(authExpired
      ? "ログイン期限が切れました。提出データは端末に保持しています。再ログイン後に同期できます。"
      : expired ? "締切後の結果を取得できません。通信確認後に結果を再取得してください。"
      : "提出結果を確認できません。提出データは端末に保持しています。通信確認後に再試行してください。");
  } finally {
    busy = false;
  }
}

async function leave(fromBack = false, destination = null) {
  if (busy) {
    if (fromBack && current) setRoute(current.id);
    return;
  }
  busy = true;
  try {
    await pending;
    if (saveError) {
      if (fromBack && current) setRoute(current.id);
      showMessage("未保存の回答があります。ページを離れる前に保存を再試行してください。");
      return;
    }
    if (study && !fromBack && (destination || location.pathname !== "/")) {
      window.history.replaceState({practiceHome:true}, "", destination || "/history");
    }
    await home({syncRoute:!fromBack});
  } finally {
    busy = false;
  }
}

function askLeave() {
  if (current.result) { leave(); return; }
  createDialog("保存して中断", "sheet", (inner, dialog) => {
    element("p", publicExamShelf() ? "ホームには未提出の受験を表示しません。成績を残すには提出してください。" : "一覧に戻っても制限時間は進みます。再開すると最後に開いた問題に戻ります。", inner);
    button(inner, "保存して一覧へ", () => {dialog.close(); leave();}, true);
  });
}

function questionName(q) {
  return q.number.startsWith("Q") ? "問" + q.number.slice(1) : "問" + q.number;
}

function moveTo(index) {
  if (index < 0 || index >= current.view.questions.length) return;
  questionIndex = index;
  rememberPosition();
  renderQuestion();
}

function jumpFilter(q, filter) {
  if (filter === "unanswered") return active(q) && q.parts.some(p => !current.answers[p.slot]);
  if (filter === "wrong") return active(q) && q.parts.some(p => {
    const review = current.review?.[p.slot];
    return review?.chosen && !reviewMatches(review);
  });
  return true;
}

function questionState(q) {
  const route = q.optional ? !current.selected ? "選択B未選択" : active(q) ? "選択B・採点対象" : "選択B・対象外" : "";
  if (!active(q)) return route;
  const answer = p => {
    const value = String(current.answers[p.slot] ?? "");
    return /^[1-5]$/.test(value) ? value : value ? "回答済み" : "未回答";
  };
  const values = q.parts.map(answer);
  const state = q.parts.length > 1
    ? q.parts.map((part, i) => (part.number || "小問" + (i + 1)) + " " + values[i]).join(" ／ ")
    : /^[1-5]$/.test(values[0]) ? "回答 " + values[0] : values[0] || "未回答";
  return [state, route].filter(Boolean).join(" · ");
}

function showQuestionList(initial = "all") {
  let selected = initial;
  let targeted = null;
  let end = false;
  createDialog(viewMode === "review" ? "復習一覧" : "問題一覧", "sheet", (inner, dialog) => {
    const s = progress();
    const hud = viewMode === "exam" && !current.result;
    if (hud) {
      dialog.classList.add("cp53-question-list");
      const stats = element("div", undefined, inner);
      stats.className = "cp53-list-stats";
      for (const [label, value] of [["回答済", s.answered + "/" + s.total + "欄"], ["未回答", s.unanswered + "欄"]]) {
        const box = element("div", undefined, stats);
        element("small", label, box);
        element("strong", value, box);
      }
      if (s.unselected) element("p", "選択B未選択 " + s.unselected + "欄", inner).className = "cp53-b-note";
    } else element("p", "回答 " + s.answered + " / " + s.total + "欄 · 未回答 " + s.unanswered + "欄" +
      (s.unselected ? " · 選択B未選択 " + s.unselected + "欄" : ""), inner);
    const filters = element("div", undefined, inner);
    filters.className = "actions filter-row";
    filters.setAttribute("aria-label", "問題フィルタ");
    const choices = [["all","全問"],["unanswered","未回答"]];
    if (viewMode === "review") choices.splice(1,0,["wrong","間違い"]);
    const controls = new Map();
    const list = element("div", undefined, inner);
    list.className = "jump-grid";
    function update() {
      for (const [k, b] of controls) b.setAttribute("aria-pressed", k === selected);
      list.replaceChildren();
      for (const [index, q] of current.view.questions.entries()) {
        if (!jumpFilter(q, selected)) continue;
        const tile = button(list, "", () => {targeted = index; dialog.close();});
        if (index === questionIndex) tile.setAttribute("aria-current", "true");
        if (!hud) {
          element("strong", questionName(q) + (index === questionIndex ? "・現在" : ""), tile);
          element("small", questionState(q), tile);
        } else {
          const state = questionState(q);
          tile.setAttribute("aria-label", questionName(q) + (index === questionIndex ? "・現在" : "") + " · " + state);
          element("strong", q.number.replace(/^Q/, ""), tile);
          if (active(q)) {
            const values = q.parts.map(p => {
              const v = String(current.answers[p.slot] ?? "");
              return /^[1-5]$/.test(v) ? v : v ? "済" : "—";
            });
            if (values.some(v => v !== "—")) tile.dataset.answered = "true";
            if (q.parts.length === 1) element("small", values[0] === "—" ? "—" : "回答 " + values[0], tile);
            else {
              q.parts.forEach((part,i) => element("small", (part.number || String(i+1)) + " " + values[i], tile));
            }
            if (q.optional) element("small", "B対象", tile).className = "cp53-tile-route";
          } else element("small", current.selected ? "B対象外" : "B未選択", tile).className = "cp53-tile-route";
        }
      }
      if (!list.childElementCount) element("p", "該当する問題はありません。", list);
    }
    for (const [k,text] of choices) controls.set(k, button(filters,text,() => {selected=k; update();}));
    update();
    if (hud) element("p", "薄青＝回答番号　青枠＝現在", inner).className = "cp53-list-legend";
    if (!current.result) {
      const endButton = button(inner, "終了確認へ", () => {end = true; dialog.close();});
      if (hud) endButton.className = "cp53-list-end";
    }
  }, () => {
    if (!current) return false;
    if (targeted !== null) {moveTo(targeted); return true;}
    if (end) {showFinish(); return true;}
    return false;
  });
}

function showFinish() {
  if (!canEdit()) return;
  let reopen = null;
  let choose = false;
  createDialog("受験の終了確認", "sheet", (inner,dialog) => {
    const s = progress();
    element("p", "残り " + formatDuration(secondsLeft()) + " · 回答 " + s.answered + " / " + s.total + "欄", inner);
    element("p", "未回答 " + s.unanswered + "欄", inner);
    if (s.unselected) {
      element("p", "選択Bが未選択です。提出前に選んでください。締切時はB選択枠が無得点になります。", inner).className = "route-panel";
    } else {
      element("p", "提出すると採点が確定します。提出後は回答を変更できません。", inner);
    }
    const actions = element("div", undefined, inner);
    actions.className = "actions";
    button(actions, "受験を続ける", () => dialog.close());
    if (s.unanswered) button(actions, "未回答へ戻る", () => {reopen = "unanswered"; dialog.close();});
    if (s.unselected) button(actions, "選択Bへ移動", () => {choose = true; dialog.close();}, true);
    else button(actions, "提出して採点", () => finish(false), true);
  }, () => {
    if (!current || current.result || busy) return false;
    if (reopen) {showQuestionList(reopen); return true;}
    if (choose) {moveTo(current.view.questions.findIndex(q => q.optional)); return true;}
    return false;
  });
}

function zoomMedia(node, name) {
  const anchor = document.createComment("media-position");
  node.before(anchor);
  let moved = false;
  const dialog = createDialog(name + "の拡大表示", "zoom", inner => {
    const size = node.getBoundingClientRect();
    const svg = node.querySelector("svg");
    const nativeImage=node.querySelector("img")?.naturalWidth;
    const intrinsic = Math.max(1, nativeImage || svg?.viewBox?.baseVal?.width || node.scrollWidth || size.width);
    const displayRatio = nativeImage || svg?.viewBox?.baseVal?.width > 0 ? intrinsic / Math.max(1, size.width) : 1;
    const tools = element("div", undefined, inner);
    tools.className = "actions";
    const pan = element("div", undefined, inner);
    pan.className = "zoom-pan";
    pan.tabIndex = 0;
    pan.setAttribute("aria-label", name + "。拡大後はスクロールで範囲を移動できます");
    const canvas = element("div", undefined, pan);
    canvas.className = "zoom-space";
    const art = element("div", undefined, canvas);
    art.className = "zoom-art";
    const width = Math.max(1, size.width, node.scrollWidth);
    art.style.width = width + "px";
    art.append(node);
    moved = true;
    let scale = 1;
    let fitSelected = true;
    const sizeLabel = element("small", "", tools);
    function setScale(next) {
      scale = Math.min(5, Math.max(.25, next));
      art.style.transform = "scale(" + scale + ")";
      canvas.style.width = Math.ceil(Math.max(art.scrollWidth, width) * scale) + "px";
      canvas.style.height = Math.ceil(art.scrollHeight * scale) + "px";
      sizeLabel.textContent = Math.round(scale * 100) + "%";
    }
    function fit() {
      fitSelected = true;
      setScale(Math.min(pan.clientWidth / Math.max(1, art.scrollWidth),
        pan.clientHeight / Math.max(1, art.scrollHeight)));
      pan.scrollTo(0,0);
    }
    button(tools, "縮小", () => {fitSelected=false; setScale(scale / 1.25);});
    button(tools, "拡大", () => {fitSelected=false; setScale(scale * 1.25);});
    button(tools, "全体", fit);
    button(tools, "原寸", () => {fitSelected=false; setScale(displayRatio);});
    requestAnimationFrame(fit);
    const resize = new ResizeObserver(() => {if (fitSelected) fit();});
    resize.observe(pan);
    modal.addEventListener("close", () => resize.disconnect(), {once:true});
  }, () => {
    if (moved) anchor.replaceWith(node);
    else anchor.remove();
    return false;
  });
  if (!dialog) anchor.remove();
}

function wrapMedia(content, parent, name) {
  const frame = element("div", undefined, parent);
  frame.className = "media-frame";
  frame.append(content);
  button(frame, "拡大", () => zoomMedia(content, name)).setAttribute("aria-label", name + "を拡大");
}

// CP59 applies only to original question figures in the past-paper course.
function cp59PastQuestion() {
  return courseList.some(c => c.kind === "past" && c.label === current?.view?.label);
}

function cp59TextCount(svg) {
  return Array.from(svg.querySelectorAll("text")).filter(t => (t.textContent || "").trim()).length;
}

function cp59ProfileStem(wrapper) {
  const svg = wrapper.firstElementChild;
  if (svg?.localName === "svg") {
    const vb = (svg.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
    if (vb.length === 4 && vb.every(Number.isFinite) && vb[2] > 0 && vb[3] > 260 && cp59TextCount(svg) >= 12) {
      svg.dataset.figProfile = "dense-tall";
      if (vb[2] <= 220 && vb[3] / vb[2] >= 1.3)
        svg.style.setProperty("--svg-cap", Math.max(Math.round(vb[2] * 1.5), 240) + "px");
    } else svg.dataset.figProfile = "standard";
    return;
  }
  const img = wrapper.firstElementChild;
  if (img?.localName !== "img") return;
  const classify = () => {
    const w = img.naturalWidth, h = img.naturalHeight;
    if (!w || !h) return;
    img.dataset.figProfile = w <= 360 && h <= 360 ? "img-compact" :
      h / w >= 1.25 && h >= 1000 ? "img-tall" : "img-standard";
  };
  if (img.complete) classify();
  else img.addEventListener("load", classify, {once: true});
}

function cp59EnableChoiceZoom(choices) {
  // Complete five-figure groups only: never emphasize a subset of answer choices.
  if (choices.classList.contains("choice-list-compact")) return;
  const labels = Array.from(choices.children);
  if (labels.length !== 5 || labels.some(label => !label.matches("label.choice"))) return;
  const figs = labels.map(label => label.querySelector("figure:has(> svg, > img)"));
  if (figs.some(fig => !fig) || !figs.some(fig => {
    const svg = fig.querySelector("svg");
    return svg && cp59TextCount(svg) >= 12;
  })) return;
  for (const [i, label] of labels.entries()) {
    const fig = figs[i];
    // A sibling button, not nested inside a radio label: no accidental selection or invalid markup.
    const card = element("div");
    card.className = "cp59-choice-figure-card";
    label.before(card);
    card.append(label);
    const zoom = element("button", "拡大", card);
    zoom.type = "button";
    zoom.className = "choice-fig-zoom-btn";
    const name = "選択肢" + (i + 1) + "の図";
    zoom.setAttribute("aria-label", name + "を拡大");
    zoom.addEventListener("click", ev => {
      ev.preventDefault();
      ev.stopPropagation();
      zoomMedia(fig, name);
    });
  }
}

function safeMarkup(text, parent, name = "") {
  if (!text) return;
  if (/^https:\/\/www\.shiken\.or\.jp\/chief\/upload\/\d{8}_ch_third_q0[124]\.pdf#page=[1-9]\d?$/.test(text)) {
    const link=element("a","公式問題PDFの "+text.split("#page=")[1]+" ページを開く（別タブ）",parent);
    link.className="study-link"; link.href=text;link.target="_blank";link.rel="noopener noreferrer";
    return;
  }
  const wrapper = element("figure");
  // Official question crops are opaque raster images, never HTML markup.
  if (text.startsWith("data:")) {
    if (text.length > 500000 || !/^data:image\/webp;base64,[A-Za-z0-9+/]+={0,2}$/.test(text)) return;
    const img = element("img", undefined, wrapper);
    img.alt = name || "公表筆記の問題原図";
    img.src = text;
  } else {
    // Only the existing server-validated markup projection reaches this sink.
    wrapper.innerHTML = text;
    const svgEl = wrapper.firstElementChild;
    if (svgEl && svgEl.localName === "svg") {
      const vb = (svgEl.getAttribute("viewBox") || "").trim().split(/[\s,]+/).map(Number);
      if (vb.length === 4 && vb[2] > 0 && vb[2] <= 220) {
        svgEl.style.setProperty("--svg-cap", Math.round(vb[2] * 1.25) + "px");
      }
    }
  }
  if (name === "問題図" && cp59PastQuestion()) cp59ProfileStem(wrapper);
  if (name) wrapMedia(wrapper, parent, name);
  else parent.append(wrapper);
}

// Native MathML only. Never parse source prose as HTML or accept URL/handling attributes.
// Preserving individual text runs also avoids font-dependent TeX display on older phones.
function inlineFormula(markup) {
  if (typeof markup!=="string" || markup.length>32768 || /<[!?]/u.test(markup)) return null;
  const ns="http://www.w3.org/1998/Math/MathML";
  const tags=new Set(["math","mi","mn","mo","mtext","mrow","mfrac","msqrt","mroot","msub","msup","msubsup",
    "mover","munder","munderover","mspace","mtable","mtr","mtd","mstyle","mfenced"]);
  const root=new DOMParser().parseFromString(markup,"application/xml").documentElement;
  function clean(n,depth) {
    if (depth>64) return false;
    if (n.nodeType===Node.TEXT_NODE) return true;
    if (n.nodeType!==Node.ELEMENT_NODE || n.namespaceURI!==ns || !tags.has(n.localName) ||
        (depth===0)!==(n.localName==="math")) return false;
    for (const {name,value} of n.attributes) {
      if (depth===0 && name==="xmlns" && value===ns) continue;
      if (depth===0 && name==="display" && ["block","inline"].includes(value)) continue;
      if (["stretchy","fence","separator","accent","accentunder","displaystyle"].includes(name) && ["true","false"].includes(value)) continue;
      if (name==="mathvariant"&&["normal","italic","bold","bold-italic","double-struck","sans-serif"].includes(value)) continue;
      if (n.localName==="mo" && name==="form"&&["prefix","infix","postfix"].includes(value)) continue;
      if (n.localName==="mspace" && name==="width"&&/^[0-9](?:\.[0-9]{1,4})?em$/.test(value)) continue;
      if (n.localName==="mfenced" && ["open","close","separators"].includes(name) && /^[()[\]{},;| ]{0,8}$/u.test(value)) continue;
      return false;
    }
    return [...n.childNodes].every(x=>clean(x,depth+1));
  }
  return root && clean(root,0) ? document.importNode(root,true) : null;
}
function appendDisplayRuns(parent,text,runs) {
  if (runs===undefined || runs===null) {parent.append(document.createTextNode(text||""));return;}
  const hold=()=>{element("span","数式表示保留（原典照合が必要です）",parent).className="math-hold";};
  if (!Array.isArray(runs) || !runs.length || runs.length>512) {hold();return;}
  for (const r of runs) {
    if (r && Object.keys(r).length===1 && typeof r.text==="string") {parent.append(document.createTextNode(r.text));continue;}
    if (r && Object.keys(r).length===2 && typeof r.text==="string" && r.underline===true) {element("u",r.text,parent);continue;}
    const m=r && Object.keys(r).length===1 && inlineFormula(r.mathml);
    if (!m) {hold();continue;}
    const el=element("span",undefined,parent);
    el.className=m.getAttribute("display")==="block"?"source-math source-math-block":"source-math";
    el.append(m);
  }
}
// Count displayed prose rather than the question type or raw MathML markup.
function appendExamPrompt(parent, text, runs) {
  const paragraph = element("p", undefined, parent);
  appendDisplayRuns(paragraph, text, runs);
  if (viewMode !== "exam" || current?.result) return;
  let density = 0;
  for (const node of paragraph.childNodes) {
    if (node.nodeType === Node.ELEMENT_NODE && node.classList.contains("source-math")) {
      // Native formulas keep their original size. Estimate the space they occupy.
      density += Math.max(6, Math.min(28, (node.textContent || "").length * .7 + 4));
      if (node.classList.contains("source-math-block")) density += 10;
      continue;
    }
    for (const ch of node.textContent || "") {
      density += ch === "\n" ? 10 : /\s/u.test(ch) ? .3 : ch.codePointAt(0) < 128 ? .55 : 1;
    }
  }
  if (density >= 230) paragraph.dataset.examProseDensity = "long";
  else if (density >= 135) paragraph.dataset.examProseDensity = "medium";
  if (paragraph.dataset.examProseDensity) addExamSentenceBreaks(paragraph);
  markExamBlankLabels(paragraph);
  keepExamCompactUnitBrackets(paragraph);
  keepExamInlineBracketsTogether(paragraph);
}
// Keep adjacent opening/closing punctuation attached to native inline math.
// The stored source, original punctuation and MathML remain byte-for-byte
// unchanged. Explicit source newlines and block formulas are not grouped.
function keepExamInlineBracketsTogether(paragraph) {
  for (const math of [...paragraph.children]) {
    if ((!math.classList.contains("source-math") && !math.classList.contains("exam-blank-label")) || math.classList.contains("source-math-block")) continue;
    const left=math.previousSibling,right=math.nextSibling;
    const open=left?.nodeType===Node.TEXT_NODE?left.data.match(/(?:[（(［\[【〔〈《「『｛{][ \t\u3000]*)+$/u)?.[0]:"";
    const close=right?.nodeType===Node.TEXT_NODE?right.data.match(/^(?:[ \t\u3000]*[）)］\]】〕〉》」』｝}])+/u)?.[0]:"";
    if(!open&&!close) continue;
    const group=document.createElement("span");
    group.className="exam-inline-brackets";
    math.before(group);
    if(open){left.data=left.data.slice(0,-open.length);group.append(document.createTextNode(open));}
    group.append(math);
    if(close){right.data=right.data.slice(close.length);group.append(document.createTextNode(close));}
  }
}
// Short measurement units with a source space before the closing bracket
// (e.g. ［μF/km ］) must not leave that bracket alone on the next line.
function keepExamCompactUnitBrackets(paragraph) {
  const unit=/\[[A-Za-z0-9μµΩω°%·・×/\. +−\-]{1,20}[ \t\u3000]+\]|［[A-Za-z0-9μµΩω°%·・×/\. +−\-]{1,20}[ \t\u3000]+］/gu;
  for(const node of [...paragraph.childNodes]){
    if(node.nodeType!==Node.TEXT_NODE)continue;
    unit.lastIndex=0;
    const matches=[...node.data.matchAll(unit)];
    if(!matches.length)continue;
    const frag=document.createDocumentFragment();let start=0;
    for(const m of matches){
      frag.append(document.createTextNode(node.data.slice(start,m.index)));
      const group=document.createElement("span");group.className="exam-inline-brackets";
      group.textContent=m[0];frag.append(group);start=m.index+m[0].length;
    }
    frag.append(document.createTextNode(node.data.slice(start)));node.replaceWith(frag);
  }
}
// Mark short identifiers in exam prose, preserving every source glyph. A
// square bracket by itself is usually a unit: retain kana-only marking there.
function markExamBlankLabels(paragraph) {
  const gap="[ \\t\\u3000]*";
  const kana="[\\p{Script=Katakana}\\p{Script=Hiragana}][\\u3099\\u309A\\uFF9E\\uFF9F]?";
  const roman="(?:[XＸxｘ]{0,3}(?:[IＩiｉ][XＸxｘVＶvｖ]|[VＶvｖ]?[IＩiｉ]{1,3}|[VＶvｖ])|[XＸxｘ]{1,3})";
  const atom="(?:"+kana+"|"+roman+"|[A-Za-zＡ-Ｚａ-ｚ][0-9０-９]{1,2}|[\\p{L}\\p{Nl}①-⑳]|[0-9０-９]{1,2}|空欄)";
  const core="[（(]"+gap+atom+"(?:"+gap+"[、，,]"+gap+kana+"){0,3}"+gap+"[）)]";
  const paired=(open,close)=>open+gap+"(?:"+core+"|"+kana+")"+gap+close;
  const token=new RegExp([paired("\\[","\\]"),paired("［","］"),paired("【","】"),
    paired("〔","〕"),paired("〈","〉"),paired("《","》"),core].join("|"),"gu");
  const numericChoices=/[（(][ \t　]*[1１][ \t　]*[)）]\s*[~〜～]\s*[（(][ \t　]*[5５][ \t　]*[)）]/gu;
  const visible=(m,text,ranges)=>{
    if(!/^[（(]/u.test(m[0]))return true;
    const id=m[0].slice(1,-1).trim().normalize("NFKC");
    if(id==="注"||id==="図")return false; // incidental prose annotations
    if(ranges.some(([a,b])=>m.index>=a&&m.index<b))return false;
    const left=text.slice(Math.max(0,m.index-14),m.index);
    // e(t), 22(33) kV and values such as 0 (V) are not reference labels.
    if(/^[\p{Script=Latin}\p{Script=Greek}\d]+$/u.test(id)&&/[\p{Script=Latin}\p{Script=Greek}\d]$/u.test(left))return false;
    if(/^[VAWFKHΩmsJ]$/u.test(id)&&/[\d０-９][ \t　]*$/u.test(left))return false;
    if(/^\d+$/.test(id)&&/零\s*$/.test(left))return false;
    return true;
  };
  // Text runs can split one label into adjacent nodes. Join only plain text
  // siblings; leave underlining, MathML and existing visual breaks intact.
  const mark=host=>{
    for (let node=host.firstChild;node;node=node.nextSibling) {
      if (node.nodeType===Node.ELEMENT_NODE&&node.localName==="u") {mark(node);continue;}
      if (node.nodeType!==Node.TEXT_NODE) continue;
      let text=node.data, next=node.nextSibling;
      while(next?.nodeType===Node.TEXT_NODE) {text+=next.data;next=next.nextSibling;}
      token.lastIndex=0;
      const ranges=[...text.matchAll(numericChoices)].map(m=>[m.index,m.index+m[0].length]);
      const matches=[...text.matchAll(token)].filter(m=>visible(m,text,ranges));
      if(!matches.length) {node=next?next.previousSibling:host.lastChild;continue;}
      const frag=document.createDocumentFragment();
      let start=0;
      for(const m of matches) {
        frag.append(document.createTextNode(text.slice(start,m.index)));
        const label=document.createElement("span");
        label.className="exam-blank-label";
        label.textContent=m[0];
        frag.append(label);
        start=m.index+m[0].length;
      }
      const tail=document.createTextNode(text.slice(start));
      frag.append(tail);
      while(node.nextSibling&&node.nextSibling!==next)node.nextSibling.remove();
      node.replaceWith(frag);
      node=tail;
    }
  };
  mark(paragraph);
  // Imported blanks may be represented as native MathML mtext, or as
  // adjacent mi/mo tokens. Style only complete kana references, never
  // mathematical variables, units, or the enclosing expression.
  const mathLabel = /^[（(][ \t\u3000]*[\p{Script=Katakana}\p{Script=Hiragana}][\u3099\u309A\uFF9E\uFF9F]?[ \t\u3000]*[）)]$/u;
  const mathToken = node => ["mi","mo","mtext"].includes(node?.localName);
  for (const math of paragraph.querySelectorAll(".source-math math")) {
    for (const node of math.querySelectorAll("mtext, mi, mo")) {
      if (mathLabel.test(node.textContent)) {
        node.classList.add("exam-math-blank-label");
        continue;
      }
      // Older imports split (kana) into three adjacent leaf tokens.
      const middle = node.nextElementSibling;
      const close = middle?.nextElementSibling;
      if (!/^[（(]$/u.test(node.textContent) || !mathToken(middle) ||
          !mathToken(close) || !mathLabel.test(node.textContent + middle.textContent + close.textContent)) continue;
      for (const part of [node,middle,close]) part.classList.add("exam-math-blank-label");
    }
  }
}
// Visual breaks at complete Japanese sentences, never inside a formula, quote,
// existing paragraph break or an opening/closing parenthesis pair.
function addExamSentenceBreaks(paragraph) {
  const closing = {"「":"」","『":"』","（":"）","(":")","［":"］","[":"]","【":"】","〈":"〉","《":"》","〔":"〕"};
  const stack = [];
  const trackNesting = ch => {
    if (Object.hasOwn(closing,ch)) stack.push(closing[ch]);
    else if (stack.at(-1) === ch) stack.pop();
  };
  const text = paragraph.textContent || "";
  let offset = 0;
  for (const node of [...paragraph.childNodes]) {
    const value = node.textContent || "";
    if (node.nodeType !== Node.TEXT_NODE) {
      // Formula nodes and underlined source text must stay intact. Quotes
      // spanning underlined text still contribute to the nesting state.
      if (node.localName === "u") for (const ch of value) trackNesting(ch);
      offset += value.length;
      continue;
    }
    let start = 0;
    const fragment = document.createDocumentFragment();
    for (let i = 0; i < value.length; i++) {
      const ch = value[i];
      trackNesting(ch);
      if (ch !== "。" || stack.length) continue;
      const rest = text.slice(offset+i+1);
      // No terminal break, duplicate existing newline or stranded closing mark.
      if (!rest.trim() || /^\s*\n/u.test(rest) || /^\s*[」』）)］\]】〉》〕、。]/u.test(rest)) continue;
      fragment.append(document.createTextNode(value.slice(start,i+1)));
      const br = document.createElement("br");
      br.dataset.examSentenceBreak = "";
      fragment.append(br);
      start = i+1;
    }
    if (start) {
      fragment.append(document.createTextNode(value.slice(start)));
      node.replaceWith(fragment);
    }
    offset += value.length;
  }
}
function fitWideMath(root) {
  if (!root || typeof root.querySelectorAll !== "function") return;
  for (const el of root.querySelectorAll(".source-math")) {
    if (el.classList.contains("source-math-block")) continue;
    el.classList.remove("source-math-scroll");
    const examGroup=el.parentElement?.classList.contains("exam-inline-brackets") ? el.parentElement : null;
    if(examGroup){
      examGroup.classList.remove("exam-inline-brackets-scroll");
      if(examGroup.scrollWidth>examGroup.clientWidth+1) examGroup.classList.add("exam-inline-brackets-scroll");
      continue;
    }
    if (el.closest("table")) continue;
    const host = el.closest("p, .choice-body, li, section, article") || el.parentElement;
    const limit = host ? host.clientWidth : 0;
    const width = el.getBoundingClientRect ? el.getBoundingClientRect().width : 0;
    if (limit > 0 && width > limit - 2) el.classList.add("source-math-scroll");
  }
}
function addStemTables(q, parent) {
  if (!Array.isArray(q.stemTables) || !q.stemTables.length) return;
  for (const t of q.stemTables) {
    if (!t || !Array.isArray(t.columns) || !t.columns.length || !Array.isArray(t.rows) || !t.rows.length) continue;
    const wrap = element("div");
    wrap.className = "table";
    wrap.tabIndex = 0;
    wrap.setAttribute("aria-label", t.caption || "問題表");
    const table = element("table", undefined, wrap);
    table.className = "stem-table";
    if (t.caption) element("caption", t.caption, table);
    const header = element("tr", undefined, element("thead", undefined, table));
    t.columns.forEach((text, i) => {
      const th = element("th", undefined, header); th.scope = "col";
      appendDisplayRuns(th, text, t.columnRuns?.[i]);
    });
    const body = element("tbody", undefined, table);
    t.rows.forEach((cells, ri) => {
      const row = element("tr", undefined, body);
      cells.forEach((cell, ci) => {
        const td = element(ci === 0 ? "th" : "td", undefined, row);
        if (ci === 0) td.scope = "row";
        appendDisplayRuns(td, cell, t.rowRuns?.[ri]?.[ci]);
      });
    });
    wrapMedia(wrap, parent, t.caption || "問題表");
  }
}
function sameDisplayedPrompt(q,p) {
  // Do not collapse a genuinely different sub-question or two formula placeholders.
  const clean=s=>String(s||"").normalize("NFC").trim().replace(/\s+/gu," ");
  if (!clean(q.stem) || clean(q.stem)!==clean(p.prompt)) return false;
  const a=q.stemRuns,b=p.promptRuns;
  if (!a&&!b) return true;
  if (a?.some(r=>r?.hold)||b?.some(r=>r?.hold)) return false;
  return Array.isArray(a)&&Array.isArray(b)&&JSON.stringify(a)===JSON.stringify(b);
}

function addTable(p, parent) {
  if (!p.columns.length) return null;
  const wrap = element("div");
  wrap.className = "table";
  wrap.tabIndex = 0;
  wrap.setAttribute("aria-label", "組合せ表");
  const table = element("table", undefined, wrap);
  table.className = "combo-table";
  const header = element("tr", undefined, element("thead", undefined, table));
  element("th","番号",header).scope="col";
  p.columns.forEach((text,i)=>{
    const th=element("th",undefined,header);th.scope="col";
    appendDisplayRuns(th,text,p.columnRuns?.[i]);
  });
  const body = element("tbody", undefined, table);
  for (const [index, entry] of p.choices.entries()) {
    const row = element("tr", undefined, body);
    row.dataset.choiceValue = String(index + 1);
    element("th", String(index + 1), row).scope = "row";
    entry.cells.forEach((cell,i)=>appendDisplayRuns(element("td",undefined,row),cell,entry.cellRuns?.[i]));
  }
  wrapMedia(wrap, parent, "組合せ表");
  return table;
}

function answerControls(p, target, enabled, comboTable = null) {
  const choices = element("div", undefined, target);
  choices.className = p.columns.length ? "choice-list choice-list-compact" : "choice-list";
  const syncTable = () => {
    if (!comboTable) return;
    const val = current.answers[p.slot] || "";
    for (const row of comboTable.querySelectorAll("tbody tr")) {
      row.dataset.selected = String(row.dataset.choiceValue === val);
      if (enabled) row.dataset.clickable = "true";
    }
  };
  for (const [index, entry] of p.choices.entries()) {
    const label = element("label", undefined, choices);
    label.className = enabled ? "choice" : "choice disabled";
    const radio = element("input", undefined, label);
    radio.type = "radio";
    radio.name = p.slot;
    radio.value = String(index + 1);
    radio.disabled = !enabled;
    radio.checked = current.answers[p.slot] === radio.value;
    const body = element("span", undefined, label);
    body.className = "choice-body";
    const choiceText=element("span",p.columns.length?radio.value:radio.value+"　",body);
    if (!p.columns.length) appendDisplayRuns(choiceText,entry.text,entry.textRuns);
    safeMarkup(entry.math, body);
    // The native checked radio and highlighted row already identify the selection.
    radio.addEventListener("change", () => {
      if (!canEdit()) {
        for (const input of choices.querySelectorAll("input")) input.checked = current.answers[p.slot] === input.value;
        syncTable();
        return;
      }
      current.answers[p.slot] = radio.value;
      syncTable();
      updateProgress();
      queueSave();
    });
  }
  if (cp59PastQuestion()) cp59EnableChoiceZoom(choices);
  if (comboTable && enabled) {
    for (const row of comboTable.querySelectorAll("tbody tr")) {
      row.addEventListener("click", () => {
        if (!canEdit() || window.getSelection?.()?.toString()) return;
        const radio = choices.querySelector('input[value="' + row.dataset.choiceValue + '"]');
        if (!radio || radio.disabled) return;
        radio.checked = true;
        radio.dispatchEvent(new Event("change", {bubbles: true}));
      });
    }
  }
  syncTable();
  if (enabled) {
    const clear = button(target, "回答を消す", () => {
      if (!canEdit()) return;
      delete current.answers[p.slot];
      for (const radio of choices.querySelectorAll("input")) radio.checked = false;
      syncTable();
      updateProgress();
      queueSave();
    });
    clear.className = "clear-answer";
  }
}

// These are separate, already converted display expressions, not HTML fragments
// from a learner. Import only the static MathML grammar used by the converter.
// Never feed raw TeX, surrounding text, or malformed XML into an HTML sink.
function reviewMath(markup, parent, index) {
  const namespace = "http://www.w3.org/1998/Math/MathML";
  const tags = new Set(["math","mrow","mi","mn","mo","mfrac","msqrt","msup","msub","msubsup",
    "mspace","mtext","mover"]);
  const attrs = new Set(["display","stretchy","mathvariant","fence","separator"]);
  function check(node, root = false, depth = 0) {
    if (depth > 64) return false;
    if (node.nodeType === Node.TEXT_NODE) return true;
    if (node.nodeType !== Node.ELEMENT_NODE || node.namespaceURI !== namespace ||
        !tags.has(node.localName) || (node.localName === "math") !== root) return false;
    for (const {name, value} of node.attributes) {
      if (root && name === "xmlns" && value === namespace) continue;
      if (node.localName === "mspace" && name === "width" && /^[0-9](?:\.[0-9]{1,4})?em$/.test(value)) continue;
      if (node.localName === "mo" && name === "form" && ["prefix","infix","postfix"].includes(value)) continue;
      if (!attrs.has(name) || /url|\\/i.test(value)) return false;
    }
    return [...node.childNodes].every(child => check(child, false, depth + 1));
  }
  let math;
  if (typeof markup === "string" && markup.length <= 32768 && !/<[!?]/.test(markup)) {
    const parsed = new DOMParser().parseFromString(markup, "application/xml");
    const root = parsed.documentElement;
    if (root && check(root, true)) math = document.importNode(root, true);
  }
  if (!math) {
    element("p", "式を表示できません。単体の解説でご確認ください。", parent).className = "review-formula-error";
    return;
  }
  const box = element("figure", undefined, parent);
  box.className = "review-formula";
  box.setAttribute("aria-label", "計算式 " + (index + 1));
  box.tabIndex = 0;
  box.append(math);
}

// Post-submission display boundary. These checks complement, not replace, the
// independent content/engineering checks at generation/admission time.
let twoWaySequence = 0;
function validTwoWayView(v, oneBasedKey) {
  const keys = (o, req, opt = []) => o != null && typeof o === "object" && !Array.isArray(o)
    && req.every(k => Object.hasOwn(o, k)) && Object.keys(o).every(k => req.includes(k) || opt.includes(k));
  const key = s => s.normalize("NFKC").toLowerCase().replace(/[^\p{L}\p{N}\p{S}]/gu, "");
  const validText = s => typeof s === "string" && s.length > 0 && [...s].length <= 2048
    && /[\p{L}\p{N}]/u.test(s) && !/[\p{Cf}\p{Cs}\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/u.test(s)
    && !/<\s*(?:\/?[a-z][\w:-]*(?:\s+[^<>]*?)?\/?|![^<>]*)\s*>/iu.test(s.normalize("NFKC"))
    && !/微積分|微分|積分|積和公式|非負|偶関数/.test(key(s))
    && !["tbd","todo","none","null","未記入","未確認","省略","同上","略","なし","na","未作成","該当なし","dummy"].includes(key(s));
  const sized = (a, min, max) => Array.isArray(a) && a.length >= min && a.length <= max
    && Array.from({length:a.length}, (_,i) => Object.hasOwn(a,i)).every(Boolean);
  const unique = a => new Set(a.map(key)).size === a.length;
  if (!keys(v, ["schema","kind","fast","detailed"], ["select","choices"]) || v.schema !== "explanation-2way/v1"
      || !["calculation","knowledge"].includes(v.kind) || !/^[1-5]$/.test(String(oneBasedKey))) return false;
  const f = v.fast, d = v.detailed, calc = v.kind === "calculation";
  if (!keys(f,["look","steps","shortcut","conditions","pitfalls"]) || !keys(d,["intuition","symbols","steps"])
      || ![f.look,f.shortcut,f.conditions,f.pitfalls,d.intuition].every(validText)
      || !sized(f.steps,1,5) || !f.steps.every(validText) || !unique(f.steps)
      || !sized(d.symbols,calc ? 1 : 0,32) || !d.symbols.every(r => keys(r,["symbol","meaning"])
            && validText(r.symbol) && validText(r.meaning) && key(r.symbol) !== key(r.meaning))
      || !unique(d.symbols.map(r => r.symbol))
      || !sized(d.steps,calc ? 2 : 1,40) || !d.steps.every(r => keys(r,["text"],["math"])
            && validText(r.text) && (!Object.hasOwn(r,"math") || validText(r.math)))
      || !unique(d.steps.map(r => r.text))) return false;
  const details = [d.intuition,...d.steps.map(r=>r.text)].map(key);
  const shortKeys=f.steps.map(key), longKey=details.join("");
  if (longKey.includes(shortKeys.join("")) || [f.look,f.shortcut,f.conditions,f.pitfalls,...f.steps].some(t=>details.includes(key(t)))
    || shortKeys.every(t=>[...t].length>=8&&longKey.includes(t))) return false;
  if (calc) {
    const equations = d.steps.filter(r=>Object.hasOwn(r,"math")).map(r=>r.math.normalize("NFKC"));
    const sides = eq => eq.split(/[=≈≒]/u);
    return !Object.hasOwn(v,"select") && !Object.hasOwn(v,"choices") && equations.length >= 2 &&
      new Set(equations.map(eq=>eq.replace(/\s/gu,""))).size===equations.length
      && equations.every(eq=>sides(eq).length >= 2 && sides(eq).every(s=>/[\p{L}\p{N}]/u.test(s)))
      && equations.some(eq=>sides(eq).some(s=>
            (s.match(/(?<![\p{L}\p{N}_.])(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?/gu)||[]).length >= 2
            && /[+×÷*/^√²³−–-]|(?:sqrt|sin|cos|tan)\s*\(/.test(s)));
  }
  if (!["true","false"].includes(v.select) || !sized(v.choices,5,5)
      || !v.choices.every((r,i)=>keys(r,["index","correct","reason","correction"]) && r.index === i
        && typeof r.correct === "boolean" && validText(r.reason) && (r.correct ? r.correction === null :
           validText(r.correction) && key(r.correction) !== key(r.reason))) || !unique(v.choices.map(r=>r.reason))) return false;
  const matches = v.choices.filter(r=>r.correct === (v.select === "true"));
  return matches.length === 1 && matches[0].index + 1 === Number(oneBasedKey);
}

function renderTwoWayView(v, target) {
  const host = element("section", undefined, target);
  host.setAttribute("data-explanation-2way","");
  const base = "explanation2way-" + ++twoWaySequence;
  const bar = element("div", undefined, host);
  bar.setAttribute("role","tablist"); bar.setAttribute("aria-label","解説の読み方");
  const tabs = [], panels = [];
  const labels = ["最速・割り切り解法","詳しい解説・正攻法"];
  function activate(index, focus) {
    tabs.forEach((t,i) => {
      t.setAttribute("aria-selected", String(i === index)); t.tabIndex = i === index ? 0 : -1;
      panels[i].hidden = i !== index;
    });
    if (focus) tabs[index].focus();
  }
  labels.forEach((label,i)=>{
    const tab = button(bar,label,()=>activate(i,false));
    tab.id = base+"-tab-"+i; tab.setAttribute("role","tab"); tab.setAttribute("aria-controls",base+"-panel-"+i);
    const panel = element("div",undefined,host);
    panel.id = base+"-panel-"+i; panel.setAttribute("role","tabpanel"); panel.setAttribute("aria-labelledby",tab.id); panel.tabIndex = 0;
    tab.addEventListener("keydown",ev=>{
      if (!["ArrowLeft","ArrowRight","Home","End"].includes(ev.key)) return;
      ev.preventDefault(); activate(ev.key === "Home" ? 0 : ev.key === "End" ? 1 : 1-i,true);
    });
    tabs.push(tab); panels.push(panel);
  });
  const label = (parent,title) => element("h4",title,parent);
  const note = (parent,title,body) => { label(parent,title); element("p",body,parent); };
  const f = v.fast, d = v.detailed, [fast,detail] = panels;
  note(fast,"最初に見るところ",f.look);
  label(fast,"最短手順"); const short = element("ol",undefined,fast);
  f.steps.forEach(text=>element("li",text,short));
  note(fast,v.kind === "calculation" ? "単位の近道" : "判断の近道",f.shortcut);
  note(fast,"使える条件",f.conditions); note(fast,"落とし穴",f.pitfalls);
  note(detail,"考え方",d.intuition);
  if (d.symbols.length) {
    label(detail,"記号の意味"); const glossary = element("dl",undefined,detail);
    d.symbols.forEach(row=>{element("dt",row.symbol,glossary); element("dd",row.meaning,glossary);});
  }
  label(detail,"順を追って確認"); const steps = element("ol",undefined,detail);
  d.steps.forEach((row,i)=>{
    const li = element("li",row.text,steps);
    if (row.math !== undefined) {
      const eq = element("div",row.math,li);
      eq.className = "math-display"; eq.tabIndex = 0; eq.setAttribute("role","region"); eq.setAttribute("aria-label","手順"+(i+1)+"の式");
    }
  });
  if (v.kind === "knowledge") {
    label(detail,"五つの選択肢を確認");
    element("p", v.select === "true" ? "正しい記述を選ぶ問題です。" : "誤っている記述を選ぶ問題です。",detail);
    const list = element("ol",undefined,detail);
    v.choices.forEach(r=>{
      const li = element("li",undefined,list);
      element("strong",r.correct ? "記述は正しい" : "記述は誤り",li); element("p",r.reason,li);
      if (!r.correct) element("p","正しく直すと："+r.correction,li);
    });
  }
  activate(0,false);
}

// Imported past explanations are typed trees, never HTML passed to innerHTML.
// The server has verified the exact admitted R2 payload hash; this renderer
// independently closes element/attribute namespaces and all network sinks.
let pastExplanationSequence=0;
function renderPastExplanationTabs(tabs,parent){
  const html=new Set("div section article aside p span h3 h4 h5 strong b em i sub sup br pre ol ul li table thead tbody tr th td caption figure figcaption details summary img".split(" "));
  const math=new Set("math semantics annotation mi mn mo mtext mrow mfrac msqrt mroot msub msup msubsup mover munder munderover mspace mtable mtr mtd mstyle mfenced mpadded menclose".split(" "));
  const svg=new Set("svg g path rect line circle ellipse polyline polygon text tspan defs marker title desc".split(" "));
  const ma=new Set("display stretchy mathvariant fence separator accent accentunder displaystyle scriptlevel form width height depth lspace rspace open close separators columnalign rowalign columnspacing rowspacing notation encoding linebreak".split(" "));
  const sa=new Set("border-radius background-color color viewBox width height x y dx dy x1 x2 y1 y2 cx cy r rx ry d points transform fill stroke stroke-width stroke-dasharray stroke-linecap stroke-linejoin fill-rule font-size font-weight font-family text-anchor dominant-baseline opacity fill-opacity stroke-opacity preserveAspectRatio refX refY markerWidth markerHeight orient markerUnits id marker-start marker-mid marker-end".split(" "));
  let budget=50000,serial=0;const token="past-expl-"+(++pastExplanationSequence)+"-";
  function build(x,ns="html",depth=0,svgScope=""){
    if(--budget<0||depth>64)throw new Error("review tree limit");
    if(typeof x==="string")return document.createTextNode(x);
    if(!x||typeof x.t!=="string"||!x.a||Array.isArray(x.a)||!Array.isArray(x.c))throw new Error("review tree");
    const tag=x.t,now=ns==="html"?(tag==="math"?"math":tag==="svg"?"svg":"html"):ns;
    if(!(now==="html"?html:now==="math"?math:svg).has(tag)||(ns==="math"&&tag==="math"))throw new Error("review tag");
    if(tag==="svg")svgScope=token+(++serial)+"-";
    const node=now==="html"?document.createElement(tag):document.createElementNS(now==="math"?"http://www.w3.org/1998/Math/MathML":"http://www.w3.org/2000/svg",tag);
    for(const [k,v] of Object.entries(x.a)){
      if(typeof v!=="string"||/[<>\u0000-\u0008]/u.test(v))throw new Error("review attribute");
      if(now==="html"){
        if(k==="src"&&tag==="img"&&/^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/]+={0,2}$/u.test(v))node.setAttribute(k,v);
        else if(k==="alt"&&tag==="img")node.setAttribute(k,v);
        else if(["colspan","rowspan","start","value"].includes(k)&&/^\d{1,3}$/.test(v))node.setAttribute(k,v);
        else if(k==="scope"&&/^(row|col|rowgroup|colgroup)$/.test(v))node.setAttribute(k,v);
        else throw new Error("review HTML attribute");
      }else if(now==="math"){
        if(!ma.has(k)||/url\s*\(|javascript:|https?:|\\/iu.test(v))throw new Error("review math attribute");
        node.setAttribute(k,v);
      }else if(now==="svg"){
        if(!sa.has(k))throw new Error("review SVG attribute");
        if(k==="border-radius"){if(!/^\d{1,3}(?:\.\d{1,3})?(?:px|%)$/.test(v))throw new Error("review border radius");node.style.borderRadius=v;}
        else if(k==="background-color"){if(!/^(?:none|currentColor|transparent|#[0-9a-fA-F]{3,8}|[A-Za-z]{1,24}|rgb\([0-9.,% ]+\))$/.test(v))throw new Error("review background");node.style.backgroundColor=v;}
        else if(k==="id"){if(!/^[A-Za-z_][A-Za-z0-9_.-]{0,63}$/.test(v))throw new Error("review svg ID");node.setAttribute(k,svgScope+v);}
        else if(["marker-start","marker-mid","marker-end"].includes(k)){
          const m=/^url\(#([A-Za-z_][A-Za-z0-9_.-]{0,63})\)$/.exec(v);if(!m)throw new Error("review marker");node.setAttribute(k,"url(#"+svgScope+m[1]+")");
        }else{
          if(/url\s*\(|javascript:|https?:|\\/iu.test(v))throw new Error("review SVG URL");
          node.setAttribute(k,v);
        }
      }
    }
    for(const c of x.c)node.append(build(c,now,depth+1,svgScope));
    if(tag==="svg"||tag==="img"){node.style.maxWidth="100%";node.style.height="auto";}
    return node;
  }
  if(!Array.isArray(tabs)||!tabs.length||tabs.length>3)throw new Error("review tabs");
  const control=element("div",undefined,parent);control.className="actions";
  const panel=element("section",undefined,parent);panel.className="past-imported-review";
  panel.style.minWidth="0";panel.style.overflowX="auto";panel.style.overflowWrap="anywhere";
  const pages=tabs.map(t=>{
    if(typeof t.label!=="string"||!Array.isArray(t.nodes)) throw new Error("review tab");
    const page=element("section");
    for(const x of t.nodes) {
      const child=build(x);
      if(child.localName==="svg"||child.localName==="img")wrapMedia(child,page,"解説図");
      else page.append(child);
    }
    // Tables and diagrams remain scrollable; diagram zoom uses the existing
    // native zoom dialog, not a separate page or network fetch.
    for(const table of page.querySelectorAll("table")){const box=element("div");box.style.overflowX="auto";table.replaceWith(box);box.append(table);}
    for(const graphic of page.querySelectorAll("figure svg,figure img")){
      if(graphic.parentElement?.closest("svg")||graphic.closest(".media-frame"))continue;
      const box=element("div");graphic.replaceWith(box);wrapMedia(graphic,box,"解説図");
    }
    return {label:t.label,page};
  });
  const buttons=pages.map((v,i)=>button(control,v.label,()=>open(i)));
  function open(i){panel.replaceChildren(pages[i].page);buttons.forEach((b,j)=>b.setAttribute("aria-pressed",String(i===j)));}
  open(0);
}
function showPastExplanation(detail,slot){
  const pane=element("section",undefined,detail);
  const b=button(pane,"詳細解説を表示",async()=>{
    if(!current?.result||b.disabled)return;
    const attempt=current.id;b.disabled=true;
    const status=element("p","解説を読み込み中…",pane);status.setAttribute("role","status");
    try{
      const data=await api("past-explanation",{id:attempt,slot});
      if(!current?.result||current.id!==attempt||!pane.isConnected)return;
      const rendered=element("div");renderPastExplanationTabs(data.tabs,rendered);
      pane.replaceChildren(rendered);
    }catch{
      if(pane.isConnected){status.textContent="解説を読み込めませんでした。正答・採点結果は保持されています。";b.disabled=false;}
    }
  });
}
function renderReview(review, target, points, slot) {
  const details = element("details", undefined, target);
  details.className = "review-details";
  details.open = true;
  const chosen = review.chosen;
  const correct = reviewMatches(review);
  element("summary", review.answerOnly ? (review.pastExplanationAvailable ? "答え合わせ・詳細解説" : "答え合わせ") : "解説", details);
  // Presentation only: both past and original reviews use the same scored data.
  const state = correct ? "correct" : chosen ? "incorrect" : "unanswered";
  const verdict = element("div", undefined, details);
  verdict.className = "review-summary";
  verdict.dataset.correct = String(correct);
  verdict.dataset.state = state;
  const head = element("div", undefined, verdict); head.className = "review-outcome-head";
  const status = element("div", undefined, head); status.className = "review-outcome-status";
  const icon = element("span", correct ? "✓" : chosen ? "×" : "−", status);
  icon.className = "review-outcome-icon"; icon.setAttribute("aria-hidden", "true");
  element("span", correct ? "正解" : chosen ? "不正解" : "未回答", status);
  element("div", (correct ? points : 0) + " / " + points + " 点", head).className = "review-outcome-score";
  const answers = element("div", undefined, verdict); answers.className = "review-outcome-answers";
  const yours = element("div", undefined, answers); yours.className = "review-outcome-column";
  element("span", "あなたの回答", yours).className = "review-outcome-label";
  element("strong", chosen ? "選択肢 " + chosen : "未回答", yours).className = "review-outcome-value review-outcome-yours";
  const expected = element("div", undefined, answers); expected.className = "review-outcome-column";
  element("span", "正しい答え", expected).className = "review-outcome-label";
  const ordinals = Array.isArray(review.accepted_ordinals) ? review.accepted_ordinals.join(" または ") : review.correct;
  element("strong", "選択肢 " + ordinals, expected).className = "review-outcome-value review-outcome-expected";
  if (review.answerOnly) {
    if(slot&&current?.offlinePack&&current?.result){
      const q=current.view?.questions?.find(q=>q.parts.some(p=>p.slot===slot));
      const tabs=q&&current.offlinePack.pastExplanationByMajor?.[q.number];
      if(tabs){renderPastExplanationTabs(tabs,details);return;}
    }
    if(review.pastExplanationAvailable===true&&slot&&current?.result)showPastExplanation(details,slot);
    else element("p", pastReviewNotice, details).className = "secondary";
    return;
  }
  if(review.legal){
    element("p","条文根拠　"+review.legal.basis+"　法令基準日　"+review.legal.day,details).className="law-reference";
  }
  // Never substitute an unvalidated legacy explanation for a held 2WAY payload.
  if (Object.hasOwn(review, "explanation2way")) {
    if (validTwoWayView(review.explanation2way, review.correct)) renderTwoWayView(review.explanation2way, details);
    else element("p", "この解説は確認中です。", details).dataset.explanationHold = "";
    return;
  }
  const notes = review.teaching;
  const split = notes?.afterIdea ? 1 : 0;
  for (const line of review.lines.slice(0, split)) element("p", line, details);
  if (Array.isArray(notes?.mathml)) notes.mathml.forEach((markup, i) => reviewMath(markup, details, i));
  else if (notes) element("p", "式のデータを読み込めません。単体の解説でご確認ください。", details).className = "review-formula-error";
  for (const line of review.lines.slice(split)) element("p", line, details);
  if (!review.lines.length) element("p", "この問題の解説は未整備です。", details);
  safeMarkup(review.formula, details);
  safeMarkup(review.figure, details, "解説図");
  if (review.rationales.some(Boolean)) {
    element("h3", "選択肢の理由", details);
    const list = element("ol", undefined, details);
    list.className = "reason-list";
    review.rationales.forEach((reason, i) => {
      if (reason) element("li", reason, list).value = i + 1;
    });
  }
  if (notes?.basis) {
    const context = element("section", undefined, details);
    context.className = "review-context";
    element("h3", "根拠・前提", context);
    element("p", notes.basis, context).className = "review-law-basis";
    if (notes.referenceDay) {
      element("p", "この教材の基準日：" + notes.referenceDay, context).className = "review-reference-day";
    }
  }
}

function changeRoute(next) {
  if (!canEdit() || next === current.selected) return;
  const old = current.view.questions.find(q => q.optional && q.number === current.selected);
  function apply() {
    if (!canEdit()) return;
    if (old) for (const p of old.parts) delete current.answers[p.slot];
    current.selected = next;
    queueSave();
    renderQuestion();
  }
  if (!old?.parts.some(p => current.answers[p.slot])) {apply(); return;}
  createDialog("選択Bを変更する", "sheet", (inner, dialog) => {
    element("p", "採点対象を変更すると、これまでの選択Bの回答が消えます。", inner);
    button(inner, "回答を消して変更", () => {dialog.close(); apply();}, true);
  });
}

function showExamTools() {
  let action = "";
  createDialog("受験メニュー", "sheet", (inner, dialog) => {
    dialog.classList.add("cp53-exam-menu");
    inner.classList.add("exam-tools");
    const state = element("div", undefined, inner);
    state.className = "cp53-menu-state";
    examHudIcon(state, "check");
    const value = element("span", "", state);
    value.id = "cp53-menu-save-status";
    value.setAttribute("role", "status");
    const item = (label, description, icon, handler, danger = false) => {
      const control = button(inner, "", handler);
      control.className = "cp53-menu-item" + (danger ? " cp53-danger" : "");
      examHudIcon(control, icon);
      const copy = element("span", undefined, control);
      element("strong", label, copy);
      element("small", description, copy);
    };
    item("回答を保存", "受験を続ける", "save", () => {dialog.close(); queueSave();});
    item("終了確認へ", "回答を確認してから採点へ進む", "end",
      () => {action="submit"; dialog.close();}, true);
    refreshSaveStatus();
  }, () => {
    if (current?.result || viewMode !== "exam") return false;
    if (action === "submit") {showFinish(); return true;}
    return false;
  });
}

// A selected optional theory B question is the end of that exam route.
function selectedTheoryBEnd() {
  if (viewMode !== "exam" || !current || current.result) return false;
  const q = current.view.questions[questionIndex];
  return Boolean(q?.optional && (q.number === "17" || q.number === "18") && q.number === current.selected);
}

function renderQuestion() {
  if (!current || viewMode === "result") return;
  examContent.replaceChildren();
  const q = current.view.questions[questionIndex];
  if (current.versioned && !current.result && !current.offlinePack) {
    const attempt = current, position = questionIndex + 1;
    requestAnimationFrame(() => {
      if (current === attempt && questionIndex + 1 === position && !document.hidden)
        api("viewed", {id:attempt.id, position}).catch(() => {}); // Missing acknowledgement stays unknown.
    });
  }
  const article = element("article", undefined, examContent);
  article.className = "practice-question";
  if (cp59PastQuestion()) article.classList.add("cp59-past-figure-layout");
  const title = element("div", undefined, article);
  title.className = "question-head";
  const caption = element("div", undefined, title);
  const heading = element("h2", questionName(q), caption);
  heading.id = "question-heading";
  element("p", (q.optional ? "選択B" : q.section === "B" || (!q.section && q.parts.length === 2) ? "必須B" : "A問題") + " · " +
    q.parts.reduce((n,p) => n + p.points, 0) + "点", caption).className = "question-meta";
  if (q.optional) {
    const box = element("div", undefined, article);
    box.className = "route-panel";
    element("p", active(q) ? "選択B・採点対象" : current.selected ? "選択B・採点対象外" : "選択B・未選択", box);
    if (!active(q) && !current.result) {
      element("p", "回答するには下のボタンを押して採点対象に選んでください", box);
      button(box, "このB問題を選ぶ", () => changeRoute(q.number));
    }
    if (!active(q) && current.result) {
      element("small", "この受験では選択されていません。", box);
      const index = courseList.findIndex(c => c.label === current.view.label);
      if (index >= 0) button(box, "このB問題で再受験へ", () => startConfirmation(index, {question:q.number}));
    }
  }
  if (q.pastLawUnverified === true)
    element("p","出題当時の法令に基づく問題です。現行法令との一致は未確認です。",article).className="law-reference";
  appendExamPrompt(article,q.stem,q.stemRuns);
  addStemTables(q, article);
  safeMarkup(q.figure, article, "問題図");
  const partBlocks = [];
  if (q.parts.length > 1) {
    const links = element("div", undefined, article);
    links.className = "actions";
    q.parts.forEach((p, i) => button(links, "小問 " + p.number, () => focusAt(partBlocks[i])));
  }
  for (const p of q.parts) {
    const target = element("fieldset", undefined, article);
    const label = element("legend", (p.number || "選択肢") + " · " + p.points + "点", target);
    partBlocks.push(label);
    if (q.parts.length > 1) {
      const partActions = element("div", undefined, target);
      partActions.className = "actions";
      if (!current.result) element("small", "", partActions).dataset.partSlot = p.slot;
      button(partActions, "共通問題文へ", () => focusAt(heading));
    }
    if ((p.prompt || p.promptRuns?.length) && !sameDisplayedPrompt(q,p))
      appendExamPrompt(target,p.prompt,p.promptRuns);
    const comboTable = addTable(p, target);
    answerControls(p, target, !current.result && active(q), comboTable);
    if (current.result && current.review[p.slot]) renderReview(current.review[p.slot], target, p.points, p.slot);
  }
  fitWideMath(article);
  navigatorBar.prev.disabled = questionIndex === 0;
  const last = questionIndex + 1 === current.view.questions.length;
  navigatorBar.next.disabled = last && Boolean(current.result);
  const selectedEnd = selectedTheoryBEnd();
  navigatorBar.next.classList.toggle("cp58-selected-b-end", selectedEnd);
  const nextText = selectedEnd ? "終了" : last && !current.result ? "終了確認へ" : "次へ";
  const nextLabel = navigatorBar.next.querySelector(".cp53-control-label");
  if (nextLabel) examHudLabel(navigatorBar.next, selectedEnd ? "end" : "next", nextText);
  else navigatorBar.next.textContent = nextText;
  scrollPane.scrollTop = 0;
  focusHeading(heading);
  updateProgress();
  if (current.result) document.querySelector("#review-position").textContent =
    "復習 · 問 " + (questionIndex + 1) + " / " + current.view.questions.length;
}

function focusAt(node) {
  if (!node) return;
  focusHeading(node);
  node.scrollIntoView({block:"start"});
}

function retentionControls(card,s) {
  const status=element("p",undefined,card);
  status.className="secondary"; status.setAttribute("role","status");
  const controls=element("div",undefined,card);
  controls.className="actions";
  let lock=false;
  const apply=async(action,dialog)=>{
    if(lock || current!==s || (dialog && !dialog.open))return;
    lock=true;
    const revision=s.retention.revision;
    if(dialog)dialog.close();
    status.textContent="保存内容を確認しています。";
    try{
      s.retention=await api("material-life",{id:s.id,action,revision});
      if(current!==s)return;
      if(s.retention.state==="removed"){
        await leave(false,"/history"); return;
      }
      paint();
    }catch{
      if(current===s){
        controls.replaceChildren();
        status.textContent="処理結果を確認できません。別タブや通信状態を確認し、履歴を開き直してください。";
      }
    }finally{lock=false;}
  };
  function paint(){
    controls.replaceChildren();
    const pinned=s.retention.state==="pinned";
    status.textContent=pinned ? "教材を保持中です。削除には保持の解除が必要です。" :
      "復習が済むまでこの回の問題と解説は残ります。";
    button(controls,pinned?"保持を解除":"教材を保持",()=>apply(pinned?"unpin":"keep"));
    if(!pinned)button(controls,"復習を完了",()=>createDialog("復習を完了しますか？","sheet",(inner,dialog)=>{
      element("p",s.view.label,inner);
      element("p","今回生成した問題・図・解説を削除し、同じ回の復習はできなくなります。得点・正誤・学習時間・分野別の記録は残ります。",inner);
      button(inner,"戻る",()=>dialog.close());
      button(inner,"復習を完了して教材を削除",()=>apply("finish",dialog));
    }));
  }
  paint();
}

function renderResult() {
  const {view, result, review} = current;
  const card = element("section", undefined, examContent);
  card.className = "result-card panel";
  const heading = element("h2", "採点結果", card);
  heading.id = "result";
  focusHeading(heading);
  element("p", formalModes && (current.mode||view.mode) ? studyFormat({...current,...view}) : current.empirical ? view.label : courseMode(view.label, current.versioned), card).className = "course-facts";
  element("p", result.score + " / " + result.maximum + "点", card).className = "result-score";
  if (view.scoringRetired===true) element("p","採点訂正前に提出した当時の結果です。得点・履歴は変更していません。",card).className="secondary";
  if (current.empirical) {
    const {displayed,scored,unknown} = current.empirical;
    const summary = (title,part) => {
      element("h3", title, card);
      for (const [code,label] of [["R0","原典一致"],["R1","軽微変更"],["R2","実質改変"],["N","独自作問"]]) {
        const {count,points} = part.counts[code].min;
        const {min,max} = part.bounds[code];
        element("p", label+"："+count+"問・"+points+"点（許容 "+min.count+"〜"+max.count+"問）",card);
      }
    };
    summary("今回の構成（表示全問）",displayed);
    if(scored && current.selected!=null)summary("今回の構成（選択後の採点対象）",scored);
    element("p","観測回の分類未確定は"+unknown+"問。今回の構成は観測の確定値ではなく、独自作問にも類似例があり得ます。",card);
  }
  const values = Object.values(review);
  const correct = values.filter(r => reviewMatches(r)).length;
  const answered = values.filter(r => r.chosen).length;
  const stats = element("dl", undefined, card);
  stats.className = "result-stats";
  for (const [label,value] of [["回答済み",answered],["未回答",result.unanswered],["正解",correct],["不正解",answered-correct]]) {
    const box = element("div", undefined, stats);
    element("dt",label,box);
    element("dd",value+"欄",box);
  }
  if (current.finished && current.started) element("p","所要時間 " + formatDuration((current.finished-current.started)/1000),card);
  if (result.unselected) element("p","締切までに選択Bが選ばれなかったため、選択枠 " + result.unselected + "欄は無得点です。",card);
  const resultStatus = element("p", "", card);
  resultStatus.id = "save-status";
  const actions = element("div", undefined, card);
  actions.className = "actions";
  const retry = button(actions, "保存を再試行", () => queueSave());
  retry.id = "retry-save";
  refreshSaveStatus();
  const answerOnly = Object.values(review).some(part => part.answerOnly);
  button(actions, answerOnly ? "答え合わせを見る" : "問題別に復習", () => {
    questionIndex = 0;
    renderFrame("review");
  }, true);
  if (answerOnly) button(actions, "点数履歴を見る", () => openPastScoreHistory(current.analysisSubject || "all")).className = "past-history-open";
  const index = courseList.findIndex(c => c.label === view.label);
  if (index >= 0) button(actions,"再受験へ",() => startConfirmation(index));
  const alternate = view.questions.find(q => q.optional && q.number !== current.selected);
  if (index >= 0 && alternate) {
    button(actions, current.selected ? "別の選択Bで再受験へ" : "選択Bを選んで再受験へ",
      () => startConfirmation(index, {question:alternate.number}));
  }
  if (study) {
    const target = studySubjects.has(current.analysisSubject)
      ? "/analysis?subject="+encodeURIComponent(current.analysisSubject) : "/analysis";
    button(actions,"成績分析へ",() => leave(false, target));
  }
  button(actions,"受験一覧・履歴へ",() => leave());
  if(study && current.retention)retentionControls(card,current);
}

function renderFrame(mode) {
  clearInterval(timer);
  timer = null;
  showScreen(true);
  viewMode = mode;
  app.replaceChildren();
  const frame = element("div", undefined, app);
  frame.className = "cbt-frame";
  if (mode === "exam") frame.classList.add("cp53-exam-frame");
  const header = element("header", undefined, frame);
  header.className = "cbt-head";
  const row = element("div", undefined, header);
  row.className = "cbt-head-row";
  const modeTitle=formalModes && (current.view.mode||current.mode) ? studyFormat({...current,...current.view}) : "";
  const name = element("span", modeTitle || current.view.label, row);
  name.className = "cbt-title";
  name.title = modeTitle ? modeTitle+" · "+current.view.label : current.view.label;
  if (mode === "exam") {
    const clock = element("span", undefined, row);
    clock.id = "remaining";
    clock.setAttribute("role", "timer");
    element("span", "残り ", clock).className = "cp53-clock-label";
    element("strong", "", clock).className = "cp53-clock-value";
    const stats = element("div", undefined, header);
    stats.className = "cbt-head-row";
    element("span", "", stats).id = "unanswered";
    stats.firstElementChild.className = "cbt-progress";
    const status = element("span", "", stats);
    status.id = "save-status";
    status.setAttribute("role", "status");
    const track = element("div", undefined, header);
    track.className = "cp53-progress-track";
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-valuemin", "0");
  } else if (mode === "review") {
    element("div", "", header).id = "review-position";
  }
  scrollPane = element("div", undefined, frame);
  scrollPane.className = "workspace-scroll";
  examContent = element("div", undefined, scrollPane);
  const footer = element("nav", undefined, frame);
  footer.setAttribute("aria-label", "受験操作");
  footer.className = "cbt-footer";
  if (mode === "exam") {
    const menu = button(row, "メニュー", showExamTools);
    menu.className = "exam-menu";
    examHudLabel(menu, "menu", "メニュー");
    const retry = button(row, "再試行", () => {
      if (expiryBlocked) {expiryBlocked = false; finish(true);}
      else queueSave();
    });
    retry.id = "retry-save";
    row.insertBefore(retry, row.querySelector("#remaining"));
    refreshSaveStatus();
  }
  if (mode === "result") {
    footer.hidden = true;
    renderResult();
    return;
  }
  const prev = button(footer, "前へ", () => moveTo(questionIndex-1));
  const list = button(footer, mode === "review" ? "復習一覧" : "問題一覧", () => showQuestionList(), mode !== "exam");
  const next = button(footer, "次へ", () => {
    if (selectedTheoryBEnd() || (!current.result && questionIndex + 1 === current.view.questions.length)) showFinish();
    else moveTo(questionIndex+1);
  });
  navigatorBar = {prev, list, next};
  if (mode === "exam") {
    examHudLabel(prev, "prev", "前へ");
    examHudLabel(list, "list", "問題一覧");
    examHudLabel(next, "next", "次へ");
    next.classList.add("primary");
  }
  if (mode === "review") {
    const tools = element("div", undefined, examContent);
    tools.className = "actions exam-tools";
    button(tools, "採点結果へ", () => renderFrame("result"));
    button(tools, "受験一覧・履歴へ", () => leave());
    examContent = element("div", undefined, examContent);
  }
  renderQuestion();
  if (mode === "exam") {
    timer = setInterval(updateCountdown, 250);
    updateCountdown();
  }
}

window.addEventListener("beforeunload", event => {
  if (current && (saveError || saving)) {
    event.preventDefault();
    event.returnValue = "";
  }
});
window.addEventListener("popstate", event => {
  if (modal?.open) {
    if (modal.dataset.startPending === "true") {
      setRoute(current?.id || null);
      return;
    }
    modal.close();
    if (current) setRoute(current.id);
    return;
  }
  if (current) {
    if (event.state?.practice === current.id) return;
    if (viewMode === "review" && !directPastReview) {setRoute(current.id); renderFrame("result");}
    else if (event.state?.practice) {
      if (!saveError && !saving && !busy) open(event.state.practice, false, {restoreRoute:true,pastListReview:event.state.pastListReview===true});
      else setRoute(current.id);
    } else leave(true);
  } else if (event.state?.practice) open(event.state.practice, false, {restoreRoute:true,pastListReview:event.state.pastListReview===true});
  else if (study) home({syncRoute:false});
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden || offline || entryScopeLost) return;
  if (current) {
    updateCountdown();
    if (!current.offlinePack && !current.result && saveError && !saving && !authExpired && navigator.onLine !== false) queueSave();
    else if (current.offlinePack && current.result && navigator.onLine !== false && Object.keys(readOfflinePendingMirror()).length) {
      flushOfflinePendingQueue({silent: false}).catch(() => {});
    }
  } else if (!busy && !modal?.open && navigator.onLine !== false &&
      (Date.now() - lastHomeLoadedAt >= 5000 || Object.keys(readOfflinePendingMirror()).length)) {
    home({syncRoute: false, keepMessage: true});
  }
});
window.addEventListener("online", () => {
  cp60Connection(true);
  if(current?.offlinePack||(!current&&cp60Access())){cp60Reconnect();return;}
  if (offline || entryScopeLost) return;
  if (current && !current.offlinePack && !current.result && saveError && !saving && !authExpired) {
    queueSave();
  } else if (current && current.offlinePack && current.result && Object.keys(readOfflinePendingMirror()).length) {
    flushOfflinePendingQueue({silent: false}).catch(() => {});
  } else if (!current && !busy && !modal?.open) {
    home({syncRoute: false, keepMessage: true});
  }
});
if (unifiedEntry) {
  // Browser Back/Forward may restore the previous DOM without requesting HTML.
  // Keep it hidden until the lightweight, uncached scope check succeeds.
  window.addEventListener("pagehide", event => {
    if (event.persisted && entryScope) app.hidden = true;
  });
  window.addEventListener("pageshow", event => {
    if (!event.persisted || !entryScope || entryScopeLost) return;
    api("view-scope").then(() => {if (!entryScopeLost) app.hidden = false;})
      .catch(() => {
        if (!entryScopeLost) showMessage("接続を確認できません。保存済みの回答を開くには画面を再読み込みしてください。");
      });
  });
}
window.addEventListener("offline",()=>cp60Connection(false));
setInterval(()=>{
  if(!offline&&!entryScopeLost&&navigator.onLine!==false&&cp60Access()&&(!cp60Connected||Object.keys(readOfflinePendingMirror()).length))
    cp60Reconnect();
},15000);
if (offline) loadLocal();
const resumeRoute = window.history.state?.practice;
if (resumeRoute) {
  if (offline) {
    courseList = offline.courses.map(courseMeta);
    open(resumeRoute,false,{restoreRoute:true,pastListReview:window.history.state?.pastListReview===true});
  } else api("courses").then(data => {
    courseList = typeof productionCatalogCourses==="function" ? productionCatalogCourses(data) : data.courses;
    study = Boolean(studyNav && data.study);
  }).catch(() => {})
    .then(() => open(resumeRoute,false,{restoreRoute:true,pastListReview:window.history.state?.pastListReview===true}));
} else {
  home({keepMessage:true});
}
