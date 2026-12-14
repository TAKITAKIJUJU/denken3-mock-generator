#!/usr/bin/env bash
# Offline rebuild only. Never downloads a runtime, enables billing/CI or writes R2.
# Usage: rebuild-offline.sh REPO NEW_ABSOLUTE_TARGET WHEELHOUSE NPM_CACHE
set -euo pipefail
[[ $# == 4 ]] || { echo "Expected: REPO NEW_TARGET WHEELHOUSE NPM_CACHE" >&2; exit 2; }
repo=$(realpath -e "$1")
target=$(realpath -m "$2")
wheels=$(realpath -e "$3")
npm_cache=$(realpath -e "$4")
[[ ! -e "$target" ]] || { echo 'Target exists; use a fresh directory.' >&2; exit 2; }
[[ -d "$wheels" && -d "$npm_cache" ]] || exit 2
[[ "$(python3 --version)" == 'Python 3.12.16' ]] || { echo 'Python runtime mismatch: need 3.12.16' >&2; exit 2; }
[[ "$(node --version)" == 'v24.24.0' && "$(npm --version)" == '11.21.3' ]] || {
  echo 'Node/npm runtime mismatch: need 24.24.0 / 11.21.3' >&2; exit 2;
}
[[ -f "$repo/requirements.lock" && -f "$repo/online/package-lock.json" ]] || exit 2
umask 077
mkdir -- "$target"
touch "$target/.incomplete"
python3 -m venv --without-pip "$target/python"
python3 -m pip --disable-pip-version-check --no-input --python "$target/python/bin/python" install \
  --no-index --find-links "$wheels" --only-binary=:all: --require-hashes -r "$repo/requirements.lock"
python3 -m pip --disable-pip-version-check --python "$target/python/bin/python" check
mkdir -- "$target/worker"
install -m 600 "$repo/online/package.json" "$repo/online/package-lock.json" "$target/worker/"
(
  cd "$target/worker"
  npm ci --offline --cache "$npm_cache" --ignore-scripts --no-audit --no-fund
  node -e 'require("miniflare")'
)
{
  python3 --version
  node --version
  npm --version
  sha256sum "$repo/requirements.lock" "$repo/online/package-lock.json"
} > "$target/.environment-ready"
rm -- "$target/.incomplete"
