#!/bin/bash
# Restores the shadow state on a new or repaired ops VM. Stop the timer first:
#   sudo systemctl stop pts-shadow.timer
#   sudo /var/pts/ops_shadow_restore.sh            # shows what it would do
#   sudo /var/pts/ops_shadow_restore.sh --apply    # installs it
#   Only after a successful restore and review: sudo systemctl start pts-shadow.timer
# The newest snapshots are downloaded to a staging directory outside the state, and nothing in
# the state changes until a candidate has passed every check (manifest hashes, hash chain,
# anchors) and holds all history still known locally. Replaced files go to state/pre_restore/.
# If a listed snapshot cannot be downloaded, nothing is restored and the script exits non-zero:
# keep the timer stopped and retry. Only if that snapshot is known to be lost for good,
# PTS_RESTORE_ALLOW_MISSING=1 lets an older one be installed, and then always with RESTORE_HOLD
# and HALT set, which stop every run until `ops_run.py accept-restore` and then
# `ops_run.py resume` after review. The same holds when only an older snapshot passes its checks.
# The HALT switch is never turned off here, and a HALT lost locally is put back (halt_only).
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/ops_shadow_lib.sh"
APPLY=""; [[ "${1:-}" == "--apply" ]] && APPLY="--apply"
if [[ -z "${PTS_PY:-}" ]] && systemctl is-active --quiet pts-shadow.timer; then
  echo "Stop the timer first: sudo systemctl stop pts-shadow.timer" >&2; exit 1
fi
KEEP="${PTS_RESTORE_CANDIDATES:-5}"
mkdir -p "$ROOT/restore-staging"
STAGE="$(mktemp -d "$ROOT/restore-staging/$(date -u +%Y%m%dT%H%M%SZ).XXXXXX")"
if ! listing="$(remote_ls snapshots)"; then
  echo "Could not list $REMOTE/snapshots (permission, network or other error); nothing restored." >&2
  exit 1
fi
[[ -n "$listing" ]] || echo "No snapshots under $REMOTE/snapshots; the local state is left as it is." >&2
# The listed ids go to the staging directory, so the restore can tell a snapshot it never saw
# from one that does not exist: a listed snapshot that is not staged is unknown history.
: > "$STAGE/_listed.txt"
failed=0
for id in $(printf '%s\n' "$listing" | sed '/^$/d' | sort -r | head -n "$KEEP"); do
  echo "$id" >> "$STAGE/_listed.txt"
  # A failed download can leave no directory, or half of one; neither is evidence.
  if ! remote_get "snapshots/$id" "$STAGE" || [[ ! -d "$STAGE/$id" ]]; then
    echo "could not download snapshot $id" >&2
    rm -rf "${STAGE:?}/$id"
    failed=1
  fi
done
if [[ $failed -eq 1 && "${PTS_RESTORE_ALLOW_MISSING:-}" != "1" ]]; then
  echo "Restore aborted; nothing changed. Keep the timer stopped and retry." >&2
  exit 1
fi
mkdir -p "$S"
set +e
py restore --config "$SHADOW_CONFIG" --state "$S" --staging "$STAGE" $APPLY
code=$?
set -e
if [[ -n "$APPLY" && $code -eq 0 && ! -f "$S/RESTORE_HOLD" ]]; then
  py verify --config "$SHADOW_CONFIG" --state "$S"
fi
echo "Staged snapshots kept in $STAGE"
exit $code
