#!/usr/bin/env bash
# Gate 1: project, APIs and a budget with email alerts. Costs nothing by itself.
# Run only after Brian approves gate 1. Usage: scripts/cloud/setup_project.sh [--apply]
source "$(dirname "$0")/_common.sh"
run gcloud projects create "$PROJECT_ID" --labels="$LABELS"
run gcloud billing projects link "$PROJECT_ID" --billing-account="$BILLING_ACCOUNT"
run gcloud services enable compute.googleapis.com storage.googleapis.com \
    artifactregistry.googleapis.com billingbudgets.googleapis.com --project="$PROJECT_ID"
run gcloud billing budgets create --billing-account="$BILLING_ACCOUNT" \
    --display-name="pts-budget" --budget-amount="${BUDGET_USD}USD" \
    --filter-projects="projects/$PROJECT_ID" \
    --threshold-rule=percent=0.10 --threshold-rule=percent=0.25 --threshold-rule=percent=0.50 \
    --threshold-rule=percent=0.75 --threshold-rule=percent=0.90 --threshold-rule=percent=1.00 \
    --threshold-rule=percent=1.00,basis=forecasted-spend
echo "Next: check Billing > Overview shows the free trial credit and its expiry date."
