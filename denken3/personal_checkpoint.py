"""Save and restore the personal-practice artifacts through the private workspace backup."""

import argparse
import io
import json
import os
from pathlib import Path
import tarfile

from .catalog.backup import _diagnostic, restore_archive, save_archive
from .catalog.checkpoint import CheckpointError, SHA256, extract_archive, sha256_file
from .personal_intake import read_json
from .personal_practice import validate_courses
from .practice_assembly import PracticeBank
from .practice_state import read_seal
from .private_checkpoint import PrivateR2

FILES = {"allowlist.json", "seal.txt", "personal-practice.html", "intake-summary.json", "source-pack.zip"}
AUTOMATION = {"allowlist.json", "inventory.json", "seal.json", "intake-summary.json", "teaching-ledger.json",
              "personal-practice-r2.html", "personal-smoke.html", "automation-source.zip", "candidate-blind.zip",
              "held-candidates.tar.gz", "acceptance.json", "browser-check.py"}
MANIFEST = "manifest.json"
FORMATS = {"personal-mvp-v1": FILES, "personal-automation-v1": AUTOMATION}


def _manifest(root):
    entries = {p.name for p in root.iterdir()} - {MANIFEST}
    schema = next((name for name, files in FORMATS.items() if files == entries), None)
    if schema is None or any((root / name).is_symlink() or not (root / name).is_file()
                             for name in entries):
        raise CheckpointError("invalid personal workspace members")
    if any(not 0 < (root / name).stat().st_size <= 4_000_000 for name in entries):
        raise CheckpointError("invalid personal workspace member sizes")
    return {"schema": schema, "files": {name: sha256_file(root / name) for name in sorted(entries)}}


def validate(archive, root):
    extract_archive(archive, root)
    manifest = _manifest(root)
    if read_json(root / MANIFEST) != manifest:
        raise CheckpointError("personal workspace hashes differ")
    allowlist = read_json(root / "allowlist.json")
    if manifest["schema"] == "personal-mvp-v1":
        courses = validate_courses(allowlist, (root / "seal.txt").read_text().strip())
    else:
        inventory, seal = read_seal(root / "seal.json")
        bank = PracticeBank(allowlist, seal, read_json(root / "inventory.json"), inventory)
        courses = bank.courses
        ledger = read_json(root / "teaching-ledger.json")
        entries = {(q["proof"]["digest"], i) for c in courses for q in c.questions
                   for i in range(1, len(q["parts"]) + 1)}
        if len(ledger) != len(entries) or {(r["input"], r["part"]) for r in ledger} != entries:
            raise CheckpointError("personal teaching ledger coverage differs")
    return {"files_verified": len(manifest["files"]), "courses_verified": len(courses)}


def pack(root, archive):
    structure = _manifest(root)
    manifest = json.dumps(structure, sort_keys=True).encode()
    with tarfile.open(archive, "x:gz") as snapshot:
        for name in structure["files"]:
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
