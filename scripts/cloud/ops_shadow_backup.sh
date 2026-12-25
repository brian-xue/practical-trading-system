#!/bin/bash
# Copies the shadow state to the private bucket without ever overwriting an earlier copy.
# Ledgers are append-only files, so each copy is named by its record count and head hash;
# a restore takes the newest one and checks it still contains every older anchor.
set -euo pipefail
source /etc/pts/config.env
S=/var/pts/state
DEST="gs://$BUCKET/ops/shadow"
for f in "$S"/ledger/*.jsonl; do
  [[ -f "$f" ]] || continue
  n=$(wc -l < "$f"); h=$(tail -n 1 "$f" | sha256sum | cut -c1-16)
  gcloud storage cp --no-clobber -q "$f" "$DEST/ledger/$(basename "$f").$(printf '%07d' "$n").$h"
done
if [[ -d "$S/reports" ]]; then gcloud storage cp -r --no-clobber -q "$S/reports" "$DEST/"; fi
if [[ -d "$S/logs" ]]; then gcloud storage cp -r --no-clobber -q "$S/logs" "$DEST/"; fi
# heartbeat.json is the one object that is replaced: it is the bucket's "last seen" marker.
[[ -f "$S/heartbeat.json" ]] && gcloud storage cp -q "$S/heartbeat.json" "$DEST/heartbeat.json"
exit 0
