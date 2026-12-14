"""Run only allowlisted synthetic probes; no content export, promotion or billing."""
import argparse,hashlib,json,platform,time
from importlib import metadata as m
from pathlib import Path
from adapters import Hold,need,passive_series,similarity,slot_assignment,solve,topology
PINS={'numpy':'2.3.5','scipy':'1.17.0','networkx':'3.4.2','rapidfuzz':'3.14.3','ortools':'9.14.6206','lcapy':'1.26'}
N={'g':'gnd','p':'port','i':'internal'}
A=(N,[('g','p','R'),('p','i','C'),('i','g','L'),('g','p','C')])
B=({'0':'gnd','in':'port','x':'internal'},[('in','0','C'),('0','in','R'),('x','in','C'),('0','x','L')])
C=(N,[('g','p','R'),('p','i','C'),('i','g','L'),('g','p','R')])
def inspect(k):
    out={'name':k,'probePin':PINS[k],'scope':'synthetic mechanical checks only','mayApprove':False}
    try: dist=m.distribution(k)
    except m.PackageNotFoundError:return {**out,'state':'HOLD/not-installed'}
    licfiles=[f for f in (dist.files or ()) if '.dist-info/' in str(f) and ('license' in str(f).lower() or 'copying' in str(f).lower())]
    out.update(installed=dist.version,licenseExpression=dist.metadata.get('License-Expression'),licenseFileHashes={
        str(f).split('.dist-info/')[-1]:hashlib.sha256(Path(f.locate()).read_bytes()).hexdigest() for f in licfiles if Path(f.locate()).is_file()})
    try:
        need(k,PINS[k]);now=time.perf_counter()
        if k in ('numpy','scipy'):
            args=([[5,-1],[-1,5]],[8,8]); a=solve(*args,k,PINS)
            assert all(abs(v-2)<1e-9 for v in a.result)
            for matrix,rhs in [([[2,4],[1,2]],[4,2]),([[1e-11,0],[0,1]],[0,1]),([[1]],[float('nan')])]:
                try:solve(matrix,rhs,k,PINS)
                except Hold:pass
                else:raise AssertionError('invalid-system-accepted')
            count=4
        elif k=='networkx':
            a=topology(A,B,PINS[k]);assert a.result is True
            assert topology(A,C,PINS[k]).result is False
            try:topology((N,[('g','p','activeSource')]),A,PINS[k])
            except Hold:pass
            else:raise AssertionError('unsupported-semantic')
            count=3
        elif k=='rapidfuzz':
            a=similarity('合成テスト１','合成テスト１',PINS[k]);assert a.result==100
            assert similarity('合成テスト１','合成テスト２',PINS[k]).result<100
            assert similarity('ａ','a',PINS[k]).result<100
            count=3
        elif k=='ortools':
            a=slot_assignment([[1,3],[1],[2]],PINS[k]); assert a.result==(3,1,2)
            assert slot_assignment([[1],[1]],PINS[k]).result is None
            count=2
        else:
            a=passive_series([3,5,7],PINS[k]);assert a.result==15
            try:passive_series([-1,5],PINS[k])
            except Hold:pass
            else:raise AssertionError('negative-resistance')
            count=2
        assert a.status=='mechanical-only'
        out.update(state='PASS/synthetic-only',checks=count,msInclFirstImport=round(1e3*(time.perf_counter()-now),3))
    except (Hold,ImportError,ValueError,AssertionError,RuntimeError) as e:
        out.update(state='HOLD/check-failed',reason=str(e)[:120])
    return out
if not __debug__:raise RuntimeError('Verification must not use python -O')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=Path);a=p.parse_args()
    r={'python':platform.python_version(),'platform':platform.system()+'-'+platform.machine(),'engines':[inspect(k) for k in PINS]}
    a.output.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    print([(e['name'],e['state']) for e in r['engines']])
