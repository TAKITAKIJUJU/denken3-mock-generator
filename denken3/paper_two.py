"""Versioned second-paper compiler. Generated outputs are held for audit."""

import argparse
from collections import Counter
from itertools import combinations
import json
import os
from pathlib import Path

from .exam import ENV, VerifiedItem, answer_position_warnings, public_item
from .exam_session import THEORY, POWER
from .job import save_json, write_atomic
from .models import Item, hashes
from .subject_candidates import candidate_hash, catalog_refs, generate, verify_candidate
from .theory import generate as theory
from .theory.source import TOPICS as THEORY_TOPICS
from .theory.similarity import compare
from .verify import verify

PAPER_ID = {subject: f"{subject}-practice-02" for subject in ("theory","power","law")}


def blueprint(subject):
    if subject == "theory":
        from .paper_two_theory import A,B,EXTRAS
        return THEORY, A+B, EXTRAS, THEORY_TOPICS
    if subject == "power":
        from .paper_two_power import A,B,FAMILIES,TOPICS
        return POWER, A+B, FAMILIES, TOPICS
    if subject == "law":
        from .law_fixed import PROFILE
        from .paper_two_law import A,B,FAMILIES,TOPICS
        return PROFILE, A+B, FAMILIES, TOPICS
    raise ValueError("unsupported paper subject")


def verify_theory(item, rules):
    from .paper_two_theory import supplement
    result = verify(item,rules)
    if result["status"] != "audit_pending":
        raise ValueError("theory physical checks failed")
    if schematic := supplement(item):
        result = result | {"figure":schematic,
                           "hashes":hashes(item,[schematic,result["solution_figure"]],rules)}
    return VerifiedItem(item,result)


def candidates(subject, seed, official_evidence=None):
    profile, order, families, topics = blueprint(subject)
    slots = tuple(zip(order, (*((p,) for p in profile.a), *profile.required_b, *profile.optional_b), strict=True))
    rules = profile.model_dump(mode="json") | {"id": PAPER_ID[subject], "campaign": 2}
    if subject == "law":
        if not official_evidence:
            raise ValueError("historical law evidence required")
        rules |= {"official_basis_date": None, "source_lookup_date": str(profile.session),
                  "evidence": official_evidence}
    boundary = len(order)-len(profile.optional_b)
    for attempt in range(64):
        entries = {}
        for index, (name, points) in enumerate(slots):
            item_seed = (seed + 17*index + 97*attempt) % 2**32
            if name in families:
                family = families[name]
                item = generate(subject,name,family,item_seed,points)
                entry = verify_candidate(item,family,points,rules)
            elif subject == "theory":
                item = theory.generate(name,item_seed,revision=4)
                entry = verify_theory(item,rules)
            else:
                raise ValueError("missing second-paper family")
            if tuple(p.points for p in item.parts) != points or item.section != ("A" if index < len(profile.a) else "B"):
                raise ValueError("official allocation differs")
            entries[name] = entry
        editorial = ({"mandatory":list(order[:boundary]),"select_one":list(order[boundary:])}
                     if profile.optional_b else {"mandatory":list(order[:-1]),"select_one":[order[-1]]})
        if not answer_position_warnings(editorial,entries):
            break
    else:
        raise ValueError("second-paper editorial limit reached")
    mandatory = order[:boundary]
    routes = [(*mandatory, b) for b in order[boundary:]] if profile.optional_b else [mandatory]
    if any(sum(p.points for n in route for p in entries[n].item.parts) != profile.maximum for route in routes):
        raise ValueError("invalid scoring route")
    if any(compare(a.item,b.item)["class"] in {"exact","variant"} for a,b in combinations(entries.values(),2)):
        raise ValueError("intra-paper duplicate")
    return rules, entries, topics, attempt


def projection(entries, rules):
    view = []
    for n,entry in enumerate(entries.values(),1):
        question = public_item(entry) | {"number":f"Q{n}","hash":candidate_hash(entry,rules)}
        for shown,part in zip(question["parts"],entry.item.parts,strict=True):
            shown["prompt"] += f"（{part.points}点）"
        view.append(question)
    if len({q["hash"] for q in view}) != len(view):
        raise ValueError("repeated audit hash")
    return view, ENV.get_template("blind.html.j2").render(questions=view)


def prepare(directory, subject, seed, catalog, previous, *, legal=None):
    evidence = None
    if subject == "law":
        from .paper_two_law import verify_evidence
        evidence = verify_evidence(legal)
    rules, entries, topics, retries = candidates(subject,seed,evidence)
    prior = [Item.model_validate_json(path.read_bytes()) for path in sorted((previous/"staged").glob("*.json"))]
    if len(prior) != {"theory":18,"power":17,"law":13}[subject] or any(p.subject!=subject for p in prior):
        raise ValueError("first-paper comparison set is incomplete")
    comparisons = Counter(compare(entry.item, p)["class"] for entry in entries.values() for p in prior)
    if comparisons["exact"] or comparisons["variant"]:
        raise ValueError("first-paper family or near-identical structure repeated")
    leads = catalog_refs(catalog,subject,topics,entries,observed_a_floor=2008 if subject=="law" else None)
    view, blind = projection(entries, rules)
    summary = {"status":"hold","subject":subject,"seed":seed,"questions":len(entries),
               "targets":sum(len(e.item.parts) for e in entries.values()),
               "editorial_retries":retries,"within_first_paper_pairs":comparisons,
               "topics":Counter(e.item.topic for e in entries.values()),
               "kinds":Counter(e.item.kind for e in entries.values()),
               "figures":sum(bool(e.result["figure"]) for e in entries.values())}
    for name,entry in entries.items():
        save_json(directory/"staged"/f"{name}.json",entry.item.model_dump(mode="json"),immutable=True)
    save_json(directory/"workspace.json",{"summary":summary,"rules":rules,"leads":leads,
        "inputs":[{"question":q["number"],"id":q["id"],"hash":q["hash"]} for q in view]},immutable=True)
    write_atomic(directory/"blind.html",blind.encode(),immutable=True)
    return summary


def readback(directory, subject):
    directory = Path(directory)
    manifest = json.loads((directory/"workspace.json").read_bytes())
    summary = manifest["summary"]
    rules, entries, _, _ = candidates(subject,summary["seed"],manifest["rules"].get("evidence"))
    if rules != manifest["rules"] or summary["status"] != "hold" or summary["subject"] != subject:
        raise ValueError("candidate campaign or rules differ")
    if {(directory/"staged"/f"{name}.json") for name in entries} != set((directory/"staged").glob("*.json")):
        raise ValueError("candidate file inventory differs")
    for name, entry in entries.items():
        loaded = Item.model_validate_json((directory/"staged"/f"{name}.json").read_bytes())
        if loaded != entry.item:
            raise ValueError("candidate staged input differs")
    view,html = projection(entries,rules)
    if (html != (directory/"blind.html").read_text() or manifest["inputs"] !=
            [{"question":q["number"],"id":q["id"],"hash":q["hash"]} for q in view]):
        raise ValueError("candidate blind projection differs")
    return entries, view


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("subject",choices=list(PAPER_ID))
    for field in ("directory","catalog","previous"):
        parser.add_argument(field,type=Path)
    parser.add_argument("--legal",type=Path)
    parser.add_argument("--seed",type=int,default=20261219)
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(prepare(args.directory,args.subject,args.seed,args.catalog,args.previous,legal=args.legal),
                     ensure_ascii=False))


if __name__ == "__main__":
    main()
