#!/usr/bin/env bash
# Read-only preflight and inventory for the first shadow deployment. Run it on the Mac from the
# repository root:   bash scripts/cloud/preflight_ops_shadow.sh
# It creates, changes, uploads and SSHes into nothing, and it never prints or sources the API key:
# every cloud call goes through ro(), which refuses any gcloud verb that is not a listing or a
# description. Works with the macOS system bash (3.2).
#
# Each check prints OK, WARN or STOP. A listing that fails counts as STOP ("unknown"), never as
# "nothing there". Exit 0: no STOP lines (read the WARN lines). Exit 1: at least one STOP line.
set -uo pipefail
if [[ "$#" != 0 ]]; then
  echo "Usage: bash scripts/cloud/preflight_ops_shadow.sh   (read only, no arguments)" >&2
  exit 2
fi
cd "$(dirname "$0")/../.." || exit 2
# The config the forward ledger will record (Brian, 2026-12-25: keep shadow_v1.yaml exactly).
EXPECTED_CONFIG_SHA=ed078931aeb0d0866072efebcc4ebfd0048345208d64be2d34db41092ef147a9
BRANCH_EXPECTED=feat/phase5-shadow-ops
STOPS=0; WARNS=0
ok()   { echo "  OK    $*"; }
warn() { echo "  WARN  $*"; WARNS=$((WARNS + 1)); }
stop() { echo "  STOP  $*"; STOPS=$((STOPS + 1)); }
fatal() { stop "$*"; echo; echo "Preflight stopped early: $STOPS STOP, $WARNS WARN."; exit 1; }
ERR="$(mktemp)"; trap 'rm -f "$ERR"' EXIT
export CLOUDSDK_CORE_DISABLE_PROMPTS=1
ro() {  # run a read-only gcloud command; refuse anything that could change state
  local w
  for w in "$@"; do
    case "$w" in
      create|delete|update|patch|add-iam-policy-binding|remove-iam-policy-binding|set-iam-policy|\
      link|unlink|enable|disable|scp|ssh|cp|mv|rm|rsync|write|start|stop|reset|resume|deploy|\
      configure-docker|install|import|activate|login|set)
        echo "preflight refused a non-read-only call: $*" >&2; return 97 ;;
    esac
  done
  "$@" 2>"$ERR"
}
sha() { if command -v shasum >/dev/null 2>&1; then shasum -a 256 "$1"; else sha256sum "$1"; fi | cut -d' ' -f1; }

echo "1. Checkout and configuration"
for tool in git docker gcloud; do
  command -v "$tool" >/dev/null 2>&1 || fatal "Missing $tool."
done
branch="$(git rev-parse --abbrev-ref HEAD 2>/dev/null)"
commit="$(git rev-parse --verify HEAD 2>/dev/null)" || fatal "Not a git checkout."
[[ "$branch" == "$BRANCH_EXPECTED" || "$branch" == "main" ]] \
  && ok "branch $branch at ${commit:0:12}" || warn "branch $branch at ${commit:0:12} (expected $BRANCH_EXPECTED)"
[[ -z "$(git status --porcelain)" ]] && ok "working tree clean" \
  || stop "working tree has changes: the image must be built from one clean commit"
upstream="$(git rev-parse '@{u}' 2>/dev/null)"
if [[ -z "$upstream" ]]; then warn "branch has no upstream; push it before building"
elif [[ "$upstream" != "$commit" ]]; then warn "HEAD differs from its upstream as last fetched; push or pull first"
else ok "HEAD matches its upstream (as last fetched)"; fi
cfgsha="$(sha configs/ops/shadow_v1.yaml 2>/dev/null)"
[[ "$cfgsha" == "$EXPECTED_CONFIG_SHA" ]] && ok "configs/ops/shadow_v1.yaml unchanged (sha256 ${cfgsha:0:12})" \
  || stop "configs/ops/shadow_v1.yaml differs from the reviewed file (sha256 ${cfgsha:0:12}); the first run records it for good"
start="$(sed -n 's/^start_session: *//p' configs/ops/shadow_v1.yaml | tr -d '"')"
ok "first forward session $start; P0, P1, P2 on $(sed -n 's/^universe: *//p' configs/ops/shadow_v1.yaml)"
[[ -f scripts/cloud/config.env ]] || fatal "Missing scripts/cloud/config.env (copy config.env.example)."
# shellcheck disable=SC1091
source scripts/cloud/config.env
for v in PROJECT_ID REGION ZONE BUCKET OPS_MACHINE BILLING_ACCOUNT; do
  val="${!v:-}"
  [[ -n "$val" && "$val" != *CHANGE-ME* ]] || fatal "scripts/cloud/config.env: $v is not filled in."
done
[[ "$OPS_MACHINE" == "e2-small" ]] && ok "config.env: $PROJECT_ID, $REGION / $ZONE, bucket $BUCKET, $OPS_MACHINE" \
  || warn "config.env: OPS_MACHINE is $OPS_MACHINE, not e2-small (cost estimate assumes e2-small)"

echo "2. Local tools and key"
docker info >/dev/null 2>&1 && ok "Docker is running" || stop "Docker is not running (needed to build the image)"
docker buildx version >/dev/null 2>&1 && ok "docker buildx present" || stop "docker buildx is missing"
# Only the presence and form of the key line are checked; the file is never sourced or printed.
if [[ -f .env ]] && awk -v q="'" '
  /^TIINGO_API_KEY=/ { n++ }
  $0 ~ ("^TIINGO_API_KEY=[^[:space:]\"" q "]+$") { valid++ }
  END { exit !(n == 1 && valid == 1) }' .env; then
  ok ".env has one plain TIINGO_API_KEY line (only that line goes to the VM)"
else
  fatal ".env needs exactly one unquoted TIINGO_API_KEY=... line (no export, no quotes)"
fi
comps="$(ro gcloud components list --only-local-state --format='value(id)' 2>/dev/null)"
if [[ -z "$comps" ]]; then warn "could not list gcloud components; setup_ops_alerts.sh needs alpha and beta"
else
  for c in alpha beta; do
    grep -qx "$c" <<<"$comps" && ok "gcloud $c component installed" \
      || warn "gcloud $c component missing (gcloud components install $c) before step 11"
  done
fi

echo "3. Account, project and billing"
active="$(ro gcloud auth list --filter=status:ACTIVE --format='value(account)')"
[[ -n "$active" ]] || fatal "No active gcloud account (gcloud auth login)."
ok "signed in"
project="$(ro gcloud config get-value project)"
[[ "$project" == "$PROJECT_ID" ]] || fatal "Active gcloud project is '$project', config.env says $PROJECT_ID."
ok "active project $PROJECT_ID"
if billing="$(ro gcloud billing projects describe "$PROJECT_ID" --format='value(billingEnabled,billingAccountName)')"; then
  case "$billing" in
    True*"billingAccounts/$BILLING_ACCOUNT") ok "billing enabled on the configured account (Free Trial status shows only in the Console; never press Activate full account)" ;;
    True*) stop "billing is linked to another account than config.env: $billing" ;;
    *) stop "billing is not enabled on $PROJECT_ID; linking it is a billing change for Brian to decide" ;;
  esac
else
  stop "could not read the billing link (unknown)"
fi

echo "4. APIs"
if apis="$(ro gcloud services list --enabled --project="$PROJECT_ID" --format='value(config.name)')"; then
  for api in compute storage artifactregistry logging monitoring iam billingbudgets; do
    grep -qx "$api.googleapis.com" <<<"$apis" && ok "$api API enabled" \
      || warn "$api API not enabled (setup_project.sh enables compute, storage, artifactregistry, iam, billingbudgets)"
  done
  for api in cloudscheduler run cloudfunctions; do
    grep -qx "$api.googleapis.com" <<<"$apis" && warn "$api API is enabled; jobs there are listed below"
  done
else
  stop "could not list enabled APIs (unknown)"; apis=""
fi

echo "5. Network"
if fw="$(ro gcloud compute firewall-rules list --project="$PROJECT_ID" --format='value(name,direction,sourceRanges.list(),disabled)')"; then
  if grep -q '^allow-ssh-from-iap' <<<"$fw"; then ok "firewall rule allow-ssh-from-iap exists (SSH only through IAP)"
  else warn "no allow-ssh-from-iap rule; IAP SSH needs it (setup_project.sh creates it)"; fi
  for r in default-allow-ssh default-allow-rdp; do
    grep -q "^$r[[:space:]]" <<<"$fw" && warn "$r exists: setup_project.sh --apply would delete it (a firewall change)"
  done
  open="$(awk '$2=="INGRESS" && $3 ~ /0\.0\.0\.0\/0/ && $4 != "True" {print $1}' <<<"$fw" | tr '\n' ' ')"
  [[ -z "$open" ]] && ok "no other ingress rule open to the internet" || warn "ingress open to 0.0.0.0/0: $open"
else
  stop "could not list firewall rules (unknown)"
fi

echo "6. Compute"
if vms="$(ro gcloud compute instances list --project="$PROJECT_ID" --format='value(name,zone.basename(),status,machineType.basename())')"; then
  if grep -q '^pts-ops[[:space:]]' <<<"$vms"; then
    stop "a pts-ops VM already exists: $(grep '^pts-ops[[:space:]]' <<<"$vms" | tr '\t' ' '); this is not a first deployment"
  else ok "no pts-ops VM yet"; fi
  others="$(grep -v '^pts-ops[[:space:]]' <<<"$vms" | grep . | tr '\t' ' ' | tr '\n' ';')"
  [[ -z "$others" ]] && ok "no other instances" || warn "other instances (they cost credit): $others"
else
  stop "could not list instances (unknown)"
fi
if disks="$(ro gcloud compute disks list --project="$PROJECT_ID" --filter='-users:*' --format='value(name,sizeGb)')"; then
  [[ -z "$disks" ]] && ok "no unattached disks" || warn "unattached disks (billed): $(tr '\t\n' ' ;' <<<"$disks")"
else
  stop "could not list disks (unknown)"
fi

echo "7. Storage and images"
SA="pts-ops-vm@$PROJECT_ID.iam.gserviceaccount.com"
if buckets="$(ro gcloud storage buckets list --project="$PROJECT_ID" --format='value(name)')"; then
  if grep -qx "$BUCKET" <<<"$buckets"; then
    ok "bucket $BUCKET exists (create_bucket.sh is skipped)"
    if prior="$(ro gcloud storage ls "gs://$BUCKET/ops/shadow/")"; then
      [[ -z "$prior" ]] && ok "no earlier shadow backups" \
        || stop "gs://$BUCKET/ops/shadow/ already holds backups: restore them (OPERATIONS §3) instead of a fresh deploy"
    elif grep -q "matched no objects" "$ERR"; then
      ok "no earlier shadow backups"
    else
      stop "could not list gs://$BUCKET/ops/shadow/ (unknown)"
    fi
    # gcloud storage buckets get-iam-policy takes no --filter (gcloud 570 rejects it), so read
    # role and member per binding and pick the VM account's lines here.
    if pol="$(ro gcloud storage buckets get-iam-policy "gs://$BUCKET" --flatten='bindings[].members' \
                  --format='value(bindings.role,bindings.members)')"; then
      roles="$(awk -F'\t' -v m="serviceAccount:$SA" '$2 == m {print $1}' <<<"$pol" | sort -u | tr '\n' ' ')"
      extra="$(tr ' ' '\n' <<<"$roles" | grep . | grep -vx 'roles/storage.objectCreator' | grep -vx 'roles/storage.objectViewer' | tr '\n' ' ')"
      [[ -z "$extra" ]] && ok "bucket roles of the VM account: ${roles:-none yet}" \
        || stop "the VM account has more than create and read on the bucket: $extra"
    else
      stop "could not read the bucket's IAM policy (unknown): $(head -c 300 "$ERR" | tr '\n' ' ')"
    fi
  else
    ok "bucket $BUCKET does not exist yet (create_bucket.sh makes it)"
    others="$(tr '\n' ' ' <<<"$buckets")"; [[ -n "${others// /}" ]] && warn "other buckets: $others"
  fi
else
  stop "could not list buckets (unknown)"
fi
if repos="$(ro gcloud artifacts repositories list --project="$PROJECT_ID" --location="$REGION" --format='value(name)')"; then
  grep -q '/pts$\|^pts$' <<<"$repos" && ok "image repository pts exists" \
    || ok "image repository pts does not exist yet (build_image.sh makes it)"
else
  stop "could not list image repositories (unknown)"
fi

echo "8. Identity"
if accts="$(ro gcloud iam service-accounts list --project="$PROJECT_ID" --format='value(email)')"; then
  if grep -qx "$SA" <<<"$accts"; then
    ok "service account pts-ops-vm exists"
  else
    ok "service account pts-ops-vm does not exist yet (setup_ops_identity.sh makes it)"
  fi
else
  stop "could not list service accounts (unknown)"
fi
if roles="$(ro gcloud projects get-iam-policy "$PROJECT_ID" --flatten='bindings[].members' \
              --filter="bindings.members:serviceAccount:$SA" --format='value(bindings.role)')"; then
  extra="$(grep . <<<"$roles" | grep -vx 'roles/logging.logWriter' | grep -vx 'roles/monitoring.metricWriter' | tr '\n' ' ')"
  [[ -z "$extra" ]] && ok "project roles of the VM account: $(tr '\n' ' ' <<<"${roles:-none yet}")" \
    || stop "the VM account has extra project roles: $extra"
else
  stop "could not read the project IAM policy (unknown)"
fi

echo "9. Monitoring, budgets and schedulers"
if m="$(ro gcloud logging metrics list --project="$PROJECT_ID" --format='value(name)')"; then
  grep -qx pts_shadow_runs <<<"$m" && ok "log metric pts_shadow_runs exists (setup_ops_alerts.sh skips it)" \
    || ok "log metric pts_shadow_runs not created yet"
else
  stop "could not list log metrics (unknown)"
fi
if grep -qx alpha <<<"${comps:-}"; then
  if pol="$(ro gcloud alpha monitoring policies list --project="$PROJECT_ID" --format='value(displayName)')"; then
    n="$(grep -c '^PTS shadow' <<<"$pol")"
    ok "$n PTS alert policies exist (setup_ops_alerts.sh skips existing ones)"
  else
    stop "could not list alert policies (unknown)"
  fi
fi
if bud="$(ro gcloud billing budgets list --billing-account="$BILLING_ACCOUNT" --format='value(displayName)')"; then
  ok "budgets on the billing account: $(grep . <<<"$bud" | tr '\n' ';' )"
else
  warn "could not list budgets (needs billing permissions); check Billing > Budgets in the Console"
fi
if grep -qx cloudscheduler.googleapis.com <<<"$apis"; then
  if j="$(ro gcloud scheduler jobs list --project="$PROJECT_ID" --location="$REGION" --format='value(name)')"; then
    [[ -z "$j" ]] && ok "no Cloud Scheduler jobs" || warn "Cloud Scheduler jobs exist: $(tr '\n' ' ' <<<"$j")"
  else
    stop "could not list Cloud Scheduler jobs (unknown)"
  fi
fi
if grep -qx run.googleapis.com <<<"$apis"; then
  if j="$(ro gcloud run jobs list --project="$PROJECT_ID" --region="$REGION" --format='value(name)')"; then
    [[ -z "$j" ]] && ok "no Cloud Run jobs" || warn "Cloud Run jobs exist: $(tr '\n' ' ' <<<"$j")"
  else
    stop "could not list Cloud Run jobs (unknown)"
  fi
fi

echo
if [[ $STOPS -gt 0 ]]; then
  echo "Preflight: $STOPS STOP, $WARNS WARN. Sort out the STOP lines before any --apply step."
  exit 1
fi
echo "Preflight: no STOP lines, $WARNS WARN. Nothing was changed. Next: runbook step 4 (dry runs first)."
