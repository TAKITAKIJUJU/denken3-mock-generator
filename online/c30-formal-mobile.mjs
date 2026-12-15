// Local synthetic browser test of presentation and wire negotiation. The
// Miniflare API integration suite independently tests the actual backend.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";

const repo=fileURLToPath(new URL("../",import.meta.url));
const [html,csp]=JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
  "from denken3.personal_web import _page; import json; h,c=_page(public_online=True,unified_entry=True,formal_modes=True); print(json.dumps([h.decode(),c]))"
],{cwd:repo,encoding:"utf8"}));
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||"playwright");
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM,args:["--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
const origin="https://denken3.test",completed=[];
const names=["A 年度別過去問改変模試","B 完全オリジナル模試","C 分野別演習","D 弱点補強演習"];
try {
  for(const width of [320,390,412]){
    const p=await browser.newPage({viewport:{width,height:860},isMobile:true,hasTouch:true});
    const seen=[],errors=[];
    let showOriginal=false;
    p.on("pageerror", e=>errors.push(String(e)));
    await p.route("**/*",async route=>{
      const request=route.request(),u=new URL(request.url());
      if(u.origin!==origin)return route.abort();
      if(!u.pathname.startsWith("/api/"))return route.fulfill({status:200,body:html,contentType:"text/html; charset=utf-8",headers:{"Content-Security-Policy":csp}});
      seen.push({path:u.pathname,mode:u.searchParams.get("mode"),version:request.headers()["x-cbt-mode-version"],body:request.postDataJSON()});
      const respond=(json,status=200)=>route.fulfill({json,status,headers:{"X-CBT-View-Scope":"public","X-CBT-Mode-Version":"2"}});
      if(u.pathname==="/api/courses")return respond({study:true,guest:!showOriginal,courses:[],variableMocks:[],topicDrills:[],assembly:{},
        instant:showOriginal?[{subject:"theory",label:"理論",B:true}]:[],history:[{mode:"legacy-original",id:"retired-attempt",label:"合成・開始済み",started:1,result:null}]});
      return respond({reasonCode:"synthetic"},404);
    });
    await p.goto(origin);
    for(const name of names)await p.getByRole("link",{name,exact:true}).waitFor();
    await p.getByText("年度別過去問（旧A・履歴のみ）",{exact:false}).waitFor();
    assert.equal(await p.locator("body").evaluate(e=>e.scrollWidth<=window.innerWidth),true);
    await p.goto(origin+"/mock");
    await p.getByText("A 年度別過去問改変模試：キーなしで利用できる教材は未登録",{exact:true}).waitFor();
    assert.equal(await p.getByText("過去問ランダム",{exact:false}).count(),0);
    await p.goto(origin+"/analysis?mode=A");
    await p.getByText("分析を取得できません。",{exact:false}).waitFor();
    assert(seen.some(x=>x.path==="/api/analysis"&&x.mode==="legacy-original"));
    await p.goto(origin+"/analysis?mode=A&modeVersion=2");
    await p.getByText("分析を取得できません。",{exact:false}).waitFor();
    assert(seen.some(x=>x.path==="/api/analysis"&&x.mode==="A"));
    await p.goto(origin+"/history");
    await p.getByRole("button",{name:"再開",exact:true}).tap();
    await p.getByText("受験を開始または再開できませんでした。",{exact:false}).waitFor();
    assert(seen.some(x=>x.path==="/api/session"));
    showOriginal=true;
    await p.goto(origin+"/mock");
    const original=p.locator("section").filter({has:p.getByRole("heading",{name:names[1],exact:true})});
    await original.getByRole("button",{name:"模試を生成する",exact:true}).tap();
    await p.getByText("生成結果を受け取れません。",{exact:false}).waitFor();
    assert(seen.some(x=>x.path==="/api/instant"&&x.body?.mode==="B"&&x.body?.variant==="original-mock-v1"));
    assert(seen.every(x=>x.version==="2"));
    assert.deepEqual(errors,[]);
    completed.push({width,colorMode:"default",requests:seen.length,status:"PASS"});
    await p.close();
  }
  console.log(JSON.stringify({browser:browser.version(),synthetic:true,androidRealDevice:false,cases:completed},null,2));
}finally{await browser.close();}
