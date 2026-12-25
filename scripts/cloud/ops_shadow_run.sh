#!/bin/bash
# Runs on the ops VM from the pts-shadow systemd timer (every 30 minutes). One run of the shadow
# system in the pinned image, then a no-clobber backup of the ledgers and reports to the bucket.
# Exit codes pass through: 0 ok, 75 data not ready yet (systemd treats it as success), 1 error.
set -uo pipefail
source /etc/pts/config.env
source /etc/pts/shadow.env      # SHADOW_IMAGE (pinned by digest), SHADOW_CONFIG
S=/var/pts/state
mkdir -p "$S"
docker run --rm --name pts-shadow \
  --env-file /etc/pts/.env -e PTS_ENV=shadow \
  -v "$S":/app/state \
  --log-driver=gcplogs --log-opt labels=app --label app=pts-shadow \
  "$SHADOW_IMAGE" python scripts/ops_run.py run --config "$SHADOW_CONFIG" --state /app/state
code=$?
/var/pts/ops_shadow_backup.sh || logger -t pts-shadow "PTS_ALERT backup to the bucket failed"
exit $code
