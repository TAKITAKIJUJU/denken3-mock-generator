// Bounded, request-time personal generation; no network inference and no paid APIs.
import {makeInstant,instantTopics} from "./instant.mjs";
import {generateVariant} from "./variant-recipes.mjs";
import {buildEmpirical,buildPractice,practiceSet} from "./empirical-runtime.mjs";
export {releaseFor,originalMockReleases,empiricalSummary} from "./empirical-runtime.mjs";
import {analysis,nativeTopic,weakSupply} from "./analysis.mjs";
import {evidence} from "./completion-study.mjs";
import {startableC,empiricalIdentity,empiricalPlanPin,practiceGrants,fingerprint,requireDisplay,versions,summary,provenance,allowedMember,validCIndex,validCPacket} from "./contracts.mjs";
import {retiredForStart} from "./plans.mjs";
import {putBody,registerLife,dropUnused,reapExpired} from "./material-life.mjs";
const subjects=["theory","power","law"];
const second=()=>Math.floor(Date.now()/1000);
const valid=condition=>{if(!condition)throw new RangeError("generation unavailable");};
const fail=(reasonCode,message)=>({stage:"insufficient",planId:null,reasonCode,message});
const names={theory:"理論",power:"電力",law:"法規"};
const findCourse=(catalog,s,mode="D")=>catalog.courses.find(c=>c.mode===mode&&c.rules?.profile?.subject===s);
const guestDay=now=>Math.floor((now+9*3600)/86400);
const guestQuota=()=>fail("quota","本日のゲスト新規作問は上限です。過去問の弱点補強は使えます。");
async function guestBudgetFull(db,day){
  return Boolean(await db.prepare("SELECT 1 FROM guest_recipe_budget WHERE day=? AND used>=40").bind(day).first());
}

// Only the authenticated local owner entry constructs this view of the
// offline pinned practice index. Neither D nor any browser supplies grants.
export function studyReleases(study,pin){
  return Object.fromEntries(Object.entries(study.releases).map(([subject,r])=>[subject,{
    ...r,catalog:pin,practice:r.practice.map(g=>({...g,catalog:pin,manifest:r.manifest,admission:r.admission})),
  }]));
}

export function pickSingle(supply,seed,tieWeights={}){
  const weight=g=>{
    const w=tieWeights[g.digest];
    return Number.isInteger(w)&&w>=32&&w<=128?w:64;
  };
  if(supply.every(g=>weight(g)===64))return supply[seed%supply.length];
  let ticket=seed%supply.reduce((sum,g)=>sum+weight(g),0);
  return supply.find(g=>(ticket-=weight(g))<0);
}

async function studyPractice({load,release,subject,rules,mode,topic,seed,label,started,blocked,count=1}){
  const candidates=practiceGrants(release,subject,mode,rules).filter(g=>
    g.topic===topic&&!blocked.has(g.digest)&&(count===1||g.setApproved===true));
  const seen=g=>started.some(x=>x.member===g.id);
  const related=g=>started.some(x=>x.family===g.family||(g.originRef&&x.originRef===g.originRef));
  const fresh=candidates.filter(g=>!seen(g)),unrelated=fresh.filter(g=>!related(g));
  const supply=unrelated.length?unrelated:fresh.length?fresh:candidates;
  valid(supply.length>0);
  const selected=count===1?[pickSingle(supply,seed,release.tieWeights)]:practiceSet(candidates,count,seed,seen);
  if(!selected)return null;
  const rows=await Promise.all(selected.map(async g=>{
    const item=await load(g.digest);
    valid(await fingerprint(item)===g.digest&&item.row.number===g.number&&
      item.meta.id===g.id&&item.meta.family===g.family&&
      (g.originRef===null?
        item.meta.origin.kind==="original"&&Object.keys(item.meta.origin).length===1&&/^O-[0-9a-f]{64}$/.test(g.family):
        item.meta.origin.kind==="modified"&&item.meta.origin.item===g.originRef));
    return item;
  }));
  const maximum=rows.reduce((sum,x)=>sum+x.row.parts[0].points,0);
  return {kind:"bank-practice",seed,rows,generated:0,choices:[],maximum,
    seconds:Math.max(60,Math.ceil(rules.profile.minutes*60*maximum/rules.profile.maximum)),
    label:label+" "+mode+" 本人専用 · "+topic+"（難易度未校正）",
    note:(selected.every(g=>g.originRef===null)?"完全オリジナル問題の練習。":selected.some(g=>g.originRef===null)?
      "改変・完全オリジナル問題の練習。":"改変問題の分野別練習。")+"配点比例の練習時間です。"+
      (selected.some(g=>g.originRef&&started.some(x=>x.originRef===g.originRef))?" 直近の演習と同一原典を含みます。":"")+
      selected.map(g=>g.attribution).join(" / "),
    empirical:{manifest:release.manifest,admission:release.admission,
      usage:count===1?selected[0]:selected,items:selected.map(g=>g.digest),
      ancestors:selected.map(g=>g.originRef)}};
}

function practiceTopics(catalog,auth,subject,mode,count=1){
  if(!auth?.ok||auth.mode!=="owner-personal"||catalog.personal?.purpose!=="denken3-owner-only-v1")return [];
  const release=auth.empirical?.[subject];
  const grants=practiceGrants(release,subject,mode,auth.studyHead?release?.rules:findCourse(catalog,subject)?.rules);
  const byTopic=new Map();
  for(const g of grants){
    if((count>1&&g.setApproved!==true)||auth.studyBlocked?.has(g.digest))continue;
    if(!byTopic.has(g.topic))byTopic.set(g.topic,new Set());
    byTopic.get(g.topic).add(g.number);
  }
  return [...byTopic].filter(([,numbers])=>numbers.size>=count).map(([topic])=>topic);
}
function bankOffers(catalog,auth,subject){
  const topics=practiceTopics(catalog,auth,subject,"E");
  const sets=[3,4,5].filter(n=>practiceTopics(catalog,auth,subject,"F",n).length);
  return {...(topics.length?{bankTopics:topics}:{}),...(practiceTopics(catalog,auth,subject,"F").length?{bankF:true}:{}),
    ...(sets.length?{bankSets:sets}:{})};
}
// Separate addendum digest: the already pinned D/E/F base is never edited.
// Only the owner test entry mounts it; there is no request-supplied object key.
export async function readCAddendum(catalog,pin,load){
  try{
    valid(catalog.personal?.purpose==="denken3-owner-only-v1");
    const x=await load();
    valid(validCIndex(x,pin));
    return x.editions.filter(e=>e.until>second());
  }catch{return [];}
}
function cChoices(catalog,auth,subject){
  const legacy=catalog.courses.filter(c=>c.mode==="C"&&c.rules.profile.subject===subject);
  const extra=(auth?.cEditions??[]).filter(e=>e.subject===subject&&e.until>second());
  return [...legacy.map(c=>({key:"legacy:"+c.rules.sitting,label:c.label.replace("（固定）","（数値変種）"),legacy:c})),...extra];
}
// Only fixed v2 sets participate in same-sitting repetition. Old v1 and
// legacy recipes remain explicitly selectable, not implicit fallbacks.
function repeatedC(options){
  const groups=new Map();
  for(const choice of options){
    if(!choice.set_id)continue;
    const {sitting}=choice;
    groups.set(sitting, {
      sitting,label:sitting.replace(/^[^:]+:(\d+):(annual|first|second)$/,
        (_,year,term)=>year+"年度"+({annual:"通年",first:"上期",second:"下期"})[term]),
      count:(groups.get(sitting)?.count??0)+1,
    });
  }
  return [...groups.values()];
}

// Count starts, not previews. Retention may discard an R2 body, never
// the D1 snapshot metadata. Old v1 attempts have no verified variant data.
export async function pickFreshC(db,owner,sitting,options){
  const {results}=await db.prepare(`SELECT DISTINCT json_extract(g.value,'$.variant') variant,
      json_extract(g.value,'$.shape') shape,json_extract(a.plan,'$.generated.set_id') set_id
    FROM attempts a,json_each(a.plan,'$.generated.units') g WHERE a.owner=?
      AND json_extract(a.plan,'$.edition.rules.sitting')=?
      AND json_extract(a.plan,'$.generated.kind')='fixed-c'`).bind(owner,sitting).all();
  const variants=new Set(results.map(r=>r.variant)),shapes=new Set(results.map(r=>r.shape));
  const taken=new Set(results.map(r=>r.set_id));
  const ranked=options.filter(e=>e.sitting===sitting&&e.set_id&&!taken.has(e.set_id))
    .map(e=>({e,newVariants:e.units.filter(x=>!variants.has(x.variant)).length,
      differentForms:e.units.filter(x=>!shapes.has(x.shape)).length}))
    .filter(item=>item.newVariants>0);
  // shape is only a text-based numeric masking heuristic, not a
  // guarantee of a different solve path or an entirely unseen exam.
  ranked.sort((a,b)=>b.newVariants-a.newVariants||b.differentForms-a.differentForms||
    (a.e.set_id<b.e.set_id?-1:a.e.set_id>b.e.set_id?1:0));
  return ranked[0]??null;
}
export function offerings(catalog,auth){
  return subjects.map(subject=>({subject,label:names[subject],D:Boolean(findCourse(catalog,subject) && instantTopics(subject).length),
    ...(auth?.originalMock?.[subject]&&findCourse(catalog,subject)?{originalMock:true}:{}),
    ...(!auth?.studyHead&&auth?.empirical?.[subject]&&findCourse(catalog,subject)?{empirical:true}:{}),
    ...bankOffers(catalog,auth,subject),
    C:cChoices(catalog,auth,subject).length>0,
    cSittings:repeatedC(cChoices(catalog,auth,subject)),
    cEditions:cChoices(catalog,auth,subject).map(({key,label,set_id,sitting,revision})=>
      ({key,label,...(set_id?{sitting,revision}:{})})),F:instantTopics(subject).length>0}));
}
function result(row){
  const p=JSON.parse(row.frozen);
  return {stage:"ready",planId:row.id,mode:p.edition.mode,subject:p.edition.rules.profile.subject,
    label:p.label,note:p.note,maximum:p.maximum,seconds:p.seconds,count:p.count,listed:p.listed,
    graded:p.graded,optional:p.choices.length,select:p.choices.length?1:0,
    generated:p.generated.generated,kind:p.generated.kind,topic:p.generated.topic??null};
}
export async function readyPlans(db,owner,auth,catalog){
  const original=auth?.formalModes?" OR json_extract(p.frozen,'$.generated.empirical.originalMock')=1":"";
  const admitted=auth?.studyHead?" OR json_extract(p.frozen,'$.generated.study')='personal_study_approved'":"";
  const {results}=await db.prepare(`SELECT p.id,p.frozen FROM plans p JOIN material_life l
    ON l.owner=p.owner AND l.plan_id=p.id WHERE p.owner=? AND l.state IN ('active','pinned')
    AND l.unstarted_until>unixepoch() AND NOT EXISTS (SELECT 1 FROM attempts a WHERE a.owner=p.owner AND a.plan_id=p.id)
    ${auth?.retireAuthored?`AND (json_extract(p.frozen,'$.edition.mode')='C'${admitted}${original})`:""}
    AND (coalesce(json_extract(p.frozen,'$.generated.fresh'),0)=0 OR NOT EXISTS(
      SELECT 1 FROM attempts a WHERE a.owner=p.owner
        AND json_extract(a.plan,'$.edition.rules.sitting')=json_extract(p.frozen,'$.edition.rules.sitting')
        AND json_extract(a.plan,'$.generated.set_id')=json_extract(p.frozen,'$.generated.set_id')))
    ORDER BY p.created DESC,p.rowid DESC LIMIT 12`).bind(owner).all();
  return results.filter(row=>{
    const plan=JSON.parse(row.frozen);
    if(auth?.integratedOwner&&retiredForStart(catalog,plan,auth))return false;
    if(!startableC(auth,plan)||plan.generated?.empirical?.items?.some(k=>auth.studyBlocked?.has(k)))return false;
    if(!plan.generated?.empirical&&!["empirical","bank-practice"].includes(plan.generated?.kind))return true;
    return Boolean(empiricalPlanPin(auth,plan));
  }).map(result);
}
function validateRows(output,rules,mode) {
  valid(output && Array.isArray(output.rows)&&output.rows.length>0&&output.rows.length<=20&&
    Array.isArray(output.choices)&&typeof output.note==="string" && typeof output.label==="string");
  if(["C","D"].includes(mode)){
    valid(output.rows.length===rules.slots.length);
    output.rows.forEach(({row},i)=>{
      const t=rules.slots[i];
      valid(row.number===t.number && row.parts.length===t.points.length &&
        row.parts.every((p,j)=>p.points===t.points[j]));
    });
    const facts=summary({rules,keys:output.rows.map(x=>x.meta.id),choices:output.choices,shuffled:false});
    valid(output.maximum===facts.maximum&&output.seconds===facts.seconds);
    return facts;
  }
  if(mode==="F"&&output.kind==="bank-practice"&&[3,4,5].includes(output.rows.length)){
    const count=output.rows.length,parts=output.rows.flatMap(r=>r.row.parts);
    const maximum=parts.reduce((a,p)=>a+p.points,0);
    valid(!output.choices.length&&output.maximum===maximum&&maximum>0&&maximum<=rules.profile.maximum&&
      output.seconds===Math.max(60,Math.ceil(rules.profile.minutes*60*maximum/rules.profile.maximum)));
    return {seconds:output.seconds,maximum,listed:parts.length,count,graded:parts.length,gradedQuestions:count,optional:0,select:0};
  }
  valid((mode==="F"||mode==="E"&&output.kind==="bank-practice")&&output.rows.length===1&&!output.choices.length&&
    Number.isSafeInteger(output.seconds)&&output.seconds>=60&&output.seconds<=1200);
  const {row}=output.rows[0], listed=row.parts.length, maximum=row.parts.reduce((a,p)=>a+p.points,0);
  valid(listed>=1&&listed<=2&&maximum===output.maximum);
  return {seconds:output.seconds,maximum,listed,count:1,graded:listed,gradedQuestions:1,optional:0,select:0};
}
// Actual starts are distinct from nonce reservations. Keep four recent D
// starts plus four E/F starts (including legacy drills with known entries)
// even when the last four generated papers were never opened. Views/answers
// remain separate; no inferred exposure from missing historic records.
export async function recentStarts(db,owner,subject,now){
  const windows=await db.batch(["='D'","IN ('E','F')"].map(filter=>db.prepare(`
    WITH recent AS (
      SELECT id,owner,plan FROM attempts WHERE owner=? AND started>? AND plan_id IS NOT NULL
        AND coalesce(json_extract(plan,'$.edition.rules.profile.subject'),
                     json_extract(plan,'$.edition.rules.subject'))=?
        AND json_extract(plan,'$.edition.mode') ${filter}
        ORDER BY started DESC,rowid DESC LIMIT 4)
    SELECT q.member,q.family,q.source,
      json_extract(a.plan,'$.entries['||(q.position-1)||'].binding.meta.origin.item') originRef,
      json_extract(a.plan,'$.generated.empirical.ancestors['||(q.position-1)||']') ancestor
      FROM recent a JOIN question_exposures q ON q.owner=a.owner AND q.attempt=a.id
      ORDER BY q.exposed DESC,q.position`).bind(owner,now-14*86400,subject)));
  return windows.flatMap(w=>w.results);
}

async function bankInputs(db,owner,catalog,auth,subject,mode,requested,count){
  const topics=practiceTopics(catalog,auth,subject,mode,count);
  const shortage=()=>({failure:fail("supply_insufficient","対象分野に演習利用が承認された大問が不足しています。")});
  if(mode==="E"){
    const topic=nativeTopic(subject,requested,topics);
    return topic===null?shortage():{topic};
  }
  const report=await analysis(db,owner,new URLSearchParams({subject,days:"90"}),second(),
    {eligible:(row,s)=>evidence(row,s,catalog,auth)});
  if(!report.weaknessComplete)return {failure:fail("incomplete_window","直近90日を確認できません。")};
  const eligible=report.weaknesses.filter(w=>w.state!=="insufficient_data");
  if(!eligible.length)return {failure:fail("insufficient_data","分野ごとに直近90日・2受験・10欄以上の採点が必要です。")};
  const weak=eligible.filter(w=>w.state==="weak");
  if(!weak.length)return {failure:fail("no_weakness","確認できる弱点候補がありません。")};
  return weakSupply(subject,weak,topics)??shortage();
}

async function studyInputs(db,owner,subject,mode){
  const {results}=await db.prepare("SELECT member FROM instant_members WHERE owner=?").bind(owner).all();
  const seen=new Set(results.map(r=>r.member));
  // A reviewed generated sitting may itself be below the weakness evidence
  // threshold. Use confirmed snapshots, not deleted bodies, and do not
  // silently replace an unavailable weak topic with an unrelated drill.
  if(mode!=="F")return {seen,topic:null};
  const report=await analysis(db,owner,new URLSearchParams({subject,days:"90"}),second());
  if(!report.weaknessComplete)return {failure:fail("incomplete_window","直近90日の確認範囲を超えています。")};
  const weak=report.weaknesses.filter(w=>w.state==="weak");
  if(!weak.length)return {failure:fail("insufficient_data","弱点判定には分野ごとに直近90日・2受験・10欄以上の採点が必要です。")};
  const target=weakSupply(subject,weak,instantTopics(subject));
  if(!target)return {failure:fail("supply_insufficient","確認できた弱点に対応する新規作問ルールは未登録です。")};
  return {seen,...target};
}

export async function createInstant(db,catalog,pin,owner,doc,auth,bucket,load,{guest=false}={}){
  const {subject,mode,request}=doc;
  const selectC=Object.hasOwn(doc,"edition"),freshC=Object.hasOwn(doc,"sitting");
  valid(!freshC||mode==="C"&&!guest&&!selectC&&typeof doc.sitting==="string"&&
    /^(theory|power|law):\d{4}:(annual|first|second)$/.test(doc.sitting)&&doc.sitting.startsWith(subject+":"));
  valid(!selectC||mode==="C"&&typeof doc.edition==="string"&&doc.edition.length<=128);
  const originalMock=doc.variant==="original-mock-v1";
  const empirical=originalMock||doc.variant==="empirical";
  const practice=doc.variant==="bank-practice",bank=practice||empirical;
  const topicRequest=practice&&mode==="E";
  const set=Object.hasOwn(doc,"count");
  valid(!set||practice&&mode==="F"&&[3,4,5].includes(doc.count));
  valid(!Object.hasOwn(doc,"variant")||!guest&&catalog.personal?.purpose==="denken3-owner-only-v1"&&
    (empirical&&mode==="D"||practice&&["E","F"].includes(mode)));
  valid(!topicRequest||typeof doc.topic==="string"&&doc.topic.length>0&&doc.topic.length<=128);
  if(guest)valid(mode==="F" && catalog.personal?.purpose==="denken3-guest-reference-v1");
  valid(auth?.mode==="owner-personal" && auth.ok && subjects.includes(subject) && (topicRequest||["C","D","F"].includes(mode)) &&
    typeof request==="string" && /^[\w-]{16,100}$/.test(request) && Object.keys(doc).length===(topicRequest||set?5:bank||selectC||freshC?4:3));
  // Before nonce replay, budget accounting, cleanup, reads and any body writes.
  const study=Boolean(practice&&auth.studyHead);
  if(auth.retireAuthored && mode!=="C"&&!study&&!(auth.formalModes&&originalMock))
    return fail("supply_retired","新方式の教材は供給準備中です。開始済みの受験は履歴から開けます。");
  const release=(originalMock?auth.originalMock:auth.empirical)?.[subject];
  const unavailable=()=>practice?fail("practice_hold","この演習の承認・利用条件を確認できません。"):fail("empirical_hold","再現型の構成・教材・利用条件を確認できません。別の模試への振替は行いません。");
  if(bank&&(!release||release.catalog!==pin))return unavailable();
  // Preserve the original nonce signature across expansion of the approved pool.
  // The resume-only list is *not* a user-selectable generation parameter.
  const requestHash=pin=>fingerprint({mode,subject,...(selectC?{edition:doc.edition}:{}),...(freshC?{sitting:doc.sitting}:{}),...(bank?{variant:doc.variant,release:empiricalIdentity(pin),...(topicRequest?{topic:doc.topic}:set?{count:doc.count}:{})}:{})});
  const signature=await requestHash(release);
  const find=()=>db.prepare(`SELECT p.id,p.frozen,g.stage,l.state,l.unstarted_until,
      EXISTS(SELECT 1 FROM attempts a WHERE a.owner=p.owner AND a.plan_id=p.id) started FROM plans p JOIN generation_jobs g
    ON g.owner=p.owner AND g.plan_id=p.id JOIN material_life l ON l.owner=p.owner AND l.plan_id=p.id
    WHERE p.owner=? AND p.nonce=?`).bind(owner,request).first();
  const replay=async()=>{
    const row=await find();
    if(!row)return null;
    const p=JSON.parse(row.frozen);
    if(bank){
      const priorPin=empiricalPlanPin(auth,p);
      valid(priorPin&&p.edition.rules.profile.subject===subject&&p.generated.signature===await requestHash(priorPin));
    }else valid(p.generated?.signature===signature);
    if(study&&!row.started&&p.generated?.empirical?.items?.some(k=>auth.studyBlocked.has(k)))return unavailable();
    if(!["active","pinned"].includes(row.state)||(!row.started&&(row.unstarted_until<=second()||!startableC(auth,p))))
      return fail("expired","生成した教材は期限切れか削除済みです。新しく生成してください。");
    return result(row);
  };
  const prior=await replay();if(prior)return prior;
  const options=mode==="C"?cChoices(catalog,auth,subject):[];
  // Pre-selector callers remain compatible only with the sole legacy recipe.
  // Unknown, stale, omitted multi-run or cross-subject ids never fall back.
  const chosen=freshC?await pickFreshC(db,owner,doc.sitting,options):null;
  if(freshC&&!chosen)return fail("no_new_c_set","この試験回に未出題の改変セットはありません。既出版の再受験は自分で選べます。別の回には振り替えません。");
  const choice=freshC?chosen.e:selectC?options.find(o=>o.key===doc.edition):options.length===1&&options[0].legacy?options[0]:null;
  const cUnavailable=()=>fail("sitting_unavailable","指定回の承認済み教材を確認できません。別の回には振り替えません。");
  if(mode==="C"&&!choice)return cUnavailable();
  const fixed=choice&&!choice.legacy?choice:null;
  if(guest && await guestBudgetFull(db,guestDay(second())))return await replay()??guestQuota();
  await reapExpired(db,bucket,owner,auth.retireAuthored);
  const now=second();
  const quotaSql="SELECT count(*) n FROM plans WHERE owner=? AND course_index=-900 AND created>?";
  // Same owner + subject; at most four recent papers. No grades or
  // cross-user exposure leave D1; no history preference in B/C/old D/E/F.
  const quota=empirical ? await db.prepare(`SELECT (${quotaSql}) n,
      (SELECT json_group_array(json(items)) FROM
       (SELECT json_extract(frozen,'$.generated.empirical.items') items FROM
        (SELECT frozen,created,rowid rid FROM plans WHERE owner=? AND course_index=-900 AND created>?
         ORDER BY created DESC,rowid DESC LIMIT 64)
       WHERE json_extract(frozen,'$.generated.kind')='empirical'
       AND json_type(frozen,'$.generated.empirical.items')='array'
       AND json_extract(frozen,'$.edition.rules.profile.subject')=?
       ORDER BY created DESC,rid DESC LIMIT 4)) recent`).bind(owner,now-3600,owner,now-14*86400,subject).first() :
    await db.prepare(quotaSql).bind(owner,now-3600).first();
  if(quota.n>=12)return fail("quota","生成回数の上限です。時間をおいてください。");
  let packet;
  if(fixed){
    try{
      packet=await load(fixed.object);
      valid(await validCPacket(packet,fixed));
    }catch{return cUnavailable();}
  }
  const course=guest ? catalog.courses.find(c=>c.mode==="A" && c.rules.profile.subject===subject &&
    (subject!=="law" || c.rules.profile.legal_reference_day==="2026-04-01")) :
    mode==="C"?packet??choice.legacy:study?release:findCourse(catalog,subject);
  if(!course)return fail("supply_insufficient","この科目の作問基準を確認できません。");
  const context=fixed?{topic:null}:practice?await bankInputs(db,owner,catalog,auth,subject,mode,doc.topic,doc.count):empirical?{topic:null}:await studyInputs(db,owner,subject,mode);
  if(context.failure)return context.failure;
  const sourceRows=[];
  if(!fixed&&!empirical&&["C","D"].includes(mode)){
    // Use one hash-pinned packet of existing rows; check every row against
    // its authoritative component hashes. A corrupt/missing declared packet
    // is a data error, never silently replaced with another paper.
    const template=catalog.personal?.templates?.[mode+":"+subject];
    const packet=template?await load(template):null;
    if(template)valid(Array.isArray(packet?.rows)&&packet.rows.length===course.keys.length);
    for(let i=0;i<course.keys.length;i+=5){
      const batch=await Promise.all(course.keys.slice(i,i+5).map(async(key,j)=>{
        const m=catalog.members[key];valid(allowedMember(m,key,auth));
        const row=packet?packet.rows[i+j]:await load(m.binding.object);
        const v=await versions(row,course.rules);
        valid(Object.keys(v).every(k=>v[k]===m.versions[k]));
        return {row,meta:m.binding.meta};
      }));
      sourceRows.push(...batch);
    }
  }
  let built;
  try{
    const seed=crypto.getRandomValues(new Uint32Array(1))[0];
    const recent=empirical&&typeof quota.recent==="string"?JSON.parse(quota.recent):[];
    const started=bank?await recentStarts(db,owner,subject,now):[];
    built=fixed?{...packet,seed:0,kind:"fixed-c",generated:0}:
      study?await studyPractice({load,release,subject,rules:course.rules,mode,topic:context.topic,seed,label:names[subject],
        started,blocked:auth.studyBlocked,count:doc.count}):practice?await buildPractice({bucket,release,subject,rules:course.rules,mode,topic:context.topic,seed,label:names[subject],started,count:doc.count}):
      empirical?await buildEmpirical({bucket,release,subject,rules:course.rules,seed,label:names[subject],
      previousDigests:recent[0]??null,recentDigests:recent,started,originalMock}):
      (mode==="C"?generateVariant:makeInstant)({subject,mode,topic:context.topic??undefined,seed,
      sourceRows,rules:course.rules,avoid:context.seen});
  }catch(e){
    if(bank)return unavailable();
    if(!(e instanceof RangeError))throw e;
    return fail("supply_insufficient","条件に合う未出題の問題を検算できませんでした。");
  }
  if(set&&!built)return fail("supply_insufficient","この弱点で重複のない指定数のセットを組めません。希望大問数を減らしてください。");
  if(set)valid(built.rows.length===doc.count);
  const facts=validateRows(built,course.rules,mode);
  const entries=await Promise.all(built.rows.map(async({row,meta},i)=>{
    valid((bank||meta?.origin?.kind===(mode==="C"?"modified":"original")) && row.parts.every(p=>Array.isArray(p.choices) &&
      p.choices.length===5 && new Set(p.choices.map(c=>c.id)).size===5 &&
      Number.isSafeInteger(p.correct) && p.correct>=1 && p.correct<=5 &&
      Number.isSafeInteger(p.points)&&p.points>0));
    const slot=practice?course.rules.slots.find(s=>s.number===row.number):course.rules.slots[i];
    if(practice)valid(slot&&!slot.group&&slot.points.length===row.parts.length&&
      row.parts.every((p,j)=>p.points===slot.points[j]));
    const source=provenance(meta,course.rules,slot,bank?"E":mode==="C"?"C":"D",auth);
    requireDisplay(row,meta.origin.kind,auth);
    const v=await versions(row,course.rules);
    return {binding:{meta,slot:row.number},versions:v,id:meta.id,family:meta.family,source,
      order:row.parts.map(p=>p.choices.map(c=>c.id))};
  }));
  valid(new Set(entries.map(e=>e.id)).size===entries.length&&new Set(entries.map(e=>e.family)).size===entries.length);
  const existingIds=new Set(sourceRows.map(x=>x.meta.id));
  // These items are assembled from admitted versions, not newly authored.
  // Exposure is recorded at start by startPlan, including repeat encounters.
  const createdIds=bank||fixed?[]:entries.map(e=>e.id).filter(id=>!existingIds.has(id));
  valid(createdIds.length===built.generated && (fixed?fixed.until>second():bank?built.empirical&&release.until*1000>Date.now():createdIds.length>0));
  const id=crypto.randomUUID();
  const {digest}=await putBody(bucket,id,practice?built.empirical.items.map(bankPacket=>({bankPacket})):built.rows.map(x=>x.row));
  const plan={authorization:auth.mode,catalog:pin,edition:{mode,rules:course.rules},entries,
    keys:entries.map(e=>e.id),choices:built.choices,label:built.label,
    note:built.note+(chosen?" この回で未出題の改変が"+chosen.newVariants+"大問あります（数値変更を含み、全問が初見とは限りません）。":"")+(context.basis?" 直近90日の採点履歴から選んだ弱点："+context.topic+"。":""),
    generated:{id,digest,catalog:pin,signature,kind:built.kind,generated:built.generated,seed:built.seed,topic:context.topic,
      ...(fixed?{edition:fixed.key,packet:fixed.object,approval:fixed.approval,
        ...(fixed.set_id?{set_id:fixed.set_id,revision:fixed.revision,units:fixed.units}:{}),
        ...(freshC?{fresh:true}:{})}:{}),
      ...(study?{study:"personal_study_approved"}:{}),...(bank?{empirical:built.empirical}:{})},
    ...facts};
  if(practice&&!empiricalPlanPin(auth,plan)){
    await dropUnused(db,bucket,owner,{id,digest});
    return unavailable();
  }
  const created=second();
  const day=guestDay(created);
  try {
    // Charge the daily budget only for the winning plan, in the same D1 batch.
    const budgetGuard=guest ? " AND NOT EXISTS(SELECT 1 FROM guest_recipe_budget WHERE day=? AND used>=40)" : "";
    const [ins]=await db.batch([
      db.prepare(`INSERT OR IGNORE INTO plans(id,owner,nonce,course_index,created,frozen)
        SELECT ?,?,?,-900,?,? WHERE (SELECT count(*) FROM plans WHERE owner=? AND course_index=-900 AND created>?)<12
        AND NOT EXISTS(SELECT 1 FROM generation_jobs WHERE owner=? AND dedupe=?)
        AND NOT EXISTS(SELECT 1 FROM instant_members WHERE owner=? AND member IN (SELECT value FROM json_each(?)))${budgetGuard}`)
        .bind(id,owner,request,created,JSON.stringify(plan),owner,created-3600,owner,request,owner,JSON.stringify(createdIds),
          ...(guest?[day]:[])),
      db.prepare('INSERT INTO instant_members(owner,member,plan_id) SELECT p.owner,j.value,p.id FROM plans p,json_each(?) j WHERE p.id=? AND p.owner=?')
        .bind(JSON.stringify(createdIds),id,owner),
      registerLife(db,owner,plan),
      db.prepare(`INSERT INTO generation_jobs(id,owner,dedupe,kind,stage,plan_id,updated)
        SELECT ?,owner,nonce,?,'ready',id,created FROM plans WHERE owner=? AND id=?`)
        .bind(crypto.randomUUID(),practice?"assembly":mode==="C"?"variant":"authoring",owner,id),
      ...(guest?[db.prepare(`INSERT INTO guest_recipe_budget(day,used)
        SELECT ?,1 FROM plans WHERE owner=? AND id=?
        ON CONFLICT(day) DO UPDATE SET used=used+1`).bind(day,owner,id)]:[]),
    ]);
    if(!ins.meta.changes)await dropUnused(db,bucket,owner,{id,digest});
  }catch(e){
    // An error may mean a committed write whose reply was lost. Never
    // delete an ambiguously committed body; quiesced reconciliation owns it.
    throw e;
  }
  const saved=await replay();
  if(saved)return saved;
  if(guest && await guestBudgetFull(db,day))return guestQuota();
  return fail("quota","他の生成が先に確定しました。必要なら再試行してください。");
}
