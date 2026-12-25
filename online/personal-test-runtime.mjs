// Miniflare only. No deployment, production binding, or external traffic.
import {Miniflare} from "miniflare";
import {readFile,readdir} from "node:fs/promises";
import {randomBytes} from "node:crypto";
import {join,resolve} from "node:path";
import {fileURLToPath} from "node:url";
import {migrateLocalPinLimit,pinFixture,sessionToken} from "./owner-auth-fixture.mjs";
const root=fileURLToPath(new URL("./",import.meta.url));
const host="denken3-final.test";
const origin="https://"+host;
export const runtimeModules=[
  "personal-entry","history-rescue","offline-past","owner-natural","owner-auth","passkey","track-a-owner","worker","browser-owner","contracts","plans","assembly","analysis","past-history","past-presentation","past-explanations","completion-study",
  "personal-generation","empirical-d","empirical-runtime","instant","variant-recipes","material-life",
];
export async function privateRuntime({pin,objects,page="",policy="",persist,cPin,study=false,productionModules,formalModes=false,originalMock,ownerProductionFixture,deferPastDiscardMigration=false,enableTestModuleRollback=false}){
  // Production-shaped URL only for synthetic Miniflare bindings. Never a real request.
  const localHost=ownerProductionFixture ? "cbt.tshr-admin.com" : host;
  const localOrigin="https://"+localHost;
  const key=randomBytes(32).toString("hex"), history=randomBytes(32).toString("hex");
  const token=await sessionToken(key);
  const {pin:loginPin,bindings:pinBindings}=pinFixture();
  const localOverlay=ownerProductionFixture?.localOverlay??ownerProductionFixture?.studyPin;
  if(localOverlay&&!/^[a-f0-9]{64}$/.test(localOverlay))throw RangeError("local overlay digest required");
  const options={
    // Keep Request.cf on Miniflare’s local defaults: its implicit default
    // can fetch workers.cloudflare.com/cf.json when the cache is absent.
    cf:false,
    compatibilityDate:"2026-07-30",modulesRoot:root,
    modules:productionModules ? Object.entries(productionModules).map(([name,contents])=>({
      type:"ESModule",path:resolve(root,name),contents
    })) : [{type:"ESModule",path:resolve(root,"local-private.mjs"),
      contents:`import {personalHandler,hasPrivateSession} from "./personal-entry.mjs";
      ${formalModes?'import {unifiedHandler} from "./unified-entry.mjs";':''}
      export default ${formalModes?'unifiedHandler(':''}personalHandler(${JSON.stringify(page)},${JSON.stringify(policy)}${formalModes?', {formalModes:true}), hasPrivateSession, {formalModes:true}':''});`},
      ...(formalModes?[{type:"ESModule",path:resolve(root,"unified-entry.mjs")}]:[]),
      ...runtimeModules.map(n=>({type:"ESModule",path:resolve(root,n+".mjs")}))],
    bindings:{HOST:localHost,PERSONAL_OWNER:"yes",PERSONAL_KEY:key,PERSONAL_HISTORY_KEY:history,CATALOG:pin,...pinBindings,...(originalMock?{ORIGINAL_MOCK_RELEASES:originalMock}:{}),...((study||originalMock)&&!ownerProductionFixture?{LOCAL_STUDY:"yes"}:{}),...(cPin?{PERSONAL_C_PIN:cPin}:{}),
      ...(ownerProductionFixture?.enabled?{PERSONAL_ORIGINAL_MOCK_MODE:"owner-v1"}:{}),
      ...(ownerProductionFixture?.integratedSupply!==undefined?{PERSONAL_V25_SUPPLY:ownerProductionFixture.integratedSupply} : {}),
      ...(localOverlay?{PERSONAL_STUDY_MODE:"owner-v1",PERSONAL_STUDY_PIN:localOverlay}:{}),
      ...(ownerProductionFixture?.localFlag?{LOCAL_STUDY:"yes"}:{}),
      ...Object.fromEntries(["OWNER_NATURAL_MOCK_RELEASES","OWNER_NATURAL_V26_RELEASES"].flatMap(k=>
        typeof ownerProductionFixture?.naturalBindings?.[k]==="string"?[[k,ownerProductionFixture.naturalBindings[k]]]:[]))},
    ratelimits:{API_LIMIT:{simple:{limit:800,period:60},namespace_id:"972179011"},
      START_LIMIT:{simple:{limit:200,period:60},namespace_id:"972179012"}},
    d1Databases:{DB:"one-owner",PASSKEY_DB:"one-owner-auth"},r2Buckets:{BANK:"workbooks"},
    ...(persist?{d1Persist:join(persist,"d1"),r2Persist:join(persist,"r2")}:{})
  };
  const instance=new Miniflare(options);
  try{
    const db=await instance.getD1Database("DB"),bucket=await instance.getR2Bucket("BANK");
    for(const f of (await readdir(join(root,"migrations"))).filter(x=>x.endsWith(".sql")&&(!deferPastDiscardMigration||x!=="0010_past_discard_audit.sql")).sort()){
      const m=await readFile(join(root,"migrations",f),"utf8");
      await db.batch(m.split(/;(?!\s*END;)/).map(x=>x.trim()).filter(Boolean).map(s=>db.prepare(s)));
    }
    await migrateLocalPinLimit(instance);
    for(const [k,b] of objects)await bucket.put("cbt/v1/"+k,b);
    // Isolated test registration only. An old environment snapshot cannot
    // replace the current head or undo an item withdrawal on a live D1.
    if(study||localOverlay){
      await db.prepare(`CREATE TABLE IF NOT EXISTS private_study_head(
        id INTEGER PRIMARY KEY CHECK(id=1),catalog TEXT NOT NULL,cpin TEXT NOT NULL,
        generation INTEGER NOT NULL,withdrawals TEXT NOT NULL)`).run();
      await db.prepare("INSERT OR IGNORE INTO private_study_head VALUES(1,?,?,1,'[]')").bind(pin,localOverlay??cPin).run();
    }
    const request=async(path,doc,{cookie="__Host-cbt_private="+token,site=localOrigin,extra={}}={})=>
      instance.dispatchFetch(localOrigin+path,{method:doc==null?"GET":"POST",
        headers:{...(cookie?{Cookie:cookie}:{}),...(doc==null?{}:{Origin:site,"Content-Type":"application/json"}),...extra},
        body:doc==null?undefined:JSON.stringify(doc)});
    return {instance,db,bucket,host:localHost,origin:localOrigin,sessionToken:token,loginPin,history,request,
      ...(study?{
        // Operator only; never routed from a request or bundled with the app.
        withdrawStudy:async digest=>{
          if(!/^[0-9a-f]{64}$/.test(digest))throw new RangeError();
          return (await instance.getD1Database("DB")).prepare(`UPDATE private_study_head SET generation=generation+1,
            withdrawals=json_insert(withdrawals,'$[#]',?) WHERE id=1 AND catalog=?`).bind(digest,pin).run();
        },
        activateStudyC:async (expected,digest)=>{
          if(!/^[0-9a-f]{64}$/.test(digest))throw new RangeError();
          return (await instance.getD1Database("DB")).prepare(`UPDATE private_study_head SET generation=generation+1,cpin=?
            WHERE id=1 AND catalog=? AND cpin=?`).bind(digest,pin,expected).run();
        },
      }:{}),
      ...(ownerProductionFixture?{setIntegratedSupply:value=>{
        if(value!=="on"&&value!=="off")throw RangeError("test only on/off switch");
        options.bindings={...options.bindings,PERSONAL_V25_SUPPLY:value};
        return instance.setOptions(options);
      }}:{}),
      ...(enableTestModuleRollback?{replaceTestModules:modules=>instance.setOptions({...options,modules:Object.entries(modules).map(([name,contents])=>({
        type:"ESModule",path:resolve(root,name),contents
      }))})}:{}),
      mountC:digest=>instance.setOptions({...options,bindings:{...options.bindings,PERSONAL_C_PIN:digest}}),
      close:()=>instance.dispose()};
  }catch(e){await instance.dispose();throw e;}
}
