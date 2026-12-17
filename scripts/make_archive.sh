#!/usr/bin/env bash
# Builds the submission archive. Usage: scripts/make_archive.sh [OUT.zip]  (default tmp/submission.zip)
# Contents: the repo's own files, plus two things git ignores but a grader needs:
# the raw experiment runs and the case study (without its venv, caches, databases or .env).
set -euo pipefail
cd "$(dirname "$0")/.."
OUT=${1:-tmp/submission.zip}
mkdir -p "$(dirname "$OUT")"
rm -f "$OUT"
{
  git ls-files --cached --others --exclude-standard
  find results/raw/exp -type f
  find case-study \( -name .venv -o -name .git -o -name dist -o -name '.*_cache' \) -prune -o -type f -print
} | grep -vE '(^|/)(__pycache__/|\.DS_Store$|\.env|\.coverage)|\.(pyc|db)$' | sort -u | zip -q -X "$OUT" -@
echo "$OUT: $(unzip -Z1 "$OUT" | wc -l | tr -d ' ') files, $(du -h "$OUT" | cut -f1)"
