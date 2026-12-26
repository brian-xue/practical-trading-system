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
# A new service account can take a minute or two to be visible to other services: a binding
# made right after the create can fail with "Service account ... does not exist" (Brian's first
# run, 2026-12-26). Retry only that error, every 15 s for up to 3 minutes; any other error stops.
# Adding a binding that is already there is a no-op, so rerunning this script is safe.
bind() {
  if [[ $APPLY -eq 0 ]]; then echo "[dry run] $*"; return 0; fi
  echo "+ $*"
  local i err; err="$(mktemp)"
  for i in $(seq 1 12); do
    if "$@" 2>"$err" >/dev/null; then rm -f "$err"; echo "  bound"; return 0; fi
    if grep -q "does not exist" "$err" && [[ $i -lt 12 ]]; then
      echo "  the new service account is not visible yet; retrying in 15 s ($i of 11)"
      sleep 15
    else
      cat "$err" >&2; rm -f "$err"; return 1
    fi
  done
}
# Bucket: create new objects and read them back. No delete, so no overwrite.
for role in roles/storage.objectCreator roles/storage.objectViewer; do
  bind gcloud storage buckets add-iam-policy-binding "gs://$BUCKET" \
      --member="serviceAccount:$SA" --role="$role"
done
# Pull the image, write logs (the heartbeat and error alerts read them) and metrics.
bind gcloud artifacts repositories add-iam-policy-binding pts --location="$REGION" --project="$PROJECT_ID" \
    --member="serviceAccount:$SA" --role=roles/artifactregistry.reader
for role in roles/logging.logWriter roles/monitoring.metricWriter; do
  bind gcloud projects add-iam-policy-binding "$PROJECT_ID" --member="serviceAccount:$SA" \
      --role="$role" --condition=None
done
echo "Next: scripts/cloud/create_ops_vm.sh, which runs the VM as $SA."
