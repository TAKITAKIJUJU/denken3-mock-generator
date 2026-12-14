#!/bin/bash
set -eu
subject=$1
online=$2
bank=$3
guest=$4
packet=$5
dest=$6
here=$(dirname "$0")
mkdir -p "$dest"
node "$here/replay.mjs" "$online" "$bank" "$guest" "$packet" "$dest" > "$dest/$subject-http.log" 2>&1 & replay=$!
node "$here/assess.mjs" "$online" "$packet" "$bank" "$dest" > "$dest/$subject-metrics.log" 2>&1 & metrics=$!
node "$here/refusal-check.mjs" "$online" "$packet" "$bank" "$dest" > "$dest/$subject-negative.log" 2>&1 & negatives=$!
code=0
for pid in "$metrics" "$replay" "$negatives"; do wait "$pid" || code=1; done
for report in "$dest/$subject-"{metrics,http,negative}.log; do head -c 420 "$report"; echo; done
exit "$code"
