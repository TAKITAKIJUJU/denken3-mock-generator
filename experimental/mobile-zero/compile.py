"""Build additive, two-lane mobile UI, using protected content and exact test
adapters held entirely outside this source tree. Never commit a built Worker."""
from pathlib import Path
import argparse, base64, hashlib, html, json, re, runpy, sys
H = Path(__file__).parent
def sha(s): return hashlib.sha256(s.encode()).hexdigest()
def j(s): return json.dumps(s,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')
def script_from(source):
    return source.split('<script>',1)[1].rsplit('</script>',1)[0]
def dig(code): return base64.b64encode(hashlib.sha256(code.encode()).digest()).decode()
def declaration(worker,key):
    marker=f'\nconst {key}='
    assert worker.count(marker)==1, key
    return json.JSONDecoder().raw_decode(worker.split(marker,1)[1])[0]
def source_js(repo):
    src = (repo/'online/contracts.mjs').read_text()
    m = re.search(r'export const modeTable=Object\.freeze\(\[([\s\S]*?)\]\.map',src)
    registry=json.loads('['+m[1].strip().removesuffix(',')+']')
    assert len(registry)==4
    return '"use strict";\nconst formalModeRegistry = '+json.dumps(registry)+';\n'+(repo/'templates/online-study.js').read_text()+'\n'+(repo/'templates/personal-practice.js').read_text()
def swap_once(text,a,b):
    assert text.count(a)==1, ('transform anchor',a[:80],text.count(a))
    return text.replace(a,b,1)
def relocate(body,kind):
    real=kind=='past'
    for a,b in (
        ('location.pathname','preview.url.pathname'),('location.search','preview.url.search'),('location.hash','preview.url.hash'),('location.assign(','preview.go('),
        ('anchor.pathname === path','anchor.hash === "#" + path'),('anchor.href = href;','anchor.href = "#" + href;'),
        ('window.history.replaceState({practiceHome:true}, "", destination || "/history")','window.history.replaceState({practiceHome:true}, "", "#" + (destination || "/history"))'),
        ('await fetch("/api/"','await preview.request("/api/"'),('await renderStudy(loaded);','await renderStudy(loaded); preview.note();'),
        ('denken3.cbt-position.',f'd3.{kind}-cbt.cursor.'),('denken3.cbt-fixed-subject',f'd3.{kind}-cbt.subject'),
        ('"保存済";','(preview.volatile ? "タブ内のみ" : "保存済");'),('サーバー','端末'),
        ('法規は教材に表示された基準日を確認してください。', '公式筆記過去問の再組版です。' if real else '合成データでの操作確認です。正式な成績には入りません。')
    ):
        body=body.replace(a,b)
    label='年度別過去問（原典再組版）' if real else '表示確認・図のバリエーション'
    name='年度別過去問改変模試'
    body=body.replace(name,label).replace(json.dumps(name)[1:-1],json.dumps(label)[1:-1])
    body=swap_once(body,'function studyFormat(item) {','function studyFormat(item) { if (item.mode === "C") return '+j('原典再組版・令和6年度上期' if real else '図のバリエーション確認')+';')
    body=body.replace('return year + "年度" + ({first:"上期",second:"下期",annual:""})[term];','return '+j('令和6年度上期' if real else '合成模試')+';')
    # Preserve native-only previews: never expose the legacy PDF helper or image.
    a=body.index('  if (/^https:'); b=body.index('  const wrapper = element("figure");',a)
    assert '別タブ' in body[a:b]
    body=body[:a]+body[b:]
    raster='  // Official question crops are opaque raster images'
    i=body.index(raster)
    k=body.index('  if (name) wrapMedia(wrapper',i)
    unsafe=body[i:k]
    assert 'groupMathRow(wrapper.firstElementChild);' in unsafe
    body=body[:i]+r"""  if (!/^<(?:math|svg)\b/i.test(text.trimStart())) return;
  wrapper.innerHTML = text;
  groupMathRow(wrapper.firstElementChild);
"""+body[k:]
    assert not re.search(r'\b(?:fetch|XMLHttpRequest|sendBeacon|WebSocket|EventSource|import)\s*\(|\blocation\s*\.',body)
    assert 'preview.request(' in body and 'preview.note();' in body
    return body
def actual(body,native):
    body=swap_once(body,'function addTable(p, parent) {',native+'\nfunction addTable(p, parent) {')
    body=swap_once(body,'  element("p", q.stem, article);','  if (q.stem && !q.stemBlocks?.some(block=>block.kind==="text")) element("p", q.stem, article);\n  nativeBlocks(q.stemBlocks,article,()=>focusAt(article.querySelector("legend")));')
    body=swap_once(body,'    if (p.prompt) element("p", p.prompt, target);','    if (p.prompt && !p.promptBlocks?.some(block=>block.kind==="text")) element("p", p.prompt, target);\n    nativeBlocks(p.promptBlocks,target);')
    body=swap_once(body,'const name = "選択肢 " + radio.value + " の式";','const name = "選択肢 " + radio.value + (formula.querySelector("svg") ? " の図" : " の式");')
    return body
def policy_for(scripts,online=True):
    return "default-src 'none'; script-src "+" ".join("'sha256-"+dig(s)+"'" for s in scripts)+"; style-src 'unsafe-inline'; connect-src "+("'self'" if online else "'none'")+"; base-uri 'none'; form-action 'none'; img-src data:"
def assemble(page_template,css,script):
    policy=policy_for([script])
    return page_template.replace('@@POLICY@@',html.escape(policy,quote=True)).replace('@@CSS@@',css).replace('@@JS@@',script), policy
def shell(worker,name,node,css,base,kind,native):
    prior=script_from(declaration(worker,name))
    start='\n"use strict";\nconst formalModeRegistry = '
    assert prior.count(start)==1
    adapter=prior.split(start,1)[0]+'\n'
    body=relocate(base,kind)
    if kind=='past':body=actual(body,native)
    else:
        # User content never shares an adapter with the real paper.
        assert 'd3.rich-cbt.cursor.' in body
    code=adapter+body+'\n})();'
    assert '</script' not in code.lower() and 'closedKeys' not in code
    return assemble(node,css,code)
def concepts(src):
    # Compile authored, self-contained concept HTML into a protected same-origin resource.
    m_style=re.search(r'<style>(.*?)</style>',src,re.S|re.I)
    m_body=re.search(r'<body[^>]*>(.*?)</body>',src,re.S|re.I)
    page_body=m_body[1] if m_body else re.sub(r'</html>\s*$', '', src[m_style.end():],flags=re.I)
    m_script=re.search(r'<script>(.*?)</script>',page_body,re.S|re.I)
    markup=page_body.replace(m_script[0],''); css=m_style[1]; code=m_script[1]
    assert src.lower().count('<script>')==1 and src.lower().count('<style>')==1
    assert not re.search(r'<(?:script|iframe|object|embed|form|link)\b|\bon[a-z]+\s*=|https?://(?!www\.w3\.org/2000/svg)',markup,re.I)
    assert not re.search(r'@import\b|url\s*\(',css,re.I)
    boot=(H/'concept-gate.js').read_text()
    policy=policy_for([boot,code])
    node='<!doctype html><html lang="ja"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta http-equiv="Content-Security-Policy" content="'+html.escape(policy,quote=True)+'"><title>回路帖・3つのデザイン</title><link rel="icon" href="data:,"></head><body><main><p id="z-gate" role="status">比較画面を読み込んでいます。</p></main><script>'+boot+'</script></body></html>'
    return node,policy,j({'html':markup,'css':css,'code':code})
def main():
    p=argparse.ArgumentParser()
    for name in ['checkout','previous','concepts','native','output']:p.add_argument(name,type=Path)
    a=p.parse_args()
    prev=a.previous.read_text()
    assert sha(prev)=='23bfda2693926990cacf68cfa68ace650268f1b1106c56a41a87c49d4a4b4c27','wrong prior release'
    base=source_js(a.checkout)
    for file in ('study.py','exam.py'):base=runpy.run_path(str(H/file))['transform'](base)
    node=(H/'shell.html').read_text();css=(H/'frontend.css').read_text()
    real,realp=shell(prev,'appPast',node,css,base,'past',a.native.read_text())
    synth,synthp=shell(prev,'appCompare',node,css,base,'rich',a.native.read_text())
    node,pd,payload=concepts(a.concepts.read_text())
    marker='    if(url.pathname.startsWith("/test/past/"))return pastCBT(request,url);'
    routes=(H/'routes.mjs').read_text()
    # Reuse existing capability by asking the pinned adapter with a HEAD only;
    # never read/return bank data from the concept router.
    tail=''.join('\nconst '+k+'='+j(v)+';' for k,v in [('zeroPast',real),('zeroPastPolicy',realp),('zeroSynthetic',synth),('zeroSyntheticPolicy',synthp),('zeroDesign',node),('zeroDesignPolicy',pd),('zeroPayload',payload)])+'\n'
    worker=swap_once(prev,marker,routes+'\n'+marker)+tail
    assert worker.removesuffix(tail).replace(routes+'\n','',1)==prev
    a.output.write_text(worker)
    print(json.dumps({'worker':sha(worker),'old':sha(prev),'real':sha(real),'synthetic':sha(synth),'concept':sha(node),'oldBytesPreserved':True},indent=2))
if __name__=='__main__':main()
