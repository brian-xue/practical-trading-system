#!/usr/bin/env bash
# Project, APIs, budget alerts and locked-down firewall. Costs nothing by itself.
# Safe to rerun: each step checks whether it is already done and skips it if so.
# The project, billing and budget checks run first and are read-only; if one cannot be read, the
# script stops before it changes anything. It never switches a project to another billing account.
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

stop() { echo "STOP: $*" >&2; echo "Nothing was changed by this step or any after it." >&2; exit 1; }

# -- Read-only checks first: project, billing link and budgets, before anything is changed --------
if gcloud projects describe "$PROJECT_ID" --format="value(projectId)" >/dev/null 2>&1; then
  NEW_PROJECT=0
else
  NEW_PROJECT=1
fi

# Billing has four states, and only one of them leads to a link:
#   linked to $BILLING_ACCOUNT   -> nothing to do
#   confirmed not linked         -> link it (the query worked and names no billing account)
#   linked to another account    -> STOP: this script never switches billing accounts
#   unknown (the query failed)   -> STOP: nothing is planned or changed
# A project that does not exist yet has no billing link, so it counts as not linked.
if [[ $NEW_PROJECT -eq 1 ]]; then
  BILLING_STATE=unlinked
else
  BILLING_INFO="$(gcloud billing projects describe "$PROJECT_ID"       --format="value(billingEnabled,billingAccountName)")"     || stop "could not read the billing link of $PROJECT_ID (permission, network or API error). Check it in Cloud Console > Billing > My projects, then rerun."
  LINKED="$(printf '%s\n' "$BILLING_INFO" | sed -n '1p' | cut -f2)"
  case "$LINKED" in
    "billingAccounts/$BILLING_ACCOUNT")
      [[ "$(printf '%s\n' "$BILLING_INFO" | sed -n '1p' | cut -f1)" == True ]] \
        || stop "$PROJECT_ID is linked to $BILLING_ACCOUNT but billing is not enabled (the account may be closed or the trial over). Check Cloud Console > Billing; this script changes nothing about it."
      BILLING_STATE=linked ;;
    "") BILLING_STATE=unlinked ;;
    billingAccounts/*)
      stop "$PROJECT_ID is linked to $LINKED, not billingAccounts/$BILLING_ACCOUNT from config.env. This script never switches billing accounts: fix config.env or change the link yourself in Cloud Console, then rerun." ;;
    *) stop "unexpected billing answer for $PROJECT_ID: \"$BILLING_INFO\"" ;;
  esac
fi

# A failed budget listing is not "no budget yet".
if [[ $NEW_PROJECT -eq 1 ]]; then
  BUDGETS=""
else
  BUDGETS="$(gcloud billing budgets list --billing-project="$PROJECT_ID" --billing-account="$BILLING_ACCOUNT" \
      --format="value(displayName)")" \
    || stop "could not list budgets on billingAccounts/$BILLING_ACCOUNT; no budget was planned or created."
fi

# -- Changes ----------------------------------------------------------------------------------------
if [[ $NEW_PROJECT -eq 0 ]]; then
  skip "project $PROJECT_ID exists"
else
  run gcloud projects create "$PROJECT_ID" --labels="$LABELS"
fi

if [[ $BILLING_STATE == linked ]]; then
  skip "billing linked to $BILLING_ACCOUNT"
else
  echo "billing: $PROJECT_ID has no billing account; it will be linked to $BILLING_ACCOUNT"
  run gcloud billing projects link "$PROJECT_ID" --billing-account="$BILLING_ACCOUNT"
fi

# Enabling an API that is already on is a no-op.
# iam: setup_ops_identity.sh creates the VM's service account through the IAM API.
run gcloud services enable compute.googleapis.com storage.googleapis.com \
    artifactregistry.googleapis.com iam.googleapis.com billingbudgets.googleapis.com --project="$PROJECT_ID"

# Email alerts as Free Trial credit is used (the trial itself stops billing at the limit).
if grep -qx "pts-research-scope" <<<"$BUDGETS"; then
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
