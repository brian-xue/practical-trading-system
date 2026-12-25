#!/usr/bin/env bash
# Email alerts for the shadow system: one policy for any PTS_ALERT log line, one for a missing
# heartbeat, plus a budget alert on the billing account. Dry run unless --apply.
# Usage: scripts/cloud/setup_ops_alerts.sh EMAIL [--apply]
# Check current Cloud Monitoring alerting prices before --apply (alert policies may be billed).
source "$(dirname "$0")/_common.sh"
EMAIL="${1:?email address for alerts}"
ROOT="$(cd "$HERE/../.." && pwd)"
run gcloud logging metrics create pts_shadow_runs --project="$PROJECT_ID" \
    --description="PTS shadow timer runs that ended normally (run_complete, nothing_to_do or waiting_for_data)" \
    --log-filter='resource.type="gce_instance" AND (jsonPayload.message:"\"event\": \"run_complete\"" OR jsonPayload.message:"\"event\": \"nothing_to_do\"" OR jsonPayload.message:"\"event\": \"waiting_for_data\"")'
if [[ $APPLY -eq 1 ]]; then
  CH=$(gcloud beta monitoring channels create --project="$PROJECT_ID" --display-name="PTS alerts" \
       --type=email --channel-labels=email_address="$EMAIL" --format='value(name)')
else
  CH="projects/$PROJECT_ID/notificationChannels/DRY-RUN"; echo "[dry run] create email channel for $EMAIL"
fi
for p in alert_policy_errors alert_policy_heartbeat; do
  f="$(mktemp)"; sed "s#\"CHANNEL\"#\"$CH\"#" "$ROOT/deploy/ops/$p.json" > "$f"
  run gcloud alpha monitoring policies create --project="$PROJECT_ID" --policy-from-file="$f"
done
run gcloud billing budgets create --billing-account="$BILLING_ACCOUNT" --display-name="PTS monthly" \
    --budget-amount=25USD --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0
