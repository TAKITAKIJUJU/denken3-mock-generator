"""Prepare and review the original fixed theory candidate set."""

import argparse
from datetime import date
import json
import os
from pathlib import Path
import sqlite3
from subprocess import TimeoutExpired

from pydantic import TypeAdapter, ValidationError

from ..audit import BlindResponse, audit_key
from ..job import save_json, write_atomic
from ..knowledge.models import Ref, Review
from ..knowledge.workflow import Registry
from ..models import ID, canonical, digest
from ..verify import verify
from .fixed import ACTIVE_REVISION, prepare, rules_for
from .release import Release, deliver, load_items, signing_statement


def intake(directory, responses):
    """Read independent responses against the private map without promoting approvals."""
    if not responses or len(responses) > 18:
        raise ValueError("audit intake requires 1 to 18 responses")
    workspace = json.loads((directory / "review-workspace.json").read_text())
    expected = {entry["question"]: entry for entry in workspace["inputs"]}
    items = load_items(directory)
    reports = {}
    for response in responses:
        entry = expected.get(response.question)
        if entry is None or response.audit_input_hash != entry["audit_sha256"] or response.question in reports:
            raise ValueError("unexpected, duplicate or mismatched audit response")
        item = items[entry["item"]]
        live = verify(item, rules_for(workspace["summary"]["revision"]).model_dump())
        if (entry["input_sha256"] != digest(item.model_dump(mode="json")) or
                live["status"] != "audit_pending" or audit_key(live["hashes"]) != entry["audit_sha256"]):
            raise ValueError("staged problem differs from its blind-review version")
        correct = [next(index for index, choice in enumerate(part.choices, 1) if choice.id == part.answer)
                   for part in item.parts]
        agrees = correct == response.independent_answer and not response.defects and response.confidence != "low"
        reports[response.question] = {
            "input_sha256": entry["input_sha256"], "status": "agrees" if agrees else "review-required",
            "response": response.model_dump(mode="json"),
        }
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    generate = commands.add_parser("prepare")
    generate.add_argument("directory", type=Path)
    generate.add_argument("--catalog", type=Path)
    generate.add_argument("--registry", type=Path)
    generate.add_argument("--seed", type=int, default=20250831)
    generate.add_argument("--revision", type=int, default=ACTIVE_REVISION)
    generate.add_argument("--day", type=date.fromisoformat, default=date.today())
    audit = commands.add_parser("audit")
    audit.add_argument("directory", type=Path)
    audit.add_argument("responses", type=Path)
    audit.add_argument("receipt", type=Path)
    for command in ("signing-statement", "release"):
        sub = commands.add_parser(command)
        sub.add_argument("directory", type=Path)
        sub.add_argument("--catalog", type=Path, required=True)
        sub.add_argument("--registry", type=Path, required=True)
        sub.add_argument("record", type=Path)
        sub.add_argument("output", type=Path)
        if command == "signing-statement":
            sub.add_argument("--teaching-review", required=True, type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == "prepare":
            result = prepare(args.directory, seed=args.seed, catalog=args.catalog,
                             registry_path=args.registry, revision=args.revision, day=args.day)
        elif args.action == "audit":
            responses = TypeAdapter(list[BlindResponse]).validate_json(args.responses.read_bytes())
            reports = intake(args.directory, responses)
            save_json(args.receipt, reports, immutable=True)
            result = {"received": len(reports), "recheck": sum(row["status"] != "agrees" for row in reports.values()),
                      "status": "independent-responses-recorded"}
        else:
            registry = Registry(args.registry, catalog=args.catalog)
            items = load_items(args.directory)
            if args.action == "signing-statement":
                refs = TypeAdapter(dict[ID, Ref]).validate_json(args.record.read_bytes())
                statement = signing_statement(registry, items, refs,
                                              Review.model_validate_json(args.teaching_review.read_bytes()))
                write_atomic(args.output, canonical(statement), immutable=True)
                result = {"status": "statement-ready"}
            else:
                result = deliver(registry, items, Release.model_validate_json(args.record.read_bytes()), args.output)
    except (ValueError, OSError, sqlite3.Error, TimeoutExpired) as exc:
        message = (exc.errors(include_input=False, include_context=False, include_url=False)
                   if isinstance(exc, ValidationError) else str(exc))
        parser.exit(1, f"{type(exc).__name__}: {message}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
