# Phase 5 — Corrections, 2026-12-25 (second review, of `19e5f6f`)

The independent review of `19e5f6f` sent seven failing regression cases
(`tests/test_phase5_review.py`, kept with its assertions unchanged; the GLD and all-symbols
real-data cases are one parametrized test, so the file has eight test items). All eight were
reproduced on `34c6159` before any change, and pass after it. Related cases are in
`tests/test_ops_review_followup.py` (12 tests).

Nothing was provisioned on GCP, no order was sent, no strategy or config changed, nothing was
merged. The 37-session rehearsal gives the same results file byte for byte as before.

## Before and after

| Issue | Before (reproduced on `34c6159`) | After |
|---|---|---|
| 1a. Ledger and anchors rolled back together | first run caught it, but appended an alert to the rolled-back ledger and wrote that ledger's head as the heartbeat anchor; exit codes over three timer runs `[1, 0, 0]`; the second run re-decided P0's Dec 2 HOLD as MISSED | every run exits 1 and the ledger bytes never change; the Dec 2 HOLD stays |
| 1b. Restore after that detection | the snapshot with the true history was rejected ("does not hold the healthy local history (21 records)"), so nothing could be restored | the snapshot holding the trusted anchor is restored; the Dec 2 HOLD is back; HALT is on |
| 1c. Fall-back to an older snapshot | `accept-restore` left no HALT, so decisions resumed without a separate `resume` | a fall-back restore turns HALT on; `accept-restore` clears only RESTORE_HOLD; `resume` is a separate step |
| 2a. GLD returns no bars for the window | `PASS`, with 25 SKIP decisions for every portfolio | `FAIL`: "GLD: no bars returned for the window", too few complete sessions, P0/P1/P2 never evaluated |
| 2b. All four ETFs return no bars | `PASS`, 25 SKIPs each | `FAIL` with the same kinds of reasons for every symbol |
| 3. Dividend 1.95 → 2.05 → 1.95 | the first correction applied, the withdrawal ignored; final cash off by +$6.40 (P0), +$6.50 (P1), +$1.00 (P2) | two corrections; final cash equals the uninterrupted 1.95 run for all three; original data record still 1.95 |
| 4. Bucket listing fails (permission or network) | `remote_ls` exited 0 with no output, so the backup treated the bucket as empty and skipped `check-extends` | `remote_ls` exits non-zero; the backup stops, raises a host alert and uploads nothing |

## What changed

**1. Rollback recovery** (`runner.py`, `backup.py`, `ops_run.py` unchanged).

- On a ledger integrity failure the runner stops using that ledger: the alert goes only to
  `alerts.jsonl` and the log, never into the ledger.
- It writes `state/INTEGRITY_HOLD` once, with the reason and the *trusted anchor*: the
  `ledger_anchor` of the previous heartbeat, written while the ledger still verified.
- Every later run sees `INTEGRITY_HOLD` before opening the ledger and exits 1, also after a
  restart or with `heartbeat.json` deleted. Heartbeats written during the hold keep the trusted
  anchor and carry `integrity_hold: true`.
- `ops_run.py resume` refuses while `INTEGRITY_HOLD` exists (it would have written to the
  untrusted ledger).
- Restore treats the local ledgers as untrusted while `INTEGRITY_HOLD` exists. A snapshot that
  holds the trusted anchor is installed without RESTORE_HOLD; one that does not is a fall-back
  with RESTORE_HOLD. Either way HALT is on afterwards, and `INTEGRITY_HOLD` moves to
  `state/pre_restore/<stamp>/` with the replaced files.
- Any restore with RESTORE_HOLD now also turns HALT on, so `accept-restore` and `resume` are
  separate acts.

**2. Real-data acceptance** (`real_data.py`). Deployment acceptance is now separate from the
runner's normal handling of missing data, which is unchanged (SKIP or MISSED and carry on).
The validation fails, with every reason listed in `SUMMARY.md` under "Why it failed", unless:

- each of SPY, EFA, IEF and GLD returned bars, has a bar for every replayed session and has no
  data problem;
- each latest bar is at most one finished session behind at fetch time;
- at least 20 of the 25 replayed sessions are `complete`;
- each of P0, P1 and P2 was evaluated (HOLD or TRADE), traded at least once, and had at most 5
  SKIP or MISSED decisions;
- the runs exit 0, the audit is clean and an unknown ticker raises an error.

The 2026-12-25 real run on Brian's Mac meets every one of these (53 bars and 0 missing sessions
per symbol, 0 sessions behind, 25 complete sessions, each portfolio traded), so its PASS stands.

**3. Withdrawn revisions** (`runner._check_revisions`). A re-served bar that equals the first
recorded one was skipped. It is now compared with the *effective* corporate action (original
plus corrections). If they differ, the provider has withdrawn an earlier revision: a
`data_revision` record and a reversing `ca_correction` follow, as for any other revision.
Keys stay unique, so restarts and duplicate timer runs add nothing. A further re-revision
(1.95 → 2.05 → 1.95 → 2.05) gives three corrections and books equal to the uninterrupted 2.05
run.

**4. Backup listing and bucket permissions** (`ops_shadow_lib.sh`, `ops_shadow_backup.sh`,
`ops_shadow_restore.sh`, new `setup_ops_identity.sh`, `create_ops_vm.sh`).

- `remote_ls` returns success with no output only for gcloud's "matched no objects" (a
  genuinely empty prefix). Any other failure exits non-zero.
- Backup: a failed listing stops the backup with a host alert. An empty `snapshots/` after this
  VM has uploaded before (`backup_last.json` exists) is refused too: it means a wiped, moved or
  wrong bucket. Restore: a failed listing stops; an empty one leaves the local state alone.
- **Nothing in the bucket is replaced any more.** `heartbeat.json` was the one object the backup
  overwrote. Overwriting an object needs `storage.objects.delete`, and any role with delete
  could also delete or replace old snapshots (`--no-clobber` is only a client-side check). Each
  heartbeat now goes to a new object `heartbeats/<UTC day>/<run time>.json`: a second copy of
  the trusted anchor, kept off the VM.
- So the VM needs only create and read on the bucket. `setup_ops_identity.sh` makes a dedicated
  account `pts-ops-vm` with Storage Object Creator and Object Viewer on the bucket, Artifact
  Registry Reader on `pts`, Logs Writer and Monitoring Metric Writer. `create_ops_vm.sh` runs
  the VM as that account and refuses `--apply` if it does not exist. The default compute
  account, which usually has the project Editor role (and so delete), is no longer used.
- Upload failures for reports, logs and heartbeats raise a host alert.

## Validation

- Full suite: **946 passed** (926 before this round + 8 review items + 12 follow-up tests), ruff clean (`scripts/profitability_calcs.py` is unrelated and
  left as it was).
- 37-session rehearsal: PASSED; `REHEARSAL_RESULTS.json` identical to the committed one, so
  ordinary decisions and final equity are unchanged.
- Shell behaviour was run with a `gcloud` stub and a local directory standing in for the bucket.
  Real `gcloud storage ls` wording for an empty prefix, IAM bindings and bucket behaviour under
  the new account are **UNVERIFIED** until the first deploy (DEPLOYMENT_READINESS).

## Deferred, unchanged

Phase 4 minimum-fee repeated selling; Phase 5 paper cash reconciliation (DEPLOYMENT_READINESS §4).

## Addendum (coordinator check of 2aff9f8)

| Issue | Before | After |
|---|---|---|
| Growing day logs | `state/logs/<UTC day>.jsonl` grows on every run, but no-clobber kept only the lines of the day's first upload (reproduced with the local `cp -n` path; older than this round) | only finished UTC days are uploaded, once and complete; today's lines go up the next day. `test_backup_uploads_each_log_day_once_and_complete` |
| Runbook step 12 | a trailing `# ...` comment on a command; interactive zsh on a Mac passes those words to gcloud | comment moved into the text; `test_runbook_commands_carry_no_trailing_comments` checks every command block |

Daily reports are written once per session, so no-clobber keeps them whole; the ledger, which
is authoritative, is in every snapshot.

