#!/usr/bin/env bash
# Installs the shadow system on the existing ops VM (created by create_ops_vm.sh) and starts its
# timer. Creates no cloud resource. Dry run unless --apply.
# Usage: scripts/cloud/deploy_ops_shadow.sh IMAGE_DIGEST_REF [--apply]
#   IMAGE_DIGEST_REF like us-central1-docker.pkg.dev/<project>/pts/pts@sha256:<digest>
#   (build_image.sh prints it; build only from a clean, pushed commit).
source "$(dirname "$0")/_common.sh"
REF="${1:?image reference pinned by digest}"
[[ "$REF" == *@sha256:* ]] || { echo "Pin the image by digest (…@sha256:…)." >&2; exit 1; }
ROOT="$(cd "$HERE/../.." && pwd)"
SSH=(gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" --command)
IMAGE_TESTS="tests/test_ops_core.py tests/test_ops_runner.py tests/test_ops_broker.py tests/test_ops_integrity.py tests/test_ops_corporate_actions.py tests/test_ops_real_data.py tests/test_ops_probe.py tests/test_phase5_review.py tests/test_ops_review_followup.py"
IMAGE_TESTS+=" tests/test_phase5_restore_probe.py tests/test_ops_final_fixes.py tests/test_ops_summary.py"
# A docs check (the image holds no docs/); images built before 2026-12-26 04:55Z lack its skip.
IMAGE_TESTS+=" --deselect tests/test_ops_review_followup.py::test_runbook_commands_carry_no_trailing_comments"
TMP="$(mktemp)"; printf 'SHADOW_IMAGE=%s\nSHADOW_CONFIG=configs/ops/shadow_v1.yaml\n' "$REF" > "$TMP"
run gcloud compute scp --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
    "$HERE/ops_shadow_lib.sh" "$HERE/ops_shadow_run.sh" "$HERE/ops_shadow_backup.sh" "$HERE/ops_shadow_restore.sh" \
    "$ROOT/deploy/ops/pts-shadow.service" "$ROOT/deploy/ops/pts-shadow.timer" pts-ops:/tmp/
run gcloud compute scp --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" "$TMP" pts-ops:/tmp/shadow.env
run "${SSH[@]}" "set -e
  sudo test -f /etc/pts/.env || { echo 'Missing /etc/pts/.env (TIINGO_API_KEY); see create_ops_vm.sh'; exit 1; }
  sudo install -m 755 /tmp/ops_shadow_lib.sh /tmp/ops_shadow_run.sh /tmp/ops_shadow_backup.sh /tmp/ops_shadow_restore.sh /var/pts/
  sudo install -m 644 /tmp/shadow.env /etc/pts/shadow.env
  sudo install -m 644 /tmp/pts-shadow.service /tmp/pts-shadow.timer /etc/systemd/system/
  sudo docker pull -q '$REF'
  sudo docker run --rm '$REF' python -m pytest -q $IMAGE_TESTS
  sudo systemctl daemon-reload && sudo systemctl enable --now pts-shadow.timer
  systemctl list-timers pts-shadow.timer --no-pager"
echo "Record the deploy: date, image digest and git commit, in docs/phase5/OPERATIONS.md (deploy log)."
