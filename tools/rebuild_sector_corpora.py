"""Offline, owner-only reconstruction of the pinned Power/Law wording corpora.

Use --help. No network, answer output, unpacking into Git or source changes.
A position is a registered occurrence, not necessarily a distinct question.
"""
import argparse
import collections
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import unicodedata

REGISTRY = "0e4ab5330d524bb77cc4d83a7ffb32742dc7c758253e8c08713dfd67f30554d2"
# Source JSONL, count and projected byte pin; corpus texts are private.
PROFILES = {
    "power": ("9a99f83b1b658dee1662893f310657ef77d9377564e8e19cb3ea1d28a0f92289", 539,
              "0fd2a7a68256c1b609bb8ab86123f71852851ab324c395601bbb45d087ada353"),
    "law": ("69270c1c858e31a52a5d4239cd10128ed3847da2dc4f7cc7050fbd2ae6565de6", 310,
            "98398d507f9dc006fccb0a5dd753c5163d05ea1f8837b2b2d760caa50fbd493e"),
}
PDFS = {
    "9733341a0f293f068c9a665d5a9a90f1aabf3a2db5d79cd530643cdea241f7b7": "20260322-q02.pdf",
    "bc587eb3b837fd4cadccf54b2d35caf9056a0b3084848efc95a6679c2b25a9cb": "20260830-q02.pdf",
    "bf719af6d3663ede7df107b86c8a68c63fdffdde7d7381c1ab3a76479cbb3776": "20260830-q04.pdf",
    "945e325f0fe221645f898efebe0dbcac32e1605a962a6850493895a67df0885e": "20260322-q04.pdf",
    "51aeb8f1cbfe8e6d3667c2848a3d9fccff40a967f48aafc292fa13a13a6efbb0": "20250831-q04.pdf",
}

def require(value, message):
    if not value:
        raise ValueError("HOLD: " + message)

def verified(path, pin):
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == pin, "input byte pin mismatch: " + path.name)
    return data

def official(row, pages):
    n = row["question_no"]
    positions = row["source_pages"]
    require(positions and all(type(i) is int and 1 <= i <= len(pages) for i in positions)
            and positions == sorted(set(positions)), "invalid official page slice")
    lines = [x.strip() for i in positions for x in pages[i-1].splitlines() if x.strip()]
    header = re.compile(r"^問\s*" + str(n) + r"(?!\d)")
    starts = [i for i, x in enumerate(lines) if header.match(x)]
    require(len(starts) == 1, "missing or ambiguous question header")
    lines = lines[starts[0]:]
    lines[0] = header.sub("", lines[0]).strip()
    def body(segment):
        end = next((i for i,x in enumerate(segment) if re.match(r"^\(\s*1\s*\)", x)
                    and not re.search(r"のうち|から一つ|の中から", x)), len(segment))
        return " ".join(x for x in segment[:end] if x and not
                        re.match(r"^[-–―ー−－]\s*\d+\s*[-–―ー−－]|^\d{3,}[A-Z]|^©", x))
    prompts = []
    if len(row["parts"]) > 1:
        a = [i for i,x in enumerate(lines) if re.match(r"^\(a\)", x)]
        b = [i for i,x in enumerate(lines) if re.match(r"^\(b\)", x)]
        require(a and len(b) == 1 and 0 < a[-1] < b[0], "undetermined two-part boundary")
        stem = body(lines[:a[-1]])
        prompts = [body(lines[a[-1]:b[0]]), body(lines[b[0]:])]
    else:
        stem = body(lines)
    require(len(stem) >= 12 and all(len(p) >= 10 for p in prompts), "empty/off-spec extracted text")
    return stem, prompts

def project(subject, source_dir, frames, owner_archives, official_dir):
    raw_pin, expected, corpus_pin = PROFILES[subject]
    source = collections.defaultdict(list)
    for ln in verified(source_dir/(subject+".jsonl"), raw_pin).splitlines():
        r=json.loads(ln)
        source[r["year"],r["period"],r["question_no"]].append(r)
    rows, pages = {}, {}
    for f in frames:
        if f["subject"] != subject:
            continue
        ns = f["numbers"] if "archive" in f else sorted({int(k.split(".")[0]) for k in f["slots"]})
        require(len(ns) == (f["count"] if "archive" in f else len(f["keys"])), "invalid registered frame")
        for n in map(int, ns):
            key=(f["year"],f["term"],n)
            match=source[key]
            if len(match)>1:
                # Disambiguate by the wording of the pinned registered archive; never guess a row/answer.
                pin=f.get("archive","")
                require(re.fullmatch("[a-f0-9]{64}",pin),"ambiguous occurrence without archive")
                arch=json.loads(gzip.decompress(verified(owner_archives/(pin+".gz"),pin)))
                stems=[q["stem"] for q in arch if int(q["number"]) == n]
                require(len(stems)==1,"no unique archived position")
                match=[r for r in match if r["stem"] and stems[0].endswith("　"+r["stem"])]
            require(len(match)==1,"no unique source for registered position")
            r=match[0]
            if r["stem"]:
                stem=r["stem"]; ps=[p["prompt"] for p in r["parts"] if p["prompt"]]; basis="restored-source"
            else:
                pin=r["source_pdf"]
                require("official_image_only" in r["quality_flags"] and pin in PDFS,"no pinned official question PDF")
                if pin not in pages:
                    pdf=verified(official_dir/PDFS[pin],pin)
                    text=subprocess.run(["pdftotext","-layout","-","-"],input=pdf,capture_output=True,check=True,timeout=30).stdout
                    pages[pin]=unicodedata.normalize("NFKC",text.decode()).split("\f")
                stem,ps=official(r,pages[pin]);basis="pinned-official-text-layer"
            rid=f"{subject}:{key[0]}:{key[1]}:{key[2]}"
            require(rid not in rows,"duplicate registered position")
            rows[rid]=dict(id=rid,stem=stem,prompts=ps,basis=basis)
    payload="".join(json.dumps(rows[k],ensure_ascii=False,separators=(",",":"))+"\n" for k in sorted(rows)).encode()
    require(len(rows)==expected and hashlib.sha256(payload).hexdigest()==corpus_pin,"projected count or byte pin mismatch")
    return payload

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("--source-dir",required=True,type=Path,help="restored data/past_exams directory")
    a.add_argument("--registered",required=True,type=Path,help="all31-reviewed.json; sibling owner/ contains pinned archives")
    a.add_argument("--official-dir",required=True,type=Path,help="pinned original question PDFs")
    a.add_argument("--private-out",required=True,type=Path,help="new private 0700 directory outside checkout")
    args=a.parse_args()
    out=args.private_out.resolve()
    require(not out.is_relative_to(Path(__file__).resolve().parents[1]),"refusing output inside checkout")
    frames=json.loads(verified(args.registered,REGISTRY))
    payloads={s:project(s,args.source_dir,frames,args.registered.parent/"owner",args.official_dir) for s in PROFILES}
    out.mkdir(mode=0o700,exist_ok=False)
    for s,data in payloads.items():
        with os.fdopen(os.open(out/(s+"-corpus.private.jsonl"),os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as f:
            f.write(data)
        print(s,PROFILES[s][1],PROFILES[s][2])
if __name__=="__main__":
    main()
