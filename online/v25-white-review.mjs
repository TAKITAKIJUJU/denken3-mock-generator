// Presentation-only override for the Playwright review environment. Not imported
// by Worker or browser production bundles; never a protocol or grading change.
import assert from "node:assert/strict";

export async function reviewWhite(page){
  assert.equal(new URL(page.url()).hostname.endsWith(".test"),true,"white review uses isolated test origin only");
  const state=await page.evaluate(()=>{
    const root=document.documentElement;
    root.style.setProperty("color-scheme","only light","important");
    root.style.setProperty("--canvas","#fff");
    root.style.setProperty("background-color","#fff","important");
    document.body.style.setProperty("background-color","#fff","important");
    return {root:getComputedStyle(root).backgroundColor,body:getComputedStyle(document.body).backgroundColor,
      scheme:getComputedStyle(root).colorScheme,prefersDark:matchMedia("(prefers-color-scheme: dark)").matches};
  });
  assert.deepEqual(state,{root:"rgb(255, 255, 255)",body:"rgb(255, 255, 255)",scheme:"light only",prefersDark:false});
  return state;
}
