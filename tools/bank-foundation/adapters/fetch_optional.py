"""Explicit bootstrap only (public PyPI). Runtime never fetches. No install here."""
import argparse,concurrent.futures,hashlib,json,pathlib,urllib.request
from urllib.parse import urlparse
from packaging.tags import sys_tags
from packaging.utils import parse_wheel_filename
pins={'networkx':'3.4.2','rapidfuzz':'3.14.3','numpy':'2.3.5','scipy':'1.17.0'}
def get(u,limit):
    if urlparse(u).scheme!='https' or urlparse(u).hostname not in ('pypi.org','files.pythonhosted.org'):raise ValueError("origin")
    with urllib.request.urlopen(u,timeout=22) as r:
        if r.geturl()!=u:raise ValueError("unexpected redirect")
        b=r.read(limit+1)
        if len(b)>limit:raise ValueError("size-cap")
        return b
def main():
    p=argparse.ArgumentParser();p.add_argument('out',type=pathlib.Path);p.add_argument('names',nargs='+',choices=pins)
    a=p.parse_args(); a.out.mkdir(parents=True,exist_ok=True);tags=list(sys_tags());rank={t:i for i,t in enumerate(tags)}
    def one(k):
        record=json.loads(get(f'https://pypi.org/pypi/{k}/{pins[k]}/json',8_000_000)); wheels=[]
        for u in record['urls']:
            if not u['filename'].endswith('.whl') or u.get('yanked'):continue
            _,version,_,tt=parse_wheel_filename(u['filename'])
            if str(version)!=pins[k] or not tt.intersection(rank):continue
            wheels.append((min(rank[t] for t in tt if t in rank),u['filename'],u))
        if not wheels:raise ValueError('no-compatible-wheel:'+k)
        _,filename,u=min(wheels);expected=u['digests']['sha256'];dest=a.out/filename
        data=get(u['url'],60_000_000)
        if hashlib.sha256(data).hexdigest()!=expected:raise ValueError('hash:'+k)
        dest.write_bytes(data)
        print(k,pins[k],expected,filename,flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        list(ex.map(one,a.names))
if __name__=='__main__':main()
