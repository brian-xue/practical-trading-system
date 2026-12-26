# Phase 5 — Corrections after the review of e4753d4 (2026-12-26)

Branch `feat/phase5-shadow-ops`. Scope: the three operational findings of the review. No GCP
resource was created, no `--apply` command was run, no billing or IAM setting was touched, no
order was sent, nothing was merged. Strategies, accounting and `configs/ops/shadow_v1.yaml`
(sha256 `ed078931…f147a9`) are unchanged. `test_shadow_deploy_review.py` was not attached, so
the five failure cases were reproduced independently; the new tests are in
`tests/test_shadow_deploy_review.py`.

## Before and after

| # | Case | Before (e4753d4) | After |
|---|---|---|---|
| 1a | `ops-summary` on a ledger with a torn last record | moved the line to `*.torn.<stamp>` and rewrote the ledger; the next run found nothing to recover and recorded no `recovery` event | no file changes (hashes of every state file equal); the summary lists it under "pending recovery"; the next run moves it aside and records the `recovery` event |
| 1b | Ledger and anchor file both rolled back (92 → 20 records); heartbeat still names record 91 | `problems: []`, exit 0 | problem "the last heartbeat saw record 91 (8f0220192c27), which is not in the ledger: truncated, rolled back or replaced", exit 1, no file changes |
| 1c | Missing ledger after history; INTEGRITY_HOLD / RESTORE_HOLD set | "Ledger: none yet" | reported as problems, exit 1 |
| 2a | `setup_ops_alerts.sh --apply`, policy listing fails, fresh project | log metric and email channel created, then exit 1 | exit 1, 0 creates, "could not list alert policies", "Nothing was created." |
| 2b | Same, budget listing fails | metric, channel and 2 policies created, then exit 1 | exit 1, 0 creates |
| 2c | A create fails part-way | stopped with no account of what existed | "Created in this run: metric channel policy:0." and "Not created: policy:1 budget."; a rerun creates only those 2 |
| 3a | `setup_project.sh`, billing query fails | planned (dry run) and ran (`--apply`) `billing projects link` | `STOP: could not read the billing link`, exit 1, no link planned or run, nothing changed |
| 3b | Project linked to another billing account | silently relinked it to the `config.env` account | `STOP: … never switches billing accounts`, exit 1 |

## What changed

1. **Read-only ledger inspection** (`ledger.py`, `summary.py`, `runner.py`, `backup.py`,
   `ops_run.py`). `Ledger(read_only=True)` verifies the chain and every anchor the same way a
   run does but never repairs, moves or appends; a torn tail, a missing final newline or a cut
   anchor line goes into `ledger.pending` and stays on disk for the run. The heartbeat anchor
   check is one function shared by the run and the summary. `ops-summary` exits 1 on any
   integrity problem or hold; a pending recovery alone exits 0, because the next run handles it
   and records it. The same read-only open is now used by the backup snapshot (which refuses a
   ledger that needs recovery, as before, but no longer repairs it first) and by `verify`.
2. **Alert setup in four steps** (`setup_ops_alerts.sh`): discover (four read-only listings,
   log metrics now by `list` so a failed query is not read as "absent"), validate (address and
   policy files), plan (one line per item), apply. Nothing is created before all listings
   succeed. Idempotent: existing items are skipped.
3. **Billing states** (`setup_project.sh`): the project, billing and budget checks run first and
   are read-only. Linked to the configured account and enabled: skip. Confirmed not linked (the
   query worked and names no account, or the project is new): link. Linked to another account,
   linked but disabled, or unknown: stop with nothing changed. A failed budget listing also stops
   instead of creating a second budget.

## Checks

- New tests: 19 in `tests/test_shadow_deploy_review.py` (6 summary, 6 alert setup, 7 billing),
  plus the alert stub in `test_ops_deploy.py` now covers each listing and create failure.
- Phase 5 tests, full suite, ruff: see DEPLOYMENT_READINESS rev 5 §1.
- 37-session rehearsal: `REHEARSAL_RESULTS.json` and all example reports byte-identical.

## Not changed (outside these findings)

- `setup_project.sh` still reads "project describe failed" as "project does not exist" and the
  firewall listing keeps its retry loop; the preflight checks both first. Noted, not changed.
- Deferred as before: Phase 4 minimum-fee repeated selling; Phase 5 paper cash reconciliation.

## Addendum: Brian's first preflight (2026-12-26 02:53Z, at `dfd078c`)

Result: 1 STOP, 4 WARN. Nothing was created; the preflight only lists.

| Line | Cause | Change |
|---|---|---|
| STOP could not read the bucket's IAM policy (unknown) | `gcloud storage buckets get-iam-policy` does not accept `--filter` (checked offline with gcloud 570: "unrecognized arguments: --filter"). The test stub accepted any flag, so the tests passed. | The preflight reads every binding as role and member and picks the VM account's lines itself; the STOP line now quotes gcloud's error. The stub now rejects `--filter` like gcloud, returns role and member, and a new case checks that an extra bucket role on the VM account stops. |
| WARN iam API not enabled | `setup_project.sh` enabled compute, storage, artifactregistry and billingbudgets, but `setup_ops_identity.sh` creates the service account through the IAM API. | `setup_project.sh` also enables `iam.googleapis.com`. |
| WARN gcloud alpha / beta missing | Local gcloud components; `setup_ops_alerts.sh` needs both. | None; runbook step 2 says to install them. |
| WARN default-allow-icmp open to 0.0.0.0/0 | The default network's ping rule. | None; ping only, left as it is. |

The project `get-iam-policy` call keeps `--filter`: that command accepts it, and it worked in
Brian's run. No other script passes `--filter` to a command that rejects it.

## Addendum 2: first `setup_ops_identity.sh --apply` (2026-12-26 03:33Z)

The account was created, then the first bucket binding failed with "HTTPError 400: Service
account pts-ops-vm@… does not exist": a new service account takes a while to be visible to other
services. The script stopped there (set -e), so no binding was made. Change: each binding retries
only that error, every 15 s for up to 3 minutes; any other error still stops. Test
`test_identity_bindings_wait_for_a_new_service_account` (two lagging failures, then five
bindings; a permission error stops after one call).

## Addendum 3: runbook steps 6 and 9 (2026-12-26 03:40Z)

Step 9 used `$REF` from step 6, which a new terminal or a `git pull` loses, and recomputing
`COMMIT` from a newer HEAD names a tag with no image. Step 6 now has the tag written down with the
digest; step 9 looks the digest up by that tag and stops if it is empty or differs. Docs only.
The image built at `cc80b71` stays valid after `5d17333`, which changes only a Mac-side script,
a test and docs.

## Addendum 4: the image tests at step 9 (2026-12-26 04:55Z)

Brian's first step 9 `--apply`: inside the image, 118 passed and 1 failed,
`test_runbook_commands_carry_no_trailing_comments`, with FileNotFoundError for
`docs/phase5/DEPLOY_RUNBOOK_MAC.md`. The Dockerfile copies no `docs/`, and this docs check was
added to an image test file after the test list was set. The deploy stopped as designed: shadow.env
was installed, but the timer was not enabled (`0 timers listed`). Fix: the test skips when the
runbook is absent, and deploy_ops_shadow.sh deselects it, so the image built at cc80b71 can be
used unchanged (no rebuild). Checked by running the image's test files from a copy with no `docs/`
(18 passed, 1 skipped). Nothing about the shadow system itself changed.

## Addendum 5: the alert policies at step 11 (2026-12-26 05:47Z)

Brian's first `setup_ops_alerts.sh --apply` created the log metric, the email channel and the
error policy, then the heartbeat policy failed: Monitoring could not yet find the metric made a
moment earlier ("it could take up to 10 minutes to become available"). The partial-failure report
was correct (`Created in this run: metric channel policy:0`, `Not created: policy:1 budget`).
Fix: the policy create retries that one error every 30 s for up to 10 minutes; any other error
still stops at once. Test `test_alert_policies_wait_for_a_new_log_metric`. A rerun of the script
before the fix was already safe: it skips the existing items.
