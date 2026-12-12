#!/usr/bin/env bash
# Copy a finished job's run folders and shard back (never overwriting local files), then merge
# its trials into ledger/trials.jsonl. Commit and push the ledger afterwards.
# Usage: scripts/cloud/collect_job.sh NAME [--apply]
NAME="$1"; shift
source "$(dirname "$0")/_common.sh" "$@"
ROOT="$(cd "$HERE/../.." && pwd)"
mkdir -p "$ROOT/runs" "$ROOT/ledger/shards"
run gcloud storage cp -r --no-clobber "gs://$BUCKET/jobs/$NAME/runs/*" "$ROOT/runs/"
run gcloud storage cp --no-clobber "gs://$BUCKET/jobs/$NAME/ledger/shards/*.jsonl" "$ROOT/ledger/shards/"
run gcloud storage cat "gs://$BUCKET/jobs/$NAME/exit_code"
run uv run --project "$ROOT" python "$ROOT/scripts/merge_ledger.py" "$ROOT/ledger/shards/$NAME.jsonl"
