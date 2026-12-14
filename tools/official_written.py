"""Build cropped original printed papers locally. Only pinned public question PDFs.
Usage: python tools/official_written.py INPUT OUTPUT. Never imports book text.
Needs poppler's pdftotext, PyMuPDF and Pillow (WebP). No network/upload.
"""
import base64, hashlib, io, json, re, subprocess, sys, unicodedata
from pathlib import Path
import fitz
from PIL import Image, ImageOps
DATA = Path(__file__).resolve().parents[1] / 'online'
PINS = {n:h for h,n in (line.split() for line in (DATA/'official-pins.sha256').read_text().splitlines())}
def check(ok, reason):
    if not ok:
        raise ValueError(reason)
def clean(s):
    return unicodedata.normalize('NFKC',s).strip()
def pdf(root,filename):
    p = root/filename
    check(not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest() == PINS[filename], filename)
    return p
def answer_sheet(p,col,na,nb):
    text = clean(subprocess.check_output(['pdftotext','-layout',str(p),'-'],encoding='utf8'))
    rows = [re.findall(r'問\s*(\d+)\s*(\([ab]\))?\s+([1-5])\s+([5-7])',s) for s in text.splitlines()]
    rows = [r for r in rows if r]
    check(list(map(len, rows)) == [4]*16+[3]*4+[2]*2, 'answer grid changed')
    keys = [r[col] for r in rows[:na+nb*2]]
    expected = [(i,'',5 if na==14 else 6) for i in range(1,na+1)]
    expected += [(na+i,part,(5 if na==14 else 7 if i==3 or part=='(b)' else 6)) for i in range(1,nb+1) for part in ('(a)','(b)')]
    check([(int(n),sub,int(pt)) for n,sub,ans,pt in keys] == expected, 'slot/points')
    return keys
def image(pages):
    strips=[]
    for page,top in pages:
        # Include every printed mark on both pages, except running furniture, then trim blank margins.
        x=page.rect.width/2
        half=247 if any(p.rect.width>510 and p.number==13 and p.parent.name.endswith("20260830-q04.pdf") for p,_ in pages) else 209
        clip=fitz.Rect(x-half, top, x+half, page.rect.height-50)
        px=page.get_pixmap(matrix=fitz.Matrix(2.6,2.6),colorspace=fitz.csGRAY, alpha=False,clip=clip)
        im=Image.frombytes('L',(px.width,px.height),px.samples)
        l,t,r,b=ImageOps.invert(im).getbbox()
        check(l>3 and t>1 and im.width-r>3 and im.height-b>1, ('possible crop',page.number+1,l,t,im.width-r,im.height-b))
        strips.append(im.crop((0,t,im.width,b)))
    out=Image.new('L',(max(s.width for s in strips),sum(s.height+32 for s in strips)),255)
    y=16
    for s in strips:
        out.paste(s,(0,y)); y+=s.height+32
    out=out.crop((26,0,out.width-26,out.height))
    # Only trim left/right margins after checking no clipped areas.
    check(all(ImageOps.invert(s.crop((x,0,x+26,s.height))).getbbox() is None for s in strips for x in (0,s.width-26)), 'side crop')
    stream=io.BytesIO()
    out.save(stream,'WEBP',quality=91,method=4)
    blob=stream.getvalue()
    check(len(blob)<370000 and Image.open(io.BytesIO(blob)).size==out.size,'WebP')
    return 'data:image/webp;base64,'+base64.b64encode(blob).decode()
def build(root,output,checkpoints=False):
    output.mkdir(parents=True,exist_ok=True)
    for filename,sha in PINS.items():
        if '-q' not in filename: continue
        day,code=filename[:8],int(filename[11])
        subject,na,nb={1:('theory',14,4),2:('power',14,3),4:('law',10,3)}[code]
        stem=f'{day}-{subject}'
        keyfile=f'{day}-a01.pdf'
        with fitz.open(pdf(root,filename)) as doc:
            keys=answer_sheet(pdf(root,keyfile),code-1,na,nb)
            qs=[]
            for i in range(3,len(doc)):
                pg=doc[i]; blocks=[(y,clean(t)) for x,y,x1,y1,t,*_ in pg.get_text('blocks') if 60<x<87 and 60<y<380]
                starts=[(y,int(m[1])) for y,t in blocks if (m:=re.match(r'^問\s*(\d+)',t)) and '選択問題' not in t and not ('問18' in t and '問17' in t)]
                if starts:
                    top,n=starts[-1]
                    check(n==len(qs)+1,(filename,'position',i+1,n))
                    qs.append([(pg,top-5)])
                else:
                    check(qs and len(qs[-1])<2,(filename,'continuation',i+1))
                    qs[-1].append((pg,58))
            check(len(qs)==na+nb,(filename,len(qs)))
            result=[]
            for i,pages in enumerate(qs,1):
                part=[dict(number=sub,points=int(pt),correct=int(ans)) for num,sub,ans,pt in keys if int(num)==i]
                fig=image(pages)
                result.append(dict(number=i,pages=[p.number+1 for p,_ in pages],parts=part,figure=fig))
                if checkpoints:
                    (output/f'{stem}-{i:02}.webp').write_bytes(base64.b64decode(fig.split(',')[1]))
            d=dict(day=day,subject=subject,paper=sha,key=PINS[keyfile],questions=result)
            path=output/(stem+'.json')
            path.write_text(json.dumps(d,separators=(',',':')),encoding='utf8')
            print(path.name,len(qs),sum(len(q['parts']) for q in result),len(doc)-3,max(len(q['figure']) for q in result),path.stat().st_size,flush=True)
if __name__=='__main__':
    build(Path(sys.argv[1]),Path(sys.argv[2]),'--previews' in sys.argv[3:])
