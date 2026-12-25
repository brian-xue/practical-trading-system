# Phase 5 — Deployment readiness for GCP shadow operation (2026-12-25)

Branch `feat/phase5-shadow-ops`. Scope of this round: ledger integrity and backup recovery,
delayed corporate actions, deployment and monitoring review, read-only real-data validation.
Nothing was provisioned on GCP, no paper or live order was sent, nothing was merged.

**Recommendation: ready for GCP shadow deployment.** Every offline requirement passes, and the
read-only real-data check passed on Brian's Mac on 2026-12-25 (§2,
[REAL_DATA_VALIDATION_2026-12-25.md](REAL_DATA_VALIDATION_2026-12-25.md)). What remains are the
first-deploy checks that only GCP can answer (marked UNVERIFIED); none needs a code change
unless it fails.

## 1. Checklist

PASS = verified offline by a test or the rehearsal in this repository. UNVERIFIED = needs GCP
or the real provider; not claimed.

### Ledger integrity and recovery (brief §1)

| Requirement | Status | Evidence |
|---|---|---|
| Truncation detected (28 → 20 records) | PASS | `test_ops_integrity.py::test_truncated_ledger_is_refused_and_no_decision_is_replaced`; independent anchor file `<ledger>.anchors` |
| Rollback detected even when ledger and anchors are both rolled back | PASS | heartbeat anchor check; `test_whole_ledger_rollback_is_caught_by_the_heartbeat_anchor` |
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
| Same with `gs://` bucket and `gcloud storage` | UNVERIFIED | the scripts use `gcloud storage cp --no-clobber`; only the local-directory path was run |

### Delayed corporate actions (brief §2)

| Requirement | Status | Evidence |
|---|---|---|
| Delayed 2:1 GLD split: holdings 27 → 54, no artificial loss | PASS | before: −$4,918 to −$5,156 vs reference; after: books equal the uninterrupted run from the correction session (`test_ops_corporate_actions.py`) |
| Original decisions and timestamps unchanged | PASS | the SKIP decided without the bar stays; correction is a separate `ca_correction` record |
| Correction applied once across revisions and restarts | PASS | keyed records; restart test |
| Trading blocked while an unexplained price break is unresolved | PASS | extreme move without a recorded split → bar rejected, SKIP, `price_break` alert, no orders |
| Reverse split with cash in lieu | PASS | `test_reverse_split_with_cash_in_lieu` (1-for-4) |
| Delayed dividend; corrected dividend amount | PASS | IEF and SPY tests |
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
| VM service account can pull the image, write the bucket and logs | UNVERIFIED | default compute account with scopes `storage-rw,logging-write`; needs Artifact Registry Reader, Storage Object Creator/Viewer on the bucket, Logs Writer (default Editor grant covers these unless an org policy removed it) |
| Monthly cost ≈ $18 from Free Trial credit | UNVERIFIED | list prices, OPERATIONS §5; budget alert at $25 |

### Real market data (brief §4)

| Requirement | Status | Evidence |
|---|---|---|
| Provider access and limits for SPY, EFA, IEF, GLD | PASS | real run 2026-12-25: 53 bars each, 11 requests on the free tier |
| Raw OHLCV, dividends and splits, calendar alignment | PASS | no missing or extra sessions (12-24 early close included); 5 dividends seen; no split in the window |
| Same-evening publication delay | UNVERIFIED | fetched the day after the last session. Before 2027-01-04 the runner fetches nothing, so a read-only probe records when each bar first appears (`probe.py`, `test_ops_probe.py`, runbook step 13); never written to the ledger |
| Retry and missing-data behaviour | PASS | runner tests; real provider: unknown ticker 404, future window 0 rows, bad token 403 |
| ≥ 20 real sessions replayed through P0, P1, P2 as reconstruction | PASS | 25 sessions, all exit 0, 204 records, audit clean, no alerts; private `reconstruction` ledger |

No synthetic result is presented as real-data validation.

### Acceptance (brief §5)

| Requirement | Status | Evidence |
|---|---|---|
| Full test suite | PASS | 920 passed (892 before this round + 28 new), ruff clean |
| 37-session rehearsal | PASS | same decisions and final equity as before; 2 extra keyed records (halt on/off events) |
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

1. Done 2026-12-25: real-data check PASS.
2. **Running the deployment.** The cloud sessions have no Google Cloud login, so Brian runs
   [DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md) on his Mac (e2-small, ≈ $18/month from Free
   Trial credit, inside the approved $200 scope).
3. **Universe, weights, capital, start date** (SPY/EFA/IEF/GLD 40/20/30/10, $100k each, first
   session 2027-01-04). If the VM is deployed after 2027-01-04, sessions before the deploy are
   recorded MISSED; to avoid that, give the config a new version with a later `start_session`.
4. **Alert email address.**
5. **After the Free Trial (early March 2027)**: upgrade and keep e2-small, upgrade and use
   e2-micro, or run the image on the Mac.
6. **Merge** of this branch into `main` (not done).

## 4. Outstanding issues deferred to separate tasks (not fixed here)

- **Phase 4 minimum-fee repeated selling** (branch `research/phase4-dynamic-trading`): the
  independent review reported that, with a minimum fee, the simulator can keep selling in
  repeated small trades. Not reproduced or changed in this round; no Phase 4 result was
  touched.
- **Phase 5 paper cash reconciliation**: the paper path reconciles broker positions with
  expected positions but does not compare broker cash with expected cash. Paper trading is not
  enabled, so the shadow system is unaffected; this is gap 5 in PAPER_TRADING_PATH §5.

## 5. Exact deployment procedure

The cloud sessions have no Google Cloud login, so Brian runs every `--apply` command on his Mac.
The step-by-step version, with a dry run before each `--apply`, a read-only check of what
already exists in the project, what each step should print and where to stop, is
[DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md). In short:

0. Settle universe, weights, capital and start date: the first run writes the config into the
   ledger, and a later change needs a new config version.
1. Switch the Mac's checkout to `feat/phase5-shadow-ops`; check `gcloud auth list`, the project
   and `scripts/cloud/config.env`.
2. List what exists (image repository, bucket, VM, log metric, alert policies).
3. `setup_project.sh` and `create_bucket.sh` only where something is missing.
4. `build_image.sh --apply` from the clean branch; read the digest.
5. `create_ops_vm.sh --apply`.
6. Copy only `TIINGO_API_KEY` to `/etc/pts/.env` (the Alpaca keys stay on the Mac).
7. `deploy_ops_shadow.sh <image>@sha256:<digest> --apply` (ops tests run in the image on the VM,
   then the timer starts).
8. Check `journalctl` and Logs Explorer: `nothing_to_do` and `publication_probe` lines before
   the start date.
9. `setup_ops_alerts.sh <email> --apply` after the first logged run; send a test alert.
10. Check the bucket snapshots; after a few sessions read `ops_run.py probe-report`; record the
    deploy in OPERATIONS §6.
