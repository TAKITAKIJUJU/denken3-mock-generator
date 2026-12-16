import json,sys
from pathlib import Path
from collections import Counter
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tools.specialist.generators.calculate import generate,KINDS
from tools.specialist.generators.verify import certify,Hold
from tools.specialist import knowledge_engine as ke

def save(p,rows):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))

def schema(q):
    assert q['stem'] and q['explanation'] and len(q['choices'])==len(set(q['choices']))==len(q['reasons'])==5
    assert all(q['choices']+q['reasons']) and q['answer'] in range(1,6)

def main():
    path='data/past_exams/power.jsonl'
    parts=ke.strict(ke.extract(path))
    save('data/knowledge_parts/power_parts.jsonl',parts)
    print(len(parts),Counter(x['topic'] for x in parts),Counter(x['truth'] for x in parts))
    calc=[generate(k,i) for k in KINDS for i in range(24)]
    for q in calc:
        schema(q);certify(q)
        try:certify(q|dict(answer=q['answer']%5+1))
        except Hold:continue
        raise AssertionError('false acceptance')
    source={r['catalog_source_id']:r for r in map(json.loads,open(path)) if r['parts']}
    knowledge=[]
    for topic in sorted({x['topic'] for x in parts}):
        for correct in (False,True):
            for i in range(6):
                try:q=ke.generate(parts,topic,i,correct)
                except ValueError:break
                schema(q)
                result=[]
                for uid,j in q['references']:
                    t=source[uid]['parts'][0]
                    truth=(j==t['answer']) if t['knowledge']['statement_polarity']=='true' else (j!=t['answer'])
                    result.append(truth==correct)
                assert sum(result)==1 and result[q['answer']-1]
                assert len(set(q['points']))==len({a for a,b in q['references']})==5
                knowledge.append(q)
    assert len({x['topic'] for x in knowledge})==9
    save('data/generated/calculations.jsonl',calc)
    save('data/generated/knowledge.jsonl',knowledge)
    print('PASS',len(calc),len(knowledge),Counter(q['select_true'] for q in knowledge))
if __name__=='__main__': main()
