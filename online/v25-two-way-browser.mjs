// No private data, production resources, screenshots or runtime deployment.
import assert from "node:assert/strict";
import {setup as mock,localOrigin as mockOrigin} from "./v25-theory-full-local.mjs";
import {setup as drill,localOrigin as drillOrigin} from "./v25-sector-local.mjs";
import {annual,original,practice} from "./v25-two-way.fixture.mjs";

if(process.env.CLOUDFLARE_CF_FETCH_ENABLED!=="false")throw Error("Run with egress blocked");
const {chromium}=await import(process.env.PLAYWRIGHT_MODULE||"playwright");
const browser=await chromium.launch({headless:true,executablePath:process.env.CHROMIUM,
  args:["--disable-dev-shm-usage","--disable-gpu","--host-resolver-rules=MAP * ~NOTFOUND"]});
const res=[];
try {
  for(const [mode,doc,setup,origin] of [["annual",annual(),mock,mockOrigin],
    ["natural-review-fixture",original(),mock,mockOrigin],["topic",practice(),drill,drillOrigin]]){
    const ctx=await browser.newContext({viewport:{width:360,height:780},isMobile:true,hasTouch:true,
      serviceWorkers:"block",colorScheme:"light"});
    const app=await setup(doc,mode==="annual"?{annualSample:true}:{});
    const page=await ctx.newPage();page.setDefaultTimeout(12000);
    const seen={};let external=0;const errors=[];
    page.on("pageerror",e=>errors.push(e.name));
    await ctx.route("**/*",async route=>{
      const req=route.request(),u=new URL(req.url());
      if(u.origin!==origin){external++;await route.abort();return;}
      try{
        const h=await req.allHeaders(),r=await app.request(u.pathname+u.search,req.method()==="POST"?req.postDataJSON():undefined,
          {cookie:h.cookie,extra:Object.fromEntries(Object.entries(h).filter(([k])=>k.startsWith("x-cbt-")))});
        const bytes=Buffer.from(await r.arrayBuffer()),headers=Object.fromEntries(r.headers);
        for(const k of ["content-length","transfer-encoding","content-encoding","connection"])delete headers[k];
        if(u.pathname.startsWith("/api/")){
          const k=u.pathname.slice(5);assert(r.ok,"non-success API "+k+":"+r.status);
          if(["courses","plans","start","save","viewed","session"].includes(k)&&!seen.submit)
            assert(!/"(?:explanation2way|correct|review)"\s*:/.test(bytes),"pre-submit leak");
          seen[k]=JSON.parse(bytes);
        }
        await route.fulfill({status:r.status,headers,body:bytes});
      }catch(e){errors.push(e.name+" "+u.pathname);await route.abort().catch(()=>{});}
    });
    const tap=(label,scope=page)=>scope.getByRole("button",{name:label,exact:true}).tap();
    try{
      await page.goto(origin+(mode==="topic"?"/practice":"/mock"));
      const dialog=page.getByRole("dialog");
      if(mode==="topic"){
        const panel=page.locator("section").filter({has:page.getByText("電力・隔離分野別演習",{exact:true})});
        await panel.getByLabel("主分野",{exact:true}).selectOption("transmission");
        await panel.getByLabel("希望大問数",{exact:true}).selectOption("5");
        await tap("編成を確認",panel);
      }else await page.locator("li.course-row").first().getByRole("button").tap();
      await tap("開始する",dialog);
      await page.locator("#question-heading").waitFor();
      assert.equal(await page.locator("[data-explanation-2way]").count(),0);
      await page.locator("fieldset label.choice").nth(1).tap();
      await tap("メニュー");await tap("終了確認へ",dialog);await tap("提出して採点",dialog);
      await page.getByRole("heading",{name:"採点結果",exact:true}).waitFor();
      assert.equal(seen.submit.result.score,5);
      const reviews=Object.values(seen.submit.review);
      assert(reviews.length>0 && reviews.every(r=>r.explanation2way));
      await tap("問題別に復習");await page.locator("#question-heading").waitFor();
      await tap("復習一覧");await page.locator(".jump-grid button").first().tap();
      const host=page.locator("[data-explanation-2way]").first();
      const tabs=host.getByRole("tab");
      await tabs.nth(0).waitFor();assert.equal(await tabs.nth(0).getAttribute("aria-selected"),"true");
      await tabs.nth(1).tap();assert.equal(await tabs.nth(1).getAttribute("aria-selected"),"true");
      const shown=host.getByRole("tabpanel");
      if(mode==="natural-review-fixture"){
        assert.equal(await shown.getByText(/記述は(?:正しい|誤り)/u).count(),5);
        assert.equal(await shown.getByText(/正しく直すと/u).count(),1);
        await tabs.nth(1).press("ArrowLeft");assert.equal(await tabs.nth(0).getAttribute("aria-selected"),"true");
        await tap("次へ");
        await tabs.nth(1).tap();
      }
      const math=host.getByRole("tabpanel").locator(".math-display").last();
      const geometry=await math.evaluate(x=>{
        x.scrollLeft=x.scrollWidth;
        return {inside:x.scrollWidth, width:x.clientWidth, moved:x.scrollLeft,
          page:document.documentElement.scrollWidth, viewport:innerWidth,
          scheme:getComputedStyle(document.documentElement).colorScheme,
          backgrounds:[document.documentElement,document.body,x.closest("[data-explanation-2way]")].map(e=>getComputedStyle(e).backgroundColor)};
      });
      assert(geometry.inside>geometry.width&&geometry.moved>0&&geometry.page<=geometry.viewport&&
        geometry.scheme.includes("light")&&geometry.backgrounds.every(color=>color==="rgb(255, 255, 255)"),
        "long formula must scroll locally on a light, white viewport "+JSON.stringify(geometry));
      assert.equal(external,0); assert.deepEqual(errors,[]);
      res.push({mode,reviewParts:reviews.length,preSubmitLeak:false,scoreChecked:true,localMathScroll:true,external});
    }catch(e){
      throw new Error(mode+" "+e.name+" "+e.message+"; route errors: "+errors.join(", "));
    }finally{await ctx.close();await app.dispose();}
  }
  console.log(JSON.stringify({viewport:[360,780],chromium:browser.version(),results:res}));
}finally{await browser.close();}
