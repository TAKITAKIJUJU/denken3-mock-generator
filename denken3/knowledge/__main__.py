"""Manage a private Wave 0 knowledge database from versioned JSON records."""

import argparse
from datetime import date
import json
import os
from pathlib import Path
import sqlite3

from ..catalog.adapt import strict_loads
from ..models import FixedRules
from ..theory.generate import HISTORICAL_ONLY, IMPLEMENTATIONS, signature_for
from .legal import egov_article, source_bytes
from .logic import Bindings
from .models import (Artifact, Atom, Certification, Evidence, LegalContext, LegalVersion,
                     ProblemReview, Recipe, Ref, Review)
from .workflow import Registry, artifact, recipe_sha256

RECORDS = {"evidence": Evidence, "legal": LegalVersion, "atom": Atom, "recipe": Recipe, "artifact": Artifact}


def read(model, path):
    data = source_bytes(path)
    strict_loads(data)
    return model.model_validate_json(data)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--catalog", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("init")
    commands.add_parser("implementations")
    for name in (*RECORDS, "egov", "generate", "evaluate", "history", "get", "impact",
                 "revoke", "revoke-certification", "review", "certify"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        sub.add_argument("revision", type=int)
        if name in (*RECORDS, "review", "certify"):
            sub.add_argument("record", type=Path)
        if name == "evidence":
            sub.add_argument("--source", type=Path)
        if name == "egov":
            sub.add_argument("evidence_id")
            sub.add_argument("evidence_revision", type=int)
            sub.add_argument("source", type=Path)
            sub.add_argument("article")
            sub.add_argument("--provision", choices=["main", "supplementary"], default="main")
        if name == "generate":
            sub.add_argument("recipe_id")
            sub.add_argument("recipe_revision", type=int)
            sub.add_argument("seed", type=int)
            sub.add_argument("rules", type=Path)
        if name == "evaluate":
            sub.add_argument("bindings", type=Path)
        if name in ("generate", "evaluate"):
            sub.add_argument("--day", type=date.fromisoformat, required=True)
            sub.add_argument("--legal-context", type=Path)
        if name in ("revoke", "revoke-certification"):
            sub.add_argument("reason")
        if name == "review":
            sub.add_argument("--problem", action="store_true")
    args = parser.parse_args(argv)
    os.umask(0o077)
    try:
        db = Registry(args.db, catalog=args.catalog)
        if args.action == "init":
            result = {"initialized": True}
        elif args.action == "implementations":
            result = {name: artifact(name).model_dump(mode="json")
                      for name in ("exam-html", "quality-gates", "logic-verifier")}
            result["recipe_sha256"] = recipe_sha256()
            result["theory_recipes"] = {
                name: {"sha256": recipe_sha256(name), "input_units": signature_for(name),
                       "status": "historical-only" if name in HISTORICAL_ONLY else "available"}
                for name in IMPLEMENTATIONS
            }
        else:
            ref = Ref(id=args.id, revision=args.revision)
            result = run(db, ref, args)
    except (OSError, ValueError, sqlite3.Error) as exc:
        # A JSON validation failure may include private source values in its default display.
        from pydantic import ValidationError
        message = exc.errors(include_input=False, include_context=False, include_url=False) if isinstance(
            exc, ValidationError) else str(exc)
        parser.exit(1, f"{type(exc).__name__}: {message}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def run(db, ref, args):
    if args.action in RECORDS:
        record = read(RECORDS[args.action], args.record)
        if args.action == "evidence":
            return db.register_evidence(ref, record, content=source_bytes(args.source) if args.source else None)
        return getattr(db, f"register_{args.action}")(ref, record)
    if args.action == "egov":
        source = Ref(id=args.evidence_id, revision=args.evidence_revision)
        evidence = Evidence.model_validate_json(json.dumps(db.get(source)["body"]))
        record = egov_article(evidence, source, source_bytes(args.source), args.article, provision=args.provision)
        return db.register_legal(ref, record)
    if args.action in ("generate", "evaluate"):
        context = read(LegalContext, args.legal_context) if args.legal_context else None
        if args.action == "evaluate":
            return db.evaluate(ref, read(Bindings, args.bindings), day=args.day, legal_context=context)
        recipe = Ref(id=args.recipe_id, revision=args.recipe_revision)
        result, _ = db.generate(ref, recipe, seed=args.seed, knowledge_date=args.day,
                                rules=read(FixedRules, args.rules), legal_context=context)
        return result
    if args.action == "review":
        return db.review(ref, read(ProblemReview if args.problem else Review, args.record))
    if args.action == "certify":
        db.certify(ref, read(Certification, args.record))
        return db.certification(ref)
    if args.action == "get":
        row = db.get(ref)
        if row["kind"] == "problem":
            row["current_status"] = db.approval_status(ref)
        return row
    if args.action == "history":
        return db.history(ref)
    if args.action == "impact":
        return [entry.model_dump() for entry in db.impact(ref)]
    if args.action == "revoke-certification":
        return {"revoked": db.revoke_certification(ref, args.reason)}
    return [entry.model_dump() for entry in db.revoke(ref, args.reason)]


if __name__ == "__main__":
    raise SystemExit(main())
