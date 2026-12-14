"""Review six private released-format candidates without printing answers."""
import argparse
from collections import Counter
from pathlib import Path
from unicodedata import normalize

from denken3.display_choices import inspect_choices
from denken3.draft_intake import _no_keys, _read, _rules, prepare


def audit(subject, mode, bp, rp):
    blind, body_hash = _read(bp)
    review, review_hash = _read(rp)
    mode = mode.upper()
    _no_keys(blind)
    rules = _rules(subject)
    slots = rules["slots"]
    shape_length = len(slots)
    if mode == "D":
        assert blind["subject"] == subject
        prepare(bp, rp)
        questions = blind["questions"]
        units = review["units"]
        id_ = blind["id"] + "-v" + str(blind["version"])
    else:
        assert mode == "C" and blind["mode"] == "C"
        assert review["prekey_sha256"] == body_hash
        assert blind["version"] == review["version"]
        assert blind["max_score"] == 100
        assert blind["minutes"] == rules["profile"]["minutes"]
        questions = blind["items"]
        assert len(review["items"]) == shape_length
        id_ = blind["version"]
    assert len(questions) == shape_length
    kinds, orders, errors, warnings = Counter(), Counter(), Counter(), Counter()
    choices_all, paths = [], {}
    long_n, long_correct = 0, 0
    for i, (q, slot) in enumerate(zip(questions, slots, strict=True)):
        number = i+1
        assert q["number"] == number and len(q["parts"]) == len(slot["points"])
        figure = q.get("figure") or " ".join(q.get("figures", []))
        for j, (p, points) in enumerate(zip(q["parts"], slot["points"], strict=True)):
            assert p["points"] == points
            if mode == "D":
                lane = "" if len(q["parts"]) == 1 else "ab"[j]
                r = units[str(number)+lane]
                reasons = r["rationale"]
            else:
                rq = review["items"][i]
                assert q["id"] == rq["id"] and len(rq["parts"]) == len(q["parts"])
                r = rq["parts"][j]
                assert r["id"] == p["id"]
                reasons = r["by_choice"]
            choice = r["choice"]
            labels = p["options"]
            assert type(choice) is int and 1<=choice<=5 and len(labels)==len(reasons)==5
            assert all(isinstance(s,str) and s.strip() for s in labels+reasons)
            report=inspect_choices(labels,mode=mode,correct=choice,figure=figure)
            kinds[report["kind"]]+=1
            if report["kind"] == "numeric":
                orders[report["order"]]+=1
            errors.update(report["errors"])
            warnings.update(report["warnings"])
            if report["kind"] == "text":
                lens=[len(normalize("NFC",x).strip()) for x in labels]
                longest=max(lens)
                long_n+=1
                long_correct+=int(lens.count(longest)==1 and lens[choice-1]==longest)
            choices_all.append((number,slot["group"],choice,points))
    optional = sorted({n for n, group, _, _ in choices_all if group})
    for n in optional or [None]:
        path=[(v,p) for number, group, v, p in choices_all if not group or number==n]
        assert sum(p for _,p in path)==100
        paths[str(n)]={"fields":len(path),"position_count":dict(Counter(v for v,_ in path))}
    return {"subject":subject,"mode":mode,"version":id_,"paper_sha256":body_hash,"review_sha256":review_hash,
            "majors":len(questions),"fields":len(choices_all),"option_shape_categories":dict(kinds),
            "pure_numeric_orders":dict(orders),"errors":dict(errors),"warnings":dict(warnings),
            "text_like":long_n,"uniquely_longest_correct":long_correct,"scoreable_paths":paths,
            "release":"HOLD"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pair",action="append",nargs=4,required=True,metavar=("SUBJECT","MODE","PAPER","REVIEW"))
    args = parser.parse_args()
    rows=[audit(subject,mode,Path(bp),Path(rp)) for subject,mode,bp,rp in args.pair]
    import json
    print(json.dumps({"scope":"structure, visible labels, scoring routes and linkage; not solution or rights review",
                      "papers":rows},ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
