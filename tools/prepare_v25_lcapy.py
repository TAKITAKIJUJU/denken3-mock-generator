"""Prepare Lcapy's audited metadata-only dependency, not a Python stdlib backport.

Linux x86-64 / CPython 3.12. First use --fetch; otherwise only uses local
SHA-pinned inputs in the supplied wheelhouse. Does not install to the caller.
"""
import argparse
import json
import os
from pathlib import Path
import platform
import runpy
import subprocess
import sys
import tempfile
import zipfile

STAGE2 = Path(__file__).resolve().parent / "bank-foundation/stage2/oss"
OUTPUT = "importlib-1.0.4-py3-none-any.whl"
# Existing stage-2 source, build tools, archive origin checks and membership gate.
PRIOR = runpy.run_path(str(STAGE2 / "rebuild.py"))


def prepare(wheelhouse: Path, fetch: bool = False) -> Path:
    if sys.version_info[:2] != (3, 12) or (platform.system(), platform.machine()) != ("Linux", "x86_64"):
        raise ValueError("validated only on Linux x86-64 with CPython 3.12")
    wheelhouse = wheelhouse.resolve()
    wheelhouse.mkdir(parents=True, exist_ok=True)
    target = wheelhouse / OUTPUT
    expected = next(line.split("sha256:")[1] for line in (STAGE2 / "optional-cp312-linux.lock").read_text().splitlines()
                    if line.startswith("importlib==1.0.4 "))
    def verify(path):
        if PRIOR["sha"](path) != expected:
            raise ValueError("metadata-only wheel SHA-256 differs from the original audited build")
        PRIOR["check_no_backport_code"](path)
    if target.exists():
        verify(target)
        return target
    records = [r for r in json.loads((STAGE2 / "wheels.json").read_text()) if r["name"] in PRIOR["BUILDER"]]
    if {r["name"] for r in records} != set(PRIOR["BUILDER"]):
        raise ValueError("incomplete build tool pins")
    for r in records:
        PRIOR["get"](wheelhouse, r["file"], r["url"], r["sha256"], fetch)
    source = PRIOR["BACKPORT"]
    PRIOR["get"](wheelhouse, source, PRIOR["BACKPORT_URL"], PRIOR["BACKPORT_SHA"], fetch)
    with tempfile.TemporaryDirectory(dir=wheelhouse) as temp:
        tmp = Path(temp)
        subprocess.run([sys.executable, "-I", "-m", "venv", str(tmp / "builder")], check=True)
        py = str(tmp / "builder/bin/python")
        buildlock = tmp / "build.lock"
        buildlock.write_text("".join(f"{r['name']}=={r['version']} --hash=sha256:{r['sha256']}\n" for r in records))
        subprocess.run([py, "-I", "-m", "pip", "--isolated", "--disable-pip-version-check", "install",
                        "--no-index", "--only-binary=:all:", "--require-hashes", "--no-cache-dir",
                        "--find-links", str(wheelhouse), "-r", str(buildlock)], check=True)
        with zipfile.ZipFile(wheelhouse / source) as z:
            z.extractall(tmp / "src")
        built = tmp / "out"
        built.mkdir()
        # Use upstream setup.py as in stage 2. -I keeps its legacy importlib/
        # off sys.path. Build at a fixed timestamp and never install its source.
        subprocess.run([py, "-I", "-c", "import setuptools,runpy; runpy.run_path('setup.py',run_name='__main__')",
                        "bdist_wheel", "--dist-dir", str(built)], cwd=tmp / "src/importlib-1.0.4",
                       env={**os.environ, "SOURCE_DATE_EPOCH": "1704067200", "PYTHONHASHSEED": "0", "TZ": "UTC"}, check=True)
        verify(built / OUTPUT)
        (built / OUTPUT).replace(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheelhouse", type=Path)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    print(prepare(args.wheelhouse, args.fetch))
