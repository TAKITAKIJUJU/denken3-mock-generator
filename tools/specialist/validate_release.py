"""One offline build. Run in repository root with the pinned W3 MNA path."""
from pathlib import Path
import sys,json,hashlib,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from tools.specialist.generate_mock_batch import run
from tools.specialist.generators.theory.audit import run as audit,cross_check
from tools.specialist.check_engines import main as regression

def release(kernel,destination):
    if not __debug__:raise RuntimeError('checks require Python without -O')
    regression()
    audit(kernel)
    for s in ('power','theory'):
        run(s,5,20270101)
        folder=Path('data/generated')
        bank=list(map(json.loads,(folder/(s+'_mocks.jsonl')).open()))
        shown=list(map(json.loads,(folder/(s+'_questions.jsonl')).open()))
        for paper,view in zip(bank,shown,strict=True):
            for row,visible in zip(paper['rows'],view['rows'],strict=True):
                assert visible['stem']==row.get('stem','')
                assert all(item=={k:q[k] for k in ('stem','choices','marks')} for q,item in zip(row['parts'],visible['parts'],strict=True))
        if s=='theory':cross_check(kernel,[x for p in bank for x in p['rows'] if x['family']=='series'])
    files=[Path('data/past_exams')/n for n in ('power.jsonl','theory.jsonl','law.jsonl','missing_or_flagged.json','coverage_summary.json')]
    files.extend(Path('data/knowledge_parts')/(s+'_parts.jsonl') for s in ('power','theory'))
    files.extend(folder/(s+'_'+t+'.jsonl') for s in ('power','theory') for t in ('questions','mocks'))
    files.extend(folder/(n+'.jsonl') for n in ('calculations','knowledge','theory_calculations','theory_knowledge'))
    with zipfile.ZipFile(destination,'w',zipfile.ZIP_DEFLATED) as z:
        for p in files:z.write(p)
        z.writestr('SHA256SUMS',''.join(hashlib.sha256(p.read_bytes()).hexdigest()+'  '+str(p)+'\n' for p in files))
        z.writestr('README.md','''# 個人用・未承認模試
data/generated/ の power_questions.jsonl と theory_questions.jsonl は各行1回分。上から順に解き、2小問では先が(a)、後が(b)。途中では丸めず最終値のみ四捨五入。90分。電力は全問必須。理論は問1〜16必須、17と18のどちらか一つ。1欄5点、計100点。
同科目の _mocks.jsonl 同じ行で復習。answer は1始まり、reasons は肢順。残りは開発者用資料で解答を含む。追加在庫として重複集計しない。
原典に基づく混成練習用。公式問題、年度全枠改変、完全新作の認定なし。知識の文脈・解説と難易度は専門校正待ち。理論は直接抽出候補を保留し、論点に対応する規則で作成したパーツを使用。
''')
    print('archive',len(files),hashlib.sha256(destination.read_bytes()).hexdigest())

if __name__=='__main__':release(*map(Path,sys.argv[1:]))
