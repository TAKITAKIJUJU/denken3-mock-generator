"""Private offline course projection. No production registration or learner state."""
from .japanese import check_question
from .r5_visual import presentation,surface
import base64,json,re,sys,zipfile
from html import escape
from pathlib import Path
from denken3.circuits import MATH,validate_markup
from denken3.personal_practice import Course
from denken3.personal_web import offline_page
from .revise_r5 import digest
from .release5 import view

def quantity(label):
    number,unit=label.split(' ',1)
    assert re.fullmatch(r'-?\d+(\.\d+)?',number)
    digits=number.lstrip('-')
    value=f'<mn>{number}</mn>'
    if digits.isdigit() and len(digits)>=6:
        coefficient=(number[:1] if number.startswith('-') else '')+digits[0]+('.'+digits[1:]).rstrip('0').rstrip('.')
        value=f'<mn>{coefficient}</mn><mo>×</mo><msup><mn>10</mn><mn>{len(digits)-1}</mn></msup>'
    xml=f'<math xmlns="{MATH}"><mrow>{value}<mspace width="0.3em"/><mtext>{escape(unit)}</mtext></mrow></math>'
    validate_markup(xml,MATH,'math')
    return xml

def course(p,index):
    subject='理論' if p['subject']=='theory' else '電力'
    kind='年度別A' if p['style']=='A' else '新作B'
    optional=tuple(i-1 for i in p['choose_one'])
    questions=[]
    for row in p['rows']:
        parts=[]
        for i,q in enumerate(row['parts']):
            calc=q['kind']!='knowledge'
            choices=[dict(text='' if calc else t.replace('事したがって','事故に'),math=quantity(t) if calc else '',cells=[]) for t in q['choices']]
            parts.append(dict(number=('(a)','(b)')[i] if len(row['parts'])==2 else '',
                prompt=q['stem'],columns=[],choices=choices,points=q['marks'],correct=q['answer'],
                lines=[q['explanation']],rationales=q['reasons'],formula=choices[q['answer']-1]['math']))
        stem,figure=presentation(row,parts)
        questions.append(dict(number='Q'+str(row['number']),stem=stem,figure=figure,solution_figure='',parts=parts))
    for question in questions:check_question(question)
    note='隔離確認用・90分。端末内に保存。'+('問17・18はいずれか一方を選択。' if optional else '全問必須。')
    c=Course(f'R5e {subject} {kind} 第{index}回',note,5400,tuple(questions),optional)
    assert c.maximum==100 and len(questions)==17+bool(optional)
    return c

def load(path):
    with zipfile.ZipFile(path) as z:
        manifest=z.read('SHA256SUMS').decode()
        assert len(manifest.splitlines())==len(z.namelist())-1
        for line in manifest.splitlines():
            sha,n=line.split('  ')
            assert digest(z.read(n))==sha
        assert json.loads(z.read('metadata.json'))['revision']=='5b'
        for style in 'AB':
            for sub in ['power','theory']:
                for i in range(1,4):
                    name=f'{style}/{sub}/{i}/'
                    p=json.loads(z.read(name+'review.json'))
                    assert json.loads(z.read(name+'exam.json'))==view(p)
                    yield course(p,i)

def b64(data):
    return base64.b64encode(data).decode()

def build(src,dest,notes=None):
    courses=list(load(src))
    page=offline_page(courses,digest(Path(src).read_bytes())).decode()
    # Pack solutions separately from the exam view, decode on submission only.
    # Offline files are not a security boundary against inspecting source.
    block=re.search(r'id="offline">(.*?)</script>',page,re.S)
    payload=json.loads(block[1])
    if notes:
        if digest(Path(src).read_bytes())!="2c350433a9c643cc5852055933b38efa140af7e39c5ebdccbe4a54c0834646d6":
            raise ValueError("Pilot requires the verified R5b source")
        from .review_tabs import attach,install,supplement
        sections=supplement(notes)
        version='R5g' if isinstance(sections['1.1']['easy'],dict) else 'R5f'
        attach(payload['courses'][0]['keys'],sections)
        for entry in payload['courses']:
            entry['label']=entry['label'].replace('R5e ',version+' ')
            entry['view']['label']=entry['label']
    for item in payload['courses']:
        item['packed']=b64(json.dumps(item.pop('keys'),ensure_ascii=False).encode())
    page=page[:block.start(1)]+json.dumps(payload,ensure_ascii=False).replace('<',r'\u003c')+page[block.end(1):]
    original=page.split('<script>')[-1].split('</script>')[0]
    script=original.replace('denken3.cbt-position.', 'isolated.r5e-position.').replace('denken3.personal.', 'isolated.r5e.').replace(
        'const key = base.keys[part.slot];',
        'const key = JSON.parse(new TextDecoder().decode(Uint8Array.from(atob(base.packed), c=>c.charCodeAt(0))))[part.slot];')
    page,script=surface(page,script)
    if notes:
        page,script=install(page,script.replace("isolated.r5e","isolated."+version.lower()))
    pin=lambda s:b64(bytes.fromhex(digest(s.encode())))
    assert pin(original) in page and 'base.keys' not in script and ('isolated.'+version.lower()+'.' if notes else 'isolated.r5e.') in script
    page=page.replace(original,script).replace(pin(original),pin(script))
    assert 'connect-src' in page and '"correct":' not in page
    Path(dest).write_text(page)
    print('registered',len(courses),'slots',sum(len(c.view()[1]) for c in courses))

if __name__=='__main__':build(*sys.argv[1:])
