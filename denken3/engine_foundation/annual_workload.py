"""Read-only structural screen for 年度別過去問改変模試. Never a supply/approval gate.

The primary paper and the variation are described separately, at the same
question position. A partial profile may disprove equivalence; it cannot prove
equivalence. No answer text, difficulty score or estimated solve time is used.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import re


def digest(obj):
    return sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()).hexdigest()


# Each part's independently assessed minimal reasoning path, not length of its explanation.
AXES = ("response", "principles", "operations", "representations", "dependency",
        "cases", "arithmetic", "scaffolding")
LEVEL = re.compile(r"[a-z][a-z0-9_-]{0,79}\Z")
UNREVIEWED = {"unknown","unreviewed","unmeasured","pending","unset","unspecified","hold","na","tbd","missing","uncertain","unclear","unverified"}
NONEMPTY = {"response","principles","operations","arithmetic","scaffolding"}
SHA = re.compile(r"[0-9a-f]{64}\Z")


@dataclass(frozen=True)
class Result:
    status: str
    reasons: tuple
    empirical_difficulty: str = "UNMEASURED"


def assess_pair(source, variant, *, source_sha, variant_sha, position):
    """Inputs are trusted-review profiles, not generator self-reports.

    Each sha is the observed digest of the pinned source PDF / specific variant
    item, not a checksum computed from the annotation. Outside this read-only
    tool, no decision may depend on passing this structural comparison.
    """
    reasons, gaps = [], []
    for side, profile, observed in (("source", source, source_sha), ("variant", variant, variant_sha)):
        if (not isinstance(profile, dict) or not isinstance(observed, str) or not SHA.fullmatch(observed)
                or profile.get("sha") != observed or profile.get("position") != position
                or not isinstance(position, str) or not position.strip()):
            return Result("HOLD", (side + ":evidence-mismatch",))
        parts = profile.get("parts")
        if not isinstance(parts, list) or not parts or not all(isinstance(p, dict) for p in parts):
            return Result("HOLD", (side + ":missing-parts",))
    if len(source["parts"]) != len(variant["parts"]):
        return Result("HOLD", ("part-count-drift",))
    for i, (a,b) in enumerate(zip(source["parts"], variant["parts"]), 1):
        for key in AXES:
            av, bv = a.get(key), b.get(key)
            # Ordered vectors; ['none'] may express observed absence, never an empty list.
            def present(v):
                return (isinstance(v, list) and bool(v) and
                        all(isinstance(t,str) and LEVEL.fullmatch(t) and t not in UNREVIEWED
                            and (t != "none" or (key not in NONEMPTY and len(v)==1)) for t in v))
            if not present(av) or not present(bv):
                gaps.append(f"{i}:{key}")
            elif av != bv:
                reasons.append(f"{i}:{key}-drift")
    if reasons:
        return Result("HOLD", tuple(reasons))
    if gaps:
        return Result("REVIEW", tuple(gaps))
    return Result("STRUCTURE_MATCH", ())


def assess_set(results, *, required_positions):
    """Explicit full frame: partial sets, extra/missing slots or nonmatches are held."""
    required = list(required_positions)
    if not required or len(set(required)) != len(required) or set(required) != set(results):
        return "HOLD"
    return ("STRUCTURE_MATCH" if all(isinstance(r,Result) and r.status=="STRUCTURE_MATCH"
                                     for r in results.values()) else "HOLD")


def audit_archive(sets, reviews, *, paper_bytes):
    """Check separately supplied primary paper bytes and already-approved package.

    Caller pins the archive and private review manifest before decoding them.
    Reviews describe the actual source and variant independently, and must have
    the correct content digests. Missing annotations never default to equivalence.
    """
    from collections import Counter
    result = {}
    if not reviews or set(paper_bytes) != set(reviews):
        raise ValueError("HOLD: primary paper inventory mismatch")
    for sitting, config in reviews.items():
        group = [s for s in sets if s["approval"]["sitting"] == sitting]
        if len(group) != 1:
            raise ValueError("HOLD: ambiguous or absent sitting")
        approval, pkg = group[0]["approval"], group[0]["pkg"]
        pin = sha256(paper_bytes[sitting]).hexdigest()
        if (approval["paperSha"] != pin or config["paper_sha"] != pin
                or approval["packageSha"] != digest(pkg) or approval["state"] != "active"
                or approval.get("policy") != "personal_study_approved" or "C" not in approval["uses"]):
            raise ValueError("HOLD: paper or approved annual package mismatch")
        needed = config["positions"]
        if (not needed or len(set(needed)) != len(needed)
                or any(type(n) != int or n < 1 for n in needed)):
            raise ValueError("HOLD: invalid official positions")
        rules = pkg.get("rules", {})
        if rules.get("sitting") != sitting:
            raise ValueError("HOLD: wrong pinned frame")
        slots = rules.get("slots", [])
        if [int(slot["number"]) for slot in slots] != needed:
            raise ValueError("HOLD: order or positions differ from pinned frame")
        points = {int(slot["number"]): slot["points"] for slot in slots}
        rows, details = {}, {}
        for item in pkg["items"]:
            number = int(item["row"]["number"])
            if item["sitting"] != sitting or item["source_paper"] != pin or number in rows:
                raise ValueError("HOLD: missing or ambiguous source binding")
            if [part.get("points") for part in item["row"]["parts"]] != points.get(number):
                raise ValueError("HOLD: part count or scoring differs from pinned frame")
            rows[number] = item
        if set(rows) != set(needed) or set(config["annotations"]) - {str(n) for n in needed}:
            raise ValueError("HOLD: positions differ from source frame")
        for n in needed:
            coordinate = f"{sitting}:{n}"
            notes = config["annotations"].get(str(n), {})
            # Variant annotation part count must also describe the material actually present.
            if len(notes.get("variant", {}).get("parts", [])) != len(rows[n]["row"]["parts"]):
                details[coordinate] = Result("HOLD", ("missing-variant-part-review",))
            else:
                details[coordinate] = assess_pair(notes.get("source"), notes.get("variant"),
                    source_sha=pin,variant_sha=digest(rows[n]),position=coordinate)
        result[sitting] = dict(status=assess_set(details, required_positions=[f"{sitting}:{n}" for n in needed]),
            counts=dict(Counter(v.status for v in details.values())),
            items={k:{"status":v.status,"reasons":v.reasons} for k,v in details.items()},
            empirical_difficulty="UNMEASURED")
    return result


def main(argv=None):
    import argparse
    from pathlib import Path
    from zipfile import ZipFile
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("archive","archive-sha","profiles","profiles-sha"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--paper",action="append",required=True,metavar="SITTING=PRIMARY_PDF")
    args=parser.parse_args(argv)
    for name,expected in ((args.archive,args.archive_sha),(args.profiles,args.profiles_sha)):
        if sha256(Path(name).read_bytes()).hexdigest()!=expected:
            raise ValueError("HOLD: detached pin mismatch")
    with ZipFile(args.archive) as z:
        if z.namelist().count("sets/sets.json")!=1:
            raise ValueError("HOLD: ambiguous annual archive")
        sets=json.loads(z.read("sets/sets.json"))
    files={}
    for entry in args.paper:
        sitting,path=entry.split("=",1)
        if sitting in files: raise ValueError("HOLD: duplicate primary paper")
        files[sitting]=Path(path).read_bytes()
    print(json.dumps(audit_archive(sets,json.loads(Path(args.profiles).read_bytes()),paper_bytes=files),
                     ensure_ascii=False,sort_keys=True,indent=2))


if __name__=="__main__":
    main()
