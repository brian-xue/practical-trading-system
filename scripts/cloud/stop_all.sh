#!/usr/bin/env bash
# Emergency stop. Deletes every Spot job VM and every unattached pts disk (label app=pts or name pts-*);
# with --ops, also stops the ops VM (its disk is kept). Bucket contents are never touched. Dry run by default.
# Usage: scripts/cloud/stop_all.sh [--ops] [--apply]
source "$(dirname "$0")/_common.sh" "$@"
OPS=0; for a in "$@"; do [[ "$a" == "--ops" ]] && OPS=1; done
while read -r name zone; do
  [[ -n "$name" ]] && run gcloud compute instances delete "$name" --zone="$zone" --project="$PROJECT_ID" --quiet
done < <(gcloud compute instances list --verbosity=error --project="$PROJECT_ID" --filter="labels.role=job" \
           --format="value(name,zone.basename())")
while read -r name zone; do
  [[ -n "$name" ]] && run gcloud compute disks delete "$name" --zone="$zone" --project="$PROJECT_ID" --quiet
done < <(gcloud compute disks list --verbosity=error --project="$PROJECT_ID" --filter="-users:* AND (labels.app=pts OR name~^pts-)" \
           --format="value(name,zone.basename())")
if [[ $OPS -eq 1 ]]; then
  run gcloud compute instances stop pts-ops --zone="$ZONE" --project="$PROJECT_ID" --quiet
fi
