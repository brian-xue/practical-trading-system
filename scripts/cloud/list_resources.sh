#!/usr/bin/env bash
# Read-only: everything in the project that can cost money. Safe to run any time.
source "$(dirname "$0")/_common.sh" --apply
gcloud compute instances list --project="$PROJECT_ID" \
  --format="table(name,zone.basename(),machineType.basename(),status,scheduling.provisioningModel,labels,creationTimestamp)"
gcloud compute disks list --project="$PROJECT_ID" --format="table(name,sizeGb,users.len():label=ATTACHED,labels)"
gcloud compute addresses list --project="$PROJECT_ID"
gcloud storage du -s "gs://$BUCKET" 2>/dev/null || echo "(no bucket yet)"
UNLABELLED=$(gcloud compute instances list --project="$PROJECT_ID" --filter="NOT labels.app=pts" --format="value(name)")
[[ -z "$UNLABELLED" ]] || echo "WARNING: instances without app=pts label: $UNLABELLED"
