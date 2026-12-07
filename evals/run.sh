#!/bin/bash
# Runs every eval suite of the marketplace with the tool and network grants the cases need.
# Usage: evals/run.sh [extra claude plugin eval options, e.g. --tag knowledge --runs 1 --max-cost-usd 20]
set -e
ROOT=$(cd "$(dirname "$0")/.." && pwd)
OUT=${EVAL_OUT:-$ROOT/evals/results/$(date +%Y%m%d-%H%M%S)}
DOMAINS=(inspirehep.net arxiv.org export.arxiv.org api.crossref.org doi.org www.hepdata.net)
GRANTS=(Write Edit Bash WebSearch WebFetch)
for d in "${DOMAINS[@]}"; do GRANTS+=("WebFetch(domain:$d)"); done
cd "$ROOT" && claude plugin eval . --scaffold --trust-plugin --no-publish --allow-tools "${GRANTS[@]}" \
    --output-dir "$OUT" "$@" || true
echo "results: $OUT"
