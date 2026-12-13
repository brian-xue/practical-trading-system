#!/usr/bin/env bash
# One Spot VM runs one command in the container as worker NAME, then deletes itself.
# Usage: scripts/cloud/run_spot_job.sh NAME MACHINE_TYPE MAX_HOURS "COMMAND" [--apply]
# Example:
#   scripts/cloud/run_spot_job.sh h1-long n2d-standard-4 2 \
#     "python scripts/run_experiment.py configs/experiments/h1_trend_long_history.yaml \
#      --snapshot 20261212-1796bade5d17 --skip-done"
#
# - Trials go to the worker's own shard (PTS_WORKER_ID=NAME), never to the main ledger, so
#   parallel jobs can't collide. Merge them with scripts/cloud/collect_job.sh.
# - Outputs are copied to gs://BUCKET/jobs/NAME/ every 2 minutes and at the end (run folders
#   with --no-clobber). If Spot preempts the VM, run the same command again: the new VM pulls
#   jobs/NAME/ first and --skip-done skips what already finished.
# - Refuses anything outside the approved scope in config.env. COMMAND must not contain '.
NAME="$1"; MACHINE="$2"; HOURS="$3"; CMD="$4"; shift 4
source "$(dirname "$0")/_common.sh" "$@"
[[ "$NAME" =~ ^[a-z0-9-]{1,40}$ ]] || { echo "NAME: lower-case letters, digits and - only" >&2; exit 1; }
VCPU="${MACHINE##*-}"
[[ "$VCPU" =~ ^[0-9]+$ ]] || { echo "Use a standard/highmem/highcpu type ending in its vCPU count" >&2; exit 1; }
(( VCPU <= MAX_JOB_VCPU )) || { echo "Outside scope: $VCPU vCPUs > MAX_JOB_VCPU=$MAX_JOB_VCPU" >&2; exit 1; }
(( HOURS >= 1 && HOURS <= MAX_JOB_HOURS )) || { echo "Outside scope: MAX_HOURS must be 1..$MAX_JOB_HOURS" >&2; exit 1; }
RUNNING=0
while read -r mt; do [[ -n "$mt" ]] && RUNNING=$(( RUNNING + ${mt##*-} )); done < <(
  gcloud compute instances list --verbosity=error --project="$PROJECT_ID" --filter="labels.role=job AND status=RUNNING" \
    --format="value(machineType.basename())" || true)
(( RUNNING + VCPU <= MAX_TOTAL_JOB_VCPU )) || {
  echo "Outside scope: $RUNNING job vCPUs running + $VCPU > MAX_TOTAL_JOB_VCPU=$MAX_TOTAL_JOB_VCPU" >&2; exit 1; }

STARTUP="$(mktemp)"
cat > "$STARTUP" <<SH
#!/bin/bash
# Container-Optimized OS: only /var and /home are writable; gcloud runs from Google's CLI image.
set -uo pipefail
BOOT=\$(date -u +%Y%m%dT%H%M%SZ)  # one log file per VM start, so a restart never overwrites the last log
W=/var/pts; mkdir -p \$W/data \$W/runs \$W/ledger \$W/reports
CLI="docker run --rm -v \$W:\$W gcr.io/google.com/cloudsdktool/google-cloud-cli:slim"
# /root is read-only on COS, so Docker's credential config must live somewhere writable.
export HOME=\$W/home; mkdir -p \$HOME
docker-credential-gcr configure-docker --registries=${REGION}-docker.pkg.dev >> \$W/job.log 2>&1
# A start clears the last run's exit_code, so its presence always means this run has finished.
\$CLI gcloud storage rm gs://$BUCKET/jobs/$NAME/exit_code 2>/dev/null || true
\$CLI gcloud storage rsync -r gs://$BUCKET/data \$W/data
# Ledger and reports baked into the image, then anything this job already wrote (restart).
docker run --rm -v \$W:/out $IMAGE bash -c 'cp -r /app/ledger/. /out/ledger/; cp -r /app/reports/. /out/reports/; true'
\$CLI gcloud storage rsync -r gs://$BUCKET/jobs/$NAME/ledger \$W/ledger 2>/dev/null || true
\$CLI gcloud storage rsync -r gs://$BUCKET/jobs/$NAME/runs \$W/runs 2>/dev/null || true
\$CLI gcloud storage rsync -r gs://$BUCKET/jobs/$NAME/reports/audit \$W/reports/audit 2>/dev/null || true
save() {
  \$CLI gcloud storage cp -r --no-clobber \$W/runs/* gs://$BUCKET/jobs/$NAME/runs/ 2>/dev/null
  \$CLI gcloud storage rsync -r \$W/ledger/shards gs://$BUCKET/jobs/$NAME/ledger/shards 2>/dev/null
  [ -d \$W/reports/audit ] && \$CLI gcloud storage rsync -r \$W/reports/audit gs://$BUCKET/jobs/$NAME/reports/audit 2>/dev/null
  \$CLI gcloud storage cp \$W/job.log gs://$BUCKET/jobs/$NAME/logs/\$(hostname)-\$BOOT.log 2>/dev/null
}
( while sleep 120; do save; done ) &
docker run --rm -e PTS_WORKER_ID=$NAME -v \$W/data:/app/data -v \$W/runs:/app/runs \\
  -v \$W/ledger:/app/ledger -v \$W/reports:/app/reports $IMAGE bash -c '$CMD' 2>&1 | tee -a \$W/job.log
echo \${PIPESTATUS[0]} > \$W/exit_code
save
\$CLI gcloud storage cp \$W/exit_code gs://$BUCKET/jobs/$NAME/exit_code
# Delete this VM and its boot disk; if that fails, stop it so it no longer bills for CPU.
\$CLI gcloud compute instances delete pts-job-$NAME --zone=$ZONE --quiet || shutdown -h now
SH
run gcloud compute instances create "pts-job-$NAME" --project="$PROJECT_ID" --zone="$ZONE" \
    --machine-type="$MACHINE" --provisioning-model=SPOT --instance-termination-action=DELETE \
    --max-run-duration="${HOURS}h" --image-family=cos-stable --image-project=cos-cloud \
    --boot-disk-size=20GB --boot-disk-auto-delete --no-address --labels="$LABELS,role=job" \
    --scopes=storage-rw,logging-write,compute-rw --metadata=google-logging-enabled=true \
    --metadata-from-file=startup-script="$STARTUP"
echo "Logs: gs://$BUCKET/jobs/$NAME/logs/ (every 2 minutes) and Cloud Logging (Logs Explorer, resource gce_instance)."
echo "Outputs: gs://$BUCKET/jobs/$NAME/. The VM deletes itself when done, preempted, or after ${HOURS}h."
