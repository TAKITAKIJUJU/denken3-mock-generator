"""Build and operate the sealed personal inventory without an AI API."""

import argparse
from itertools import combinations
import json
import os
from pathlib import Path
from secrets import randbits

from .models import canonical, digest
from .personal_build import build
from .personal_intake import read_json
from .personal_web import offline_page
from .practice_assembly import LABELS, PracticeBank
from .practice_state import PracticeJournal, read_seal


def open_bank(directory, seal):
    inventory_seal, allowlist_seal = read_seal(seal)
    return PracticeBank(read_json(directory / "allowlist.json"), allowlist_seal,
                        read_json(directory / "inventory.json"), inventory_seal)


def _private(path):
    if ".catalog-data" not in path.resolve().parts:
        raise ValueError("choose an output below .catalog-data")
    return path


def _teaching_ledger(before, after):
    changes = {"added": 0, "expanded": 0, "missing": 0, "existing": 0}
    rows = []
    for old, new in zip(before["courses"], after["courses"], strict=True):
        for a, b in zip(old["questions"], new["questions"], strict=True):
            if any(a[k] != b[k] for k in a if k != "parts"):
                raise ValueError("frozen question data differs")
            for number, (pa, pb) in enumerate(zip(a["parts"], b["parts"], strict=True), 1):
                if any(pa[k] != pb[k] for k in pa if k not in {"lines", "rationales", "formula"}):
                    raise ValueError("frozen answer or scoring data differs")
                current = {k: pb[k] for k in ("lines", "rationales", "formula")}
                if not pb["lines"]:
                    state = "missing"
                elif not pa["lines"]:
                    state = "added"
                else:
                    state = "expanded" if any(pa[k] != v for k,v in current.items()) else "existing"
                changes[state] += 1
                rows.append({"input": a["proof"]["digest"], "part": number, "edition": 2 if state in {"added", "expanded"} else 1,
                             "status": state, "sha256": digest(current)})
    return changes, rows


def prepare(args):
    out = _private(args.output)
    previous = read_json(args.baseline / "allowlist.json")
    legacy_seal = (args.baseline / "seal.txt").read_text().strip()
    if digest(previous) != legacy_seal:
        raise ValueError("baseline seal differs")
    members = {}
    doc, seal, report = build(args.private_root, args.verified_extract, catalog=args.catalog,
                              teaching=True, inventory=members)
    counts, ledger = _teaching_ledger(previous, doc)
    inventory = {"schema": "practice-inventory-v1", "allowlist": seal, "members": members, "enemies": []}
    inventory_seal = digest(inventory)
    bank = PracticeBank(doc, seal, inventory, inventory_seal)
    out.mkdir(mode=0o700)
    (out / "allowlist.json").write_bytes(canonical(doc))
    (out / "inventory.json").write_bytes(canonical(inventory))
    (out / "seal.json").write_bytes(canonical({"allowlist": seal, "inventory": inventory_seal}))
    (out / "personal-practice-r2.html").write_bytes(offline_page(
        bank.courses, seal, history_key=legacy_seal, assembly=bank.offline_index()))
    (out / "teaching-ledger.json").write_bytes(canonical(ledger))
    (out / "intake-summary.json").write_bytes(canonical(report | {"teaching": counts}))
    return report | {"teaching": counts}


def inspect(bank, *, size=4):
    report = {}
    for subject, keys in bank.drills.items():
        count = min(size, len(keys))
        compatible = [frozenset(c) for c in combinations(keys, count) if c and bank._compatible(c)]
        separated = []
        for current in compatible:
            if all(len(current & old) / len(current | old) <= .7 for old in separated):
                separated.append(current)
            if len(separated) == 30:
                break
        report[subject] = {"drill_families": len({bank.members[k].family for k in keys}),
                           "drill_set_size": count, "drill_sets": len(compatible),
                           "drill_separated_sets": len(separated),
                           "drill_separated_max_jaccard": max((
                               len(x & y) / len(x | y) for x, y in combinations(separated, 2)), default=None),
                           "full_paper": bank.full_pattern_status(subject)}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    creation = sub.add_parser("prepare")
    for name in ("catalog", "private_root", "verified_extract", "baseline", "output"):
        creation.add_argument(name, type=Path)
    for name in ("inspect", "assemble", "replay"):
        command = sub.add_parser(name)
        command.add_argument("bank", type=Path)
        command.add_argument("seal", type=Path)
        if name == "replay":
            command.add_argument("plan", type=Path)
        if name != "assemble":
            continue
        command.add_argument("subject", choices=LABELS)
        command.add_argument("mode", choices=("fixed", "shuffle", "random", "unseen"))
        command.add_argument("output", type=Path)
        command.add_argument("--seed", type=int)
        command.add_argument("--size", type=int, default=4)
        command.add_argument("--topic")
        command.add_argument("--level", choices=("foundation-standard", "standard-applied"))
        command.add_argument("--history", type=Path, help="private exported exposure ledger")
    export = sub.add_parser("exposure")
    export.add_argument("journal", type=Path)
    export.add_argument("output", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.command == "prepare":
            report = prepare(args)
        elif args.command == "exposure":
            if not args.journal.is_file():
                raise ValueError("missing persistent practice journal")
            journal = PracticeJournal(args.journal)
            with journal.transaction() as db:
                data = journal.exposures(db)
            with _private(args.output).open("xb") as handle:
                handle.write(canonical(data))
            report = {k: len(v) for k, v in data.items()}
        else:
            bank = open_bank(args.bank, args.seal)
            if args.command == "inspect":
                report = inspect(bank)
            else:
                if args.command == "assemble":
                    seed = args.seed if args.seed is not None else randbits(64)
                    if args.mode in {"fixed", "shuffle"}:
                        plan = bank.fixed_plan(bank.course_index(args.subject, shuffled=args.mode == "shuffle"), seed)
                    else:
                        known = read_json(args.history) if args.history else {"ids": [], "families": []}
                        plan = bank.assemble(args.subject, args.mode, seed=seed, size=args.size,
                                             seen_ids=known["ids"], seen_families=known["families"],
                                             topic=args.topic, level=args.level)
                    with _private(args.output).open("xb") as handle:
                        handle.write(canonical(plan))
                else:
                    plan = read_json(args.plan)
                if plan["keys"]:
                    course = bank.course(plan)
                    report = {"state": "ready", "questions": len(course.questions), "maximum": course.maximum,
                              "seconds": course.seconds, "plan_sha256": digest(plan),
                              "shortage": plan["requested"] - len(course.questions)}
                else:
                    report = {"state": "insufficient", "shortage": plan["requested"]}
    except (ValueError, OSError, TypeError, KeyError, OverflowError):
        parser.exit(2, "private practice inputs or assembly could not be verified\n")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
