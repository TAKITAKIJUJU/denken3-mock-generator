"""CLI for original technical fixtures and local source-cache operations."""

import argparse
import json
from pathlib import Path

from .audit import BlindResponse, fixed_definition, record_response
from .exam import ROOT, require_random_availability
from .job import generate, job_lock, run, save_json, verify_staged
from .models import Item
from .sources import CanonicalPastQuestion, SourceIndex, extract, require_distinct_paths
from .verify import verify


def main():
    parser = argparse.ArgumentParser(prog="python -m denken3")
    current_rules = json.loads((ROOT / "config/exam_rules.json").read_text())["technical_prototype"]
    current_job = ROOT / "jobs" / current_rules["id"]
    actions = parser.add_subparsers(dest="command", required=True)
    demo = actions.add_parser("demo", help="stage and run the technical prototype")
    resume = actions.add_parser("resume", help="continue from staged inputs/checkpoints")
    for cmd in (demo, resume):
        cmd.add_argument("--job", type=Path, default=current_job)
        cmd.add_argument("--output", type=Path, default=ROOT / "output")
    verify_one = actions.add_parser("verify", help="verify one staged item")
    verify_one.add_argument("item", type=Path)
    verify_one.add_argument("--record", type=Path)
    audit = actions.add_parser("audit-record", help="link a local blind response to its fixed input version")
    audit.add_argument("manifest", type=Path)
    audit.add_argument("response", type=Path)
    audit.add_argument("record", type=Path)
    audit.add_argument("--job", type=Path, default=current_job)
    source = actions.add_parser("extract", help="create a review-pending cache from a local PDF")
    source.add_argument("pdf", type=Path)
    source.add_argument("--page", type=int, required=True)
    source.add_argument("--kind", required=True, choices=("official-paper", "official-answer", "owned-material", "synthetic"))
    source.add_argument("--origin", required=True)
    source.add_argument("--cache", required=True, type=Path)
    source.add_argument("--image", type=Path)
    put = actions.add_parser("index", help="index a canonical source record")
    put.add_argument("database", type=Path)
    put.add_argument("record", type=Path)
    search = actions.add_parser("search")
    search.add_argument("database", type=Path)
    search.add_argument("term")
    search.add_argument("--subject")
    random = actions.add_parser("random-check", help="report unavailable random assembly")
    random.add_argument("--needed", type=int, default=18)
    args = parser.parse_args()

    try:
        if args.command in ("demo", "resume"):
            if args.command == "demo":
                with job_lock(args.job):
                    generate(args.job)
            value = run(args.job, args.output)
        elif args.command == "verify":
            result = verify(Item.model_validate_json(args.item.read_bytes()), current_rules)
            if args.record:
                save_json(args.record, result)
            value = {k: result[k] for k in ("status", "diagnostics", "hashes")}
            print(json.dumps(value, ensure_ascii=False, indent=2))
            return 0 if result["status"] == "audit_pending" else 1
        elif args.command == "audit-record":
            response = BlindResponse.model_validate_json(args.response.read_bytes())
            manifest = json.loads(args.manifest.read_text())
            definition = fixed_definition(manifest)
            with job_lock(args.job):
                entries, _, _, _ = verify_staged(args.job, definition["rules"])
                value = record_response(manifest, response, entries)
                save_json(args.record, value, immutable=True)
            value = {k: value[k] for k in ("id", "revision", "technical_outcome", "approval_status")}
        elif args.command == "extract":
            require_distinct_paths(args.pdf, args.image, args.cache)
            value = extract(args.pdf, page=args.page, kind=args.kind, origin=args.origin, image_path=args.image)
            save_json(args.cache, value)
            print(json.dumps({k: value[k] for k in ("status", "reason")}, ensure_ascii=False))
            return 1
        elif args.command == "random-check":
            require_random_availability(0, args.needed)
        else:
            index = SourceIndex(args.database, json.loads((ROOT / "config/topics.json").read_text()))
            if args.command == "index":
                record = CanonicalPastQuestion.model_validate_json(args.record.read_bytes())
                index.put(record)
                value = {"indexed": record.id, "identical_confirmed": record.identical_confirmed}
            else:
                value = index.search(args.term, args.subject)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{type(exc).__name__}: {exc}\n")
    print(json.dumps(value, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
