#!/bin/bash
# Restores the shadow state on a new or repaired ops VM from the newest bucket copies, then
# verifies the chain and every anchor. Run it with the timer stopped:
#   sudo systemctl stop pts-shadow.timer && sudo /var/pts/ops_shadow_restore.sh && sudo systemctl start pts-shadow.timer
# It refuses to replace a local ledger that has more records than the bucket copy.
set -euo pipefail
source /etc/pts/config.env
source /etc/pts/shadow.env
S=/var/pts/state; SRC="gs://$BUCKET/ops/shadow"
mkdir -p "$S/ledger"
for name in $(gcloud storage ls "$SRC/ledger/" | sed -E 's#.*/([^/]+\.jsonl)\.[0-9]{7}\.[0-9a-f]{16}$#\1#' | sort -u); do
  newest=$(gcloud storage ls "$SRC/ledger/$name.*" | sort | tail -n 1)
  remote_n=$(echo "$newest" | sed -E 's#.*\.([0-9]{7})\.[0-9a-f]{16}$#\1#' | sed 's/^0*//')
  local_n=0; [[ -f "$S/ledger/$name" ]] && local_n=$(wc -l < "$S/ledger/$name")
  if (( local_n > remote_n )); then echo "keeping local $name ($local_n > $remote_n records)"; continue; fi
  gcloud storage cp -q "$newest" "$S/ledger/$name"
done
docker run --rm -v "$S":/app/state "$SHADOW_IMAGE" \
  python scripts/ops_run.py verify --config "$SHADOW_CONFIG" --state /app/state
