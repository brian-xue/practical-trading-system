#!/usr/bin/env bash
# Checks to run once, before relying on the cloud for research. Each prints what it found.
#   quotas       read-only: real Free Trial vCPU, Spot and disk quotas (set MAX_TOTAL_JOB_VCPU from it)
#   spot-expiry  start a tiny Spot VM with a 10-minute limit that just sleeps; after ~12 minutes run
#                'check' and confirm the VM and its disk are gone (termination action DELETE)
#   resume       start the H-1 long-history job, then delete its VM after the first variant is saved;
#                rerun the same job and confirm finished variants are skipped, each logged once
#   check        list leftover job VMs and unattached disks (should be none)
# Usage: scripts/cloud/verify_platform.sh quotas|spot-expiry|resume|check [--apply]
STEP="${1:-}"; shift || true
source "$(dirname "$0")/_common.sh" "$@"
case "$STEP" in
  quotas)
    gcloud compute project-info describe --project="$PROJECT_ID" \
      --flatten="quotas[]" --format="table(quotas.metric,quotas.limit,quotas.usage)" \
      | grep -E "METRIC|CPUS_ALL_REGIONS|GPUS_ALL_REGIONS|IN_USE_ADDRESSES" || true
    gcloud compute regions describe "$REGION" --project="$PROJECT_ID" \
      --flatten="quotas[]" --format="table(quotas.metric,quotas.limit,quotas.usage)" \
      | grep -E "METRIC|^CPUS |N2D_CPUS|PREEMPTIBLE_CPUS|SSD_TOTAL_GB|DISKS_TOTAL_GB|IN_USE_ADDRESSES" || true
    echo "Spot VMs count against PREEMPTIBLE_CPUS when it is above 0, otherwise the normal CPU quotas."
    echo "Set MAX_TOTAL_JOB_VCPU in config.env to the lower of those, minus the ops VM's 2 vCPUs."
    ;;
  spot-expiry)
    run gcloud compute instances create pts-job-expiry-test --project="$PROJECT_ID" --zone="$ZONE" \
      --machine-type=e2-small --provisioning-model=SPOT --instance-termination-action=DELETE \
      --max-run-duration=10m --image-family=cos-stable --image-project=cos-cloud --no-address \
      --boot-disk-auto-delete --labels="$LABELS,role=job" --metadata=startup-script='sleep 3600'
    echo "Wait about 12 minutes, then: scripts/cloud/verify_platform.sh check"
    ;;
  resume)
    CMD="python scripts/run_experiment.py configs/experiments/h1_trend_long_history.yaml --snapshot 20261212-1796bade5d17 --skip-done"
    echo "1) Start: scripts/cloud/run_spot_job.sh resume-test n2d-standard-2 1 \"$CMD\" --apply"
    echo "2) Watch: gcloud storage ls gs://$BUCKET/jobs/resume-test/runs/  (wait for the first run folder)"
    echo "3) Simulate preemption: gcloud compute instances delete pts-job-resume-test --zone=$ZONE --quiet"
    echo "4) Rerun step 1 and wait for gs://$BUCKET/jobs/resume-test/exit_code"
    echo "5) scripts/cloud/collect_job.sh resume-test --apply  -> each variant must appear once"
    echo "6) uv run python scripts/compare_runs.py --worker resume-test --allow-commit-change  -> matches the Mac runs"
    ;;
  check)
    echo "Job VMs:";         gcloud compute instances list --verbosity=error --project="$PROJECT_ID" --filter="labels.role=job"
    echo "Unattached disks:"; gcloud compute disks list --verbosity=error --project="$PROJECT_ID" --filter="-users:*"
    ;;
  *) echo "usage: verify_platform.sh quotas|spot-expiry|resume|check [--apply]" >&2; exit 2 ;;
esac
