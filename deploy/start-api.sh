#!/bin/sh
# Start the COP-ilot API in a container (feature 21, docs/on-prem.md).
#
# 1. Build the ledger for every scenario in COPILOT_SCENARIOS (default: S1) from the dataset in /app/data.
#    By default this uses the extraction cache only (--offline): no message leaves the machine and nothing is
#    billed. Set COPILOT_EXTRACT=1 to let the pipeline call the model for messages that are not cached yet.
# 2. Serve the API on port 8000 (the web container reaches it as http://api:8000).
set -e

SCENARIOS="${COPILOT_SCENARIOS:-S1}"
FLAGS="--offline"
if [ "${COPILOT_EXTRACT:-0}" = "1" ]; then
  FLAGS=""
fi

if [ ! -d "/app/${COPILOT_DATA_DIR:-data/1_dataset_for_teams}" ]; then
  echo "No dataset found at /app/${COPILOT_DATA_DIR:-data/1_dataset_for_teams}."
  echo "Mount it with DATASET_DIR=/path/to/1_dataset_for_teams docker compose up (see docs/on-prem.md)."
  exit 1
fi

for d in /app/runs /app/cache /app/anchors; do
  if ! touch "$d/.write-test" 2>/dev/null; then
    echo "$d is not writable for this container's user (uid $(id -u))."
    echo "On Linux: mkdir -p runs cache anchors && sudo chown -R 10001 runs cache anchors   (see docs/on-prem.md)"
    exit 1
  fi
  rm -f "$d/.write-test"
done

for s in $(echo "$SCENARIOS" | tr ',' ' '); do
  echo "== pipeline $s $FLAGS"
  # A fresh ledger per start: it is derived from the dataset and the extraction cache (rebuilding costs nothing).
  # With signed anchors on (S2.2) the ledger is kept: its history is anchored, and a rebuilt one would lose the
  # approvals and show up as "rows removed". The pipeline only adds what is missing (INSERT OR IGNORE).
  if [ -z "${COPILOT_ANCHOR_KEY:-}" ]; then
    rm -f "/app/runs/$s/ledger.sqlite"
  fi
  python -m core.pipeline "$s" $FLAGS
done

exec uvicorn api.main:app --host 0.0.0.0 --port 8000
