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
  if ! listing="$(remote_ls snapshots)"; then
    host_alert "backup aborted: could not list $REMOTE/snapshots (permission, network or other error); nothing uploaded"
    exit 1
  fi
  latest="$(printf '%s\n' "$listing" | sed '/^$/d' | sort | tail -n 1)"
  if [[ -z "$latest" && -f "$S/backup_last.json" ]]; then
    # A bucket that answers "empty" after this VM has uploaded to it was wiped, moved or is the
    # wrong bucket: never start a new history there without review.
    host_alert "backup refused: $REMOTE/snapshots is empty but a snapshot was uploaded before; check BUCKET and PTS_BACKUP_URL"
    exit 1
  fi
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
# Reports, logs and heartbeats are write-once objects too: nothing under $REMOTE is ever replaced,
# so the VM's account needs create and read on the bucket but never delete (DEPLOYMENT_READINESS).
# Each heartbeat goes to heartbeats/<UTC day>/<run time>.json; it is an anchor kept off the VM.
put_or_alert() {
  "$@" || { host_alert "backup: upload failed ($*); snapshots are safe, retried next run"; exit 1; }
}
[[ -d "$S/reports" ]] && put_or_alert remote_put_tree_new "$S/reports" reports
# Logs: state/logs/<UTC day>.jsonl grows all day, and a no-clobber upload would keep only the
# lines present at the first upload. So only finished days (before today, UTC) are uploaded;
# each is complete by then and goes up once. Today's lines reach the bucket the next day.
if [[ -d "$S/logs" ]]; then
  today="${PTS_BACKUP_UTC_DAY:-$(date -u +%F)}"
  LOG_STAGE="$(mktemp -d)"; mkdir -p "$LOG_STAGE/logs"
  for f in "$S"/logs/????-??-??.jsonl; do
    [[ -e "$f" ]] || continue
    day="$(basename "$f" .jsonl)"
    [[ "$day" < "$today" ]] && cp "$f" "$LOG_STAGE/logs/"
  done
  if compgen -G "$LOG_STAGE/logs/*" >/dev/null; then
    put_or_alert remote_put_tree_new "$LOG_STAGE/logs" logs
  fi
  rm -rf "$LOG_STAGE"
fi
if [[ -f "$S/heartbeat.json" ]]; then
  hb_time="$(sed -nE 's/.*"time": *"([^"]+)".*/\1/p' "$S/heartbeat.json" | head -n 1)"
  hb_name="$(printf '%s' "${hb_time:-unknown}" | tr -c 'A-Za-z0-9.-' '_')"
  hb_day="${hb_time:0:10}"
  if ! existing="$(remote_ls "heartbeats/${hb_day:-unknown}")"; then
    host_alert "backup: could not list $REMOTE/heartbeats; heartbeat not uploaded"
    exit 1
  fi
  if ! grep -qx "$hb_name.json" <<<"$existing"; then
    HB_DIR="$(mktemp -d)"; cp "$S/heartbeat.json" "$HB_DIR/$hb_name.json"
    put_or_alert remote_put_new "$HB_DIR/$hb_name.json" "heartbeats/${hb_day:-unknown}/$hb_name.json"
    rm -rf "$HB_DIR"
  fi
fi
exit 0
