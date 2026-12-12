#!/usr/bin/env bash
# One private regional bucket. Snapshots and run outputs are only ever added, never overwritten:
# all uploads use --no-clobber, and scratch/ is the only prefix that expires (after 30 days).
source "$(dirname "$0")/_common.sh"
run gcloud storage buckets create "gs://$BUCKET" --project="$PROJECT_ID" --location="$REGION" \
    --default-storage-class=STANDARD --uniform-bucket-level-access --public-access-prevention
LIFECYCLE="$(mktemp)"
cat > "$LIFECYCLE" <<'JSON'
{"rule": [{"action": {"type": "Delete"}, "condition": {"age": 30, "matchesPrefix": ["scratch/"]}}]}
JSON
run gcloud storage buckets update "gs://$BUCKET" --lifecycle-file="$LIFECYCLE" --update-labels="$LABELS"
