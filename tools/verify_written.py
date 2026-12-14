"""Offline second-reader check, using PDF coordinates rather than Poppler's text.
Usage: python tools/verify_written.py INPUT_DIR CROPPED_DIR
No statements or answer keys printed. This does not validate lesson semantics.
"""
import base64
import hashlib
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

import fitz
from PIL import Image
from official_written import DATA, check, pdf


def verify(root, outputs):
    pins = json.loads((DATA/'official-digests.json').read_bytes())
    lessons = json.loads((DATA/'official-lessons.json').read_bytes())
    check(set(pins) == set(lessons) and len(pins)==7, 'sittings')
    all_images = set()
    result = {}
    for code, digest in sorted(pins.items()):
        path = outputs/(code+'.json')
        check(path.is_file() and not path.is_symlink(), 'missing pack')
        src = path.read_bytes()
        check(hashlib.sha256(src).hexdigest()==digest, 'changed question pack')
        day,subject = code.split('-')
        col={'theory':1,'power':2,'law':4}[subject]
        package=json.loads(src)
        questions=package['questions']
        check(package['day']==day and package['subject']==subject and
              len(questions)==len(lessons[code]), 'course')
        with fitz.open(pdf(root, day+'-q0'+str(col)+'.pdf')) as doc:
            pages=[p for q in questions for p in q['pages']]
            check(pages==list(range(4,len(doc)+1)), 'pages missing or duplicated')
            for idx,q in enumerate(questions,1):
                page=doc[q['pages'][0]-1]
                number='問'+str(idx)
                text=''.join(unicodedata.normalize('NFKC',page.get_text()).split())
                check(idx==q['number'] and re.search(r'問\s*'+str(idx)+r'(?!\d)',unicodedata.normalize('NFKC',page.get_text())), ('number',code,idx))
                if subject=='law' and idx==1:
                    year='8' if day=='20260830' else '7'
                    check('令和'+year+'年4月1日' in text,'statute date')
        with fitz.open(pdf(root, day+'-a01.pdf')) as doc:
            words=doc[0].get_text('words')
            # Bounding windows for answer tables in the three published keys.
            xmin={1:55,2:182,4:431}[col]
            rows=[(x,y,unicodedata.normalize('NFKC',s)) for x,y,_,_,s,*_ in words
                  if xmin<x<xmin+106 and 83<y<404]
            cells=[]
            for x,y,question in sorted(rows,key=lambda item:item[1]):
                if not question.startswith('問'):
                    continue
                nums=[s for u,v,s in sorted(rows) if abs(v-y)<3 and x<u and s.isdigit()]
                check(len(nums)==2,('key columns',code,question))
                cells.append([question,int(nums[0]),int(nums[1])])
        packed=[]
        for q,lesson in zip(questions,lessons[code],strict=True):
            data=q['figure'].split(',')
            check(data[0]=='data:image/webp;base64','image')
            b=base64.b64decode(data[1],validate=True)
            with Image.open(io.BytesIO(b)) as img:
                img.load()
                check(img.format=='WEBP' and 1000<=img.width<=1300 and
                      80<=img.height<3500 and img.getextrema()[0][0]<100, 'unreadable image')
            all_images.add(hashlib.sha256(b).hexdigest())
            check(len(lesson)-2==len(q['parts']),'lesson has different slots')
            for part,line in zip(q['parts'],lesson[2:],strict=True):
                check(len(line)>=24 and not re.search('暫定動作|TODO|調整中',line),'lesson')
                packed.append(['問'+str(q['number'])+part['number'],part['correct'],part['points']])
        check(packed==cells,('year/column/key/points mismatch',code))
        result[code]={'questions':len(questions),'key_and_point_cells':len(cells),
                      'pdf_pages_after_preamble':len(pages),'topics':len(set(q[0] for q in lessons[code])),
                      'sha256':digest}
    check(len(all_images)==109,'duplicate or missing source image')
    check(sum(r['key_and_point_cells'] for r in result.values())==132,'unit count')
    return result


if __name__ == '__main__':
    print(json.dumps(verify(Path(sys.argv[1]),Path(sys.argv[2])), indent=2))
