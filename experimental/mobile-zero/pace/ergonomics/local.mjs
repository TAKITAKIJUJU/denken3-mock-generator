import {createServer} from 'node:http'
import {readFile} from 'node:fs/promises'
const bundle=await readFile(process.argv[2]);
const app=(await import('data:text/javascript;base64,'+bundle.toString('base64'))).default;
const srv=createServer(async(req,res)=>{
 try{
  const headers=new Headers(req.headers);headers.delete('host');
  const parts=[];for await(const c of req)parts.push(c);
  const raw=Buffer.concat(parts);
  if(headers.get('origin')==='http://127.0.0.1:'+srv.address().port)headers.set('origin','https://cbt.tshr-admin.com');
  const resp=await app.fetch(new Request('https://cbt.tshr-admin.com'+req.url,{method:req.method,headers,...(raw.length?{body:raw}:{})}));
  res.writeHead(resp.status,Object.fromEntries(resp.headers));res.end(Buffer.from(await resp.arrayBuffer()));
 }catch{res.writeHead(500);res.end();}
});
await new Promise(r=>srv.listen(0,'127.0.0.1',r));
console.log('http://127.0.0.1:'+srv.address().port);
