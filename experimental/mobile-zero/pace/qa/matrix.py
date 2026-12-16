"""Run and aggregate all real-paper Chromium regressions in fresh, isolated contexts.
Usage: python matrix.py PATH_TO_PRIVATE_TEST_WORKER PROOF_FILE PRIVATE_OUTPUT_FOLDER
Only the resulting matrix.json / compat.json and test scripts are reportable.
"""
from pathlib import Path
import concurrent.futures,hashlib,json,os,sys,subprocess
qa=Path(__file__).resolve().parent
worker,proof,dest=(Path(x).resolve() for x in sys.argv[1:])
dest.mkdir(parents=True,exist_ok=True)
sha=hashlib.sha256(worker.read_bytes()).hexdigest()
plans=[(w,s) for s in ('theory','power','law') for w in (320,360,390,412)]
def run(case):
 w,subject=case
 path='pace' if subject=='theory' else 'pace/'+subject
 output=dest/f'{w}-{subject}.json'
 r=subprocess.run([sys.executable,str(qa/'full.py'),str(worker),str(proof),str(output),f'{path}:{w}'])
 data=json.loads(output.read_text())
 assert data['worker']==sha and len(data['routes'])==1
 return data
def compat():
 r=subprocess.run([sys.executable,str(qa/'compat.py'),str(worker),str(proof),str(dest/'compat.json')]);data=json.loads((dest/'compat.json').read_text())
 assert data['worker']==sha
 return data['status']=='PASS'
with concurrent.futures.ThreadPoolExecutor(max_workers=int(os.getenv('QA_PROCESSES','4'))) as pool:
 futures=[pool.submit(run,p) for p in plans];check=pool.submit(compat)
 results=[future.result() for future in futures]
 checks=check.result()
assert sha==hashlib.sha256(worker.read_bytes()).hexdigest(),'Worker changed during QA'
versions={s['chromium'] for s in results};assert len(versions)==1
rows=[s['routes'][0] for s in results]
assert plans==[(r['width'],r['subject']) for r in rows]
good=[r for r in rows if r['status']=='PASS'];summary={'worker':sha,'chromium':versions.pop(),'environment':'Chromium touch emulation (local Worker, fresh per-route storage); no Android hardware or live user sessions.','fullPathsPassed':len(good),'fullPathsExpected':12,'failed':len(rows)-len(good),'compatibility':checks,'status':'PASS' if len(good)==12 and checks else 'ERROR'}
for metric in ['visits','visibleChoices','choiceTaps','choiceLong','choiceGraphics','jumpToAnswer','noSheetQuestionCount','screenedBanks','preSubmitBanks','labelSample']:
 summary[metric]=sum(r.get(metric,0) for r in good)
summary['subjectChanges']={name:sum(len(r['subjectTransitions'][name]) for r in good) for name in ('mock','analysis','history')}
summary['zoomedAndRestored']={k:sum(r['zoom'][k] for r in good) for k in ('svg','math','table')}
summary['submissions']=sum(r['network']['submit'] for r in good)
if good:
 summary['maxScrollDeltaPx']=max(r['maxScrollDeltaPx'] for r in good)
 summary['minChoicePx']=min(r['minChoicePx'] for r in good)
 summary['minSvgPx']=min(r['minSvgPx'] for r in good)
 summary['minInitialZoomSvgPx']=min(r['minZoomSvgPx'] for r in good)
 summary['electiveFinal']=[row['finalRoute'] for row in good if row['subject']=='theory']
if len(good)==12:
 assert summary['visits']==192 and summary['visibleChoices']==1160 and summary['submissions']==12 and summary['noSheetQuestionCount']==192
 assert summary['zoomedAndRestored']=={'svg':108,'math':164,'table':76} and summary['electiveFinal']==[17,18,17,18]
 assert summary['subjectChanges']=={'mock':36,'analysis':36,'history':36}
print(summary,flush=True)
summary['routes']=rows
(dest/'matrix.json').write_text(json.dumps(summary,indent=2)+'\n')
sys.exit(summary['status']!='PASS')
