#!/usr/bin/env bash
# Email alerts for the shadow system: one policy for any PTS_ALERT log line, one for a missing
# heartbeat (no normal run ending for 2 hours: process or VM down; data retries still count as
# runs), plus a $25 monthly budget alert for this project. Dry run unless --apply.
#
# The script works in four steps, and nothing is created before the first three have finished:
#   1. discover: list what exists (log metrics, email channels, alert policies, budgets). A failed
#      listing stops the script with nothing created: an unknown list is never read as "none yet".
#   2. validate: check the email address and both policy files.
#   3. plan: print, for each of the five items, whether it will be created or is already there.
#   4. apply (only with --apply): create the planned items in order. If one fails, the script
#      stops and says which items it created and which are left; a rerun skips what exists.
# Safe to rerun: an item that already exists (same metric name, an email channel for the same
# address, a policy with the same display name, a budget with the same name) is skipped.
# Usage: scripts/cloud/setup_ops_alerts.sh EMAIL [--apply]
# Needs the gcloud alpha and beta components. Check current Cloud Monitoring alerting prices
# before --apply (alert policies may be billed).
source "$(dirname "$0")/_common.sh"
EMAIL="${1:?email address for alerts}"
ROOT="$(cd "$HERE/../.." && pwd)"
METRIC=pts_shadow_runs
BUDGET="PTS monthly"
POLICY_FILES=(alert_policy_errors alert_policy_heartbeat)

stop() { echo "STOP: $*" >&2; echo "Nothing was created." >&2; exit 1; }

# -- 1. discover (read-only) --------------------------------------------------------------------
METRICS="$(gcloud logging metrics list --project="$PROJECT_ID" --format='value(name)')" \
  || stop "could not list log metrics"
CHANNELS="$(gcloud beta monitoring channels list --project="$PROJECT_ID" \
      --filter="type=\"email\" AND labels.email_address=\"$EMAIL\"" --format='value(name)')" \
  || stop "could not list notification channels"
POLICIES="$(gcloud alpha monitoring policies list --project="$PROJECT_ID" --format='value(displayName)')" \
  || stop "could not list alert policies"
BUDGETS="$(gcloud billing budgets list --billing-account="$BILLING_ACCOUNT" --format='value(displayName)')" \
  || stop "could not list budgets"

# -- 2. validate ----------------------------------------------------------------------------------
[[ "$EMAIL" =~ ^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$ ]] || stop "\"$EMAIL\" is not an email address"
NAMES=()
for p in "${POLICY_FILES[@]}"; do
  src="$ROOT/deploy/ops/$p.json"
  [[ -f "$src" ]] || stop "missing $src"
  name="$(sed -n 's/^  "displayName": "\(.*\)",$/\1/p' "$src" | head -n 1)"
  [[ -n "$name" ]] || stop "no displayName in $src"
  grep -q '"CHANNEL"' "$src" || stop "$src has no \"CHANNEL\" placeholder for the email channel"
  NAMES+=("$name")
done

# -- 3. plan --------------------------------------------------------------------------------------
CH="$(printf '%s\n' "$CHANNELS" | sed -n '1p')"
PLAN=()
plan() { # plan KEY "description" EXISTS(0/1)
  if [[ "$3" -eq 1 ]]; then echo "already done: $2"; else echo "plan: create $2"; PLAN+=("$1"); fi
}
grep -qxF "$METRIC" <<<"$METRICS" && have=1 || have=0
plan metric "log metric $METRIC" "$have"
[[ -n "$CH" ]] && have=1 || have=0
plan channel "email channel for $EMAIL${CH:+ ($CH)}" "$have"
for i in "${!POLICY_FILES[@]}"; do
  grep -qxF "${NAMES[$i]}" <<<"$POLICIES" && have=1 || have=0
  plan "policy:$i" "alert policy \"${NAMES[$i]}\"" "$have"
done
grep -qxF "$BUDGET" <<<"$BUDGETS" && have=1 || have=0
plan budget "budget \"$BUDGET\" (\$25 a month, this project only)" "$have"

if [[ ${#PLAN[@]} -eq 0 ]]; then echo "Everything is in place; nothing to create."; exit 0; fi
if [[ $APPLY -ne 1 ]]; then
  echo "[dry run] ${#PLAN[@]} item(s) would be created. Rerun with --apply to create them."
  exit 0
fi

# -- 4. apply -------------------------------------------------------------------------------------
DONE=()
failed() { # failed KEY
  echo "STOP: creating $1 failed." >&2
  echo "Created in this run: ${DONE[*]:-none}." >&2
  local left=() k seen=0
  for k in "${PLAN[@]}"; do [[ "$k" == "$1" ]] && seen=1; [[ $seen -eq 1 ]] && left+=("$k"); done
  echo "Not created: ${left[*]}. A rerun skips what exists and creates the rest." >&2
  exit 1
}
for key in "${PLAN[@]}"; do
  case "$key" in
    metric)
      echo "+ create log metric $METRIC"
      gcloud logging metrics create "$METRIC" --project="$PROJECT_ID" \
        --description="PTS shadow timer runs that ended normally (run_complete, nothing_to_do or waiting_for_data)" \
        --log-filter='resource.type="gce_instance" AND (jsonPayload.message:"\"event\": \"run_complete\"" OR jsonPayload.message:"\"event\": \"nothing_to_do\"" OR jsonPayload.message:"\"event\": \"waiting_for_data\"")' \
        || failed metric ;;
    channel)
      echo "+ create email channel for $EMAIL"
      CH="$(gcloud beta monitoring channels create --project="$PROJECT_ID" --display-name="PTS alerts" \
            --type=email --channel-labels=email_address="$EMAIL" --format='value(name)')" || failed channel
      [[ -n "$CH" ]] || failed channel
      echo "  created $CH" ;;
    policy:*)
      i="${key#policy:}"
      [[ -n "$CH" ]] || failed "$key"
      f="$(mktemp)"; sed "s#\"CHANNEL\"#\"$CH\"#" "$ROOT/deploy/ops/${POLICY_FILES[$i]}.json" > "$f"
      echo "+ create alert policy \"${NAMES[$i]}\""
      # A log metric made a moment ago can take up to 10 minutes to reach Monitoring; only that
      # error is retried (every 30 s, up to 10 minutes). Any other error stops at once.
      err="$(mktemp)"; ok=0
      for try in $(seq 1 21); do
        if gcloud alpha monitoring policies create --project="$PROJECT_ID" --policy-from-file="$f" 2>"$err"; then
          ok=1; break
        fi
        if grep -q "Cannot find metric" "$err" && [[ $try -lt 21 ]]; then
          echo "  the new log metric is not visible to Monitoring yet; retrying in ${PTS_RETRY_SECONDS:-30} s ($try of 20)"
          sleep "${PTS_RETRY_SECONDS:-30}"
        else
          break
        fi
      done
      [[ $ok -eq 1 ]] || cat "$err" >&2
      rm -f "$err" "$f"
      [[ $ok -eq 1 ]] || failed "$key" ;;
    budget)
      echo "+ create budget \"$BUDGET\""
      gcloud billing budgets create --billing-account="$BILLING_ACCOUNT" --display-name="$BUDGET" \
        --budget-amount=25USD --filter-projects="projects/$PROJECT_ID" \
        --threshold-rule=percent=0.5 --threshold-rule=percent=0.9 --threshold-rule=percent=1.0 \
        || failed budget ;;
  esac
  DONE+=("$key")
done
echo "Created: ${DONE[*]}."
