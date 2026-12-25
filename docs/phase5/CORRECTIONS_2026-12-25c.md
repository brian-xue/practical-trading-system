# Phase 5 — Corrections record, third round (2026-12-25c)

Base: `5f08743` on `feat/phase5-shadow-ops`. Scope: the three findings of the review of
`2aff9f8`, and deployment preparation. No cloud resource was created, no `--apply` command was
run, nothing was merged, `configs/ops/shadow_v1.yaml` is unchanged (sha256 `ed078931…`), and no
strategy, decision rule or accounting rule changed.

The patch `phase5_restore_gcp_prep.patch` (prepared against `2aff9f8`) was reviewed before use.
Its regression tests (`tests/test_phase5_restore_probe.py` and its additions to
`test_ops_probe.py` and `test_ops_integrity.py`) are committed unchanged and pass. Its restore
abort, `_listed.txt` listing, `halt_only` restore and probe `failed_checks` design were adopted.
Two parts were replaced: its preflight script became a fuller read-only inventory (below), so
the patch's preflight test was replaced by a stricter one; and its OPERATIONS hunk, which no
longer applied to `5f08743`, was rewritten by hand.

## 1. Findings: before and after

Reproduced with the same script on `5f08743` (before) and on this round's code (after).

| Finding | Before (`5f08743`) | After |
|---|---|---|
| P0: newest snapshot listed but not downloadable | older snapshot installed with no hold, no HALT; next run exit 0 and records new decisions | restore script aborts ("Restore aborted; nothing changed", exit 1). If forced with `PTS_RESTORE_ALLOW_MISSING=1`: older snapshot installed with `RESTORE_HOLD` and HALT, hold reason names the missing snapshot, next run exit 1, no decision recorded until `accept-restore` and `resume` |
| P1: HALT lost locally, ledgers identical to the backup | `already_current`, HALT stays lost | `restore` with `halt_only`, HALT written back; dry run reports `would_restore` and changes nothing; a second run is `already_current` |
| P2: probe request fails (network, 401/403, provider error) | symbols recorded as absent; summary shows a confirmed absence at +30 min | symbols recorded as unknown, with the error kept; summary counts failed checks separately and uses only confirmed absences as the lower bound. Records written before this change (schema 1) with an error are read as unknown |

Tests: `test_phase5_restore_probe.py` (patch), `test_ops_final_fixes.py` (this round:
restore script default abort and forced fallback, HALT-only restore in dry run, apply and rerun,
probe failures and legacy records).

## 2. Deployment preparation

| Change | Why |
|---|---|
| `scripts/cloud/preflight_ops_shadow.sh` rewritten: one read-only command for the Mac, nine check groups (checkout, pinned `shadow_v1.yaml`, local tools and key form, account, project, billing link, APIs, firewall, instances and disks, bucket and earlier backups, image repository, VM account roles, metric, policies, budgets, Scheduler and Cloud Run jobs) | the brief's preflight and inventory; every gcloud call passes a guard that refuses mutating verbs; a failed listing counts as STOP; the key is never printed or sourced |
| `create_ops_vm.sh` installs no scheduled job by default and refuses if `pts-ops` exists | it used to install the Stage 1 `ops_daily.sh` cron with the `:latest` image, a job unrelated to the shadow system; now opt-in with `--with-daily-collector`. A second `--apply` could otherwise fail halfway or be mistaken for a fresh VM |
| `create_ops_vm.sh` copies only `config.env` to the VM | no secret goes through the VM creation step; the key is copied separately (runbook step 8) |
| `setup_ops_alerts.sh` is safe to rerun | a rerun used to create a second channel, two more policies and a second budget; it now skips existing items, stops before creating anything if a listing fails, removes its temporary policy files and limits the budget to this project |
| `ops_run.py ops-summary` (`src/pts/ops/summary.py`) | the operational summary of the brief's Part 3; read-only, exit 1 on a ledger audit failure or a hold |
| Runbook rev 2 | preflight first; what each step changes; digest check after deploy; restore rehearsal; heartbeat and email tests; emergency stop, rollback and cleanup |

Review of the other scripts, with no change needed: `setup_project.sh` links billing only if
unlinked and deletes `default-allow-ssh` / `default-allow-rdp` (the Stage 1 hardening; the
preflight warns before it and the runbook says to skip `--apply` when the dry run shows
everything done); `deploy_ops_shadow.sh` copies no `.env`; `stop_all.sh --ops` stops the VM and
keeps its disk; no script creates a Cloud Scheduler or Cloud Run job.

Tests added in `test_ops_deploy.py`: preflight with a gcloud stub (no mutating call, key never
printed, STOP on an existing VM, failed listing, earlier backups, extra role, dirty tree,
changed config, wrong project, bad key line), the pinned config hash, the VM script's cron
default, and an alert-setup rerun that creates nothing twice.

## 3. Checks

| Check | Result |
|---|---|
| Phase 5 tests (`test_ops_*.py`, `test_phase5_*.py`) | 130 passed |
| Full suite | 972 passed (948 at `5f08743` + 24 new), same pre-existing warnings |
| ruff check | clean |
| 37-session rehearsal | passed; `REHEARSAL_RESULTS.json` identical to the committed file (287 values, 0 differences), so decisions and accounting are unchanged |
