#!/bin/bash
# Runs on the ops VM from the pts-shadow systemd timer (every 30 minutes). One run of the shadow
# system in the pinned image, then a backup of the ledgers and reports to the bucket.
# Exit codes pass through: 0 ok, 75 data not ready yet (systemd treats it as success), 1 error.
# Any other code means the container did not run (docker, image or disk): a host alert is raised.
set -uo pipefail
# shellcheck disable=SC1091
source "$(dirname "$0")/ops_shadow_lib.sh"
mkdir -p "$S"
docker run --rm --name pts-shadow \
  --env-file "$ETC/.env" -e PTS_ENV=shadow \
  -v "$S":/app/state \
  --log-driver=gcplogs --log-opt labels=app --label app=pts-shadow \
  "$SHADOW_IMAGE" python scripts/ops_run.py run --config "$SHADOW_CONFIG" --state /app/state
code=$?
case $code in
  0|75) ;;
  1) ;;  # the runner itself raised an alert in the run log
  *) host_alert "shadow container did not run (docker exit $code)";;
esac
"$(dirname "$0")/ops_shadow_backup.sh" || host_alert "backup to the bucket failed (run exit $code)"
exit $code
