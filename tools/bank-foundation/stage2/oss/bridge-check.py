"""Exercise the exact known stage-1 typed adapters without copying or modifying them."""
from pathlib import Path
import sys,json,runpy,hashlib
p=Path(sys.argv[1]);raw=p.read_bytes()
if hashlib.sha256(raw).hexdigest()!='c702247e276c5a1730d428da2519ecb5d1a9ff76b5107cb2bff3e79cf70e0550':raise SystemExit('HOLD: adapt and re-review bridge for changed stage-1 adapter revision')
a=runpy.run_path(str(p));checks={}
def bind(name,e,ok):
    if not ok(e.result):raise ValueError(name)
    checks[name]={'status':e.status,'version':e.version,'mayApprove':False}
for backend in ('numpy','scipy'):bind(backend,a['solve']([[3,0],[0,2]],[6,8],backend,{'numpy':'2.3.5','scipy':'1.17.0'}),lambda v:v==(2.,4.))
g=({'a':'gnd','b':'port'},[('a','b','R')]);bind('networkx',a['topology'](g,g,'3.4.2'),lambda v:v is True)
bind('rapidfuzz',a['similarity']('test','test','3.14.3'),lambda v:v==100)
bind('ortools',a['slot_assignment']([[0],[0,1]],'9.14.6206'),lambda v:v==(0,1))
bind('lcapy',a['passive_series']([1,3],'1.26'),lambda v:v==4)
print(json.dumps(checks,indent=2))
