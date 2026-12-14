"""Spawn the fixture probe with bounded runtime; never returns a synthetic PASS on timeout."""
from pathlib import Path
import argparse,json,os,subprocess,tempfile,time
def main():
    p=argparse.ArgumentParser();p.add_argument('interpreter',type=Path);p.add_argument('--seconds',type=int,default=60);a=p.parse_args()
    if not 1<=a.seconds<=300:raise ValueError('bounded between 1 and 300 s')
    with tempfile.TemporaryDirectory() as tmp:
        env=dict(os.environ,MPLBACKEND='Agg',MPLCONFIGDIR=tmp,OPENBLAS_NUM_THREADS='1',
                 OMP_NUM_THREADS='1',HOME=tmp,TZ='UTC')
        start=time.monotonic()
        try:
            result=subprocess.run([str(a.interpreter.absolute()),'-I',str(Path(__file__).with_name('fixtures.py'))],capture_output=True,text=True,env=env,timeout=a.seconds)
        except subprocess.TimeoutExpired:
            print(json.dumps({'status':'HOLD','reason':'timeout','mayApprove':False}));raise SystemExit(2)
        if result.returncode:
            import sys
            sys.stderr.write(result.stderr[-3000:]);raise SystemExit(result.returncode)
        payload=json.loads(result.stdout);payload.update(elapsedSeconds=round(time.monotonic()-start,3),mayApprove=False)
        print(json.dumps(payload,indent=2))
if __name__=='__main__':main()
