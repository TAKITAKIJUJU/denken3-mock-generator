#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
phase0_target=${1:-.venv}
python - <<'PY'
import platform
import sqlite3
import sys

assert (sys.platform, platform.machine(), sys.version_info[:2]) == ("linux", "x86_64", (3, 12))
with sqlite3.connect(":memory:") as db:
    db.execute("CREATE VIRTUAL TABLE terms USING fts5(body, tokenize='trigram')")
print("Python", platform.python_version(), "| SQLite", sqlite3.sqlite_version)
PY
chromium --version
python -m venv "$phase0_target"
"$phase0_target/bin/python" -m pip --disable-pip-version-check install \
    --no-cache-dir --require-hashes --only-binary=:all: -r requirements.lock
"$phase0_target/bin/python" -m pip --disable-pip-version-check check
