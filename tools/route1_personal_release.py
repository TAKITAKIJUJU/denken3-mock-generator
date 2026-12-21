"""Offline, explicit owner-only Route 1 packaging; never uploads or grants editorial approval."""
from __future__ import annotations

import argparse
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

from tools.route1_release import _require_outside_git, pinned, read_batch, verify

BUILDER = Path(__file__).resolve().parents[1] / "online" / "route1-personal-build.mjs"


def check_summary(summary):
    if summary.get("status") != "PASS" or summary.get("approval") is not False:
        raise ValueError("independent verifier")
    subjects = summary["subjects"]
    if set(subjects) != {"theory", "power"}:
        raise ValueError("subjects")
    for subject, families, parts in (("theory", 54, 22), ("power", 51, 20)):
        result = subjects[subject]
        if (result["forms_count"] != 3 or result["unique_families_across_3_forms"] != families
                or [form["subquestions"] for form in result["forms"]] != [parts] * 3):
            raise ValueError("form counts")
    if len(set(subjects["power"]["sparse_lu_families_across_3_forms"])) != 3:
        raise ValueError("sparse count")


def build(args):
    if not args.owner_personal_use_only or type(args.until) is not int or args.until <= int(time.time()):
        raise ValueError("owner-only consent or validity")
    raw = pinned(args.input, args.sha256)
    if not zipfile.is_zipfile(io.BytesIO(raw)):
        raise ValueError("expected pinned zip")
    batch = read_batch(raw)
    owner = json.loads(pinned(args.catalog, args.catalog_sha256))
    output = _require_outside_git(args.output)
    if output.exists() or args.output.is_symlink():
        raise FileExistsError
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        work = Path(temp)
        batch_path = work / "batch.json"
        batch_path.write_text(json.dumps(batch, ensure_ascii=False), encoding="utf-8")
        check_summary(verify(batch_path))
        stage = work / "pack"
        stage.mkdir(mode=0o700)
        payload = dict(batch=batch, owner=owner, catalog=args.catalog_sha256, zipSha256=args.sha256,
                       until=args.until, scope="owner-personal-only")
        p = subprocess.run(["node", str(BUILDER)], input=json.dumps(payload), text=True,
                           cwd=stage, capture_output=True, check=True,
                           env={**os.environ, "PYTHON": sys.executable})
        result = json.loads(p.stdout)
        if result != {"forms": 6, "parts": 126, "objects": 109, "independentEditorialApproval": False}:
            raise ValueError("pack result")
        stage.rename(output)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--catalog-sha256", required=True)
    parser.add_argument("--until", type=int, required=True, help="owner grant expiry: Unix seconds")
    parser.add_argument("--owner-personal-use-only", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True)
    os.umask(0o077)
    try:
        result = build(parser.parse_args())
    except Exception:
        print("HOLD: pin, independent verification, owner-only projection or readback failed", file=sys.stderr)
        return 1
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
