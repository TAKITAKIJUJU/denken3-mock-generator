"""Read-only hash intake; availability or existence is never a grant of use."""
import argparse, hashlib, json, sys
from pathlib import Path
from urllib.parse import urlsplit

KINDS={"official-written-paper","official-written-key","public-law","public-technical-standard","public-operations-doc"}
HOSTS={
 "www.shiken.or.jp","www01.shiken.or.jp","laws.e-gov.go.jp","elaws.e-gov.go.jp",
 "www.meti.go.jp","www.safety.meti.go.jp","www.enecho.meti.go.jp"
}
def register(root:Path, records:list):
    root=root.resolve(strict=True)
    if not isinstance(records,list) or not records or len(records)>1000:raise ValueError("invalid inventory size")
    out=[];pairs=set()
    for row in records:
        if set(row)!={"kind","url","asset","as_of"} or row["kind"] not in KINDS:raise ValueError("unexpected descriptor")
        u=urlsplit(row["url"])
        if u.scheme!="https" or u.netloc not in HOSTS or u.fragment or not u.path or u.query:
            raise ValueError("untrusted source")
        key=(row["kind"],row["url"])
        if key in pairs:raise ValueError("duplicate URL")
        pairs.add(key)
        if row["as_of"] is not None:
            from datetime import date
            if date.fromisoformat(row["as_of"]).isoformat()!=row["as_of"]:raise ValueError("invalid date")
        relative=Path(row["asset"])
        if relative.is_absolute() or ".." in relative.parts:raise ValueError("unsafe input path")
        m=(root/relative).resolve(strict=True)
        if not m.is_relative_to(root) or not m.is_file():raise ValueError("unsafe asset")
        size=m.stat().st_size
        if not 0<size<=30_000_000:raise ValueError("size outside intake limit")
        with m.open("rb") as f: digest=hashlib.file_digest(f,"sha256").hexdigest()
        out.append(dict(kind=row["kind"],url=row["url"],as_of=row["as_of"],sha256=digest,size=size,
                        verification="bytes-observed",rights="not-reviewed",production="hold"))
    return {"schema":"denken3-source-register/0.1","items":out}
if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("root",type=Path);ap.add_argument("input",type=Path)
    a=ap.parse_args()
    print(json.dumps(register(a.root,json.loads(a.input.read_bytes())),indent=2,ensure_ascii=False))
