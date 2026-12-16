"""Offline catalog + book page index. Never run code embedded in source records."""
import argparse, collections, hashlib, json, sqlite3, zipfile
from pathlib import Path
import pymupdf

SUBJECTS={'power':'電力','theory':'理論','law':'法規'}

def official(folder,name):
    records={}
    archives=sorted(folder.glob(f'02_公式公表筆記_本人用_{name}*.zip'))
    if archives:
        with zipfile.ZipFile(archives[-1]) as z:
            for f in z.namelist():
                if not f.endswith(('.json','.jsonl')): continue
                data=json.loads(z.read(f))
                day=str(data['day'])
                for q in data['questions']:
                    k=(int(day[:4])-(day[4:6]<'04'),'second' if day[4:6]<'04' else 'first',int(q['number']))
                    keys=[part['correct'] for part in q['parts']]
                    records[k]=dict(answer=keys[0] if len(keys)==1 else keys,day=day,
                        source=archives[-1].name,pages=q['pages'],figure=q['figure'],
                        paper=data['paper'],key=data['key'])
    return records

def build(catalog,folder,out):
    out.mkdir(exist_ok=True,parents=True)
    conn=sqlite3.connect(catalog.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    report,issues={},[]
    for sub,name in SUBJECTS.items():
        refs=official(folder,name)
        rows=[]; books={}
        for doc,topic,file in conn.execute('select id,topic,filename from documents where subject=? order by filename',(sub,)):
            path=folder/file
            books[file]=hashlib.sha256(path.read_bytes()).hexdigest()
            with pymupdf.open(path) as pdf:
                cache={}
                for uid,rev,raw in conn.execute('select id,revision,body from current_items where document=? order by id',(doc,)):
                    b=json.loads(raw); pages=b['problem_pages']
                    for p in pages:
                        if p not in cache: cache[p]=pdf[p-1].get_text().strip() if 1<=p<=len(pdf) else ''
                    base=[]
                    if not pages or not all(cache[p] for p in pages):base.append('page_review')
                    parts=[]
                    for t in b['targets']:
                        opts=sorted(t['choices'],key=lambda o:o['number'])
                        labels=[o.get('text') for o in opts]
                        key=t['printed_answer']
                        answer=key[0] if len(key)==1 else key
                        if [o['number'] for o in opts]!=[1,2,3,4,5] or not all(labels):base.append('choices')
                        if answer not in range(1,6):base.append('answer')
                        reasons=[o.get('rationale') for o in opts]
                        explanation=t.get('solution') or (reasons if all(reasons) else None)
                        if not explanation and len(pages)>1 and '解答' in cache[pages[-1]][:90]:
                            explanation=cache[pages[-1]]
                        if not explanation:base.append('explanation')
                        parts.append(dict(prompt=t.get('prompt'),choices=labels,answer=answer,explanation=explanation,
                                          knowledge=t.get('knowledge'),reasons=reasons))
                    if not b.get('stem'):base.append('stem')
                    for year,period,num,event in conn.execute('select year,session,original_number,data from occurrences where item=? and revision=? order by ordinal',(uid,rev)):
                        section=json.loads(event).get('category')
                        flags=base.copy()
                        if not year or not num or period=='unknown':flags.append('coordinate')
                        if section not in ('A','B'):flags.append('section')
                        ref=refs.get((year,period,num))
                        if not ref:flags.append('official_unverified')
                        def field(k):return parts[0][k] if len(parts)==1 else [p[k] for p in parts]
                        if ref and ref.get('answer')!=field('answer'):flags.append('official_difference')
                        rows.append(dict(subject=sub,year=year,period=period,question_no=num,section=section,topic=topic,
                            stem=b['stem'],choices=field('choices'),answer=field('answer'),explanation=field('explanation'),
                            source_pdf=file,source_pages=pages,has_figure=bool(b.get('circuits') or '図' in (b['stem'] or '')),
                            catalog_source_id=uid,revision=rev,parts=parts,quality_flags=sorted(set(flags))))
        def coord(q):return q['year'] or 0,q['period'] or '',q['question_no'] or 0
        matched=set()
        for row in rows:
            k=coord(row)
            if k in refs:
                row['official']=refs[k]
                matched.add(k)
        for (y,period,n),ref in refs.items():
            if (y,period,n) in matched: continue
            a=ref['answer']
            rows.append(dict(subject=sub,year=y,period=period,question_no=n,
                section='B' if n>(10 if sub=='law' else 14) else 'A',topic=None,
                stem=None,choices=None,answer=a,explanation=None,source_pdf=ref['paper'],
                source_pages=ref['pages'],has_figure=True,catalog_source_id=None,
                quality_flags=['official_image_only','explanation','topic'],parts=[],official=ref))
        counts=collections.Counter(map(coord,rows))
        with (out/(sub+'.jsonl')).open('w') as f:
            for q in sorted(rows,key=coord):
                if counts[coord(q)]>1:q['quality_flags'].append('duplicate')
                if q['quality_flags']:issues.append({k:q[k] for k in ('subject','year','period','question_no','catalog_source_id','quality_flags')})
                print(json.dumps(q,ensure_ascii=False),file=f)
        years=sorted({k[0] for k in counts if k[0]})
        gaps=0
        for y in years:
            for period in (('annual',) if y<2022 else ('first','second')):
                if y==max(years) and not any(a==y and b==period for a,b,_ in counts):continue
                for n in range(1,{'power':18,'theory':19,'law':14}[sub]):
                    if (y,period,n) not in counts:
                        gaps+=1
                        issues.append(dict(subject=sub,year=y,period=period,question_no=n,quality_flags=['missing_coordinate']))
        report[sub]=dict(records=len(rows),years=years,coordinates=len(counts),books=books,missing=gaps,official_rows=len(refs),matched=len(matched),
                         flags=collections.Counter(x for r in rows for x in r['quality_flags']))
        print(sub,len(rows),min(years),max(years),len(years),len(books),gaps,report[sub]['flags'])
    for name,data in [('coverage_summary',report),('missing_or_flagged',issues)]:
        (out/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('catalog',type=Path);ap.add_argument('folder',type=Path)
    build(**vars(ap.parse_args()),out=Path('data/past_exams'))
