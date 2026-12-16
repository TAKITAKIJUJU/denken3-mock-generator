"""Add only Pace preview shells to a pinned, locally available test Worker."""
import argparse, base64, hashlib, html, json, re
from pathlib import Path

PIN = '90c5cfd8f0d76e6886183b44027551705d97ccc6cdab6e18d94058a9f76beb7a'
HOOK = '    if(url.pathname.startsWith("/test/r6-power/"))return r6_power(request,url);'
ROUTES = r'''    if (!url.search && ["GET","HEAD"].includes(request.method)) {
      const m = /^\/test\/pace(?:\/(power|law|compare|compare-before))?(\/?)$/.exec(url.pathname);
      if (m) {
        if (!m[2]) return new Response(null,{status:308,headers:{...common,Location:url.pathname+"/"}});
        const [page,policy] = paceViews[m[1] || "theory"];
        return new Response(request.method==="GET" ? page : null, {headers:{...common,
          "Content-Type":"text/html; charset=utf-8","Content-Security-Policy":policy}});
      }
    }
'''
def exact(s,a,b):
    if s.count(a)!=1: raise ValueError('unexpected source marker: '+a[:80])
    return s.replace(a,b,1)
def js(v):
    return json.dumps(v, ensure_ascii=False, separators=(',',':')).replace('<',r'\u003c')
def value(s,name):
    return json.JSONDecoder().raw_decode(s.split('\nconst '+name+'=',1)[1])[0]
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def policy(page):
    return html.unescape(re.search(r'<meta http-equiv="Content-Security-Policy" content="([^"]*)"',page)[1])
def csp(page):
    old = policy(page)
    script = re.search(r'<script>(.*?)</script>',page,re.S)[1]
    pin='sha256-'+base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    new,n=re.subn(r"sha256-[A-Za-z0-9+/=]+",pin,old)
    if n != 1: raise ValueError('unexpected CSP shape')
    # Keep exact directive order and serialization; update the single inline script hash.
    return re.sub(r'(<meta http-equiv="Content-Security-Policy" content=")([^"]*)(")',lambda m:m[1]+html.escape(new,quote=False)+m[3],page,count=1)
def synthetic(page, pace_page):
    page=exact(page,'<html lang="ja">','<html lang="ja" data-design="pace" data-design-name="ペース">')
    page=exact(page,'<title>回路帖 · 電験三種</title>','<title>ペース · 電験三種</title>')
    page=exact(page,'<h1>回路帖</h1>','<h1>ペース</h1>')
    page=exact(page,'heading.setAttribute("aria-label","回路帖 · "', 'heading.setAttribute("aria-label","ペース · "')
    style=r'<style>.*?</style>'
    return re.sub(style,lambda _:re.search(style,pace_page,re.S)[0],page,count=1,flags=re.S)
def build(base, apply_polish):
    if sha(base)!=PIN: raise ValueError('Worker differs from approved isolated base; stop and reconcile')
    pages={
        'theory': value(base,'thirdFullViews')[1],
        'power': value(base,'r6Pages_power')[2],
        'law': value(base,'r6Pages_law')[2],
    }
    before=synthetic(value(base,'zeroSynthetic'),pages['theory'])
    results={}
    for k,v in pages.items():
        routable=exact(v,r'(zero|[123])(?:\/(power|law))?',r'(zero|pace|[123])(?:\/(power|law))?')
        results[k]=csp(apply_polish(routable))
    results['compare']=csp(apply_polish(before))
    results['compare-before']=csp(before)
    appendix='\nconst paceViews='+js({k:[v,policy(v)] for k,v in results.items()})+';\n'
    final=exact(base,HOOK,ROUTES+HOOK)+appendix
    assert exact(final[:-len(appendix)],ROUTES+HOOK,HOOK)==base
    return final,{k:sha(v) for k,v in results.items()}
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('base',type=Path);cli.add_argument('output',type=Path)
    cli.add_argument('--no-polish',action='store_true',help='Test routes with existing Pace style only; do not deploy')
    args=cli.parse_args()
    if args.no_polish:
        def polish(x): return x
    else:
        from ui_polish import polish
    out,hashes=build(args.base.read_text(),polish)
    args.output.write_text(out)
    print(json.dumps({'base':PIN,'worker':sha(out),'shells':hashes},indent=2))
