"""Rebuild a fresh stage-2 venv with no index access. Download is an explicit separate step."""
import argparse, hashlib, json, os, pathlib, platform, subprocess, sys, tempfile, zipfile
from urllib.parse import urlsplit

HERE = pathlib.Path(__file__).resolve().parent
BACKPORT = "importlib-1.0.4.zip"
BACKPORT_URL = "https://files.pythonhosted.org/packages/31/77/3781f65cafe55480b56914def99022a5d2965a4bb269655c89ef2f1de3cd/" + BACKPORT
BACKPORT_SHA = "b6ee7066fea66e35f8d0acee24d98006de1a0a8a94a8ce6efe73a9a23c8d9826"
BUILDER = ("setuptools","wheel","packaging")
def sha(p):
    with p.open('rb') as f: return hashlib.file_digest(f, 'sha256').hexdigest()
def check(ok, why):
    if not ok: raise ValueError(why)
def get(wheelhouse, name, url, digest, network):
    u = urlsplit(url)
    check(u.scheme=='https' and u.netloc=='files.pythonhosted.org' and '/' not in name and u.path.rsplit('/', 1)[-1]==name, 'origin')
    dest=wheelhouse/name
    if not dest.exists() and network:
        with tempfile.NamedTemporaryFile(dir=wheelhouse,delete=False) as f: part=pathlib.Path(f.name)
        try:
            subprocess.run(['curl','-fsS','--proto','=https','--max-time','90','--retry','1','-o',str(part),url],check=True)
            check(sha(part)==digest,'hash:'+name); part.replace(dest)
        finally: part.unlink(missing_ok=True)
    check(dest.is_file() and sha(dest)==digest,'missing or digest:'+name)
def check_no_backport_code(path):
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        check(names and all(n.split('/')[0]=='importlib-1.0.4.dist-info' and len(n.split('/'))>=2 and not any(t in ('','.','..') for t in n.split('/')) for n in names),'backport must not install code')

def main():
    pa=argparse.ArgumentParser(); pa.add_argument('wheelhouse',type=pathlib.Path);pa.add_argument('target',type=pathlib.Path);pa.add_argument('--fetch',action='store_true');args=pa.parse_args()
    w=args.wheelhouse.resolve();target=args.target.resolve()
    check(not target.exists(),'target must not exist')
    check(sys.version_info[:2]==(3,12) and platform.system()=='Linux' and platform.machine()=='x86_64','tested target Linux x86_64 Python3.12 only')
    w.mkdir(parents=True,exist_ok=True)
    records=json.loads((HERE/'wheels.json').read_text())
    for r in records: get(w,r['file'],r['url'],r['sha256'],args.fetch)
    get(w,BACKPORT,BACKPORT_URL,BACKPORT_SHA,args.fetch)
    with tempfile.TemporaryDirectory() as tmp:
        t=pathlib.Path(tmp)
        subprocess.run([sys.executable,'-m','venv',str(t/'build')],check=True)
        bp=t/'build/bin/python'
        pins='\n'.join(r['name']+'=='+r['version']+' --hash=sha256:'+r['sha256'] for r in records if r['name'] in BUILDER)
        (t/'build.lock').write_text(pins+'\n')
        def install(py, lock, *paths):
            base=[str(py),'-I','-m','pip','--isolated','--disable-pip-version-check','install','--no-index','--only-binary=:all:','--require-hashes','--no-cache-dir','--find-links',str(w)]
            subprocess.run(base+list(paths)+['-r',str(lock)],check=True)
        install(bp,t/'build.lock')
        # This exact upstream setup creates an empty backport distribution for Python >=3.1.
        # -I keeps its obsolete importlib/ source tree off sys.path during packaging.
        with zipfile.ZipFile(w/BACKPORT) as z: z.extractall(t/'src')
        src=t/'src/importlib-1.0.4'; dest=t/'built'; dest.mkdir()
        env=dict(os.environ,SOURCE_DATE_EPOCH='1704067200',PYTHONHASHSEED='0',TZ='UTC')
        subprocess.run([str(bp),'-I','-c',"import setuptools,runpy; runpy.run_path('setup.py',run_name='__main__')",'bdist_wheel','--dist-dir',str(dest)],cwd=src,env=env,check=True)
        backwheel,=dest.glob('*.whl')
        check(sha(backwheel)=='54129e14acd52bd1b6cd61585f9ef3ffe58e1df574bba949bf9723353b5253ef','derived wheel digest')
        check_no_backport_code(backwheel)
        (target.parent).mkdir(parents=True,exist_ok=True)
        subprocess.run([sys.executable,'-m','venv',str(target)],check=True)
        py=target/'bin/python'
        install(py,HERE/'optional-cp312-linux.lock','--find-links',str(dest))
        subprocess.run([str(py),'-I','-m','pip','--isolated','check'],check=True)
        # Isolated solver, not student runtime or a production-quality assertion.
        subprocess.run([str(py),'-I','-c',"import importlib,pathlib,sysconfig; assert pathlib.Path(importlib.__file__).resolve().parent==pathlib.Path(sysconfig.get_path('stdlib')).resolve()/'importlib'"],check=True)
        print('READY',platform.python_version(),platform.libc_ver(),backwheel.name,sha(backwheel),flush=True)
if __name__=='__main__': main()
