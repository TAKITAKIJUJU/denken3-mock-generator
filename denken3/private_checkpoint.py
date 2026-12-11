"""Private exam workspace snapshots in a namespace separate from source catalogs."""

import argparse
from contextlib import closing
import json
import logging
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tarfile
from tempfile import TemporaryDirectory

from pydantic import Field

from .catalog.backup import R2, _diagnostic, _key, restore_archive, save_archive
from .catalog.checkpoint import CheckpointError, SHA256, _decode_json, extract_archive, sha256_file
from .knowledge.store import APPLICATION_ID, SCHEMA_VERSION
from .models import Model, canonical

PREFIX = "private-workspaces/checkpoints/v1/"
CATALOG = "three-subjects-complete-2026-12-10"
CATALOG_SHA = "b6eb5ea84880654eb4f778de639f3d5de9c231444582250f70148236d73408e0"
MAX_FILES = 256
MAX_FILE = 32 * 1024**2
REQUIRED = {"candidate/blind.html", "candidate/review-workspace.json", "registry.sqlite3",
            "audit-original.json", "audit-cli.json", "audit-receipt.json", "freeze.json"}
STAGED = re.compile(r"candidate/staged/[a-z0-9][a-z0-9-]{0,79}\.json")


class PrivateR2(R2):
    @staticmethod
    def object_key(checkpoint):
        return PREFIX + _key(checkpoint).rsplit("/", 1)[-1]


class Member(Model):
    size: int = Field(ge=1, le=MAX_FILE)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Manifest(Model):
    schema_version: int = Field(ge=1, le=1)
    commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    requirements: str = Field(pattern=r"^[0-9a-f]{64}$")
    subject: str = Field(pattern=r"^(theory|power|law)$")
    revision: int = Field(ge=1)
    seed: int = Field(ge=0, lt=2**32)
    catalog_checkpoint: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,79}$")
    catalog_archive_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    resume: str = Field(min_length=1, max_length=256)
    files: dict[str, Member] = Field(min_length=len(REQUIRED) + 1, max_length=MAX_FILES)


def inventory(root):
    files = {}
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        if path.is_symlink():
            raise CheckpointError("workspace links are prohibited")
        if path.is_dir() and name in {"candidate", "candidate/staged"}:
            continue
        if name == "manifest.json" and path.is_file():
            continue
        if (name not in REQUIRED and not STAGED.fullmatch(name)) or not path.is_file():
            raise CheckpointError("file is outside the private workspace allowlist")
        if len(files) == MAX_FILES:
            raise CheckpointError("private workspace file limit exceeded")
        size = path.stat().st_size
        if not 0 < size <= MAX_FILE:
            raise CheckpointError("private workspace member size is invalid")
        files[name] = Member(size=size, sha256=sha256_file(path))
    if not REQUIRED <= files.keys() or len(files) <= len(REQUIRED):
        raise CheckpointError("private workspace is incomplete")
    return files


def verify_tree(root):
    manifest = Manifest.model_validate(_decode_json((root / "manifest.json").read_bytes()))
    if manifest.files != inventory(root):
        raise CheckpointError("private workspace hashes or sizes differ")
    workspace = _decode_json((root / "candidate/review-workspace.json").read_bytes())
    freeze = _decode_json((root / "freeze.json").read_bytes())
    if (workspace["summary"]["revision"] != manifest.revision or workspace["summary"]["seed"] != manifest.seed
            or freeze["revision"] != manifest.revision or freeze["seed"] != manifest.seed
            or freeze["html_sha256"] != manifest.files["candidate/blind.html"].sha256
            or freeze["original_sha256"] != manifest.files["audit-original.json"].sha256
            or freeze["cli_sha256"] != manifest.files["audit-cli.json"].sha256
            or freeze["workspace_sha256"] != manifest.files["candidate/review-workspace.json"].sha256
            or freeze["inputs"] != workspace["inputs"]):
        raise CheckpointError("frozen workspace metadata differs")
    if {name for name in manifest.files if STAGED.fullmatch(name)} != {
        f"candidate/staged/{entry['item']}.json" for entry in workspace["inputs"]
    }:
        raise CheckpointError("private workspace staged item set differs")
    with closing(sqlite3.connect((root / "registry.sqlite3").resolve().as_uri() + "?mode=ro&immutable=1",
                                 uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        if (db.execute("PRAGMA application_id").fetchone() != (APPLICATION_ID,)
                or db.execute("PRAGMA user_version").fetchone() != (SCHEMA_VERSION,)
                or db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or db.execute("PRAGMA foreign_key_check").fetchone() is not None):
            raise CheckpointError("private registry snapshot failed integrity or schema check")
    return {"subject": manifest.subject, "revision": manifest.revision, "files_verified": len(manifest.files)}


def verify_archive(archive, root):
    extract_archive(archive, root)
    return verify_tree(root)


def pack(candidate, registry, audit, archive, *, commit, requirements, subject, catalog=CATALOG,
         catalog_sha=CATALOG_SHA):
    with TemporaryDirectory(prefix="denken3-private-") as directory:
        root = Path(directory)
        staged = root / "candidate" / "staged"
        staged.mkdir(parents=True)
        for name in ("blind.html", "review-workspace.json"):
            _copy_member(candidate / name, staged.parent / name)
        for path in (candidate / "staged").iterdir():
            if not STAGED.fullmatch(f"candidate/staged/{path.name}"):
                raise CheckpointError("invalid staged member")
            _copy_member(path, staged / path.name)
        for source, name in (("r4-audit-original.json", "audit-original.json"),
                             ("r4-audit-cli.json", "audit-cli.json"), ("r4-receipt.json", "audit-receipt.json"),
                             ("r4-freeze.json", "freeze.json")):
            _copy_member(audit / source, root / name)
        with (closing(sqlite3.connect(registry.resolve().as_uri() + "?mode=ro", uri=True)) as source,
              closing(sqlite3.connect(root / "registry.sqlite3")) as snapshot):
            source.backup(snapshot)
        data = json.loads((root / "freeze.json").read_text())
        manifest = Manifest(schema_version=1, commit=commit, requirements=sha256_file(requirements),
                            subject=subject, revision=data["revision"], seed=data["seed"],
                            catalog_checkpoint=catalog, catalog_archive_sha256=catalog_sha,
                            resume="python -m denken3.theory audit candidate audit-cli.json audit-receipt.json",
                            files=inventory(root))
        (root / "manifest.json").write_bytes(canonical(manifest.model_dump()))
        report = verify_tree(root)
        try:
            target = archive.open("xb")
        except FileExistsError:
            raise CheckpointError("private archive already exists") from None
        try:
            with target, tarfile.open(fileobj=target, mode="w:gz", format=tarfile.USTAR_FORMAT) as tar:
                for name in sorted({"manifest.json", *manifest.files}):
                    tar.add(root / name, arcname=name, recursive=False)
        except BaseException:
            archive.unlink()
            raise
    return {"archive_sha256": sha256_file(archive), **report}


def _copy_member(source, target):
    if source.is_symlink() or not source.is_file() or not 0 < source.stat().st_size <= MAX_FILE:
        raise CheckpointError("invalid private workspace input file")
    with source.open("rb") as body, target.open("xb") as output:
        shutil.copyfileobj(body, output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    build = commands.add_parser("pack")
    for name in ("candidate", "registry", "audit", "archive"):
        build.add_argument(name, type=Path)
    build.add_argument("--commit", required=True)
    build.add_argument("--requirements", type=Path, default=Path("requirements.lock"))
    build.add_argument("--subject", choices=["theory"], default="theory")
    for name in ("verify", "save"):
        command = commands.add_parser(name)
        if name == "save":
            command.add_argument("checkpoint")
        command.add_argument("archive", type=Path)
    fetch = commands.add_parser("restore")
    fetch.add_argument("checkpoint")
    fetch.add_argument("destination", type=Path)
    fetch.add_argument("--sha256", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    try:
        if args.action == "pack":
            result = pack(args.candidate, args.registry, args.audit, args.archive,
                          commit=args.commit, requirements=args.requirements, subject=args.subject)
        elif args.action == "verify":
            with TemporaryDirectory(prefix="denken3-private-verify-") as directory:
                result = verify_archive(args.archive, Path(directory))
        elif args.action == "save":
            PrivateR2.object_key(args.checkpoint)
            result = save_archive(PrivateR2(), args.checkpoint, args.archive, verify_archive)
        else:
            PrivateR2.object_key(args.checkpoint)
            if not SHA256.fullmatch(args.sha256):
                raise CheckpointError("expected SHA-256 must be 64 lowercase hexadecimal digits")
            result = restore_archive(PrivateR2(), args.checkpoint, args.destination,
                                     expected_sha256=args.sha256, validate=verify_archive)
    except Exception as exc:
        parser.exit(1, f"{_diagnostic(exc)}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
