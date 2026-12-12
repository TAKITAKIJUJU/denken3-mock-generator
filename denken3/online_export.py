"""Export the sealed personal bank as private content-addressed R2 objects."""

import argparse
import os
from hashlib import sha256
from pathlib import Path

from .job import write_atomic
from .models import canonical
from .personal_intake import read_json
from .personal_practice import Course
from .personal_web import _page
from .practice_assembly import LABELS
from .practice_cli import open_bank
from .practice_teaching import TeachingEdition


def export(bank, out, edition=None):
    def put(data):
        key = sha256(data).hexdigest()
        write_atomic(out / "objects" / key, data, immutable=True)
        return key

    members = {}
    for key, member in bank.members.items():
        q = member.question
        if edition:
            q, = edition.apply(Course("", "", 1, (q,))).questions
        members[key] = {"object": put(canonical(q)), "id": member.id, "family": member.family}

    courses = []
    for i, course in enumerate(bank.courses):
        view, _ = course.view(shuffle=False)
        listed = sum(len(q["parts"]) for q in view["questions"])
        excluded = sum(len(course.questions[j]["parts"]) for j in course.optional[1:])
        courses.append({
            "label": course.label, "note": course.note, "seconds": course.seconds,
            "maximum": course.maximum, "count": len(course.questions), "listed": listed,
            "graded": listed - excluded, "optional": len(course.optional),
            "choices": list(course.optional), "keys": list(bank.fixed[i]), "shuffled": course.shuffled,
        })
    catalog = put(canonical({
        "schema": 1, "members": members, "courses": courses,
        "drills": {s: {"label": LABELS[s], "keys": sorted(pool)} for s, pool in bank.drills.items() if pool},
        "enemies": sorted(sorted(pair) for pair in bank.enemies),
    }))
    write_shell(out)
    write_atomic(out / "catalog.sha256", (catalog + "\n").encode())
    return catalog


def write_shell(out):
    html, policy = _page(public_online=True)
    write_atomic(out / "index.html", html)
    write_atomic(out / "csp.txt", policy.encode())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bank", type=Path, nargs="?")
    parser.add_argument("output", type=Path)
    parser.add_argument("--teaching", type=Path)
    parser.add_argument("--shell-only", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    if args.shell_only:
        if args.bank or args.teaching:
            parser.error("--shell-only takes only an output directory")
        write_shell(args.output)
        return
    if not args.bank:
        parser.error("a sealed bank is required unless --shell-only is set")
    bank = open_bank(args.bank, args.bank / "seal.json")
    edition = None
    if args.teaching:
        edition = TeachingEdition(read_json(args.teaching / "teaching.json"),
                                  (args.teaching / "teaching.sha256").read_text().strip(), bank.courses)
    print(export(bank, args.output, edition))


if __name__ == "__main__":
    main()
