#!/usr/bin/env bash
# Project, APIs, budget alerts and locked-down firewall. Costs nothing by itself.
# Usage: scripts/cloud/setup_project.sh [--apply]
# First confirm in Cloud Console > Billing > Overview that the account is on the Free Trial
# (it shows the credit left, days remaining and an "Activate full account" button). Do not
# press that button: activating a full account is a billing upgrade and needs Brian's approval.
source "$(dirname "$0")/_common.sh"
run gcloud projects create "$PROJECT_ID" --labels="$LABELS"
run gcloud billing projects link "$PROJECT_ID" --billing-account="$BILLING_ACCOUNT"
run gcloud services enable compute.googleapis.com storage.googleapis.com \
    artifactregistry.googleapis.com billingbudgets.googleapis.com --project="$PROJECT_ID"
# Email alerts as Free Trial credit is used (the trial itself stops billing at the limit).
run gcloud billing budgets create --billing-project="$PROJECT_ID" --billing-account="$BILLING_ACCOUNT" \
    --display-name="pts-research-scope" --budget-amount="${SCOPE_SPEND_USD}USD" \
    --filter-projects="projects/$PROJECT_ID" \
    --threshold-rule=percent=0.25 --threshold-rule=percent=0.50 --threshold-rule=percent=0.75 \
    --threshold-rule=percent=0.90 --threshold-rule=percent=1.00 \
    --threshold-rule=percent=1.00,basis=forecasted-spend
# The default network allows SSH and RDP from anywhere. Replace that with SSH through IAP only.
run gcloud compute firewall-rules delete default-allow-ssh default-allow-rdp --project="$PROJECT_ID" --quiet
run gcloud compute firewall-rules create allow-ssh-from-iap --project="$PROJECT_ID" --network=default \
    --direction=INGRESS --allow=tcp:22 --source-ranges=35.235.240.0/20
# Job VMs have no external IP; Private Google Access lets them reach the bucket and registry.
run gcloud compute networks subnets update default --region="$REGION" --project="$PROJECT_ID" \
    --enable-private-ip-google-access
echo "Next: scripts/cloud/verify_platform.sh quotas"
