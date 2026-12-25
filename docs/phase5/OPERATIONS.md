# Phase 5 — Operations: deploy, run, recover, cost (2026-12-25)

Nothing here has been run against GCP. Every cloud script is a dry run unless `--apply` is
passed, and this round created no resource. Placeholders: `<project>`, `<zone>`, `<bucket>`
come from `scripts/cloud/config.env` (gitignored).

## 1. Daily cycle (times America/New_York)

| When | What |
|---|---|
| every :05 and :35 | systemd timer starts `ops_shadow_run.sh`; the runner decides whether there is work |
| close + 120 min (18:00, or 15:00 after an early close) | first run that fetches the session's bars |
| if bars are missing | exit 75, try again at the next timer run |
| next open − 60 min (08:30) | last data attempt; missing symbols are recorded and the decision is SKIP for orders that need them |
| next open − 30 min (09:00) | decision deadline; a session processed after it records MISSED |
| after each run | ledgers, reports and logs copied to the bucket without overwrite; heartbeat replaced |

Holidays and weekends produce no session. The timer keeps running; the runner does nothing.

## 2. First deployment (needs Brian's go-ahead: it creates the VM)

1. `scripts/cloud/create_ops_vm.sh --apply` (existing script: e2-small, Debian 12, Docker, no
   inbound ports, SSH through IAP). It also installs the existing `ops_daily.sh` research data
   cron; the shadow system does not depend on it.
2. Copy the Tiingo token to the VM yourself (not through the repo or bucket):
   `gcloud compute scp --tunnel-through-iap .env pts-ops:/tmp/.env --zone=<zone>` then
   `sudo install -m 600 -o root /tmp/.env /etc/pts/.env && rm /tmp/.env`.
   Only `TIINGO_API_KEY` is needed for shadow mode. No Alpaca keys yet.
3. Build the image from a clean, pushed commit: `scripts/cloud/build_image.sh --apply`. Note the
   digest it prints.
4. `scripts/cloud/deploy_ops_shadow.sh <region>-docker.pkg.dev/<project>/pts/pts@sha256:<digest> --apply`.
   It installs the run, backup and restore scripts and the systemd units, pins the image by
   digest in `/etc/pts/shadow.env`, runs the ops test files inside the image on the VM, and
   enables the timer.
5. `scripts/cloud/setup_ops_alerts.sh <email> --apply`: email channel, an alert on any log line
   with `PTS_ALERT`, an alert when no timer run has been logged for 3 hours, and a $25/month budget alert.
   The timer runs every 30 minutes and every normal run logs `run_complete`, `nothing_to_do` or
   `waiting_for_data`, so 3 hours means about six missed runs. A late data feed does not trip it; that
   has its own `data_missing` alert. Google allows at most 23.5 hours of absence and at most 25 hours for
   alignment period plus absence time (Cloud Monitoring docs, read 2026-12-25); `tests/test_ops_deploy.py`
   checks the policy against these limits. The policy starts working only after the first data point
   arrives once it is created, so apply it after the timer is running.
   On the first deploy, check in Logs Explorer that the container's lines arrive as
   `jsonPayload.message` (docker `gcplogs` driver) so the two filters match; adjust if not.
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
| resume | `... ops_run.py resume --reason "..."` |
| logs | `journalctl -u pts-shadow`, Logs Explorer (label app=pts-shadow), `$S/logs/` |

## 4. Failure handling and recovery

| Failure | What happens | Operator action |
|---|---|---|
| Data late or provider error | exit 75, retried every 30 min until the last attempt | none; a missing session at the final attempt raises an error alert |
| One symbol missing at the last attempt | data `partial`, decisions SKIP; last valid mark carried | none; a later-served bar is recorded as a revision, never rewritten |
| Bar rejected (bad price, stale, extreme move without split) | treated as missing for that symbol; alert | check the provider |
| Host down past a deadline | timer runs at boot (`Persistent=true`); late sessions MISSED, books settle | none |
| Process killed mid-run | next run resumes from the last record; a torn last line is moved to `*.torn.*` with an alert | none |
| Two runs at once | the second sees the lock and exits 0 | none |
| Ledger edited or damaged | run stops with a critical alert; nothing more is written | restore (below); investigate |
| Config changed without a new version | run refuses, critical alert | give the change a new `version` (new ledger) |
| Disk or VM lost | — | new VM (section 2), then restore |

**Restore**: `sudo systemctl stop pts-shadow.timer && sudo /var/pts/ops_shadow_restore.sh`. It
takes the newest bucket copy of each ledger, refuses to replace a local ledger with more records,
and runs `verify`. Then `sudo systemctl start pts-shadow.timer`. Sessions that passed their
deadline while the VM was down are recorded MISSED.

**Backups**: each ledger copy is named `<ledger>.jsonl.<record count>.<hash>` and written with
`--no-clobber`, so a bad local file can never overwrite a good copy. Reports and logs are copied
the same way. Bucket stays private (Tiingo licence is personal use).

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
| — | — | — | — | not deployed yet |
