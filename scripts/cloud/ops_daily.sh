#!/bin/bash
# Runs on the ops VM from cron: download the latest Tiingo prices into a new snapshot, validate
# it, and add it to the bucket. Snapshots are content-addressed, so uploads never overwrite.
set -euo pipefail
source /etc/pts/config.env
W=/var/pts; mkdir -p $W/data $W/reports
docker pull -q "$IMAGE"
gcloud storage rsync -r "gs://$BUCKET/data" $W/data
docker run --rm --env-file /etc/pts/.env -v $W/data:/app/data -v $W/reports:/app/reports "$IMAGE" \
  bash -c 'python scripts/download_data.py configs/data/etf_daily_tiingo.yaml &&
           python scripts/validate_snapshot.py latest:etf_daily_tiingo_v1'
gcloud storage cp -r --no-clobber $W/data/* "gs://$BUCKET/data/"
gcloud storage cp -r --no-clobber $W/reports/data "gs://$BUCKET/ops/reports/"
