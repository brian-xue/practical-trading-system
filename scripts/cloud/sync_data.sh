#!/usr/bin/env bash
# Copy data snapshots between this machine and storage with rclone (GCS, B2, R2 or a local path).
# Usage: scripts/cloud/sync_data.sh push|pull [--apply]
# Uses copy, not sync, so nothing is ever deleted on either side.
DIR="$1"; shift
source "$(dirname "$0")/_common.sh" "$@"
ROOT="$(cd "$HERE/../.." && pwd)"
case "$DIR" in
  push) run rclone copy --checksum "$ROOT/data" "$RCLONE_REMOTE:$BUCKET/data" ;;
  pull) run rclone copy --checksum "$RCLONE_REMOTE:$BUCKET/data" "$ROOT/data" ;;
  *) echo "usage: sync_data.sh push|pull [--apply]" >&2; exit 2 ;;
esac
