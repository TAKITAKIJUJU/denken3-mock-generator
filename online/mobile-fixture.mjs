import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
import {join} from "node:path";
import {runtime} from "./test-runtime.mjs";

const path = process.argv[2];
const r = await runtime(await readFile(join(path,"index.html"),"utf8"),await readFile(join(path,"csp.txt"),"utf8"),["phase1","phase2","completion"].includes(process.argv[3]),{completion:process.argv[3]==="completion"});
if (process.argv[3]==="phase2") await r.replace(await r.phase2());
if (process.argv[3]==="completion") {
  if (process.argv[4]==="signed-multi") {
    const {installSignedFixture}=await import("./completion-multi-fixture.mjs");
    await installSignedFixture(r);
  } else await r.replace(await r.completion());
}
if (process.argv[3]==="empty") await r.clearCatalog();
const server = createServer(async (req,res) => {
  try {
    const chunks = [];
    for await (const chunk of req) chunks.push(chunk);
    const doc = req.method === "POST" ? JSON.parse(Buffer.concat(chunks)) : undefined;
    const widthClient = {320:30,390:39,412:41}[req.headers["x-completion-fixture-width"]];
    const explicitClient = Number(req.headers["x-completion-fixture-client"]);
    const client = Number.isInteger(explicitClient) && explicitClient >= 50 && explicitClient <= 76
      ? explicitClient : widthClient;
    const response = await r.request(req.url,doc,{origin:req.headers.origin,
      cookie:req.headers.cookie,...(process.argv[3]==="completion" && client ? {ip:"192.0.2."+client} : {})});
    res.writeHead(response.status,Object.fromEntries(response.headers));
    res.end(Buffer.from(await response.arrayBuffer()));
  } catch { res.writeHead(500).end(); }
});
server.listen(0,"127.0.0.1",()=>console.log(server.address().port));
process.on("SIGTERM",async()=>{server.close();await r.dispose();});
