# Phase 5 — Corrections, 2026-12-25 (deployment readiness, rev 2)

Base: `feat/phase5-shadow-ops` at 5ba0bd5 (2703fa1 plus the earlier heartbeat fix). No forward
record existed yet, so no forward ledger was affected. The rehearsal was rerun; its decisions
and final equity are unchanged.

## 1. Truncated ledger passed verification

- **Before.** A 28-record ledger cut to 20 complete records verified cleanly (the hash chain of
  a prefix is valid). The next run re-processed the cut sessions after their deadline and
  replaced the recorded 2026-12-02 HOLD with MISSED.
- **Cause.** Nothing outside the ledger recorded how long it had been.
- **Fix.** An independent anchor file (`<ledger>.anchors`, seq and hash per record, fsynced)
  checked on every load; heartbeat anchors compared too. Truncation, rollback (ledger and
  anchors both cut) and a different history of the same length stop the run: HALT, critical
  alert, nothing appended. A ledger without an anchor file fails closed;
  `adopt_anchors` is an explicit operator step.
- **After.** Refused; the HOLD stays.

## 2. Missing final newline lost records

- **Before.** With the last newline removed, the next append joined two records on one line;
  the following load treated that line as torn and moved it aside, losing 2 valid records.
- **Fix.** On load a complete last record without its newline is kept and the newline added,
  with a recovery note. A cut anchor line is repaired the same way. Only an incomplete last
  line is treated as torn.
- **After.** No record lost.

## 3. Restore replaced a healthy ledger with a corrupt backup; HALT lost

- **Before.** The old restore copied the newest bucket file over the local ledger and verified
  afterwards. A corrupt remote copy replaced a healthy local ledger and the script exited 0.
  HALT was not in the backup, so a restored VM resumed trading decisions.
- **Fix.** Snapshots with manifests (ledgers, anchors, HALT, RESTORE_HOLD). Restore downloads to
  a staging directory, checks each candidate (hashes, chain, anchors, contains all local
  history) and only then installs, keeping replaced files in `pre_restore/`. A healthy local
  ledger is kept. HALT is carried and recreated from the ledger's `halt_state` events if the
  file is lost. An older valid snapshot is installed only with RESTORE_HOLD and HALT until the
  operator accepts it. Uploads are refused when the local history is shorter than or different
  from the bucket's newest snapshot.
- **After.** Covered by unit tests and an end-to-end backup and restore rehearsal with the real
  shell scripts and a temporary directory as the bucket.

## 4. Delayed split left the books wrong

- **Before.** GLD 2:1 split, split-date bar served the next session. The revision was recorded,
  but shares stayed at the pre-split count and the mark was compared with a halved price. Seed
  data in this reproduction (26 shares instead of 52): equity −$13 on the split session, then
  −$4,918 to −$5,156 against an uninterrupted run once the stale window passed (the reviewer's
  case: −$5,076.25).
- **Fix.** When a revision changes a split or dividend, a separate `ca_correction` record gives
  each portfolio's missed entitlement (shares, cash in lieu, dividend cash, mark ratio); it is
  applied once at the next session's settlement. The original decision and timestamps stay.
  A price break with no recorded split is rejected (SKIP, alert) until the split is known.
- **After.** Books equal the uninterrupted run from the correction session. Covered: restart
  and repeated revisions, reverse split with cash in lieu, delayed and corrected dividends.
- **Legitimate difference.** When the late bar falls on a rebalance or DCA day, P1 and P2 miss
  the fills that needed it; shares and equity then differ from the uninterrupted run by those
  trades only (equity within 0.2% in the test). P0 matches exactly.

## 5. Monitoring and deployment

- Heartbeat absence 26 h (refused by Google) → 3 h (5ba0bd5) → 2 h now, 30-min alignment.
  Process alerts and data alerts are separate; data retries keep the heartbeat alive.
- Host-side alerts (docker cannot start, backup refused) were written without `PTS_ALERT` to a
  log the error filter did not match; now `pts-shadow-host` with `PTS_ALERT`, matched.
- The sourced shell library was not installed on the VM; now deployed and tested.
- The in-image test list missed new ops tests; a test now requires every `test_ops_*.py`.

## 6. Real-data validation

Not run: this session's network refuses `api.tiingo.com` and holds no key. The script
`scripts/ops_validate_real_data.py` is ready (DEPLOYMENT_READINESS §2). No synthetic result is
reported in its place.

## 7. Deferred (documented, not fixed)

Phase 4 minimum-fee repeated selling; Phase 5 paper cash reconciliation (DEPLOYMENT_READINESS §4).

## Addendum (later on 2026-12-25): publication time and who runs the deploy

Found by the coordinating session's check of `19e5f6f`.

1. **The first VM week would not have shown Tiingo's publication delay.** REAL_DATA_VALIDATION
   and DEPLOYMENT_READINESS said it would, but before `start_session` the runner logs
   `nothing_to_do` and fetches nothing. Fix: a read-only probe (`src/pts/ops/probe.py`) runs only
   on those pre-start forward runs, notes which ETFs already have a complete bar for the latest
   finished session, stops asking once all four are seen, and writes only
   `state/probe/publication.jsonl`, never the ledger. A failed request is noted and never fails
   the run. `ops_run.py probe-report` prints, per session and symbol, the last check without the
   bar and the first check with it. Tests: `tests/test_ops_probe.py` (6), also run inside the
   image at deploy. The config file and its hash are unchanged, so the forward ledger's config
   record is the same as before.
2. **The deployment runs on Brian's Mac.** Neither cloud session has a Google Cloud login, so
   the task's question "should I create the VM" was misleading. New
   [DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md): branch switch, login and config checks, a
   read-only list of what already exists, a dry run before each `--apply`, expected output and
   stop points.
3. **Only the Tiingo key goes to the VM.** The documented step copied the whole `.env`, which can
   also hold Alpaca keys that shadow mode does not need. The runbook copies the single
   `TIINGO_API_KEY` line; OPERATIONS and `create_ops_vm.sh` point to it.
4. The runbook states that the first run writes the config into the ledger, so universe,
   weights, capital and start date must be settled before deploying.
