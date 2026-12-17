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
    elif f=='sources':
        u,r,v,s,t=d
        path='M55 87V63h-7V30h14V63H55M55 30V16H285V30h-7V63h14V30h-7M285 63V87M39 87H71M47 95H63M269 87H301M277 95H293M55 95V141H285V95M170 16V38M170 52l-9 -13M170 52V76h-7v42h14V76h-7M170 118V141'
        labels=[(96,51,f'{r} Ω'),(244,51,f'{s} Ω'),(96,96,f'{u} V'),(244,96,f'{v} V'),(213,101,f'{t} Ω'),(123,101,'負荷'),(37,80,'＋'),(267,80,'＋'),(206,46,'開閉器')]
    elif f in ('invert','noninvert','cascade'):
        stages=[(f!='noninvert',d[0],d[1])]
        if f=='cascade':stages.append((False,d[2],d[3]))
        for i,(inv,r,b) in enumerate(stages):
            x=(10+i*162) if len(stages)==2 else 90
            path+=f'M{x+70} 55v68l54 -34Z M{x+124} 89h26M{x+136} 89V30h-26v-6h-32v12h32v-6M{x+78} 30H{x+58}V73H{x+70}M{x+58} 73h-12v-6h-28v12h28v-6M{x+18} 73H{x}M{x+70} 105H{x}'
            g=105 if inv else 73
            path+=f'M{x} {g}v8m-7 0h14m-11 4h8'
            labels.extend([(x+93,16,f'{b} kΩ'),(x+30,58,f'{r} kΩ'),(x+80,78,'−'),(x+80,110,'＋')])
        if f=='cascade':path+='M160 89H165V105H172'
        labels.append((74,145,f'入力 {d[-1]} '+('mV' if f=='cascade' else 'V')))
    elif f=='coulomb':
        a,b,l,_=d
        path='M65 68a15 15 0 1 1 30 0a15 15 0 1 1 -30 0M245 68a15 15 0 1 1 30 0a15 15 0 1 1 -30 0M80 99V115M260 99V115M80 107H260'
        labels=[(80,36,f'{a} μC'),(260,36,f'{b} μC'),(80,73,'＋'),(260,73,'＋'),(170,130,f'{l} cm')]
    elif f in ('parallel_dc','parallel','parallel_ac','shunt'):
        path='M14 80H84V40H143V32H197V48H143V40M197 40H256V120H197V112H143V128H197V120M143 120H84V80M256 80H326'
        if f=='parallel_dc':labels=[(170,23,f'A　{d[1]} Ω'),(170,148,f'B　{d[2]} Ω'),(43,64,f'{d[0]} A')]
        if f=='parallel':labels=[(170,22,f'A　{d[0]} kVA　{d[2]}%'),(170,149,f'B　{d[1]} kVA　{d[3]}%'),(292,62,f'{d[4]} kVA')]
        if f=='shunt':
            path=path.replace('H143V32H197V48H143V40M197','H155a15 15 0 1 0 30 0a15 15 0 1 0 -30 0M185')
            labels=[(170,17,f'{d[0]} Ω　{d[1]} mA'),(170,45,'M'),(170,148,'分流器'),(43,65,f'{d[2]} 倍')]
        if f=='parallel_ac':
            path=path.replace('H197V112H143V128H197V120M143','H175V103V137M165 103V137M165')
            labels=[(170,22,f'{d[1]} Ω'),(170,154,f'{d[3]} μF'),(42,62,f'{d[0]} V'),(42,105,f'{d[2]} Hz')]
    elif f=='force':
        path='M66 44H274V120H66Z M35 82H305M66 130V144M274 130V144M66 137H274'
        for x in range(88,270,40):
            for y in (60,102):path+=f'M{x} {y}l9 9m-9 0l9 -9'
        labels=[(170,28,f'磁界（紙面の奥向きの例） {d[0]} T'),(170,154,f'{d[1]} cm'),(304,69,'導体')]
    elif f=='multiplier':
        path='M25 80H85V71H140V89H85V80M140 80H220a20 20 0 1 0 40 0a20 20 0 1 0 -40 0M260 80H315'
        labels=[(112,58,'倍率器'),(240,85,'M'),(240,47,f'{d[0]} Ω　{d[1]} mA'),(171,131,f'測定上限 {d[2]} V')]
    elif f in ('rl','rc','decay','capacitors'):
        cap='h25m0 -17v34m10 0v-34m0 17h25'
        res='h10v-8h40v16h-40v-8m40 0h10'
        coil='a10 10 0 0 1 20 0'*3
        path='M35 65V45H70'+(cap if f=='capacitors' else res)+'H210'+(coil if f=='rl' else cap)+'H305V121H35V95'
        if f=='decay':path+='M35 65V95'
        else:path+='a15 15 0 1 0 0 -30a15 15 0 1 0 0 30'
        if f=='capacitors':labels=[(100,20,f'A {d[0]} μF'),(240,20,f'B {d[1]} μF'),(84,84,f'{d[2]} V'),(35,84,'直')]
        else:
            labels=[(100,20,f'{d[1]} '+('kΩ' if f=='decay' else 'Ω')),(240,20,f'{d[2] if f=="decay" else d[3]} '+('mH' if f=='rl' else 'μF'))]
            if f=='decay':labels.append((170,91,f'初期 {d[0]} V　経過 {d[3]} ms'))
            else:labels.extend([(35,84,'∿'),(157,85,f'{d[0]} V　{d[2]} Hz')])
    elif f=='dielectric':
        path='M48 50H126M48 86H126M87 27V50M87 86V110M210 30H288M210 110H288M249 15V30M249 110V125M145 70H185l-8 -6m8 6l-8 6'
        labels=[(87,72,'真空'),(249,74,f'比誘電率 {d[2]}'),(87,140,f'{d[0]} μF'),(249,143,f'間隔 {d[3]} 倍')]
    elif f=='magnet':
        path='M73 23H277V130H73Z M100 48H250V105H100Z M40 48H113'+ 'v7H60v7H113'*4+'H40'
        labels=[(173,79,f'{d[0]} 巻'),(34,33,f'{d[1]} A'),(175,151,f'磁気抵抗 {d[2]} kA/Wb')]
    elif f=='meters':
        path='M25 32H90a16 16 0 1 0 32 0a16 16 0 1 0 -32 0M122 32H251M25 80H251M25 128H90a16 16 0 1 0 32 0a16 16 0 1 0 -32 0M122 128H251M106 48V112M251 16H320V144H251Z'
        labels=[(106,36,'W₁'),(106,133,'W₂'),(180,23,f'{d[0]} kW'),(180,150,f'{d[1]} kW'),(285,85,'三相負荷')]
    elif f=='dispatch':
        path='M53 16V134H295L53 16M53 76L295 134M53 123H64V134M32 16H53M32 76H53M36 16V76M32 24L36 16L40 24M32 68L36 76L40 68M227 93L207 113'
        labels=[(175,153,f'P = {d[1]} kW'),(16,51,'Qc'),(183,43,f'改善前 {d[2]}%'),(106,117,'改善後'),(268,88,f'定格 {d[0]} kVA')]
    elif f=='line':
        path='M20 73H85V65H141V81H85V73M141 73H179'+'a10 10 0 0 1 20 0'*3+'H310'
        labels=[(34,54,'送電端'),(113,50,f'{d[3]} Ω'),(209,50,f'j{d[4]} Ω'),(292,54,'受電端'),(170,116,f'{d[0]} kW　{d[1]} kV　力率 {d[2]}%')]
    elif f=='pump':
        path='M15 42H98V57L237 117H325V137H232L89 76H15M106 89L162 113l-9 1M225 97L172 74l9 -1'
        labels=[(54,29,'上池'),(290,106,'下池'),(95,134,f'発電 {d[5]} MW'),(235,47,f'揚水 {d[0]} MW')]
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
        if f=='wind':return stem,''
        stem='定格電圧、変圧比、極性の等しい単相変圧器 A、B を並列運転する。図の百分率インピーダンスは各自己容量基準で、インピーダンス角は等しい。励磁電流は無視する。'
        parts[0]['prompt']='図の合計負荷のうち A の分担容量として、最も近い値を選べ。'
    else:
        pairs=re.findall(r'([^、。=]+?) = ([-.\d]+)',stem)
        assert list(map(float,[v for _,v in pairs]))==d,f
        stem=stem[:stem.index(pairs[0][0])].strip()
    notes={
        'hydro':'水車効率を{2} %、発電機効率を{3} %とし、年間の運転時間は{4} hとする。',
        'share':'充電時の電源電圧は{3} Vである。',
        'tuned':'角周波数は{2} rad/s、電源電圧の実効値は{3} Vとする。',
        'force':'導体に働く電磁力の大きさは{2} Nである。',
        'dielectric':'電源電圧は{1} Vで一定である。',
        'pump':'揚水時間は{1} h、揚水効率、水路効率及び発電効率はそれぞれ{2} %、{3} %、{4} %とする。',
        'coulomb':'クーロンの法則の比例定数を9 × 10⁹ N·m²/C²とする。',
        'electron':'加速電圧を{0} Vとし、電子の比荷の絶対値を1.76 × 10¹¹ C/kgとする。',
        'reactor':'熱出力は{0} MW、発電端熱効率は{1} %、所内率は{2} %である。',
        'heat':'送電端出力は{0} MW、発電端熱効率は{1} %、所内率は{2} %である。発熱量{3} MJ/kgの燃料を用いて{4} h運転する。',
        'transformer':'定格容量{0} kVAの変圧器を、負荷率{1} %で{3} h、残りの時間は負荷率{2} %で運転する。鉄損は{4} kW、定格銅損は{5} kW、力率は{6} %とする。',
        'capacitor':'有効電力{0} kWの負荷の力率を{1} %から{2} %に改善する。',
        'induction':'巻数は{0}で、磁束は{3} msの間に{1} mWbから{2} mWbに変化する。',
        'thevenin':'電源電圧は{0} V、抵抗 R、S はそれぞれ{1} Ω、{2} Ωである。'}
    svg=diagram(f,d)
    assert svg or f in notes
    return stem+notes.get(f,'').format(*d),svg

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
    page=re.sub(r'(?m)^\.choice(?:-body|-list| input|:has\(input:checked\)) \{[^}]+\}', '',page)
    page=page.replace('grid-template-columns: auto minmax(0, 1fr) auto; align-items: center; gap: 8px;', 'grid-template-columns:minmax(0,1fr) auto;align-items:center;position:relative;')
    js=js.replace('const tools = element("div", undefined, examContent);','const tools = element("div", undefined, header.querySelector("#unanswered").parentElement);',1)
    css=Path(__file__).with_name('r5c.css').read_text()
    page=re.sub(r'figure math \{ display: block;[^}]*}', '',page).replace('</style>',css+'</style>')
    js=js.replace('element("p", q.stem, article);',
        'element("p", q.parts.length===1 ? q.stem+q.parts[0].prompt : q.stem, article);')
    js=js.replace('if (p.prompt) element(', 'if (q.parts.length>1 && p.prompt) element(')
    js=js.replace('partBlocks.push(label);','if(q.parts.length===1) target.classList.add("single"); partBlocks.push(label);')
    js=js.replace('wrapper.innerHTML = text;', 'wrapper.innerHTML = text; groupMathRow(wrapper.firstElementChild);').replace('box.append(math);','groupMathRow(math); box.append(math);')
    js=js.replace('clock.setAttribute("role", "timer");','''clock.setAttribute("role", "timer");
    const pace=element("progress",undefined,header);
    pace.id="pace";  pace.setAttribute("aria-label","解答ペース");''')
    js=js.replace('function updateProgress() {','''function updateProgress() {
  const bar=document.querySelector("#pace");
  if(bar){const p=progress(); bar.max=Math.max(1,p.total); bar.value=p.answered;}''')
    js=js.replace('element("span", p.columns.length ? radio.value : radio.value + "　" + entry.text, body);','''element("span",radio.value,body).className="choice-index";
    if(entry.text) element("span",entry.text,body).className="choice-text";''')
    return page,js+'\n'+MATH_ROW
