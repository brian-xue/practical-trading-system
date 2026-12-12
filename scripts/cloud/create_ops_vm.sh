#!/usr/bin/env bash
# The always-on ops VM (Debian, Docker). It runs the daily data refresh (ops_daily.sh) and,
# later, paper trading. No inbound ports: SSH only through IAP.
# Usage: scripts/cloud/create_ops_vm.sh [--apply]
# Afterwards copy your .env (Tiingo/Alpaca keys) yourself:
#   gcloud compute scp --tunnel-through-iap .env pts-ops:/tmp/.env --zone=$ZONE
#   gcloud compute ssh pts-ops --tunnel-through-iap --zone=$ZONE \
#     --command='sudo install -m 600 -o root /tmp/.env /etc/pts/.env && rm /tmp/.env'
source "$(dirname "$0")/_common.sh"
STARTUP="$(mktemp)"
cat > "$STARTUP" <<SH
#!/bin/bash
set -euo pipefail
command -v docker >/dev/null || { apt-get update && apt-get install -y docker.io; }
mkdir -p /etc/pts /var/pts
gcloud auth configure-docker ${REGION}-docker.pkg.dev --quiet
cat > /etc/cron.d/pts <<'CRON'
# Weekdays 23:45 UTC, after Tiingo end-of-day prices are out.
45 23 * * 1-5 root /var/pts/ops_daily.sh >> /var/log/pts-daily.log 2>&1
CRON
SH
run gcloud compute instances create pts-ops --project="$PROJECT_ID" --zone="$ZONE" \
    --machine-type="$OPS_MACHINE" --image-family=debian-12 --image-project=debian-cloud \
    --boot-disk-size=20GB --boot-disk-type=pd-balanced --labels="$LABELS,role=ops" \
    --scopes=storage-rw,logging-write --metadata-from-file=startup-script="$STARTUP"
run gcloud compute scp --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
    "$HERE/ops_daily.sh" "$HERE/config.env" pts-ops:/tmp/
run gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
    --command="sudo install -m 755 /tmp/ops_daily.sh /var/pts/ && sudo install -m 644 /tmp/config.env /etc/pts/"
