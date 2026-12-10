#!/usr/bin/env bash
set -euo pipefail
ocr_script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
ocr_root=${1:-"$ocr_script_dir/../../.ocr"}
python - <<'PY'
import platform
import sys

if sys.platform != "linux" or platform.machine() != "x86_64" or sys.version_info[:2] != (3, 12):
    raise SystemExit("This lock targets Python 3.12 on Linux x86_64.")
PY
command -v tesseract >/dev/null
tesseract --version | sed -n '1p'
python -m venv "$ocr_root/venv"
"$ocr_root/venv/bin/python" -m pip --disable-pip-version-check install \
    --no-cache-dir --only-binary=:all: --require-hashes -r "$ocr_script_dir/requirements.lock"
"$ocr_root/venv/bin/python" -m pip --disable-pip-version-check check
"$ocr_root/venv/bin/python" "$ocr_script_dir/fetch_models.py" "$ocr_root/models"
tesseract --tessdata-dir "$ocr_root/models" --list-langs
