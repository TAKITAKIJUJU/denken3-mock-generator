"""Prepare an *isolated*, no-index CPython 3.12 venv from verified optional wheels."""
import argparse,hashlib,json,os,pathlib,subprocess,sys,venv
from zipfile import ZipFile
from email.parser import BytesParser
def main():
    p=argparse.ArgumentParser();p.add_argument('wheels',type=pathlib.Path);p.add_argument('lock',type=pathlib.Path);p.add_argument('venv',type=pathlib.Path);p.add_argument('report',type=pathlib.Path)
    a=p.parse_args()
    if a.venv.exists():raise ValueError('must be a fresh destination')
    if sys.version_info[:2]!=(3,12):raise ValueError('requires recorded CPython 3.12 ABI')
    if not a.lock.is_file():raise ValueError('missing reviewed lock')
    confirmations={}
    for row in a.lock.read_text().splitlines():
        if not row or row.startswith('#'):continue
        pin,digest=row.split(' --hash=sha256:')
        candidates=[f for f in a.wheels.glob('*.whl') if hashlib.file_digest(f.open('rb'),'sha256').hexdigest()==digest]
        if len(candidates)!=1:raise ValueError('missing or duplicate wheel: '+pin)
        with ZipFile(candidates[0]) as z:
            meta=BytesParser().parsebytes(z.read(next(n for n in z.namelist() if n.endswith('.dist-info/METADATA'))))
        assert meta['Name'].lower()+'=='+meta['Version']==pin
        confirmations[pin]=digest
    if not confirmations:raise ValueError('empty lock')
    venv.EnvBuilder(with_pip=True).create(a.venv)
    py=a.venv/'bin'/'python'
    subprocess.run([str(py),'-m','pip','--disable-pip-version-check','install','--no-index','--require-hashes','--find-links',str(a.wheels),'-r',str(a.lock)],check=True)
    subprocess.run([str(py),'-m','pip','check'],check=True)
    subprocess.run([str(py),str(pathlib.Path(__file__).with_name('probe.py')),str(a.report)],check=True)
    result=json.loads(a.report.read_bytes())
    for pin in confirmations:
        found=next(x for x in result['engines'] if pin==x['name']+'=='+x['probePin'])
        assert found['state']=='PASS/synthetic-only'
if not __debug__:raise RuntimeError('Verification must not use python -O')
if __name__=='__main__':main()
