"""Offline, held real-law D recipe: choose the sole compliant AC branch.

This is additional candidate supply, not an approval path. No downloading,
publication or mutation of an existing paper. The article is pinned to the
2026 exam-year snapshot; an updated response requires a separate review.
"""
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
from random import Random

from .knowledge.legal import egov_article, source_bytes
from .knowledge.logic import Bindings, Compare, Junction, Quantity, Signature, Variable, prove
from .knowledge.models import Evidence, Ref
from .law import _article_text
from .models import canonical, digest

DAY = date(2026, 4, 1)
REVISION = "409M50000400052_20230320_504M60000400096"
PIN = "fc3f322dccf59132c0267e8d9fe62d33eb62f4a8cd382cf5b9e084746f6bafe2"
SOURCE = "https://laws.e-gov.go.jp/api/2/law_data/409M50000400052?response_format=json&asof=2026-04-01"
RECIPE = "insulation-ac-site-v1"
SIG = Signature(numbers={"line": "V", "earth": "V", "resistance": "kOhm"})


def basis(data: bytes):
    evidence = Evidence(origin="egov-v2", title="電気設備に関する技術基準を定める省令",
                        sha256=PIN, url=SOURCE, retrieved_on=date(2026, 12, 14))
    revision = egov_article(evidence, Ref(id="ac-consumer", revision=1), data, "58")
    if revision.official_revision_id != REVISION or not revision.enforced_on or revision.enforced_on > DAY:
        raise ValueError("HOLD: wrong provision edition")
    body = _article_text(data, "58")
    anchors = ("電気使用場所", "開閉器又は過電流遮断器", "以上でなければならない",
               "三百ボルト以下", "百五十ボルト以下の場合〇・一メガオーム", "その他の場合〇・二メガオーム",
               "三百ボルトを超えるもの〇・四メガオーム")
    if not all(fragment in body for fragment in anchors):
        raise ValueError("HOLD: source does not support thresholds")
    return {"source": SOURCE, "sha256": PIN, "edition": REVISION, "article": "58",
            "as_of": DAY.isoformat(), "scope": "交流・使用場所・実測可能・特例なし"}


def _cmp(name, op, value):
    return Compare(op=op, left=Variable(kind="variable", name=name),
                   right=Quantity(kind="quantity", value=str(value), unit=SIG.numbers[name]))


def _and(*args):
    return Junction(op="and", arguments=list(args))


def _fits(line, earth, resistance):
    # Independent proof by requirements triggered by the measured resistance:
    # >=400 kΩ always; [200,400) needs U<=300; [100,200) also needs Ue<=150.
    if any(type(x) is not int for x in (line, earth, resistance)):
        raise ValueError("HOLD: unconfirmed units or missing facts")
    facts = Bindings(numbers=dict(line=str(line), earth=str(earth), resistance=str(resistance)))
    premises = [_cmp("line", "gt", 0), _cmp("line", "le", 600), _cmp("earth", "gt", 0),
                Compare(op="le", left=Variable(kind="variable", name="earth"),
                        right=Variable(kind="variable", name="line")), _cmp("resistance", "ge", 0)]
    claim = Junction(op="or", arguments=[
        _cmp("resistance", "ge", 400),
        _and(_cmp("resistance", "ge", 200), _cmp("line", "le", 300)),
        _and(_cmp("resistance", "ge", 100), _cmp("line", "le", 300), _cmp("earth", "le", 150)),
    ])
    result = prove(SIG, premises, claim, facts)
    limit = 400 if line > 300 else 200 if earth > 150 else 100
    expected = resistance >= limit
    if (result.truth, result.diagnostic) != (("TRUE", "entailed") if expected else ("FALSE", "refuted")):
        raise ValueError("HOLD: independent check " + result.diagnostic)
    return expected, limit


def _rows(seed):
    if type(seed) is not int or not 0 <= seed <= 2**32 - 1:
        raise ValueError("seed out of bounds")
    rand = Random(f"{RECIPE}:{seed}")
    # Use distinct circuits and overlapping value bands, even for exact 100/200 boundaries.
    pool = [(300, 150, 100), (200, 200, 200), (400, 400, 400),
            (100, 100, 100), (300, 300, 200)]
    good = rand.randrange(5)
    data = []
    for i, (u, ue, limit) in enumerate(pool):
        if i == good:
            margin = rand.choice((0, 5, 10, 20))
        else:
            wrong = {100: (70, 80, 90, 95), 200: (100, 120, 150, 195),
                     400: (100, 200, 300, 395)}
            margin = rand.choice(wrong[limit]) - limit
        data.append((u, ue, limit + margin))
    rand.shuffle(data)
    return data


def generate(data: bytes, seed: int):
    pin = basis(data)
    options, reasons, matches = [], [], []
    for idx, (u, ue, value) in enumerate(_rows(seed), 1):
        ok, floor = _fits(u, ue, value)
        if ok:
            matches.append(idx)
        options.append(f"{u} V ／ {ue} V ／ {value} kΩ")
        why = ("使用電圧が300 Vを超える" if u > 300 else
               f"使用電圧が300 V以下で対地電圧が150 V{'以下' if ue <= 150 else 'を超える'}")
        relation = "＝" if value == floor else "＞" if ok else "＜"
        reasons.append(f"{why}ため、{floor} kΩ以上必要。{value} {relation} {floor} なので"
                       + ("適合。" if ok else "不足。"))
    if len(matches) != 1 or len(set(options)) != 5:
        raise ValueError("HOLD: no unique choice")
    paper = {"stem": "工場の電気使用場所で、開閉器で区切った五つの独立した交流低圧電路を調べた。"
             "各組は使用電圧、対地電圧、電線相互間及び電路と大地との間で測った絶縁抵抗の最小値の順である。"
             "測定誤差や特例は考えず、電気設備技術基準第58条の表を満たすものを一つ選べ。",
             "options": options, "as_of": pin["as_of"]}
    review = {"choice": matches[0], "rationale": reasons, "basis": pin,
              "steps": "表の単位はMΩ。1 MΩ＝1000 kΩなので、0.1、0.2、0.4を100、200、400に直す。"
              "先に使用電圧で分け、300 V以下のときだけ対地電圧を見る。下限と同じ値は適合する。"}
    return {"recipe": RECIPE, "seed": seed, "paper": paper, "paper_sha256": digest(paper),
            "review": review, "review_sha256": digest(review), "release": "HOLD",
            "formal_rights": "not_granted", "formal_specialist": "not_granted"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("seed", type=int)
    args = parser.parse_args()
    print(canonical(generate(source_bytes(args.snapshot), args.seed)).decode())
