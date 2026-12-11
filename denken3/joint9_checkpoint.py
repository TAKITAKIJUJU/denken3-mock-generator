"""Restore the dedicated nine-family audit backup via the existing private transport."""

import argparse
from pathlib import Path

from .catalog.backup import _diagnostic,restore_archive,save_archive
from .catalog.checkpoint import CheckpointError,SHA256,_decode_json,extract_archive,sha256_file
from .private_checkpoint import PrivateR2

NAMES={"source.zip","gemini.zip","vector-ledger.json",
       "theory-frozen.json","power-frozen.json","law-frozen.json"}


V2_NAMES={"source.zip","accepted-receipt.json"}

def validate(archive,root):
    extract_archive(archive,root)
    members={p.name for p in root.iterdir()}-{"manifest.json"}
    schema={"joint9-v1":NAMES,"joint9-v2-intake":V2_NAMES}
    versions=[version for version,names in schema.items() if members==names]
    if len(versions)!=1 or not (root/"manifest.json").is_file():
        raise CheckpointError("unexpected joint audit checkpoint members")
    manifest=root/"manifest.json"
    if manifest.stat().st_size>16000:
        raise CheckpointError("joint audit manifest exceeds limit")
    if any(not p.is_file() or not 0<p.stat().st_size<=4_000_000 for p in root.iterdir()):
        raise CheckpointError("invalid joint audit checkpoint member")
    expected={name:sha256_file(root/name) for name in members}
    if _decode_json(manifest.read_bytes()) != {"schema":versions[0],"files":expected}:
        raise CheckpointError("joint audit checkpoint hash mismatch")
    return {"files_verified":len(expected)}


def main():
    import json
    import os

    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("save","restore"))
    parser.add_argument("checkpoint")
    parser.add_argument("path",type=Path)
    parser.add_argument("--sha256")
    args=parser.parse_args()
    os.umask(0o077)
    try:
        PrivateR2.object_key(args.checkpoint)
        if args.action=="save":
            report=save_archive(PrivateR2(),args.checkpoint,args.path,validate)
        else:
            if not args.sha256 or not SHA256.fullmatch(args.sha256):
                raise CheckpointError("expected SHA-256 required")
            report=restore_archive(PrivateR2(),args.checkpoint,args.path,
                                   expected_sha256=args.sha256,validate=validate)
    except Exception as exc:
        parser.exit(1,_diagnostic(exc)+"\n")
    print(json.dumps(report))


if __name__=="__main__":
    main()
