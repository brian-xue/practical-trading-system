#!/usr/bin/env bash
# Stop every pts VM. With --delete, also delete job VMs and unattached disks. Dry run by default.
# Usage: scripts/cloud/stop_all.sh [--delete] [--apply]
source "$(dirname "$0")/_common.sh" "$@"
DELETE=0; for a in "$@"; do [[ "$a" == "--delete" ]] && DELETE=1; done
while read -r name zone; do
  [[ -n "$name" ]] || continue
  run gcloud compute instances stop "$name" --zone="$zone" --project="$PROJECT_ID" --quiet
done < <(gcloud compute instances list --project="$PROJECT_ID" --filter="labels.app=pts AND status=RUNNING" \
           --format="value(name,zone.basename())")
if [[ $DELETE -eq 1 ]]; then
  while read -r name zone; do
    [[ -n "$name" ]] || continue
    run gcloud compute instances delete "$name" --zone="$zone" --project="$PROJECT_ID" --quiet
  done < <(gcloud compute instances list --project="$PROJECT_ID" --filter="labels.role=job" \
             --format="value(name,zone.basename())")
  while read -r name zone; do
    [[ -n "$name" ]] || continue
    run gcloud compute disks delete "$name" --zone="$zone" --project="$PROJECT_ID" --quiet
  done < <(gcloud compute disks list --project="$PROJECT_ID" --filter="-users:*" \
             --format="value(name,zone.basename())")
fi
