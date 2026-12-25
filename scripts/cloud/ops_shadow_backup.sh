#!/bin/bash
# Backs up the shadow state after each run (called by ops_shadow_run.sh). Nothing in the bucket is
# ever replaced: each change of a ledger head becomes a new snapshot directory
#   $REMOTE/snapshots/<UTC stamp>-<records>-<digest>/   (gzip ledgers, anchors, HALT, manifest)
# Before uploading, the local ledgers must extend the newest snapshot already in the bucket. A
# shorter or different local history is not uploaded: the HALT switch goes on and an alert fires.
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/ops_shadow_lib.sh"
OUT="$ROOT/backup-outbox"; CHECK="$ROOT/backup-check"
rm -rf "$OUT" "$CHECK"; mkdir -p "$OUT" "$CHECK"
id="$(py snapshot --state "$S" --out "$OUT" | tail -n 1)"
if [[ "$id" != "unchanged" ]]; then
  latest="$(remote_ls snapshots | sort | tail -n 1)"
  if [[ -n "$latest" ]]; then
    remote_get "snapshots/$latest/manifest.json" "$CHECK"
    if ! py check-extends --state "$S" --manifest "$CHECK/manifest.json"; then
      py halt --state "$S" --reason "backup refused: local ledgers do not extend snapshot $latest" || true
      host_alert "backup refused: local ledgers do not extend the newest bucket snapshot $latest; HALT on"
      exit 1
    fi
  fi
  remote_put_new "$OUT/$id" "snapshots/$id"
  remote_get "snapshots/$id/manifest.json" "$CHECK/uploaded"
  cmp -s "$OUT/$id/manifest.json" "$CHECK/uploaded/manifest.json" \
    || { host_alert "backup $id: uploaded manifest differs from the local one"; exit 1; }
  py mark-uploaded --state "$S" --manifest "$OUT/$id/manifest.json"
fi
rm -rf "$OUT" "$CHECK"
# Reports and logs are write-once files; heartbeat.json is the one object that is replaced.
if [[ "$REMOTE" == gs://* ]]; then
  [[ -d "$S/reports" ]] && gcloud storage cp -r --no-clobber -q "$S/reports" "$REMOTE/"
  [[ -d "$S/logs" ]] && gcloud storage cp -r --no-clobber -q "$S/logs" "$REMOTE/"
  [[ -f "$S/heartbeat.json" ]] && gcloud storage cp -q "$S/heartbeat.json" "$REMOTE/heartbeat.json"
fi
exit 0
