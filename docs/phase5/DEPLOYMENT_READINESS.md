# Phase 5 — Deployment readiness for GCP shadow operation (2026-12-26, rev 6)

Branch `feat/phase5-shadow-ops`. Nothing was provisioned on GCP, no `--apply` command was run,
no paper or live order was sent, nothing was merged. `configs/ops/shadow_v1.yaml` is unchanged.

Rev 5 closes the three findings of the review of `e4753d4`: `ops-summary` is now read-only
and checks the heartbeat anchor like a run; the alert setup lists everything before it creates
anything; `setup_project.sh` never plans a billing link from an unknown state and never
switches billing accounts. Rows marked "rev 5" below; record in
[CORRECTIONS_2026-12-26.md](CORRECTIONS_2026-12-26.md).

Rev 4 closes the three findings of the review of `2aff9f8` (snapshot download failure, HALT
restore with identical ledgers, failed probe requests) and prepares the deployment: a
read-only Mac preflight and inventory, a VM script with no unrelated scheduled job, an alert
setup that is safe to rerun, an operational summary command and runbook rev 2. Rows marked
"rev 4" below; record in [CORRECTIONS_2026-12-25c.md](CORRECTIONS_2026-12-25c.md).

**First command on the Mac** (repository root, Docker running):

```bash
git fetch origin && git switch feat/phase5-shadow-ops && git pull && bash scripts/cloud/preflight_ops_shadow.sh
```

It changes nothing. Then follow [DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md) from step 3.

## 1. Checklist

PASS = verified offline by a test or the rehearsal in this repository. UNVERIFIED = needs GCP
or the real provider; not claimed. Every UNVERIFIED row names the runbook step that checks it.

### Ledger integrity and recovery (brief §1)

| Requirement | Status | Evidence |
|---|---|---|
| Truncation detected (28 → 20 records) | PASS | `test_ops_integrity.py::test_truncated_ledger_is_refused_and_no_decision_is_replaced`; independent anchor file `<ledger>.anchors` |
| Rollback detected even when ledger and anchors are both rolled back | PASS | heartbeat anchor check; `test_whole_ledger_rollback_is_caught_by_the_heartbeat_anchor` |
| rev 3: after detection, nothing is appended to the untrusted ledger and the block persists across runs and restarts | PASS | `INTEGRITY_HOLD` with the trusted anchor; `test_joint_rollback_stays_blocked_across_timer_ticks`, `test_integrity_hold_keeps_the_trusted_anchor_and_blocks_resume` |
| rev 3: a snapshot with the original history restores after detection; HALT kept | PASS | `test_clean_backup_restores_after_joint_rollback_detection`, `test_restore_after_integrity_hold_keeps_decisions_and_needs_resume` |
| rev 3: fall-back to an older snapshot needs `accept-restore` and then `resume` | PASS | `test_accept_older_snapshot_still_requires_separate_resume`, `test_restore_refuses_a_snapshot_older_than_the_trusted_anchor` |
| Divergent history detected | PASS | `test_divergent_history_of_the_same_length_is_refused` |
| A later run can never replace a recorded decision (HOLD → MISSED) | PASS | damaged ledger fails closed: HALT, critical alert, nothing appended |
| Complete last record without a final newline | PASS | kept, newline added, recovery note; `test_complete_last_record_without_newline_is_kept`, `test_append_after_an_external_edit_left_no_newline` |
| Torn last line (kill mid-write) | PASS | moved to `*.torn.<stamp>`; a torn anchor line is also repaired |
| Backups staged and validated before replacing local state | PASS | `backup.py` restore: manifest hashes, chain, anchors, must contain all local history |
| Healthy local ledger never replaced by a corrupt backup | PASS | `test_restore_never_replaces_healthy_local_with_a_corrupt_snapshot` and the E2E rehearsal |
| HALT survives recovery (or fails closed) | PASS | HALT carried in snapshots, lost HALT file recreated from the ledger's `halt_state`, resume only through `ops_run.py resume` |
| Older valid backups stay recoverable | PASS | no-clobber snapshot ids; fallback to an older snapshot sets RESTORE_HOLD + HALT until `accept-restore` |
| Backup and restore rehearsal with the real shell scripts | PASS | `test_backup_and_restore_rehearsal_with_isolated_storage` (real scripts, temporary directory as bucket) |
| Upload refused when local history is shorter than the bucket's | PASS | `check-extends`: halt + host alert, nothing uploaded |
| rev 3: a failed bucket listing is never taken as an empty bucket | PASS (offline) | `test_failed_remote_listing_is_not_an_empty_bucket`, `test_any_failed_listing_exits_non_zero`, `test_backup_aborts_on_failed_listing_and_on_an_emptied_bucket` (gcloud stub) |
| rev 3: nothing in the bucket is overwritten (heartbeats are new objects) | PASS (offline) | `heartbeats/<day>/<time>.json`; same backup test |
| rev 4: newest snapshot listed but not downloadable never leads to an older snapshot and resumed decisions | PASS | restore script aborts by default; forced fallback installs under RESTORE_HOLD + HALT; `test_phase5_restore_probe.py`, `test_ops_final_fixes.py` |
| rev 4: HALT restored when local and backup ledgers are identical; dry run changes nothing; idempotent | PASS | `halt_only`; same test files |
| rev 4: restore rehearsal on the VM (dry run) | UNVERIFIED | runbook step 12 |
| Same with `gs://` bucket and `gcloud storage` | UNVERIFIED | only a gcloud stub and a local directory were run; gcloud's "matched no objects" wording for an empty prefix is from its documented behaviour, check it at step 12 of the runbook |

### Delayed corporate actions (brief §2)

| Requirement | Status | Evidence |
|---|---|---|
| Delayed 2:1 GLD split: holdings 27 → 54, no artificial loss | PASS | before: −$4,918 to −$5,156 vs reference; after: books equal the uninterrupted run from the correction session (`test_ops_corporate_actions.py`) |
| Original decisions and timestamps unchanged | PASS | the SKIP decided without the bar stays; correction is a separate `ca_correction` record |
| Correction applied once across revisions and restarts | PASS | keyed records; restart test |
| Trading blocked while an unexplained price break is unresolved | PASS | extreme move without a recorded split → bar rejected, SKIP, `price_break` alert, no orders |
| Reverse split with cash in lieu | PASS | `test_reverse_split_with_cash_in_lieu` (1-for-4) |
| Delayed dividend; corrected dividend amount | PASS | IEF and SPY tests |
| rev 3: withdrawn revision (1.95 → 2.05 → 1.95) and a re-revision | PASS | compared with the effective state; `test_withdrawn_dividend_revision_reverses_the_cash_adjustment`, `test_revision_reapplied_after_withdrawal_and_restart_counts_once` |
| No retrospective trading decision from revised data | PASS | corrections touch only shares, cash and marks; `audit()` recomputes each correction |
| Legitimate differences from missed trades explained | PASS | month-start split test: P0 shares equal, P1/P2 differ only by fills that could not happen without the bar (equity within 0.2%) |

### Deployment and monitoring (brief §3)

| Requirement | Status | Evidence |
|---|---|---|
| Heartbeat ≈ 2 hours, within Google's limits (absence ≤ 23.5 h, alignment + absence ≤ 25 h) | PASS (offline) | `alert_policy_heartbeat.json` 7200 s, 1800 s alignment; `test_ops_deploy.py` |
| Process availability separate from data availability | PASS (offline) | heartbeat counts every normal run end incl. `waiting_for_data`; late data has its own `data_missing` alert |
| Data retries do not raise outage alerts | PASS (offline) | same; retries log `waiting_for_data` every 30 min |
| Host-side failures alert (docker cannot start, backup refused) | PASS (offline) | `host_alert` writes `PTS_ALERT` to log `pts-shadow-host`; error policy matches it |
| All deployed scripts present on the VM; image tests cover every ops test file | PASS | `test_deploy_installs_every_sourced_script_and_runs_the_ops_tests_in_the_image` |
| All shell scripts parse | PASS | `bash -n` test |
| systemd timer syntax and Persistent catch-up | PASS (offline) | unit files unchanged from the reviewed version; rehearsal covers late runs |
| Container logs arrive as `jsonPayload.message` with `resource.type="gce_instance"` (docker `gcplogs`) | UNVERIFIED | check in Logs Explorer on first deploy (OPERATIONS §2 step 5) |
| Alert policies accepted by the Monitoring API; email delivered | UNVERIFIED | `setup_ops_alerts.sh --apply`, then a test alert |
| rev 3: VM account cannot delete or replace bucket objects | PASS (offline) | dedicated `pts-ops-vm` account from `setup_ops_identity.sh`: Object Creator + Object Viewer on the bucket, Artifact Registry Reader, Logs Writer, Monitoring Metric Writer; no delete. `test_vm_account_has_no_delete_permission` |
| VM account can pull the image, write the bucket and logs | UNVERIFIED | the bindings above; check at runbook steps 7, 10 and 12 |
| rev 4: one read-only preflight and inventory; stops on conflicts and on any failed listing; key never printed | PASS (offline) | `preflight_ops_shadow.sh`; `test_preflight_is_read_only_and_stops_on_conflicts_and_unknowns` (gcloud stub) |
| rev 4: the same preflight against the real project | PARTLY VERIFIED | Brian's run at `dfd078c` (2026-12-26): every listing worked except the bucket IAM read |
| rev 6: bucket IAM read fixed (no `--filter`, which gcloud rejects); iam API added to `setup_project.sh` | PASS (offline) | stub now rejects `--filter`; `bucketextra` case; CORRECTIONS_2026-12-26 addendum. Rerun on the Mac still needed |
| rev 4: no unrelated scheduled job on the VM; no secret copied at VM creation | PASS (offline) | `create_ops_vm.sh` cron only with `--with-daily-collector`; `test_ops_vm_installs_no_unrelated_scheduled_job_by_default` |
| rev 4: alert setup safe to rerun; budget limited to this project | PASS (offline) | `test_alert_setup_can_be_rerun_without_duplicates` |
| rev 5: `ops-summary` changes nothing (torn or unterminated record left for the run, which records the recovery) | PASS | `test_summary_leaves_a_torn_record_for_the_run_to_recover`, `test_summary_reports_a_missing_newline_without_adding_it`; backup snapshot and `verify` also open read-only (`test_backup_and_verify_do_not_consume_a_torn_record`) |
| rev 5: `ops-summary` rejects a joint ledger + anchor rollback the heartbeat contradicts, reports holds and a missing ledger, exits 1 | PASS | `test_summary_rejects_a_rollback_that_the_heartbeat_contradicts`, `test_summary_reports_integrity_and_restore_holds_and_a_missing_ledger` |
| rev 5: alert setup lists metrics, channels, policies and budgets before any create; a failed listing creates nothing | PASS (offline) | `test_alerts_a_failed_listing_creates_nothing` (each listing, dry run and `--apply`) |
| rev 5: a failed create reports what was and wasn't created; a rerun finishes without duplicates | PASS (offline) | `test_alerts_a_failed_create_reports_what_was_made_and_a_rerun_finishes`, `test_alerts_fresh_init_plans_then_creates_all_five` |
| rev 5: billing linked / confirmed unlinked / other account / unknown handled; no link from unknown; no account switch | PASS (offline) | 7 `test_project_*` tests (gcloud stub) |
| rev 5: the same scripts against the real project | UNVERIFIED | runbook steps 4 and 11 |
| rev 4: no billing change, firewall change or extra job without a visible dry run | PASS (review) | `setup_project.sh` is the only script that can link billing or change firewall rules; the preflight warns first and the runbook says when to skip it; CORRECTIONS_2026-12-25c §2 |
| rev 4: deployed image matches the built digest | UNVERIFIED | runbook step 9 compares `/etc/pts/shadow.env` with the digest from step 6 |
| Email and heartbeat alert delivered | UNVERIFIED | runbook step 11 (test alert; optional 2-hour timer stop before 2027-01-04) |
| Monthly cost ≈ $18 from Free Trial credit | UNVERIFIED | list prices, OPERATIONS §5; budget alert at $25 |

### Real market data (brief §4)

| Requirement | Status | Evidence |
|---|---|---|
| Provider access and limits for SPY, EFA, IEF, GLD | PASS | real run 2026-12-25: 53 bars each, 11 requests on the free tier |
| Raw OHLCV, dividends and splits, calendar alignment | PASS | no missing or extra sessions (12-24 early close included); 5 dividends seen; no split in the window |
| rev 4: a failed probe request is unknown availability, not a missing bar; old probe records read correctly | PASS | `test_ops_probe.py`, `test_phase5_restore_probe.py` |
| Same-evening publication delay | UNVERIFIED | fetched the day after the last session. Before 2027-01-04 the runner fetches nothing, so a read-only probe records when each bar first appears (`probe.py`, `test_ops_probe.py`, runbook step 13); never written to the ledger |
| Retry and missing-data behaviour | PASS | runner tests; real provider: unknown ticker 404, future window 0 rows, bad token 403 |
| ≥ 20 real sessions replayed through P0, P1, P2 as reconstruction | PASS | 25 sessions, all exit 0, 204 records, audit clean, no alerts; private `reconstruction` ledger |
| rev 3: acceptance cannot pass on missing data (one symbol or all empty, too few complete sessions, stale bars, an unevaluated portfolio) | PASS | `acceptance_failures()`; `test_preflight_cannot_pass_an_entirely_skipped_window` (GLD, ALL) and 3 follow-up tests. The Dec 25 real run meets every new criterion, so its PASS stands |

No synthetic result is presented as real-data validation.

### Acceptance (brief §5)

| Requirement | Status | Evidence |
|---|---|---|
| Full test suite at rev 5 | PASS | 991 passed, ruff clean (rev 4: 972) |
| Phase 5 tests at rev 5 | PASS | 149 passed (rev 4: 130), including the earlier review tests unchanged |
| 37-session rehearsal | PASS | rev 5: results file and all example reports byte-identical to the committed ones (same decisions, accounting and final equity) |
| New failure and recovery scenarios | PASS | 12 integrity + 7 corporate-action + 4 deploy + 5 real-data harness tests |

## 2. Real-data check (blocked from the cloud session; passed on Brian's Mac 2026-12-25)

From this session `api.tiingo.com` is refused by the session's network proxy
(`CONNECT tunnel failed, response 403`; the proxy reports the host as not allowed for this
session), and no `TIINGO_API_KEY` is present here. So the check has to run where the key
already lives: Brian's Mac or, after deployment, the ops VM.

```bash
# On the Mac (repository root, .env holds TIINGO_API_KEY)
set -a; source .env; set +a
uv run python scripts/ops_validate_real_data.py --out ~/pts-private/realdata-$(date +%Y%m%d)
```

About 11 requests (4 metadata, 4 price windows, 3 deliberate errors), well inside the free
tier. Output stays outside the repository: raw responses, a private JSON report, and a
`reconstruction` ledger. `SUMMARY.md` in the output has no prices and can be pasted into the
project. Exit 0 = pass, 1 = a check failed, 2 = could not run.

## 3. Remaining blockers and decisions

No code blocker is known. What is left needs Brian's Mac, his Google login, or his decision:

1. **Run the deployment** from the Mac with [DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md),
   starting with the preflight above. The cloud sessions have no Google Cloud login.
2. **Live checks only GCP can give** (runbook steps): preflight output formats (2), IAM bindings
   and image pull with the VM account (7, 9), deployed digest (9), container log format in
   Logs Explorer (10), alert policies accepted and email delivered (11), `gcloud storage`
   "matched no objects" wording and a restore dry run (12), same-evening publication time (13),
   actual cost and remaining credit (15).
3. **Alert email address** (step 11).
4. **Deploy before 2027-01-04**, or the sessions before the first run are recorded MISSED
   (`shadow_v1.yaml` stays as it is).
5. **After the Free Trial (early March 2027)**: upgrade and keep e2-small, upgrade and use
   e2-micro, or run the image on the Mac.
6. **Merge** of this branch into `main` (not done).

## 3a. Continuous observation

Before 2027-01-04 the publication probe records when each ETF's bar first appears (runbook
step 13). `ops_run.py ops-summary` gives, for any window: runs that ended normally, waited for
data or failed; failed data requests and probe runs; publication latency and failed checks;
missing or revised bars and corporate-action corrections; backup age; ledger integrity; alerts;
state size and the VM cost estimate. From the first session the ledger keeps every decision,
simulated fill with its cost, position, cash and equity per portfolio, and a snapshot of it is
uploaded after every run without overwriting earlier ones.

## 4. Outstanding issues deferred to separate tasks (not fixed here)

- **Phase 4 minimum-fee repeated selling** (branch `research/phase4-dynamic-trading`): the
  independent review reported that, with a minimum fee, the simulator can keep selling in
  repeated small trades. Not reproduced or changed in this round; no Phase 4 result was
  touched.
- **Phase 5 paper cash reconciliation**: the paper path reconciles broker positions with
  expected positions but does not compare broker cash with expected cash. Paper trading is not
  enabled, so the shadow system is unaffected; this is gap 5 in PAPER_TRADING_PATH §5.

## 5. Exact deployment procedure

Brian runs every command on his Mac; each `--apply` comes after its dry run. Full version with
expected output and stop points: [DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md).

1. `git fetch origin && git switch feat/phase5-shadow-ops && git pull`
2. `bash scripts/cloud/preflight_ops_shadow.sh` (read-only; stop on any STOP line).
3. `setup_project.sh` dry run; `--apply` only if it lists something missing.
4. `create_bucket.sh` only if the preflight found no bucket.
5. `build_image.sh --apply`; read the digest.
6. `setup_ops_identity.sh --apply`, then `create_ops_vm.sh --apply`.
7. Copy only `TIINGO_API_KEY` to `/etc/pts/.env` (mode 600).
8. `deploy_ops_shadow.sh <region>-docker.pkg.dev/<project>/pts/pts@sha256:<digest> --apply`;
   check the digest in `/etc/pts/shadow.env`.
9. Check the first runs (`journalctl`, Logs Explorer, `ops-summary`).
10. `setup_ops_alerts.sh <email> --apply`; send a test alert.
11. Check snapshots and run a restore dry run; after a few sessions, `probe-report`.
12. Record the deploy in OPERATIONS §6.

Emergency stop, rollback (redeploy an earlier digest) and cleanup are in the runbook's last
section. Cost: about $18 a month, about $41 of Free Trial credit to early March 2027.
