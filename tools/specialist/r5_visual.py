"""Presentation only, using displayed input quantities."""
import re
from html import escape

def diagram(f,d):
    path=''
    labels=[]
    if f=='feeder':
        i,j,r,s=d
        path='M15 55H65V45H110V65H65V55M110 55H205V45H250V65H205V55M250 55H307V111l-5 -8m5 8l5 -8M158 55V111l-5 -8m5 8l5 -8'
        labels=[(23,39,'電源'),(87,32,f'{r} Ω'),(228,32,f'{s} Ω'),(158,132,f'中間 {i} A'),(288,132,f'末端 {j} A')]
    elif f=='fault':
        s,t,z,v=d
        path='M20 76H112a21 21 0 1 0 42 0a21 21 0 1 0 -42 0M140 76a21 21 0 1 0 42 0a21 21 0 1 0 -42 0M182 76H300M234 46V106M312 50L294 77H309L291 102'
        labels=[(45,40,'電源'),(46,103,f'{s} MVA'),(147,40,f'{t} MVA'),(147,120,f'X = {z}%'),(234,33,f'{v} kV'),(293,124,'短絡点')]
    elif f=='sag':
        l,w,t=d
        path='M26 140V34Q170 198 314 34V140M26 34H314M170 34V116m-5 -8l5 8 5 -8'
        labels=[(170,22,f'径間 {l} m'),(185,72,'D'),(170,143,f'{w} N/m　水平張力 {t} kN')]
    elif f=='hydro':
        h,q=d[:2]
        path='M12 24H123V45L220 109H280V132H218L103 55H12M58 24V132m-5 -8l5 8 5 -8M14 132H140M280 121H328'
        labels=[(65,17,'上池'),(67,89,f'H = {h} m'),(224,53,f'Q = {q} m³/s'),(249,124,'水車'),(77,149,'下池')]
    elif f=='bridge':
        a,b,c=d
        path='M92 80H155a15 15 0 1 0 30 0a15 15 0 1 0 -30 0M185 80H248M170 5V17H92V32h-7v31h14V32h-7M92 63V97h-7v31h14V97h-7M92 128V143H248V128h-7V97h14v31h-7M248 97V63h-7V32h14v31h-7M248 32V17H170M170 143V155'
        labels=[(47,52,f'A {a} Ω'),(47,117,f'B {b} Ω'),(292,52,f'C {c} Ω'),(288,117,'X'),(170,84,'G'),(186,13,'＋'),(186,154,'−')]
    elif f=='share':
        a,b,c,u=d
        path='M25 40H95M95 23V57M105 23V57M105 40H220M220 23V57M230 23V57M230 40H315V111H175M175 94V128M165 94V128M165 111H25V40'
        labels=[(100,16,f'A {a} μF'),(225,16,f'B {b} μF'),(170,146,f'C {c} μF'),(170,78,'接続後')]
    elif f in ('series','resonance','tuned'):
        parallel=f=='tuned'
        r,l=(d[0],d[1]) if parallel else (d[1],d[3 if f=='series' else 2])
        path='M32 64V38H77V30H127V46H77V38M127 38H176'+ 'a9 9 0 0 1 18 0'*4+'H302V122H32V96a16 16 0 1 1 0 -32a16 16 0 1 1 0 32'
        if parallel:path+='M32 80H16M48 80H165M165 65V95M175 65V95M175 80H302'
        else:path=path.replace('V122H32','V122H175M175 107V137M165 107V137M165 122H32')
        labels=[(102,20,f'{r} Ω'),(212,20,f'{l} mH'),(170,110 if parallel else 151,'C'),(32,84,'∿')]
        if parallel:
            path=path.split('M32 80')[0]+'M60 38V80H165M165 65V95M175 65V95M175 80H302'
    elif f in ('star','delta','watts','yd'):
        y=f in ('star','yd')
        path='M137 18V80L59 132M137 80L215 132' if y else 'M137 18L59 132H215Z'
        labels=[(137,13,'U'),(47,146,'V'),(224,146,'W'),(274,34,'Y 結線' if y else 'Δ 結線'),(274,61,f'{d[0]} V'),(274,87,f'{d[1]} A' if f=='yd' else f'R {d[1]} Ω')]
        if len(d)>2:labels.append((274,111,f'X {d[2]} Ω'))
        for x,y0,_ in ([(137,49,90),(98,106,-34),(176,106,34)] if y else [(98,75,-56),(176,75,56),(137,132,0)]):
            labels.append((x,y0+4,'Z' if len(d)>2 else 'R'))
            path+=f'M{x-12} {y0-10}h24v20h-24Z'
    if not path:return ''
    svg=f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 340 160" role="img" aria-label="条件の概念図"><rect width="340" height="160" fill="white"/><path d="{path}" stroke="black" stroke-width="1.7" fill="none"/>'
    for x,y,t in labels:
        if t in ('Z','R'):svg+=f'<rect x="{x-11}" y="{y-13}" width="22" height="18" fill="white"/>'
        svg+=f'<text x="{x}" y="{y}" font-size="13" text-anchor="middle" fill="black">{escape(t)}</text>'
    return svg+'</svg>'

def presentation(row,parts):
    stem=row.get('stem','')
    q=row['parts'][0]
    if q['kind']=='knowledge':return stem,''
    f=row['family']
    d=q['givens']
    if f in ('wind','parallel'):
        if f=='wind':
            names=['ロータ直径〔m〕','風速〔m/s〕','パワー係数〔%〕','発電機効率〔%〕']
        else:names=['A定格〔kVA〕','B定格〔kVA〕','Aインピーダンス〔%〕','Bインピーダンス〔%〕','合計負荷〔kVA〕']
        stem,parts[0]['prompt']=parts[0]['prompt'].rsplit('。',1)
        stem+='。'
        pairs=list(zip(names,d,strict=True))
    else:
        pairs=re.findall(r'([^、。=]+?) = ([-.\d]+)',stem)
        assert list(map(float,[v for _,v in pairs]))==d,f
        stem=stem[:stem.index(pairs[0][0])].strip()
    table='<table class="conditions"><tbody>'+''.join(f'<tr><th scope="row">{escape(k)}</th><td>{escape(str(v))}</td></tr>' for k,v in pairs)+'</tbody></table>'
    return stem,diagram(f,d)+table

MATH_ROW="""function groupMathRow(math) {
  if (math?.namespaceURI === "http://www.w3.org/1998/Math/MathML" &&
      math.localName === "math" && math.childElementCount > 1) {
    const row = document.createElementNS(math.namespaceURI, "mrow");
    row.append(...math.childNodes);
    math.append(row);
  }
}

"""
def surface(page,js):
    from pathlib import Path
    css=Path(__file__).with_name('r5c.css').read_text()
    page=re.sub(r'figure math \{ display: block;[^}]*}', '',page).replace('</style>',css+'</style>')
    js=js.replace('safeMarkup(q.figure, article, "問題図");','if(q.figure) article.insertAdjacentHTML("beforeend",q.figure);')
    js=js.replace('wrapper.innerHTML = text;', 'wrapper.innerHTML = text; groupMathRow(wrapper.firstElementChild);').replace('box.append(math);','groupMathRow(math); box.append(math);')
    js=js.replace('clock.setAttribute("role", "timer");','''clock.setAttribute("role", "timer");
    const pace=element("progress",undefined,header);
    pace.id="pace"; pace.max=20; pace.setAttribute("aria-label","解答ペース");''')
    js=js.replace('function updateProgress() {','''function updateProgress() {
  const bar=document.querySelector("#pace");
  if(bar) bar.value=progress().answered;''')
    js=js.replace('element("span", p.columns.length ? radio.value : radio.value + "　" + entry.text, body);','''element("span",radio.value,body).className="choice-index";
    if(entry.text) element("span",entry.text,body).className="choice-text";''')
    return page,js+'\n'+MATH_ROW
