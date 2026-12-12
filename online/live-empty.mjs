/* Cloudflare Browser Run check for the empty production release. */
async function emptyRelease(argument) {
  const browser = argument?.browser ?? argument;
  const context = await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  const page = await context.newPage();
  const site = "https://cbt.tshr-admin.com";
  const entry = await page.goto(site);
  const notice = page.getByText("現在、受験できる教材は登録されていません。",{exact:true});
  await notice.waitFor();
  const result = await page.evaluate(async () => {
    const listing = await fetch("/api/courses");
    const catalog = await listing.json();
    const attempted = await fetch("/api/start",{method:"POST",headers:{"Content-Type":"application/json"},
      body:JSON.stringify({index:0,request:crypto.randomUUID()})});
    const raw = await fetch("/cbt/v1/nonpublic");
    return {courses:catalog.courses.length,history:catalog.history.length,
      assembly:Object.keys(catalog.assembly).length,rejectedStart:attempted.status,blockedRaw:raw.status,
      viewportFits:document.documentElement.scrollWidth <= innerWidth};
  });
  const noindex = entry.headers()["x-robots-tag"]?.includes("noindex");
  if (entry.status() !== 200 || !noindex || result.courses || result.history || result.assembly
      || result.rejectedStart !== 409 || result.blockedRaw !== 404 || !result.viewportFits)
    throw new Error("Production empty-release check failed");
  await context.close();
  return {host:true,noindex,emptyUI:true,...result};
}
