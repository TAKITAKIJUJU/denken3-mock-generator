"""Private indexing CLI for structured past-exam source extracts."""

import argparse
import json
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile

from .adapt import load_document, strict_loads
from .schema import CatalogDocument
from .store import Catalog


def encoded(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        pending = Path(temp.name)
        try:
            temp.write(encoded(value))
            temp.flush()
            os.fsync(temp.fileno())
            pending.replace(path)
        finally:
            pending.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    schema = actions.add_parser("schema")
    schema.add_argument("--output", type=Path)
    validate = actions.add_parser("validate")
    validate.add_argument("--law-manifest", type=Path)
    validate.add_argument("inputs", nargs="+", type=Path)
    ingest = actions.add_parser("import")
    ingest.add_argument("--db", required=True, type=Path)
    ingest.add_argument("--pdf", type=Path, help="optional original PDF for exactly one input")
    ingest.add_argument("--export-dir", type=Path)
    ingest.add_argument("--law-manifest", type=Path)
    ingest.add_argument("inputs", nargs="+", type=Path)
    for cmd in ("stats", "search", "show"):
        sub = actions.add_parser(cmd)
        sub.add_argument("--db", required=True, type=Path)
        if cmd == "search":
            sub.add_argument("term")
            sub.add_argument("--subject", choices=("theory", "power", "law"))
        if cmd == "show":
            sub.add_argument("id")
        if cmd != "stats":
            sub.add_argument("--production", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)

    try:
        if args.action == "schema":
            value = CatalogDocument.model_json_schema()
            if args.output:
                write_json(args.output, value)
                return 0
        elif args.action in ("import", "validate"):
            if getattr(args, "pdf", None) and len(args.inputs) != 1:
                parser.error("--pdf requires exactly one input")
            verified_inputs = None
            if args.law_manifest:
                from .law_v3 import verify_law_manifest

                verified_inputs = {path.name: path.read_bytes() for path in args.inputs}
                if len(verified_inputs) != len(args.inputs):
                    raise ValueError("duplicate filenames in law import")
                verify_law_manifest(strict_loads(args.law_manifest.read_bytes()), verified_inputs)
            catalog = None
            if args.action == "import":
                args.db.parent.mkdir(parents=True, exist_ok=True)
                catalog = Catalog(args.db)
            results = []
            failed = False
            for path in args.inputs:
                try:
                    data = verified_inputs[path.name] if verified_inputs is not None else path.read_bytes()
                    if catalog is None:
                        doc = load_document(strict_loads(data))
                        results.append({"file": path.name, "topic": doc.topic, "structure_valid": True,
                                        "items": len(doc.problems)})
                    else:
                        record = catalog.import_bytes(data, pdf=args.pdf)
                        if args.export_dir:
                            doc = load_document(strict_loads(data))
                            export_name = f"{record['document']}.json"
                            write_json(args.export_dir / export_name, doc.model_dump(mode="json"))
                        results.append({"file": path.name, **record})
                    if verified_inputs is not None:
                        results[-1]["law_manifest_verified"] = True
                except (OSError, ValueError, TypeError, AttributeError, KeyError, sqlite3.Error) as exc:
                    # Keep excerpts and raw validation values out of CLI logs.
                    results.append({"file": path.name, "result": "failed", "error_class": type(exc).__name__,
                                    "location": [list(e["loc"]) for e in exc.errors()]
                                    if hasattr(exc, "errors") else [],
                                    "hint": str(exc)[:400] if type(exc) is ValueError else None})
                    failed = True
            print(encoded(results), end="")
            return int(failed)
        else:
            if not args.db.is_file():
                parser.error("catalog database is missing")
            catalog = Catalog(args.db)
            if args.action == "stats":
                value = catalog.overview()
            elif args.action == "search":
                value = catalog.search(args.term, subject=args.subject, production=args.production)
            else:
                value = catalog.get(args.id, production=args.production)
        print(encoded(value), end="")
        return 0
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.exit(1, f"{type(exc).__name__}: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
