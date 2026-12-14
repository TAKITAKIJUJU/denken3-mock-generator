import base64, hashlib, importlib.metadata as md, json, re, sys
from pathlib import Path
lock=Path(sys.argv[1]); entries=[]
for line in lock.read_text().splitlines():
    if not line.strip() or line.startswith("#"):continue
    name, ver=re.match(r"([a-zA-Z0-9._-]+)==([^ ]+)",line).groups()
    dist=md.distribution(name)
    assert ver==dist.version,(name,ver,dist.version)
    bad=[];verified=0
    for item in dist.files or ():
        h=item.hash
        if not h: continue
        f=Path(item.locate())
        if not f.is_file():
            bad.append(item.name)
            continue
        with f.open("rb") as handle:
            dig=hashlib.file_digest(handle,h.mode).digest()
        if base64.urlsafe_b64encode(dig).rstrip(b"=").decode()!=h.value:bad.append(item.name)
        else:verified+=1
    assert not bad,(name,bad[:15])
    expr=dist.metadata.get("License-Expression")
    classifiers=[x.rsplit(" :: ",1)[-1] for x in dist.metadata.get_all("Classifier",[]) if x.startswith("License ::")]
    entries.append({"name":name,"version":ver,"verifiedInstallFiles":verified,"licenseExpression":expr,"licenseClassifiers":classifiers})
print(json.dumps({"python":sys.version.split()[0],"packages":entries},indent=2))
