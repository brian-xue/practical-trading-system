#!/usr/bin/env bash
# Project, APIs, budget alerts and locked-down firewall. Costs nothing by itself.
# Safe to rerun: each step checks whether it is already done and skips it if so.
# Usage: scripts/cloud/setup_project.sh [--apply]
# First confirm in Cloud Console > Billing > Overview that the account is on the Free Trial
# (it shows the credit left, days remaining and an "Activate full account" button). Do not
# press that button: activating a full account is a billing upgrade and needs Brian's approval.
# A Free Trial billing account allows only a few linked projects. If linking fails with
# "Cloud billing quota exceeded", unlink an old project from billing first:
#   gcloud billing projects list --billing-account=$BILLING_ACCOUNT
#   gcloud billing projects unlink OLD_PROJECT_ID
source "$(dirname "$0")/_common.sh"
skip() { echo "already done: $*"; }

if gcloud projects describe "$PROJECT_ID" --format="value(projectId)" >/dev/null 2>&1; then
  skip "project $PROJECT_ID exists"
else
  run gcloud projects create "$PROJECT_ID" --labels="$LABELS"
fi

LINKED="$(gcloud billing projects describe "$PROJECT_ID" --format="value(billingAccountName)" 2>/dev/null || true)"
if [[ "$LINKED" == "billingAccounts/$BILLING_ACCOUNT" ]]; then
  skip "billing linked to $BILLING_ACCOUNT"
else
  run gcloud billing projects link "$PROJECT_ID" --billing-account="$BILLING_ACCOUNT"
fi

# Enabling an API that is already on is a no-op.
run gcloud services enable compute.googleapis.com storage.googleapis.com \
    artifactregistry.googleapis.com billingbudgets.googleapis.com --project="$PROJECT_ID"

# Email alerts as Free Trial credit is used (the trial itself stops billing at the limit).
if gcloud billing budgets list --billing-project="$PROJECT_ID" --billing-account="$BILLING_ACCOUNT" \
     --format="value(displayName)" 2>/dev/null | grep -qx "pts-research-scope"; then
  skip "budget pts-research-scope exists"
else
  run gcloud billing budgets create --billing-project="$PROJECT_ID" --billing-account="$BILLING_ACCOUNT" \
      --display-name="pts-research-scope" --budget-amount="${SCOPE_SPEND_USD}USD" \
      --filter-projects="projects/$PROJECT_ID" \
      --threshold-rule=percent=0.25 --threshold-rule=percent=0.50 --threshold-rule=percent=0.75 \
      --threshold-rule=percent=0.90 --threshold-rule=percent=1.00 \
      --threshold-rule=percent=1.00,basis=forecasted-spend
fi

# The default network allows SSH and RDP from anywhere. Replace that with SSH through IAP only.
# Right after the Compute API is first enabled, the default network can take a minute to appear.
RULES=""
for _ in 1 2 3 4 5 6; do
  RULES="$(gcloud compute firewall-rules list --project="$PROJECT_ID" --format="value(name)" 2>/dev/null || true)"
  [[ -n "$RULES" || $APPLY -eq 0 ]] && break
  sleep 10
done
if [[ -z "$RULES" ]]; then
  echo "Could not list firewall rules yet; rerun this script in a minute to finish the firewall steps."
fi
for r in default-allow-ssh default-allow-rdp; do
  if [[ -z "$RULES" ]]; then
    echo "will check firewall rule $r on --apply"
  elif grep -qx "$r" <<<"$RULES"; then
    run gcloud compute firewall-rules delete "$r" --project="$PROJECT_ID" --quiet
  else
    skip "firewall rule $r removed"
  fi
done
if [[ -n "$RULES" ]] && grep -qx "allow-ssh-from-iap" <<<"$RULES"; then
  skip "firewall rule allow-ssh-from-iap exists"
else
  run gcloud compute firewall-rules create allow-ssh-from-iap --project="$PROJECT_ID" --network=default \
      --direction=INGRESS --allow=tcp:22 --source-ranges=35.235.240.0/20
fi

# Job VMs have no external IP; Private Google Access lets them reach the bucket and registry.
# Setting it again when it is already on is a no-op.
run gcloud compute networks subnets update default --region="$REGION" --project="$PROJECT_ID" \
    --enable-private-ip-google-access
echo "Next: scripts/cloud/verify_platform.sh quotas"
