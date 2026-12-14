import {readFile} from "node:fs/promises";
import {resolve,join} from "node:path";
import {runtimeModules} from "./personal-test-runtime.mjs";
const shell=resolve(process.argv[2]);
const [html,csp]=await Promise.all(["index.html","csp.txt"].map(p=>readFile(join(shell,p),"utf8")));
const entry=`import {guestHandler} from "./guest-entry.mjs";export default guestHandler(${JSON.stringify(html)},${JSON.stringify(csp)});`;
const obj=Object.fromEntries([["entry.mjs",entry],...await Promise.all([...runtimeModules,"guest-entry"].map(async n=>
  [n+".mjs",await readFile(new URL(n+".mjs",import.meta.url),"utf8")]))]);
console.log(JSON.stringify(obj));
