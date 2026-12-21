"""Build private review packets or a reviewed CAS bundle. Never uploads.

python -m tools.route1_release INPUT --sha256 HASH --catalog FILE --catalog-sha256 HASH --output NEW_DIR
Add --review FILE --review-sha256 HASH for release. The independent review file
maps each subject to {profiles, admission}, in form order. The admission must
pin the generated manifest. Without review, only isolated review inputs are made.
"""
import argparse
import ast
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

from denken3.engine_foundation.original_natural_mock import _require_outside_git, verify

BUILDER = Path(__file__).resolve().parents[1] / "online" / "route1-release.mjs"
LIMIT = 32 * 1024 * 1024


def pinned(path, expected):
    source = _require_outside_git(path)
    if source.stat().st_size > LIMIT:
        raise ValueError("size")
    data = source.read_bytes()
    if sha256(data).hexdigest() != expected:
        raise ValueError("SHA-256")
    return data


def read_batch(raw):
    stream = io.BytesIO(raw)
    if zipfile.is_zipfile(stream):
        with zipfile.ZipFile(stream) as archive:
            names = {"batch.json", "route1_original_natural_mock.json"}
            matches = [entry for entry in archive.infolist()
                       if entry.filename.split("/")[-1] in names]
            if len(matches) != 1 or matches[0].file_size > LIMIT:
                raise ValueError("batch.json")
            raw = archive.read(matches[0])
    doc = json.loads(raw)
    if doc["route"] != "route1_original_only":
        raise ValueError("route")
    # The existing verifier passes these strings to SymPy. Restrict its input
    # to the numeric expression vocabulary emitted by Route 1.
    for subject in doc["subjects"].values():
        for form in subject["forms"]:
            for major in form["majors"]:
                for part in major["parts"]:
                    check_expression(part["exact_answer"])
    return doc


def check_expression(value):
    if not isinstance(value, str) or len(value) > 1024:
        raise ValueError("expression")
    for node in ast.walk(ast.parse(value, mode="eval")):
        if isinstance(node, ast.Name) and node.id in {"pi", "I", "sqrt", "exp"}:
            continue
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            continue
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and (
            node.func.id in {"sqrt", "exp"} and len(node.args) == 1 and not node.keywords
        ):
            continue
        if not isinstance(node, (ast.Expression, ast.Load, ast.BinOp, ast.UnaryOp, ast.Add,
                                 ast.Sub, ast.Mult, ast.Div, ast.Pow, ast.USub, ast.UAdd)):
            raise ValueError("expression")


def build(args):
    batch = read_batch(pinned(args.input, args.sha256))
    owner = json.loads(pinned(args.catalog, args.catalog_sha256))
    review = None
    if args.review or args.review_sha256:
        review = json.loads(pinned(args.review, args.review_sha256))
        if not isinstance(review, dict) or set(review) != {"theory", "power"}:
            raise ValueError("review")
    output = _require_outside_git(args.output)
    if output.exists() or args.output.is_symlink():
        raise FileExistsError
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        source = Path(work) / "batch.json"
        source.write_text(json.dumps(batch, ensure_ascii=False))
        verify(source)
        stage = Path(work) / "bundle"
        stage.mkdir(mode=0o700)
        payload = dict(batch=batch, owner=owner, catalog=args.catalog_sha256, review=review)
        result = subprocess.run(
            ["node", str(BUILDER)], cwd=stage, input=json.dumps(payload), text=True,
            capture_output=True, env={**os.environ, "PYTHON": sys.executable}, check=True,
        )
        summary = json.loads(result.stdout)
        if summary["released"] != (review is not None):
            raise ValueError("release")
        stage.rename(output)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--catalog", type=Path, required=True)
    parser.add_argument("--catalog-sha256", required=True)
    parser.add_argument("--review", type=Path)
    parser.add_argument("--review-sha256")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        summary = build(args)
    except Exception:
        print("HOLD: input, projection or independent admission failed", file=sys.stderr)
        return 1
    print(json.dumps(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
