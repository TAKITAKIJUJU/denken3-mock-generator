"""Generate or reopen a private, held candidate campaign without an AI API."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from .catalog.checkpoint import sha256_file
from .models import canonical
from .paper_two import prepare, readback
from .personal_intake import read_json
from .practice_assembly import LABELS


def campaign(directory, subject, seed, catalog, previous, *, legal=None):
    if ".catalog-data" not in directory.resolve().parts or type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("use a private campaign and a valid seed")
    # The original comparison set is bound by the actual staged bytes, not a path.
    pins = {"subject": subject, "seed": seed, "catalog": sha256_file(catalog),
            "prior": {p.name: sha256_file(p) for p in sorted((previous / "staged").glob("*.json"))},
            "legal": ({n: sha256_file(legal / f"egov-asof-{n}.json")
                       for n in ("business", "electrician", "technical")} if legal else None)}
    if directory.exists():
        if pins != read_json(directory / "request.json"):
            raise ValueError("existing campaign belongs to another request")
        return inspect_held(directory, subject)
    directory.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with TemporaryDirectory(dir=directory.parent, prefix=".campaign-") as temporary:
        stage = Path(temporary) / "stage"
        prepare(stage, subject, seed, catalog, previous, legal=legal)
        (stage / "request.json").write_bytes(canonical(pins))
        report = inspect_held(stage, subject)
        directory.mkdir(mode=0o700)
        try:
            stage.replace(directory)
        except OSError:
            directory.rmdir()
            raise
    return report


def inspect_held(directory, subject):
    entries, _ = readback(directory, subject)
    manifest = read_json(directory / "workspace.json")
    if len(manifest["leads"]) != len(entries):
        raise ValueError("candidate campaign has incomplete references")
    return {"subject": subject, "questions": len(entries), "state": "hold",
            "blueprint": manifest["rules"]["rules_state"],
            "official_law_cutoff_confirmed": bool(manifest["rules"].get("official_basis_date")) if subject == "law" else None,
            "targets": sum(len(entry.item.parts) for entry in entries.values())}


def audit_bundle(directories, output):
    if ".catalog-data" not in output.resolve().parts or not directories:
        raise ValueError("audit bundle requires a private output")
    files = {}
    manifest = {}
    for subject, directory in sorted(directories.items()):
        report = inspect_held(directory, subject)
        document = directory / "blind.html"
        name = f"{subject}-blind.html"
        files[name] = document.read_bytes()
        manifest[name] = report | {"sha256": sha256_file(document)}
    text = (
        "独立ブラインド監査用の候補です。専門承認と配信許可は別途判定します。\n"
        "各問題の表示選択肢を独立に検算し、question、audit_input_hash、independent_answer、"
        "reasoning、defects、confidence を科目別JSONで記録してください。"
        "図・解答の一意性・解説に必要な前提・難度も点検してください。\n"
        "法規は法令基準日と一次資料の未確認事項を明記してください。\n"
    )
    with ZipFile(output, mode="x", compression=ZIP_DEFLATED) as archive:
        archive.writestr("audit-manifest.json", canonical(manifest))
        archive.writestr("監査依頼.txt", text)
        for name, content in files.items():
            archive.writestr(name, content)
    return {"state": "hold", "subjects": len(directories)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    for name in ("prepare", "inspect"):
        command = actions.add_parser(name)
        command.add_argument("subject", choices=LABELS)
        command.add_argument("directory", type=Path)
        if name == "prepare":
            command.add_argument("catalog", type=Path)
            command.add_argument("previous", type=Path)
            command.add_argument("--legal", type=Path)
            command.add_argument("--seed", required=True, type=int)
    pack = actions.add_parser("pack")
    pack.add_argument("output", type=Path)
    for subject in LABELS:
        pack.add_argument(f"--{subject}", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.action == "prepare":
            report = campaign(args.directory, args.subject, args.seed, args.catalog, args.previous, legal=args.legal)
        elif args.action == "inspect":
            report = inspect_held(args.directory, args.subject)
        else:
            report = audit_bundle({s: getattr(args, s) for s in LABELS if getattr(args, s)}, args.output)
    except (ValueError, OSError, TypeError, KeyError, OverflowError):
        parser.exit(2, "private candidate workspace could not be verified\n")
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
