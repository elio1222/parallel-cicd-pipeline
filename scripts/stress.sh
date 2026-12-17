#!/usr/bin/env bash
# Runs fast fake DAGs many times and checks every run. Usage: scripts/stress.sh [ITERS]  (default 50)
# Uses an empty project folder, so no per-run copy of case-study/ is needed.
set -u
N=${1:-50}
OUT=${TMPDIR:-/tmp}/stress_out
PROJ=$(mktemp -d)
trap 'rm -rf "$PROJ" "$OUT"' EXIT
for dag in diamond wide; do
  for p in 2 4 8; do
    for i in $(seq "$N"); do
      runner/build/runner --jobs tests/dags/$dag.tsv --threads $p --out "$OUT" --project "$PROJ" >/dev/null \
        && python3 scripts/check_run.py --jobs tests/dags/$dag.tsv --run "$OUT" --p $p >/dev/null \
        || { echo "FAIL $dag p=$p iter=$i"; python3 scripts/check_run.py --jobs tests/dags/$dag.tsv --run "$OUT" --p $p; exit 1; }
    done
    echo "ok $dag p=$p ($N runs)"
  done
done
echo "all stress runs passed"
