"""Allowlisted follow-up audit checkpoint using the private R2 transport."""

import argparse
import json
import os
from pathlib import Path
import re
import sqlite3
import tarfile
from tempfile import TemporaryDirectory

from .catalog.backup import _diagnostic, restore_archive, save_archive
from .catalog.checkpoint import SHA256, CheckpointError, _decode_json, extract_archive, sha256_file
from .private_checkpoint import PrivateR2
from .knowledge.store import APPLICATION_ID, SCHEMA_VERSION

BASE = "theory-r4-audited-2026-12-11"
BASE_SHA = "865321d4b3c2ce1adc6d669aa0eb28b66690f469240a3cc1f0678c4ab9c0864e"
REQUIRED = {"source.zip", "gemini.zip", "workbench.sqlite3", "theory-receipt.json",
            "power-receipt.json", "law-receipt.json", "law-clauses.json"}
PAPERS = ("old-power", "old-law", "new-power", "new-law")
ALLOWED = re.compile(r"(old-(?:power|law)|new-(?:theory|power|law))/(?:blind\.html|workspace\.json|staged/[a-z][a-z0-9-]{0,63}\.json)")


def inventory(root, *, second=False):
    result = {}
    papers = (*PAPERS,"new-theory") if second else PAPERS
    required = REQUIRED | {"first-explanations.zip"} if second else REQUIRED
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise CheckpointError("private archive links prohibited")
        if path.is_dir() and name in {*papers, *(f"{p}/staged" for p in papers)}:
            continue
        if name == "manifest.json" and path.is_file():
            continue
        if (name not in required and (name.split("/")[0] not in papers or not ALLOWED.fullmatch(name))) or not path.is_file():
            raise CheckpointError("unknown follow-up checkpoint member")
        size = path.stat().st_size
        if not 0 < size <= 8_000_000 or len(result) == 100:
            raise CheckpointError("follow-up checkpoint limit exceeded")
        result[name] = {"bytes": size, "sha256": sha256_file(path)}
    if not required <= result.keys() or any(f"{p}/blind.html" not in result or
            f"{p}/workspace.json" not in result for p in papers):
        raise CheckpointError("incomplete follow-up checkpoint")
    for paper in papers:
        content = _decode_json((root / paper / "workspace.json").read_bytes())
        expected = {f"{paper}/staged/{x['id']}.json" for x in content["inputs"]}
        if expected != {n for n in result if n.startswith(f"{paper}/staged/")}:
            raise CheckpointError("private staged file list differs")
    return result


def verify_tree(tree):
    with (tree/"manifest.json").open("rb") as source:
        data = source.read(128_001)
    if len(data) > 128_000:
        raise CheckpointError("follow-up manifest exceeds size limit")
    manifest = _decode_json(data)
    formats = {"three-subject-followup-v1", "three-subject-followup-v2"}
    second = manifest["format"] == "three-subject-followup-v2"
    if (manifest["format"] not in formats or manifest["baseline"] != [BASE, BASE_SHA]
            or not re.fullmatch(r"[0-9a-f]{40}", manifest["commit"])
            or manifest["files"] != inventory(tree, second=second)):
        raise CheckpointError("follow-up checkpoint manifest differs")
    path = (tree/"workbench.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1"
    db = sqlite3.connect(path, uri=True)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        if (db.execute("PRAGMA application_id").fetchone() != (APPLICATION_ID,) or
                db.execute("PRAGMA user_version").fetchone() != (SCHEMA_VERSION,) or
                db.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or
                db.execute("PRAGMA foreign_key_check").fetchall()):
            raise CheckpointError("follow-up SQLite integrity check failed")
    finally:
        db.close()
    return {"files_verified": len(manifest["files"])}


def validate(archive, tree):
    extract_archive(archive, tree)
    return verify_tree(tree)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    pack = modes.add_parser("pack")
    pack.add_argument("tree", type=Path)
    pack.add_argument("archive", type=Path)
    pack.add_argument("--commit", required=True)
    pack.add_argument("--second-paper", action="store_true")
    save = modes.add_parser("save")
    save.add_argument("checkpoint")
    save.add_argument("archive", type=Path)
    restore = modes.add_parser("restore")
    restore.add_argument("checkpoint")
    restore.add_argument("destination", type=Path)
    restore.add_argument("--sha256", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.mode == "pack":
            files = inventory(args.tree, second=args.second_paper)
            (args.tree/"manifest.json").write_text(json.dumps(
                {"format":"three-subject-followup-v2" if args.second_paper else "three-subject-followup-v1","commit":args.commit,"baseline":[BASE,BASE_SHA],
                 "files":files},sort_keys=True))
            with args.archive.open("xb") as stream, tarfile.open(
                    fileobj=stream, mode="w:gz", format=tarfile.USTAR_FORMAT) as tar:
                for path in sorted({"manifest.json", *files}):
                    tar.add(args.tree/path, arcname=path, recursive=False)
            with TemporaryDirectory() as tmp:
                result = validate(args.archive, Path(tmp))
        else:
            PrivateR2.object_key(args.checkpoint)
            if args.mode == "save":
                result = save_archive(PrivateR2(), args.checkpoint, args.archive, validate)
            else:
                if not SHA256.fullmatch(args.sha256):
                    raise CheckpointError("invalid expected SHA-256")
                result = restore_archive(PrivateR2(), args.checkpoint, args.destination,
                                         expected_sha256=args.sha256, validate=validate)
    except Exception as exc:
        parser.exit(1, _diagnostic(exc)+"\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
