"""Local structure attestation of 6 specifically indexed public written papers.

This does not emit prompts, keys, drawings or PDF files. Rights, full visual
and content transcription checks, and C/D release gates are outside its scope.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import unicodedata

BASE = "https://www.shiken.or.jp/chief/upload/"
SETS = {"20260322": ("令和7年度", "下期",2025,"second"),
        "20260830": ("令和8年度", "上期",2026,"first")}
PLANS = {
    "theory": ("q01", "理論", 14, [[5,5]]*4, (17,18)),
    "power": ("q02", "電力", 14, [[5,5]]*3, ()),
    "law": ("q04", "法規", 10, [[6,7],[6,7],[7,7]], ()),
}
ANSWER = re.compile(r"問\s*(\d+)(?:\(([ab])\))?\s+([1-5])\s+(\d+)")
HEADING = re.compile(r"^[ \t]{20,23}問[ \t]*(\d+)[ \t]+(?![ \t]*及[ \t]*び)\S", re.MULTILINE)


def text(path):
    s = subprocess.check_output(["pdftotext", "-layout", str(path), "-"]).decode("utf-8")
    return unicodedata.normalize("NFKC", s).rstrip("\f")


def pin(path, stem, kind):
    data = path.read_bytes()
    if not data.startswith(b"%PDF-"):
        raise ValueError("not a PDF")
    return dict(url=BASE + stem + "_ch_third_" + kind + ".pdf",
                bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def one_set(folder, stem):
    title, term_title, year, term = SETS[stem]
    ans = folder / f"{stem}-a01.pdf"
    all_text = text(ans)
    header=all_text.replace(" ", "")
    if title not in header or term_title+"試験解答" not in header:
        raise ValueError("answer sitting identity")
    columns = [[], [], [], []]
    for line in all_text.splitlines():
        for match in ANSWER.finditer(line):
            left = match.start()
            column, offset = divmod(left, 18)
            if column >= 4 or offset not in (0,1):
                raise ValueError("unrecognized answer table layout")
            number, lane, choice, points = match.groups()
            columns[column].append((int(number), lane, int(choice), int(points)))
    for subject, col in [("theory",0),("power",1),("law",3)]:
        suffix, label, a_count, b_points, optional = PLANS[subject]
        paper = folder / f"{stem}-{suffix}.pdf"
        pages = text(paper).split("\f")
        cover=pages[0].replace(" ", "")
        if title not in cover or term_title not in cover or label not in cover:
            raise ValueError("paper sitting/subject identity")
        if bool(optional) != ("どちらか1問を選択" in "".join(pages[:3]).replace(" ", "")):
            raise ValueError("optional B instruction")
        positions = [(int(match[1]),no) for no, page in enumerate(pages[3:],4)
                     for match in HEADING.finditer(page)]
        maximum = a_count * (6 if subject=="law" else 5)
        expected = [(i+1,None,6 if subject=="law" else 5) for i in range(a_count)]
        for n, lanes in enumerate(b_points,a_count+1):
            expected.extend((n,L,p) for L,p in zip("ab",lanes,strict=True))
            maximum += sum(lanes) if n not in optional or n==optional[0] else 0
        if maximum!=100 or [n for n,_ in positions]!=list(range(1,a_count+len(b_points)+1)):
            raise ValueError(f"{stem} {subject}: paper numbering/maximum")
        if [(n,l,p) for n,l,_,p in columns[col]] != expected:
            raise ValueError(f"{stem} {subject}: answer/points layout")
        yield dict(sitting=f"{subject}:{year}:{term}",
                   question=pin(paper,stem,suffix), answer=pin(ans,stem,"a01"),
                   shape={"page_count":len(pages), "number_pages":positions,
                          "units":len(expected),"max_points":maximum,"optional_b":optional,
                          "official_points":[p for _,_,p in expected]},
                   evidence="paper identity, indexed question boundaries, answer table shape and points",
                   missing=["visual item/choices/circuit alignment","full transcription","rights","independent approval"],
                   distribution="HOLD")


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("verified_pdf_directory",type=Path)
    args=cli.parse_args()
    rows=[r for stem in SETS for r in one_set(args.verified_pdf_directory,stem)]
    print(json.dumps({"scope":"two public written sittings, three subjects; no learner payload",
                      "indexed_slots":sum(r["shape"]["units"] for r in rows),
                      "rows":rows},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
