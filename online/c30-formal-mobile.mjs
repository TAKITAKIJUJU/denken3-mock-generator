// Local synthetic browser test of presentation and wire negotiation. The
// Miniflare API integration suite independently tests the actual backend.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {fileURLToPath} from "node:url";

const repo=fileURLToPath(new URL("../",import.meta.url));
const shell=formal=>JSON.parse(execFileSync(process.env.PYTHON||"python3",["-c",
  "from denken3.personal_web import _page; import json; h,c=_page(public_online=True,unified_entry=True,formal_modes="+(formal?"True":"False")+"); print(json.dumps([h.decode(),c]))"
],{cwd:repo,encoding:"utf8"}));
const [html,csp]=shell(true),legacy=shell(false);
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||"playwright");
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM,args:["--no-sandbox","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
const origin="https://denken3.test",completed=[];
const names=["A 年度別過去問改変模試","B 完全オリジナル模試","C 分野別演習","D 弱点補強演習"];
try {
  for(const width of [320,390,412]){
    const p=await browser.newPage({viewport:{width,height:860},isMobile:true,hasTouch:true});
    const seen=[],errors=[];
    let showOriginal=false, scenario=null, formal=true;
    p.on("pageerror", e=>errors.push(String(e)));
    await p.route("**/*",async route=>{
      const request=route.request(),u=new URL(request.url());
      if(u.origin!==origin)return route.abort();
      if(!u.pathname.startsWith("/api/"))return route.fulfill({status:200,body:formal?html:legacy[0],contentType:"text/html; charset=utf-8",headers:{"Content-Security-Policy":formal?csp:legacy[1]}});
      seen.push({path:u.pathname,mode:u.searchParams.get("mode"),version:request.headers()["x-cbt-mode-version"],body:request.postDataJSON()});
      const respond=(json,status=200)=>route.fulfill({json,status,headers:{"X-CBT-View-Scope":"public","X-CBT-Mode-Version":"2"}});
      if(u.pathname==="/api/courses"&&scenario)return respond({study:true,courses:[],variableMocks:[],topicDrills:[],assembly:{},history:[],completionStudy:true,...scenario});
      if(u.pathname==="/api/courses")return respond({study:true,guest:!showOriginal,courses:[],variableMocks:[],topicDrills:[],assembly:{},
        instant:showOriginal?[{subject:"theory",label:"理論",B:true,originalMock:true}]:[],history:[{mode:"legacy-original",id:"retired-attempt",label:"合成・開始済み",started:1,result:null}]});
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
    const subjects=[["theory","理論"],["power","電力"],["law","法規"]];
    scenario={guest:false,instant:[],history:[{mode:"B",historicalMode:"legacy-mixed",id:"legacy-mock",label:"合成・旧混合",started:1,result:null}]};
    await p.goto(origin+"/history");
    await p.getByText("旧D オリジナル・編成方式（既存履歴）",{exact:false}).waitFor();
    const pool={poolId:"synthetic-pool",label:"合成分野",subject:"theory",mode:"C",candidateCount:3,heldCount:0,maxQuestions:3,topics:[{id:"synthetic",label:"合成",count:3}]};
    let practiceCases=0,mockCases=0;
    for(const [guest,hold,bank,drill] of [
      [false,false,true,false],[false,false,true,true],[false,false,false,true],
      [false,false,false,false],[true,false,false,true],[true,false,false,false],
      [false,true,false,false],[true,true,false,false],
    ]){
      scenario={guest,hold,instant:bank?[{subject:"theory",label:"理論",D:true,bankF:true}]:[],topicDrills:drill?[pool]:[]};
      await p.goto(origin+"/practice");
      await p.getByRole("link",{name:"演習",exact:true}).waitFor();
      if(hold)await p.getByText("教材の承認を確認できません", {exact:false}).waitFor();
      else if(bank)await p.locator("#bank-reinforce").waitFor();
      else await p.locator("#reinforce").waitFor();
      assert.equal(await p.locator("#fresh-weakness").count(),0,"retired legacy action");
      assert.equal(await p.getByRole("button",{name:"承認済みの大問を選ぶ",exact:true}).count(),bank?1:0);
      assert.equal(await p.getByRole("button",{name:"弱点から編成を確認",exact:true}).count(),drill?1:0);
      if(bank){
        await p.getByRole("button",{name:"承認済みの大問を選ぶ",exact:true}).tap();
        await p.getByText("確認できませんでした。同じ条件で再試行できます。",{exact:true}).waitFor();
        assert.equal(seen.at(-1).body?.variant,"bank-practice");
        assert.equal(seen.at(-1).body?.mode,"D");
      }
      if(drill){
        await p.getByRole("button",{name:"弱点から編成を確認",exact:true}).tap();
        await p.waitForFunction(()=>Array.from(document.querySelectorAll("#reinforce [role=status]")).some(e=>/できません|確認中|確認しています/.test(e.textContent)));
        assert(seen.some(x=>x.path==="/api/reinforce"));
      }
      practiceCases++;
    }
    for(const [enabled,guest,hold] of [[[],false,false],[["theory"],false,false],[["law"],false,false],
      [["theory","power","law"],false,false],[[],true,false],[[],false,true],[[],true,true]]){
      scenario={guest,hold,instant:hold?[]:subjects.map(([subject,label])=>({subject,label,
        B:enabled.includes(subject)||subject==="power"&&!guest,originalMock:enabled.includes(subject),empirical:subject==="power"&&!guest}))};
      await p.goto(origin+"/mock");
      await p.getByRole("heading",{name:"模試の選び方",exact:true}).waitFor();
      assert.equal(await p.getByRole("heading",{name:names[1],exact:true}).count(),enabled.length?1:0);
      for(const [id,label] of subjects){
        const status=enabled.includes(id)?"利用可":"教材は準備中";
        assert.equal(await p.getByText(label+"："+status,{exact:true}).count(),guest||hold?0:1);
      }
      if(enabled.length){
        const mock=p.locator("section").filter({has:p.getByRole("heading",{name:names[1],exact:true})});
        assert.deepEqual(await mock.locator("select option").evaluateAll(opts=>opts.map(x=>x.value)),subjects.map(([id])=>id).filter(id=>enabled.includes(id)));
      }
      if(enabled.length)assert.equal(await p.getByText("可変編成できる模試は未登録です。",{exact:true}).count(),0);
      mockCases++;
    }
    assert(seen.every(x=>x.version==="2"));
    formal=false;
    scenario={guest:false,hold:false,instant:[{subject:"theory",label:"理論",F:true}],topicDrills:[]};
    await p.goto(origin+"/practice");
    await p.locator("#fresh-weakness").getByRole("button",{name:"弱点から新規作問",exact:true}).waitFor();
    assert.equal(seen.at(-1).version,undefined);

    assert.deepEqual(errors,[]);
    completed.push({width,colorMode:"default",requests:seen.length,practiceCases,mockCases,status:"PASS"});
    await p.close();
  }
  console.log(JSON.stringify({browser:browser.version(),synthetic:true,androidRealDevice:false,cases:completed},null,2));
}finally{await browser.close();}
