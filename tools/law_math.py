"""Bind the owner's rendered dictionary to immutable past-paper reviews."""
import gzip
import hashlib
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

PIN = "3e52dbf128036b584179f9f6206cec35854dfce44fdccfddc3ebcdd500d602fa"
MARK = "<small>数式データ未収録（元の解説も参照）</small>"


def dictionary(root):
    raw = gzip.decompress((root/"law_rendered_math.json.gz").read_bytes())
    if hashlib.sha256(raw).hexdigest() != PIN:
        raise ValueError("dictionary digest")
    data = json.loads(raw)
    if len(data) != 1862:
        raise ValueError("dictionary size")
    return data


def resolve(block, data):
    m = re.fullmatch(r'<div class="math-display" data-m="(\d+)"></div>', block)
    if not m or int(m[1]) >= len(data):
        raise ValueError("invalid formula reference")
    html = data[int(m[1])]["html"]
    nodes = ET.fromstring("<root>"+html+"</root>")
    if not len(nodes) or any(n.tag != "{http://www.w3.org/1998/Math/MathML}math" for n in nodes):
        raise ValueError("not MathML")
    return html


def patch(root):
    data = dictionary(root)
    source = json.load(gzip.open(root/"law_explanations.json.gz"))
    records = json.loads((root/"papers.json").read_text())
    lookup = {}
    for item in source["problems"]:
        for e, n, term, q in re.findall(r"([HR])(\d+)([上下]?)-[AB](\d+)", item["year"] or ""):
            key = (int(n)+(1988 if e=="H" else 2018), {"上":"first","下":"second","":"annual"}[term], str(int(q)))
            lookup.setdefault(key, {})[item["id"]] = item
    total = 0
    for record in records:
        if record["subject"] != "law":
            continue
        raw = (root/"owner"/(record["archive"]+".gz")).read_bytes()
        if hashlib.sha256(raw).hexdigest() != record["archive"]:
            raise ValueError("edition mismatch")
        formulas = []
        for row in json.loads(gzip.decompress(raw)):
            for j, part in enumerate(row["parts"]):
                if not part["imported"]:
                    continue
                item, = lookup[record["year"],record["term"],row["number"]].values()
                p = item["subquestions"][j]
                if not p["allowed"] or p.get("hold") or p["key"] != part["correct"]:
                    raise ValueError("key mismatch")
                blocks = [source["common_blocks"][i] for group in ("B","A")
                          for step in p["tabs"][group] for i in step["block_ids"]]
                values = [resolve(b["content"], data) for b in blocks if b["kind"]=="math"]
                if len(values) != part["imported"][0].count(MARK):
                    raise ValueError("formula count")
                formulas.extend(values)
        if formulas:
            record["renderedMath"] = formulas
            total += len(formulas)
    if total != 239:
        raise ValueError(total)
    (root/"resolved.json").write_text(json.dumps(records,ensure_ascii=False))
    print(total)


if __name__ == "__main__":
    patch(Path(sys.argv[1]))
