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
if command -v chromium >/dev/null 2>&1; then
    chromium --version
fi
python -m venv "$phase0_target"
"$phase0_target/bin/python" -m pip --disable-pip-version-check install \
    --no-cache-dir --require-hashes --only-binary=:all: -r requirements.lock
if [ -f requirements-r2.lock ]; then
    "$phase0_target/bin/python" -m pip --disable-pip-version-check install \
        --no-cache-dir --require-hashes --only-binary=:all: -r requirements-r2.lock
fi
"$phase0_target/bin/python" -m pip --disable-pip-version-check check
if ! command -v chromium >/dev/null 2>&1; then
    "$phase0_target/bin/python" - <<'PY'
import os
import subprocess
import sys
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    exe = pw.chromium.executable_path
if not exe or not os.path.exists(exe):
    subprocess.run([sys.executable, "-m", "playwright", "install", "chromium"], check=True)
with sync_playwright() as pw:
    browser = pw.chromium.launch(headless=True)
    print("Playwright Chromium", browser.version)
    browser.close()
PY
fi
