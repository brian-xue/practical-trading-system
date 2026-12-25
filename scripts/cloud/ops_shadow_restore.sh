#!/bin/bash
# Restores the shadow state on a new or repaired ops VM. Stop the timer first:
#   sudo systemctl stop pts-shadow.timer
#   sudo /var/pts/ops_shadow_restore.sh            # shows what it would do
#   sudo /var/pts/ops_shadow_restore.sh --apply    # installs it
#   sudo systemctl start pts-shadow.timer
# The newest snapshots are downloaded to a staging directory outside the state, and nothing in
# the state changes until a candidate has passed every check (manifest hashes, hash chain,
# anchors) and holds all history still known locally. Replaced files go to state/pre_restore/.
# If only an older snapshot is valid, it is installed with RESTORE_HOLD set, which stops every
# run until `ops_run.py accept-restore` after review. The HALT switch is never turned off here.
set -euo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/ops_shadow_lib.sh"
APPLY=""; [[ "${1:-}" == "--apply" ]] && APPLY="--apply"
if [[ -z "${PTS_PY:-}" ]] && systemctl is-active --quiet pts-shadow.timer; then
  echo "Stop the timer first: sudo systemctl stop pts-shadow.timer" >&2; exit 1
fi
KEEP="${PTS_RESTORE_CANDIDATES:-5}"
STAGE="$ROOT/restore-staging/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$STAGE" "$S"
if ! listing="$(remote_ls snapshots)"; then
  echo "Could not list $REMOTE/snapshots (permission, network or other error); nothing restored." >&2
  exit 1
fi
[[ -n "$listing" ]] || echo "No snapshots under $REMOTE/snapshots; the local state is left as it is." >&2
for id in $(printf '%s\n' "$listing" | sed '/^$/d' | sort -r | head -n "$KEEP"); do
  remote_get "snapshots/$id" "$STAGE" || echo "could not download snapshot $id" >&2
done
set +e
py restore --config "$SHADOW_CONFIG" --state "$S" --staging "$STAGE" $APPLY
code=$?
set -e
if [[ -n "$APPLY" && $code -eq 0 && ! -f "$S/RESTORE_HOLD" ]]; then
  py verify --config "$SHADOW_CONFIG" --state "$S"
fi
echo "Staged snapshots kept in $STAGE"
exit $code
