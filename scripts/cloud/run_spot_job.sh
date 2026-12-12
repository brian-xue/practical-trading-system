#!/usr/bin/env bash
# Start one Spot VM that runs one command in the container, syncs results, then deletes itself.
# COMMAND must not contain single quotes.
# Usage: scripts/cloud/run_spot_job.sh NAME MACHINE_TYPE MAX_HOURS "COMMAND" [--apply]
# Example: scripts/cloud/run_spot_job.sh h1-rerun n2d-standard-4 1 \
#   "python scripts/run_experiment.py configs/experiments/h1_trend_long_history.yaml"
NAME="$1"; MACHINE="$2"; HOURS="$3"; CMD="$4"; shift 4
source "$(dirname "$0")/_common.sh" "$@"
STARTUP="$(mktemp)"
cat > "$STARTUP" <<SH
#!/bin/bash
# Container-Optimized OS: only /var and /home are writable; gcloud runs from Google's CLI image.
set -uo pipefail
W=/var/pts; mkdir -p \$W/data \$W/runs \$W/ledger \$W/reports
CLI="docker run --rm -v \$W:\$W gcr.io/google.com/cloudsdktool/google-cloud-cli:slim"
docker-credential-gcr configure-docker --registries=${REGION}-docker.pkg.dev
\$CLI gcloud storage rsync -r gs://$BUCKET/data \$W/data
# Start from the ledger and reports baked into the image, so trial numbers continue.
docker run --rm -v \$W:/out $IMAGE bash -c 'cp -r /app/ledger/. /out/ledger/ && cp -r /app/reports/. /out/reports/ 2>/dev/null; true'
docker run --rm -v \$W/data:/app/data -v \$W/runs:/app/runs -v \$W/ledger:/app/ledger \\
  -v \$W/reports:/app/reports $IMAGE bash -c '$CMD'
echo \$? > \$W/exit_code
for d in runs ledger reports; do \$CLI gcloud storage rsync -r \$W/\$d gs://$BUCKET/jobs/$NAME/\$d; done
\$CLI gcloud storage cp \$W/exit_code gs://$BUCKET/jobs/$NAME/exit_code
# Delete this VM (and its boot disk); if that fails, stop it so it no longer bills for CPU.
\$CLI gcloud compute instances delete pts-job-$NAME --zone=$ZONE --quiet || shutdown -h now
SH
run gcloud compute instances create "pts-job-$NAME" --project="$PROJECT_ID" --zone="$ZONE" \
    --machine-type="$MACHINE" --provisioning-model=SPOT --instance-termination-action=DELETE \
    --max-run-duration="${HOURS}h" --image-family=cos-stable --image-project=cos-cloud \
    --boot-disk-size=20GB --labels="$LABELS,role=job" \
    --scopes=storage-rw,logging-write,compute-rw --metadata-from-file=startup-script="$STARTUP"
echo "Results land in gs://$BUCKET/jobs/$NAME/. The VM deletes itself after the job or after ${HOURS}h."
