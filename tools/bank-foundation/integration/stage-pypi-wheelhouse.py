from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit
from packaging.tags import sys_tags
from packaging.utils import parse_wheel_filename, canonicalize_name
import hashlib, json, re, subprocess, sys
lock=Path(sys.argv[1]); wheels=Path(sys.argv[2])
tags={t:i for i,t in enumerate(sys_tags())}
def get(url,p=None):
    cmd=["curl","-fsS","--compressed","--proto","=https","--max-time","45","--retry","1"]
    if p:cmd+=["-o",str(p)]
    return subprocess.check_output(cmd+[url])
def stage(line):
    name,vers,digest=re.fullmatch(r"([a-zA-Z0-9._-]+)==([^ ]+) --hash=sha256:([0-9a-f]{64})",line).groups()
    api=f"https://pypi.org/pypi/{name}/{vers}/json"
    manifest=json.loads(get(api))
    items=[]
    for x in manifest["urls"]:
        if x["packagetype"]!="bdist_wheel" or x["digests"]["sha256"]!=digest:continue
        fn=x["filename"]; u=urlsplit(x["url"])
        assert u.scheme=="https" and u.netloc=="files.pythonhosted.org" and u.path.rsplit("/",1)[-1]==fn
        assert "/" not in fn and "\\" not in fn
        n,v,_,supported=parse_wheel_filename(fn)
        assert canonicalize_name(name)==n and str(v)==vers
        rank=min((tags[t] for t in supported if t in tags),default=None)
        if rank is not None:items.append((rank,x))
    if not items:raise ValueError(f"No compatible wheel with the pinned hash: {name} {vers}")
    _,x=sorted(items,key=lambda z:z[0])[0]
    src=wheels/x["filename"]; part=src.with_suffix(".part")
    if not src.is_file():
        get(x["url"],part)
        with part.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==digest
        part.replace(src)
    with src.open("rb") as f:assert hashlib.file_digest(f,"sha256").hexdigest()==digest
    return {"name":name,"version":vers,"filename":src.name,"size":src.stat().st_size,"sha256":digest,"origin":x["url"]}
with ThreadPoolExecutor(max_workers=4) as pool:
   result=list(pool.map(stage,[l for l in lock.read_text().splitlines() if l.strip() and not l.startswith("#")]))
print(json.dumps(result,indent=2))
