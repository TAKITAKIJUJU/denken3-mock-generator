// Validate the real CBT menu in a disposable in-memory Worker. No live services.
// Requires PRIVATE_EXAM, PRIVATE_SCREEN_DIR; optional PYTHON, PLAYWRIGHT_MODULE, CHROMIUM.
import assert from "node:assert/strict";
import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";
import {setupLocalB} from "./v25-formal-b-local.mjs";
import {reviewWhite} from "./v25-white-review.mjs";

const {PRIVATE_EXAM,PRIVATE_SCREEN_DIR,PLAYWRIGHT_MODULE,CHROMIUM}=process.env;
if(!PRIVATE_EXAM||!PRIVATE_SCREEN_DIR)throw Error("Set PRIVATE_EXAM and PRIVATE_SCREEN_DIR");
const {chromium}=await import(PLAYWRIGHT_MODULE||"playwright");
const app=await setupLocalB(JSON.parse(await readFile(PRIVATE_EXAM,"utf8")));
let browser;
const report={status:"FAIL",screenshots:{},externalRequests:0,pageErrors:[]};
const hash=x=>createHash("sha256").update(x).digest("hex");
try{
  await mkdir(PRIVATE_SCREEN_DIR,{recursive:true,mode:0o700});
  browser=await chromium.launch({executablePath:CHROMIUM,headless:true,args:[
    "--no-sandbox","--disable-dev-shm-usage","--host-resolver-rules=MAP * ~NOTFOUND"]});
  report.chromium=browser.version();
  const ctx=await browser.newContext({viewport:{width:360,height:780},colorScheme:"light",
    isMobile:true,hasTouch:true,serviceWorkers:"block"});
  await ctx.addCookies([{name:"__Host-cbt_private",value:app.sessionToken,url:app.origin,secure:true,sameSite:"Strict"}]);
  const page=await ctx.newPage();
  page.on("pageerror",e=>report.pageErrors.push(e.message));
  await page.route("**/*",async route=>{
    const req=route.request(),url=new URL(req.url());
    if(url.origin!==app.origin){report.externalRequests++;await route.abort();return;}
    const hs=await req.allHeaders();
    const reply=await app.request(url.pathname+url.search,req.method()==="POST"?req.postDataJSON():undefined,{
      cookie:hs.cookie||"",extra:Object.fromEntries(Object.entries(hs).filter(([k])=>k.startsWith("x-cbt-")))});
    const headers=Object.fromEntries(reply.headers);
    for(const k of ["content-length","content-encoding","transfer-encoding","connection"])delete headers[k];
    await route.fulfill({status:reply.status,body:Buffer.from(await reply.arrayBuffer()),headers});
  });
  await page.goto(app.origin+"/mock?subject="+app.subject);
  await reviewWhite(page);
  const generate=page.getByRole("button",{name:"模試を生成する",exact:true});
  const section=page.locator("section").filter({has:generate}).last();
  await section.getByLabel("科目",{exact:true}).selectOption(app.subject);
  await generate.tap();
  const dialog=page.getByRole("dialog");
  await dialog.getByRole("button",{name:"開始する",exact:true}).tap();
  const header=page.locator(".cbt-head");
  const menu=header.getByRole("button",{name:"メニュー",exact:true});
  await menu.waitFor({state:"visible"});
  report.display=await menu.evaluate(el=>{
    const style=getComputedStyle(el),r=el.getBoundingClientRect();
    return {label:el.innerText,fg:style.color,bg:style.backgroundColor,width:r.width,height:r.height,
      viewport:[innerWidth,innerHeight],documentWidth:document.documentElement.scrollWidth};
  });
  for(const [key,locator] of [["frame",page],["header",header]]){
    const png=await locator.screenshot();
    await writeFile(join(PRIVATE_SCREEN_DIR,key+".png"),png,{mode:0o600});
    report.screenshots[key]={file:key+".png",sha256:hash(png)};
  }
  await menu.tap();
  await dialog.getByRole("heading",{name:"受験メニュー",exact:true}).waitFor();
  report.opened=true;
  // Luminance from the browser's actual opaque sRGB colors, not the CSS tokens.
  function luminance(rgb){
    const m=rgb.match(/^rgb\((\d+), (\d+), (\d+)\)$/);assert(m,"opaque RGB color required");
    return m.slice(1).map(x=>Number(x)/255).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4)
      .reduce((n,x,i)=>n+x*[.2126,.7152,.0722][i],0);
  }
  const pair=[luminance(report.display.fg),luminance(report.display.bg)];
  report.contrast=(Math.max(...pair)+.05)/(Math.min(...pair)+.05);
  assert.equal(report.display.label,"メニュー");
  assert.deepEqual(report.display.viewport,[360,780]);
  assert.equal(report.display.documentWidth,360);
  assert(report.display.width>=44&&report.display.height>=44,"44px tap target");
  assert.equal(report.externalRequests,0);assert.deepEqual(report.pageErrors,[]);
  assert(report.contrast>=4.5,`menu text: ${report.contrast.toFixed(2)}:1; needs 4.5:1`);
  report.status="PASS";
}catch(e){
  report.reason=e.message;throw e;
}finally{
  if(browser)await browser.close();
  await app.close();
  await writeFile(join(PRIVATE_SCREEN_DIR,"report.json"),JSON.stringify(report,null,2)+"\n",{mode:0o600});
}
