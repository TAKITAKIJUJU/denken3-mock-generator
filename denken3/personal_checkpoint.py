"""Save and restore the personal-practice artifacts through the private workspace backup."""

import argparse
import json
import os
from pathlib import Path
import tarfile

from .catalog.backup import _diagnostic, restore_archive, save_archive
from .catalog.checkpoint import CheckpointError, SHA256, extract_archive, sha256_file
from .personal_intake import read_json
from .personal_practice import validate_courses
from .private_checkpoint import PrivateR2

FILES = {"allowlist.json", "seal.txt", "personal-practice.html", "intake-summary.json", "source-pack.zip"}
MANIFEST = "manifest.json"


def _manifest(root):
    return {"schema": "personal-mvp-v1",
            "files": {name: sha256_file(root / name) for name in sorted(FILES)}}


def validate(archive, root):
    extract_archive(archive, root)
    if ({p.name for p in root.iterdir()} != FILES | {MANIFEST}
            or any(not p.is_file() or not 0 < p.stat().st_size <= 4_000_000 for p in root.iterdir())):
        raise CheckpointError("invalid personal workspace members")
    if read_json(root / MANIFEST) != _manifest(root):
        raise CheckpointError("personal workspace hashes differ")
    courses = validate_courses(read_json(root / "allowlist.json"), (root / "seal.txt").read_text().strip())
    return {"files_verified": len(FILES), "courses_verified": len(courses)}


def pack(root, archive):
    manifest = json.dumps(_manifest(root), sort_keys=True).encode()
    import io
    with tarfile.open(archive, "x:gz") as snapshot:
        for name in sorted(FILES):
            path = root / name
            if path.is_symlink() or not path.is_file():
                raise CheckpointError("invalid private input member")
            snapshot.add(path, name, recursive=False)
        member = tarfile.TarInfo(MANIFEST)
        member.size = len(manifest)
        member.mode = 0o600
        snapshot.addfile(member, io.BytesIO(manifest))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("pack")
    create.add_argument("root", type=Path)
    create.add_argument("archive", type=Path)
    for action in ("save", "restore"):
        command = sub.add_parser(action)
        command.add_argument("checkpoint")
        command.add_argument("path", type=Path)
        if action == "restore":
            command.add_argument("--sha256", required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == "pack":
            pack(args.root, args.archive)
            return
        if args.action == "save":
            report = save_archive(PrivateR2(), args.checkpoint, args.path, validate)
        else:
            if not SHA256.fullmatch(args.sha256):
                raise CheckpointError("valid expected SHA-256 required")
            report = restore_archive(PrivateR2(), args.checkpoint, args.path, expected_sha256=args.sha256,
                                     validate=validate)
    except Exception as exc:
        parser.exit(1, _diagnostic(exc) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
