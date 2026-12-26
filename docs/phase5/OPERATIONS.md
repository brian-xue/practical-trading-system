# Phase 5 — Operations: deploy, run, recover, cost (2026-12-26, rev 5)

Nothing here has been run against GCP. Every cloud script is a dry run unless `--apply` is
passed, and this round created no resource. Placeholders: `<project>`, `<zone>`, `<bucket>`
come from `scripts/cloud/config.env` (gitignored). Rev 3 changes are recorded in
[CORRECTIONS_2026-12-25b.md](CORRECTIONS_2026-12-25b.md), rev 4 changes in
[CORRECTIONS_2026-12-25c.md](CORRECTIONS_2026-12-25c.md).

## 1. Daily cycle (times America/New_York)

| When | What |
|---|---|
| every :05 and :35 | systemd timer starts `ops_shadow_run.sh`; the runner decides whether there is work |
| close + 120 min (18:00, or 15:00 after an early close) | first run that fetches the session's bars |
| if bars are missing | exit 75, try again at the next timer run |
| next open − 60 min (08:30) | last data attempt; missing symbols are recorded and the decision is SKIP for orders that need them |
| next open − 30 min (09:00) | decision deadline; a session processed after it records MISSED |
| after each run | ledger snapshot and reports copied to the bucket without overwrite; a new heartbeat object; logs of finished UTC days (a day's log is uploaded once, the day after) |

Holidays and weekends produce no session. The timer keeps running; the runner does nothing.

## 2. First deployment (Brian runs it on his Mac; it creates the VM)

The full step-by-step version is [DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md). It starts with
`bash scripts/cloud/preflight_ops_shadow.sh`, a read-only check and inventory that stops on an
existing `pts-ops` VM, earlier shadow backups, extra roles on the VM account, a changed
`shadow_v1.yaml` or any listing that fails.


1. `scripts/cloud/setup_ops_identity.sh --apply`, then `scripts/cloud/create_ops_vm.sh --apply`
   (the VM runs as `pts-ops-vm`, which can create and read bucket objects but not delete
   them; e2-small, Debian 12, Docker, no inbound ports, SSH through IAP). It installs no
   scheduled job of its own and refuses to run if `pts-ops` already exists. The Stage 1
   `ops_daily.sh` research cron is added only with `--with-daily-collector`, which the shadow
   deployment does not use.
2. Copy only the Tiingo key to the VM yourself (not through the repo or bucket), with the
   commands in [DEPLOY_RUNBOOK_MAC.md](DEPLOY_RUNBOOK_MAC.md) step 8: they copy the single
   `TIINGO_API_KEY` line, never the whole `.env`, so Alpaca keys stay on the Mac.
3. Build the image from a clean, pushed commit: `scripts/cloud/build_image.sh --apply`. Note the
   digest it prints.
4. `scripts/cloud/deploy_ops_shadow.sh <region>-docker.pkg.dev/<project>/pts/pts@sha256:<digest> --apply`.
   It installs the run, backup and restore scripts and the systemd units, pins the image by
   digest in `/etc/pts/shadow.env`, runs the ops test files inside the image on the VM, and
   enables the timer.
5. `scripts/cloud/setup_ops_alerts.sh <email> --apply` (it lists everything that exists,
   validates, prints a plan, then creates; a failed listing stops it with nothing created, a
   failed create reports what was and wasn't created, and a rerun skips what exists): email channel, an alert on any log line
   with `PTS_ALERT` (container logs and the host log `pts-shadow-host`), an alert when no timer run
   has been logged for 2 hours, and a $25/month budget alert limited to this project.
   The timer runs every 30 minutes and every normal run logs `run_complete`, `nothing_to_do` or
   `waiting_for_data`, so 2 hours means about four missed runs: the process or the VM is down.
   Late data is a different alert (`data_missing` at the final attempt); retries while waiting
   for data keep the heartbeat alive. Google allows at most 23.5 hours of absence and at most
   25 hours for alignment period plus absence time (Cloud Monitoring docs, read 2026-12-25);
   `tests/test_ops_deploy.py` checks the policy against these limits. The policy starts working
   only after the first data point arrives once it is created, so apply it after the timer is
   running. On the first deploy, check in Logs Explorer that the container's lines arrive as
   `jsonPayload.message` with `resource.type="gce_instance"` (docker `gcplogs` driver) so the
   filters match; adjust if not. Then send a test alert:
   `gcloud logging write pts-shadow-host "PTS_ALERT test" --severity=ERROR`.
6. Record the deploy below (date, digest, commit, config version).

Before 2027-01-04 every run logs `nothing_to_do`, which exercises the timer, logging, backup and
heartbeat alert for a week before the first real session.

## 3. Routine operations

| Task | Command (on the VM, in the image; `S=/var/pts/state`) |
|---|---|
| status | `docker run --rm -v $S:/app/state $IMG python scripts/ops_run.py status --state /app/state` |
| full audit | `... ops_run.py verify --state /app/state` (recomputes every book and decision) |
| audit against a backup anchor | `... verify --anchor <seq>:<hash>` (anchor from an older `heartbeat.json`) |
| re-render a report | `... ops_run.py report --session 2027-01-05 --state /app/state` |
| emergency stop | `... ops_run.py halt --reason "..."`: decisions become HALTED, no orders are proposed |
| resume | `... ops_run.py resume --reason "..."` (the only way to clear HALT; recorded as a `halt_state` event) |
| accept a restore from an older backup | `... ops_run.py accept-restore --reason "..."` (clears RESTORE_HOLD after review; HALT stays until `resume`) |
| operational summary (read-only) | `... ops_run.py ops-summary --state /app/state [--days 7] [--json]`: runs ok / waiting / failed, data-request and probe failures, publication latency, backup age, ledger integrity, decisions, revisions, per-portfolio equity, cash and costs, alerts, state size and VM cost estimate. It writes nothing: a torn or unterminated last record is reported as "pending recovery" and left for the next run, which records the recovery. It checks the hash chain, the anchor file and the heartbeat's anchor as the run does. Exit 1 on an integrity problem (incl. a rollback the heartbeat contradicts, a missing ledger after history), INTEGRITY_HOLD, RESTORE_HOLD or HALT; a pending recovery alone exits 0 |
| publication probe (before 2027-01-04) | `... ops_run.py probe-report --state /app/state`: last confirmed absence and first sighting per session and ETF; failed checks are unknown, not absent |
| real-data check (read-only) | `scripts/ops_validate_real_data.py --out <private dir>` (DEPLOYMENT_READINESS §2) |
| logs | `journalctl -u pts-shadow`, Logs Explorer (label app=pts-shadow), `$S/logs/` |

## 4. Failure handling and recovery

| Failure | What happens | Operator action |
|---|---|---|
| Data late or provider error | exit 75, retried every 30 min until the last attempt | none; a missing session at the final attempt raises an error alert |
| One symbol missing at the last attempt | data `partial`, decisions SKIP; last valid mark carried | none; a later-served bar is recorded as a revision, never rewritten |
| Bar rejected (bad price, stale, extreme move without split) | treated as missing for that symbol; alert | check the provider |
| Host down past a deadline | timer runs at boot (`Persistent=true`); late sessions MISSED, books settle | none |
| Process killed mid-run | next run resumes from the last record; a torn last line is moved to `*.torn.*` with an alert; a complete last record without its newline is kept | none |
| Two runs at once | the second sees the lock and exits 0 | none |
| Ledger edited, truncated, rolled back or diverged | checked against the independent `<ledger>.anchors` file and the heartbeat anchor; the run sets HALT and `INTEGRITY_HOLD` (with the last trusted anchor), raises a critical alert and writes nothing to the ledger; every later run stops the same way and `resume` is refused | restore (below); investigate |
| Bucket listing fails (permission, network) | backup stops with a host alert, nothing uploaded; an empty bucket after earlier uploads is refused too | check the bucket and the VM account |
| HALT file deleted by hand | recreated from the ledger's last `halt_state` | use `ops_run.py resume` |
| Split or dividend bar served after the deadline | recorded as a revision, then a separate `ca_correction` that fixes shares, cash and marks at the next session; the original decision stays | none; an error alert reports it |
| Price break with no recorded split | bar rejected, decisions SKIP, `price_break` alert, no trading in that symbol | check the provider; the correction follows once the split is served |
| Docker cannot start the container | host alert `PTS_ALERT shadow container did not run` | check the VM |
| Config changed without a new version | run refuses, critical alert | give the change a new `version` (new ledger) |
| Disk or VM lost | — | new VM (section 2), then restore |

**Backups** (after every run, `ops_shadow_backup.sh`): a snapshot directory
`snapshots/<id>/` with every ledger, its anchors, HALT and RESTORE_HOLD state and a
`manifest.json` of hashes. Before uploading, `check-extends` compares the local ledgers with
the newest snapshot in the bucket; a shorter or different local history is refused (halt and
host alert), so a damaged VM cannot push a bad copy. A listing that fails is never taken as an
empty bucket. Nothing is replaced in the bucket: snapshots, reports and logs are no-clobber
(a log is uploaded once its UTC day has ended, so the copy is complete; today's lines reach the
bucket the next day, and the ledger itself is in every snapshot),
and each run's heartbeat is a new object `heartbeats/<UTC day>/<run time>.json`. The VM runs as
`pts-ops-vm`, which may create and read objects but not delete them, so it cannot replace an
old snapshot either. The bucket stays private (Tiingo licence is personal use).

**Restore** (new or repaired VM):

```bash
sudo systemctl stop pts-shadow.timer
sudo /var/pts/ops_shadow_restore.sh            # shows what it would do
sudo /var/pts/ops_shadow_restore.sh --apply    # installs it
sudo systemctl start pts-shadow.timer
```

The newest five snapshots are downloaded to a staging directory. Nothing in the state changes
until a candidate passes every check (manifest hashes, hash chain, anchors) and contains all
history that is still valid locally; a healthy local ledger is never replaced (`kept_local`).
Replaced files are kept in `state/pre_restore/`. HALT is carried over and never turned off by
a restore, and a HALT that exists in the backup but was lost locally is put back even when the
ledgers are identical (`halt_only`). If a listed snapshot cannot be downloaded, the script
prints "Restore aborted; nothing changed", exits non-zero and leaves the state as it was: keep
the timer stopped and retry. Only when that snapshot is known to be lost for good,
`PTS_RESTORE_ALLOW_MISSING=1` lets an older one be installed, always with RESTORE_HOLD and HALT. If only an older snapshot is valid, it is installed with RESTORE_HOLD and HALT set:
runs stop until `ops_run.py accept-restore` and `ops_run.py resume` after review. After an
integrity failure (`INTEGRITY_HOLD`) the local ledger counts as untrusted: the snapshot that
holds the trusted anchor is installed (or an older one with RESTORE_HOLD), HALT stays on, and
the hold file moves to `state/pre_restore/`. Sessions
whose deadline passed while the VM was down are recorded MISSED.

## 5. Cost (us-central1, list prices checked 2026-12-25)

| Item | Monthly |
|---|---:|
| e2-small VM, on demand ($0.0168/h × 730) | $12.23 |
| 20 GB balanced persistent disk ($0.10/GB) | $2.00 |
| External IPv4 for outbound access to Tiingo ($0.005/h) | $3.65 |
| Bucket (a few MB of ledgers and reports) | < $0.01 |
| Logging (well under the 50 GiB/project free ingestion) | $0 |
| Log-based metric (a few KB; 150 MiB/month free) | $0 |
| Alerting policies (charges start no sooner than 2027-09-01: $0.35 per metric reference/month) | $0 now, ~$0.35 later |
| **Total** | **≈ $18** |

- **Free Trial**: about $18 × 2.3 months ≈ $41 of credit from deployment around 2026-12-28 to
  early March 2027, within the approved $200 research scope. The ops VM was already part of plan
  v2.1. No billing upgrade, no out-of-pocket charge.
- **When the trial ends** (early March 2027), Free Trial resources stop unless the billing
  account is upgraded. Options, all Brian's decision: (a) upgrade and keep e2-small (~$18/month);
  (b) upgrade and move to the free-tier e2-micro (1 GB RAM is enough for this workload; the
  external IPv4 charge of about $3.65/month may still apply; check the free-tier terms at that
  time); (c) run the same image on the Mac with launchd, restoring the ledger from the bucket
  first. The ledger format and code do not change in any option.
- Spot VMs are not suitable here: a preempted VM misses decision deadlines.

Prices: Compute Engine e2-small list price via economize.cloud (retrieved 2026-12-25); Cloud
Monitoring and Logging pricing page (cloud.google.com/monitoring/pricing, read 2026-12-25).
Confirm in the GCP pricing calculator before `--apply`.

## 6. Deploy log

| Date | Image digest | Commit | Config | By |
|---|---|---|---|---|
| 2026-12-26 05:10Z | `sha256:3dab0081854c7ada30a1bb1506f873423014da5eb8ab66720ec66e54dbe06ad2` | image built at `cc80b71`; deploy scripts at `9abb5b4` | `configs/ops/shadow_v1.yaml` (sha256 `ed078931aeb0…`) | Brian (Mac); timer enabled, first run 05:35Z |
