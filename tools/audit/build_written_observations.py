"""Join identifier-only written-paper observations. Never issue a verified profile."""
import argparse
import collections
import csv
import json
from pathlib import Path

def table(path, delimiter=","):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f,delimiter=delimiter))

def key(r):
    return r["sitting"],r["subject"],int(r["question"])

def official_key(r):
    return (f"R{int(r['exam_year'])-2018}-{1 if r['term']=='first' else 2}",
            r["subject"],int(r["question_id"]))

def unique(rows, getkey):
    out={}
    for r in rows:
        k=getkey(r)
        if k in out: raise ValueError(f"duplicate: {k}")
        out[k]=r
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path,help="evidence folder containing official, research and brionac")
    p.add_argument("out",type=Path)
    a=p.parse_args()
    root=a.root
    official=unique(table(root/"official/official_slots.tsv","\t"),official_key)
    source=unique(table(root/"brionac/source_question_observations.csv"),key)
    titles=unique(table(root/"brionac/topic_ledger.csv"),key)
    authors=unique(table(root/"brionac/topic_author_index.csv"),key)
    official_index={(r["year"],r["term"],r["subject"]):r for r in
        json.loads((root/"official/index_evidence.json").read_text())}
    prior={}
    for subject in ("theory","power","law"):
        path=root/f"research/{subject}_topics.csv"
        if path.exists():
            prior.update(unique(table(path),lambda r:(f"R{int(r['year'])-2018}-{1 if r['term']=='first' else 2}",subject,int(r["question"]))))
    checks=unique(table(root/"research/den1_official_spot_checks.csv"),
        lambda r:(r["target"],r["subject"],int(r["question"])))
    by_round=collections.defaultdict(list)
    positions=collections.defaultdict(collections.Counter)
    items=[]
    for k, row in sorted(official.items()):
        repeat=source.get(k,{})
        title=titles.get(k,{})
        primary=prior.get(k,{})
        author=authors.get(k,{})
        pub_section=title.get("section_as_published_by_source")
        if pub_section and pub_section!=row["section"]:
            title={} # mismatched card cannot be treated as a match
        topic=author.get("topic_as_labeled") or title.get("coarse_topic_inferred_from_title") or "unknown"
        demand=author.get("type_as_labeled") or title.get("type_explicit_in_title") or "unknown"
        check=checks.get(k,{})
        points=int(row["points"])
        item={**row,"sitting":k[0],"category":check.get("local_classification","U"),"eligible":False,
            "primary_sample_check":check.get("verification_note"),
            "primary_sample_source_pdf":check.get("source_pdf"),
            "external_reuse_bin":repeat.get("source_bin"),"external_prior_reference":repeat.get("source_prior_reference"),
            "external_reuse_url":repeat.get("url"),"observed_topic":topic,
            "observed_demand":demand,"secondary_topics":primary.get("secondary") or None,
            "topic_evidence":"independent author taxonomy" if author else title.get("evidence"),
            "topic_url":author.get("source") or title.get("source"),
            "primary_manual_topic":primary.get("topic"),"primary_manual_demand":primary.get("demand"),
            "primary_manual_confidence":primary.get("confidence")}
        items.append(item)
        by_round[k[:2]].append(item)
        positions[(k[1],row["section"],k[2])][topic]+=1
    assert len(items)==336 and len(by_round)==21
    rounds=[]
    for (sitting,subject),rows in sorted(by_round.items()):
        section_totals=collections.defaultdict(lambda:collections.defaultdict(lambda:{"majors":0,"listed_points":0}))
        required=optional=0
        for row in rows:
            pts=int(row["points"])
            t=section_totals[row["section"]][row["observed_topic"]]
            t["majors"]+=1;t["listed_points"]+=pts
            if row["required_or_optional"]=="required": required+=pts
            else: optional+=pts
        per_major={"theory":18,"power":17,"law":13}[subject]
        assert sorted(int(r["question_id"]) for r in rows)==list(range(1,per_major+1))
        assert (required,optional)==((90,20) if subject=="theory" else (100,0))
        index=official_index[(rows[0]["exam_year"],rows[0]["term"],subject)]
        rounds.append({"sitting":sitting,"subject":subject,"majors":len(rows),"required_points":required,
           "displayed_optional_points":optional,"scoring_maximum":100,
           "legal_reference_day":None,"legal_reference_status":"not independently established" if subject=="law" else "not applicable",
           "distribution_verified":False,
           "classifications_confirmed_in_spot_checks":dict(collections.Counter(r["category"] for r in rows if r["category"]!="U")),
           "demand_evidence_histogram":dict(collections.Counter(r["observed_demand"] for r in rows)),
           "topic_by_section_observations":section_totals,"official_source":index["official_question_pdf_url"]})
    a.out.mkdir(exist_ok=True)
    with (a.out/"問別照合台帳.csv").open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=items[0]);w.writeheader();w.writerows(items)
    docs={"schema":"empirical-written-observations-v1","state":"HOLD","approved_profiles":[],
       "reason":"Primary scoring structure verified; reuse, skill and topical joint labels and candidate admission incomplete.",
       "rounds":rounds,"topic_by_position_observations":[{"subject":s,"section":a,"position":i,"topics":v}
       for (s,a,i),v in sorted(positions.items())]}
    (a.out/"筆記観測とプロファイル.json").write_text(json.dumps(docs,ensure_ascii=False,indent=2)+"\n")
    print(f"Validated {len(items)} official slots / {len(rounds)} sittings; no approved generation profile.")

if __name__=="__main__":
    main()
