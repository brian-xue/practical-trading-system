#!/usr/bin/env bash
# Email alerts for the shadow system: one policy for any PTS_ALERT log line, one for a missing
# heartbeat (no normal run ending for 2 hours: process or VM down; data retries still count as
# runs), plus a $25 monthly budget alert for this project. Dry run unless --apply.
# Safe to rerun: each item that already exists (same metric name, an email channel for the same
# address, a policy with the same display name, a budget with the same name) is skipped, so a
# second run creates nothing twice. The existence checks are read-only and run in the dry run too.
# Usage: scripts/cloud/setup_ops_alerts.sh EMAIL [--apply]
# Needs the gcloud alpha and beta components. Check current Cloud Monitoring alerting prices
# before --apply (alert policies may be billed).
source "$(dirname "$0")/_common.sh"
EMAIL="${1:?email address for alerts}"
ROOT="$(cd "$HERE/../.." && pwd)"
skip() { echo "already done: $*"; }

if gcloud logging metrics describe pts_shadow_runs --project="$PROJECT_ID" >/dev/null 2>&1; then
  skip "log metric pts_shadow_runs exists"
else
  run gcloud logging metrics create pts_shadow_runs --project="$PROJECT_ID" \
      --description="PTS shadow timer runs that ended normally (run_complete, nothing_to_do or waiting_for_data)" \
      --log-filter='resource.type="gce_instance" AND (jsonPayload.message:"\"event\": \"run_complete\"" OR jsonPayload.message:"\"event\": \"nothing_to_do\"" OR jsonPayload.message:"\"event\": \"waiting_for_data\"")'
fi

CH="$(gcloud beta monitoring channels list --project="$PROJECT_ID" \
      --filter="type=\"email\" AND labels.email_address=\"$EMAIL\"" --format='value(name)' | head -n 1)"
if [[ -n "$CH" ]]; then
  skip "email channel for $EMAIL exists ($CH)"
elif [[ $APPLY -eq 1 ]]; then
  CH=$(gcloud beta monitoring channels create --project="$PROJECT_ID" --display-name="PTS alerts" \
       --type=email --channel-labels=email_address="$EMAIL" --format='value(name)')
  [[ -n "$CH" ]] || { echo "Could not create the email channel." >&2; exit 1; }
  echo "+ created email channel $CH"
else
  CH="projects/$PROJECT_ID/notificationChannels/DRY-RUN"; echo "[dry run] create email channel for $EMAIL"
fi

# A failed listing stops the script: an unknown list is never read as "none yet".
POLICIES="$(gcloud alpha monitoring policies list --project="$PROJECT_ID" --format='value(displayName)')" \
  || { echo "Could not list alert policies; nothing created." >&2; exit 1; }
for p in alert_policy_errors alert_policy_heartbeat; do
  src="$ROOT/deploy/ops/$p.json"
  name="$(sed -n 's/^  "displayName": "\(.*\)",$/\1/p' "$src" | head -n 1)"
  [[ -n "$name" ]] || { echo "No displayName in $src" >&2; exit 1; }
  if grep -qxF "$name" <<<"$POLICIES"; then
    skip "alert policy \"$name\" exists"
    continue
  fi
  f="$(mktemp)"; sed "s#\"CHANNEL\"#\"$CH\"#" "$src" > "$f"
  run gcloud alpha monitoring policies create --project="$PROJECT_ID" --policy-from-file="$f"
  rm -f "$f"
done

BUDGETS="$(gcloud billing budgets list --billing-account="$BILLING_ACCOUNT" --format='value(displayName)')" \
  || { echo "Could not list budgets; the budget was not created." >&2; exit 1; }
if grep -qxF "PTS monthly" <<<"$BUDGETS"; then
  skip "budget \"PTS monthly\" exists"
else
  run gcloud billing budgets create --billing-account="$BILLING_ACCOUNT" --display-name="PTS monthly" \
      --budget-amount=25USD --filter-projects="projects/$PROJECT_ID" \
      --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0
fi
