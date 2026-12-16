"""Serve three visual treatments of a single, unchanged full past-paper session.
Build inputs include the existing isolated Worker and must never be committed."""
import argparse,base64,hashlib,html,json,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
PRIOR_HASH='e4ad95c5d3109834bed9a2eac68b787b75679be8f320e77f7beb2c0a9294efe8'
def digest(s): return hashlib.sha256(s.encode()).hexdigest()
def js(s): return json.dumps(s,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
def once(s,a,b):
 assert s.count(a)==1,(a[:100],s.count(a))
 return s.replace(a,b,1)
def declared(module,key):
 return json.JSONDecoder().raw_decode(module.split('\nconst '+key+'=',1)[1])[0]
def build(prior):
 assert digest(prior)==PRIOR_HASH
 source=declared(prior,'zeroPast')
 policy=declared(prior,'zeroPastPolicy')
 old_script=source.split('<script>',1)[1].rsplit('</script>',1)[0]
 script=once(old_script,'/^#past=([0-9a-f]{64})$/',r'/^#(?:past|design)=([0-9a-f]{64})$/')
 script=once(script,'heading.setAttribute("aria-label","回路帖 · " + anchor.textContent.trim());',
       'heading.setAttribute("aria-label", (document.documentElement.dataset.designName || "回路帖") + " · " + anchor.textContent.trim());')
 script_hash=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
 policy,n=re.subn(r"sha256-[A-Za-z0-9+/=]+",'sha256-'+script_hash,policy);assert n==1
 src,n=re.subn(r'(<meta http-equiv="Content-Security-Policy" content=")[^"]*',lambda m:m[1]+html.escape(policy,quote=True),source);assert n==1
 src=once(src,old_script,script)
 shells=[]
 for scheme,name,f in [('circuits','回路帖',None),('pace','ペース','pace.css'),('marks','しるし','marks.css')]:
  page=once(src,'<html lang="ja">',f'<html lang="ja" data-design="{scheme}" data-design-name="{name}">')
  page=once(page,'<title>回路帖 · 電験三種</title>',f'<title>{name} · 電験三種</title>')
  page=once(page,'<h1>回路帖</h1>',f'<h1>{name}</h1>')
  if f:
   style=(HERE/f).read_text()
   assert not re.search(r'@import|url\s*\(|</style|display\s*:\s*none',style,re.I),f
   page=once(page,'</style>','\n'+style+'\n</style>')
  assert page.split('<script>',1)[1].rsplit('</script>',1)[0]==script
  shells.append(page)
 marker='    if(url.pathname.startsWith("/test/past/"))return pastCBT(request,url);'
 entry='    if (!url.search && ["GET","HEAD"].includes(request.method)) {\n      const p = url.pathname;\n      if (p === "/test/zero"'
 # Intercept the old comparison shell bindings only. Earlier /test/zero/, /test/past/,
 # /test/app/, the published banks, and the scoring handlers stay byte-for-byte.
 a=prior.index(entry)
 add=(HERE/'routes.mjs').read_text()+'\n'
 out=prior[:a]+add+prior[a:]
 tail='\nconst thirdFullViews='+js(shells)+';\nconst thirdFullPolicy='+js(policy)+';\n'
 out+=tail
 assert out.removesuffix(tail).replace(add,'',1)==prior and marker in out
 return out, {'build':digest(out),'prior':digest(prior),'sharedApplicationScript':digest(script),
              'shells':{str(i+1):digest(p) for i,p in enumerate(shells)},'purePresentationOnly':True}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('previous',type=Path);p.add_argument('output',type=Path)
 args=p.parse_args()
 result, info=build(args.previous.read_text())
 args.output.write_text(result)
 print(json.dumps(info,indent=2))
