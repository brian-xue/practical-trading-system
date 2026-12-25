#!/usr/bin/env bash
# A dedicated service account for the ops VM, so that nothing on the VM can replace or delete
# objects in the bucket. Everything the VM writes is write-once (--no-clobber, new names), which
# needs create and read; overwriting or deleting an object needs storage.objects.delete, which
# this account does not get. The default compute account usually has the project Editor role,
# which includes delete, so a bug or an intruder on the VM could rewrite old snapshots with it.
# Usage: scripts/cloud/setup_ops_identity.sh [--apply]     (run before create_ops_vm.sh)
source "$(dirname "$0")/_common.sh"
SA_NAME=pts-ops-vm
SA="$SA_NAME@$PROJECT_ID.iam.gserviceaccount.com"
if gcloud iam service-accounts describe "$SA" --project="$PROJECT_ID" >/dev/null 2>&1; then
  echo "Service account $SA exists."
else
  run gcloud iam service-accounts create "$SA_NAME" --project="$PROJECT_ID" \
      --display-name="PTS ops VM (create and read only on the bucket)"
fi
# Bucket: create new objects and read them back. No delete, so no overwrite.
for role in roles/storage.objectCreator roles/storage.objectViewer; do
  run gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
      --member="serviceAccount:$SA" --role="$role"
done
# Pull the image, write logs (the heartbeat and error alerts read them) and metrics.
run gcloud artifacts repositories add-iam-policy-binding pts --location="$REGION" --project="$PROJECT_ID" \
    --member="serviceAccount:$SA" --role=roles/artifactregistry.reader
for role in roles/logging.logWriter roles/monitoring.metricWriter; do
  run gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$SA" \
      --role="$role" --condition=None
done
echo "Next: scripts/cloud/create_ops_vm.sh, which runs the VM as $SA."
