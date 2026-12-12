/* Cloudflare Browser Run script for the temporary synthetic release. */
async function smoke(argument) {
  const browser = argument?.browser ?? argument;
  if (typeof browser?.newContext !== "function") return {
    error:"Browser Run did not provide a Playwright browser",
    keys:Object.keys(argument || {}).filter(k=>/browser|page|context/.test(k)),
    kind:typeof argument,
  };
  const site = "https://cbt.tshr-admin.com";
  const assert = (ok, label) => { if (!ok) throw new Error(label); };
  const mobile = width => browser.newContext({viewport:{width,height:844},isMobile:true,hasTouch:true});
  const first = await mobile(390);
  const second = await mobile(320);
  const api = (page, route, body, method) => page.evaluate(async ({route,body,method}) => {
    const res = await fetch("/api/" + route,{method:method ?? (body ? "POST" : "GET"),
      ...(body ? {body:JSON.stringify(body),headers:{"Content-Type":"application/json"}} : {})});
    return {status:res.status,data:await res.json()};
  },{route,body,method});
  const press = (page, name) => page.getByRole("button",{name,exact:true}).click();
  const page = await first.newPage();
  const entry = await page.goto(site);
  assert(entry.status() === 200 && entry.headers()["x-robots-tag"]?.includes("noindex"),"live hostname and noindex");
  await press(page,"理論 合成CBT 開始");
  await press(page,"開始する");
  await page.locator('input[value="3"]').first().check();
  await page.waitForFunction(()=>document.querySelector("#save-status")?.textContent === "保存済");
  assert(await page.locator(".review-details").count()===0,"review before submission");
  const {data:{history:[attempt]}} = await api(page,"courses");
  assert(attempt?.id,"persisted attempt");
  const {data:{code}} = await api(page,"recovery-code",{});
  assert(/^[0-9a-f]{64}$/.test(code),"recovery code");
  await first.close();

  const outsider = await second.newPage();
  await outsider.goto(site);
  const strangerHistory = await api(outsider,"courses");
  assert(strangerHistory.data.history.length===0,"isolated listing");
  for (const route of ["session","save","submit"])
    assert((await api(outsider,route,{id:attempt.id})).status===404,"denied foreign "+route);
  assert((await api(outsider,"session",{id:attempt.id},"DELETE")).status===404,"denied delete");
  await press(outsider,"復旧コードから履歴を開く");
  await outsider.getByLabel("控えた復旧コード").fill(code);
  await press(outsider,"履歴を開く");
  await press(outsider,"再開");
  await outsider.locator("input:checked").first().waitFor();
  assert(await outsider.locator("input:checked").count()===1,"resumed saved answer");
  await press(outsider,"次へ");
  await press(outsider,"このB問題を選ぶ");
  await outsider.waitForFunction(()=>document.querySelector("#save-status")?.textContent === "保存済");
  assert(await outsider.evaluate(()=>document.documentElement.scrollWidth <= innerWidth),"320px overflow");
  await press(outsider,"問題一覧");
  await press(outsider,"終了確認へ");
  await press(outsider,"提出して採点");
  await outsider.locator(".result-score").waitFor();
  assert(await outsider.locator(".result-score").textContent()==="5 / 15点","scoring");
  await press(outsider,"問題別に復習");
  await outsider.locator(".review-details").first().waitFor();
  const outcome = await api(outsider,"session",{id:attempt.id});
  assert(outcome.status===200 && outcome.data.result.score===5,"persisted score");
  assert(Object.keys(outcome.data.review).length===3,"review excludes unselected B");
  await second.close();
  return {host:true,noindex:true,mobileWidths:[390,320],isolated:true,recovery:true,
    saved:true,resumed:true,scored:true,reviewed:true,deleted:false};
}
