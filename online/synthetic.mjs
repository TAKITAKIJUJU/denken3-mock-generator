import {createHash} from "node:crypto";
import {mkdir,readFile,writeFile} from "node:fs/promises";
import {join} from "node:path";

export async function put(path,value) {
  const dir = join(path,"objects");
  await mkdir(dir,{recursive:true});
  const data = JSON.stringify(value);
  const key = createHash("sha256").update(data).digest("hex");
  await writeFile(join(dir,key),data,{mode:0o600});
  return key;
}

export async function writeCatalog(path, data) {
  const digest = await put(path,data);
  await writeFile(join(path,"catalog.sha256"),digest+"\n",{mode:0o600});
  return digest;
}

export function emptyCatalog(path) {
  return writeCatalog(path,{schema:1,members:{},courses:[],drills:{},enemies:[]});
}

export async function fixture(path, revision = "one") {
  const members = {}, keys = [];
  for (let n=1; n<=5; n++) {
    const object = await put(path,{number:"",stem:"合成教材",figure:"",solution_figure:"",
      parts:Array.from({length:n === 1 ? 1 : 2},(_,i) => ({
        number:n === 1 ? "" : ["(a)","(b)"][i],prompt:"操作確認の設問です。",columns:[],
        choices:Array.from({length:5},(_,k)=>({text:String(k+1),cells:[],math:""})),
        points:5,correct:3,lines:["復習確認 " + revision],rationales:[],formula:"",
      }))});
    const key = String(n).repeat(64);
    keys.push(key);
    members[key] = {object,id:"sample"+n,family:n>3?"practice":"sample"+n};
  }
  if (revision === "revoked") delete members[keys[1]];
  const courses = [{label:"理論 合成CBT",note:"操作確認用",seconds:180,maximum:15,count:3,
    listed:5,graded:3,optional:2,choices:[1,2],keys:revision === "revoked" ? [keys[0],keys[2],keys[3]] : keys.slice(0,3),shuffled:false}];
  return writeCatalog(path,{schema:1,members,courses,drills:{theory:{label:"理論",keys:keys.slice(3)}},enemies:[]});
}
if (process.argv[1]?.endsWith("/synthetic.mjs")) {
  const out = process.argv[2];
  if (!out) throw new Error("Provide the synthetic output directory");
  await fixture(out);
  for (const name of ["index.html","csp.txt"]) await writeFile(join(out,name),await readFile(join(process.argv[3],name)));
}
