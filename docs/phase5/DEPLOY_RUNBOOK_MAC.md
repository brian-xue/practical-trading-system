# Phase 5 — Deployment runbook for the Mac (2026-12-26, rev 4)

The cloud sessions that prepared this branch have no Google Cloud login, so every command that
creates or changes a cloud resource runs on Brian's Mac, signed in to `gcloud` as himself.
Each script is a dry run unless `--apply` is added: run the dry run first, read what it
prints, then run the same line with `--apply`. Run the steps in order from the repository
root. **Stop** marks a point where something is wrong; nothing later should run until it is
sorted out. Rev 2 changes are listed in [CORRECTIONS_2026-12-25c.md](CORRECTIONS_2026-12-25c.md);
rev 3 and rev 4 changes in [CORRECTIONS_2026-12-26.md](CORRECTIONS_2026-12-26.md).

Nothing here buys data, upgrades billing or places orders. On the Billing page, never press
"Activate full account". The VM is about $18 a month from Free Trial credit (step 15).

Commands that run on the VM use this helper; paste it once per terminal after step 2:

```bash
source scripts/cloud/config.env
vm() { gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" --command="$1"; }
ops() { vm "sudo bash -c 'source /etc/pts/shadow.env && docker run --rm -v /var/pts/state:/app/state \$SHADOW_IMAGE python scripts/ops_run.py $1 --state /app/state'"; }
```

`ops` runs one `ops_run.py` command inside the pinned image on the VM. Keep apostrophes out of
a `--reason` text, because the command passes through two layers of quoting.

## 0. Settle the configuration first

The first run on the VM writes `configs/ops/shadow_v1.yaml` into the forward ledger as its
`config` record, together with one `init` record per portfolio. After that, changing the
universe, weights, capital, costs or start date under the same version is refused; a change
needs a new config version and a new ledger. The deployed file is the reviewed one
(sha256 `ed078931…`, checked by the preflight):

- Universe and weights: SPY / EFA / IEF / GLD at 40 / 20 / 30 / 10.
- Capital: $100,000 per portfolio (P0 buy and hold, P1 monthly fixed weight, P2 12-month DCA).
- First session: 2027-01-04. If the VM first runs after that date, the sessions before the
  first run are recorded MISSED.
- The email address that alerts go to (step 11).

## 1. Switch to the branch

```bash
git fetch origin
git switch feat/phase5-shadow-ops
git pull
git log --oneline -1
```

`git log` shows the newest commit of the branch.

## 2. Preflight: one read-only command

With Docker Desktop running:

```bash
bash scripts/cloud/preflight_ops_shadow.sh
```

It creates, changes, uploads and SSHes into nothing, and it never prints the key: every cloud
call goes through a guard that refuses anything but a listing or a description. It checks, in
nine groups: a clean checkout that matches its upstream; the reviewed `shadow_v1.yaml`;
`config.env`; Docker and buildx; one plain `TIINGO_API_KEY` line in `.env`; the gcloud alpha
and beta components; the active account and project; the billing link; enabled APIs;
firewall rules; instances and unattached disks; the bucket and any earlier shadow backups; the
image repository; the VM service account and its roles; the log metric, alert policies and
budgets; Cloud Scheduler and Cloud Run jobs if those APIs are on.

The last line is either `Preflight: no STOP lines, N WARN` (exit 0) or `Preflight: N STOP …`
(exit 1). A listing that fails counts as STOP, never as "nothing there". **Stop** on any STOP
line and tell Claude what it says. Typical ones: a `pts-ops` VM already exists, the bucket
already holds `ops/shadow/` backups (that is a restore, OPERATIONS §4, not a first deploy),
the VM account has more roles than it should, or the working tree has changes. Read each WARN
line; the expected ones are listed with the step they concern.

Brian's first preflight (2026-12-26, at `dfd078c`) gave these lines, all expected now:

| Line | What to do |
|---|---|
| STOP could not read the bucket's IAM policy | A preflight bug: `gcloud storage buckets get-iam-policy` takes no `--filter`. Fixed after `dfd078c`; pull and rerun. |
| WARN gcloud alpha / beta component missing | `gcloud components install alpha beta` before step 11 (a local install on the Mac, no cloud change). If gcloud came from a package manager that disables components, install them with that package manager. |
| WARN iam API not enabled | Step 4 enables it (`setup_project.sh` now lists `iam.googleapis.com`); step 7 needs it to create the VM account. |
| WARN ingress open to 0.0.0.0/0: default-allow-icmp | Ping only, no ports. Nothing in these steps changes it; leaving it is fine. |

## 3. What each later step will change

| Step | Creates or changes | Skips what exists |
|---|---|---|
| 4 `setup_project.sh` | links billing only if the project has no billing account (stops if the link can't be read or names another account); enables APIs; deletes `default-allow-ssh` and `default-allow-rdp`; adds `allow-ssh-from-iap`; turns on Private Google Access | yes |
| 5 `create_bucket.sh` | the private bucket | yes |
| 6 `build_image.sh` | the `pts` image repository and one image | repository yes |
| 7 `setup_ops_identity.sh` | the `pts-ops-vm` account and its five roles | yes |
| 7 `create_ops_vm.sh` | the e2-small VM; no scheduled job of its own | refuses if `pts-ops` exists |
| 9 `deploy_ops_shadow.sh` | scripts and systemd timer on the VM | reinstalls |
| 11 `setup_ops_alerts.sh` | log metric, email channel, two alert policies, $25 budget for this project | yes, rerun is safe |

## 4. Project and APIs

```bash
scripts/cloud/setup_project.sh
```

Stage 1 already ran this. The script first reads the project, its billing link and its
budgets, and changes nothing until all three are known. It prints `STOP:` and exits 1 if the
billing link can't be read, if the project is linked to another billing account than
`config.env` (it never switches accounts), or if the budget list can't be read. **Stop** on any
`STOP:` line. The `gcloud services enable …` line always prints (enabling an API that is on is a
no-op). On pts-research-48213 it now also enables `iam.googleapis.com`, which step 7 needs, so
run the `--apply` once even if every other line says `already done: …`. Otherwise read what it would do: deleting `default-allow-ssh` / `default-allow-rdp`
is a firewall change (SSH then works only through IAP), and linking billing is only expected if
the preflight said billing is not enabled, in which case **Stop** and decide first. Only if the
dry run listed something you want:

```bash
scripts/cloud/setup_project.sh --apply
```

## 5. Bucket (only if the preflight found none)

```bash
scripts/cloud/create_bucket.sh
scripts/cloud/create_bucket.sh --apply
```

## 6. Build and push the image

```bash
scripts/cloud/build_image.sh
scripts/cloud/build_image.sh --apply
COMMIT=$(git rev-parse HEAD | cut -c1-12)
DIGEST=$(gcloud artifacts docker images describe "$REGION-docker.pkg.dev/$PROJECT_ID/pts/pts:$COMMIT" --format='value(image_summary.digest)')
echo "$DIGEST"
REF="$REGION-docker.pkg.dev/$PROJECT_ID/pts/pts@$DIGEST"
```

The dry run prints `[skip] Artifact Registry repository pts exists` (or the line that would
create it) and the `docker buildx build` line. `echo` prints `sha256:…`. **Stop** if the build
fails or no digest is printed. Write down both the digest and `$COMMIT` (the 12-character tag):
the digest is also the rollback point later. A later `git pull` that changes only Mac-side
scripts or docs needs no rebuild; step 9 looks the image up by this tag, not by the new HEAD.

## 7. Create the ops VM

First the VM's own account, which can add and read bucket objects but never delete or replace
them (so old snapshots stay safe even if something on the VM goes wrong):

```bash
scripts/cloud/setup_ops_identity.sh
scripts/cloud/setup_ops_identity.sh --apply
```

The dry run prints one `gcloud iam service-accounts create pts-ops-vm` line (or "exists") and
five `add-iam-policy-binding` lines: Object Creator and Object Viewer on the bucket, Artifact
Registry Reader, Logs Writer, Monitoring Metric Writer. **Stop** if any line shows another role.
A brand-new account can take a minute or two to be visible to the bucket and the registry. With
`--apply`, a binding that fails with "Service account … does not exist" is retried every 15 s for
up to 3 minutes; any other error stops. Rerunning the script is safe: it skips the existing
account, and a binding that is already there is a no-op.
Then the VM:

```bash
scripts/cloud/create_ops_vm.sh
scripts/cloud/create_ops_vm.sh --apply
```

The dry run prints the `gcloud compute instances create pts-ops … --machine-type=e2-small`
line with `--service-account=pts-ops-vm@…` and copies only `config.env` (no key) to the VM.
It installs no cron job; the Stage 1 daily collector is added only with
`--with-daily-collector`, which this deployment does not use. After `--apply`, wait about two
minutes for the start-up script, then:

```bash
vm 'docker --version && ls /etc/pts /var/pts && ls /etc/cron.d'
```

Expected: a Docker version line, `config.env` in `/etc/pts`, and no `pts` file in `/etc/cron.d`.

## 8. Copy only the Tiingo key to the VM

Shadow mode needs only `TIINGO_API_KEY`. Your `.env` may also hold Alpaca keys, which stay on
the Mac. Nothing below prints the key.

```bash
umask 077; KEYF="$(mktemp)"
grep -E '^TIINGO_API_KEY=' .env > "$KEYF"; wc -l < "$KEYF"
gcloud compute scp --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" "$KEYF" pts-ops:/tmp/pts.env
rm -f "$KEYF"
vm 'sudo install -m 600 -o root /tmp/pts.env /etc/pts/.env && rm /tmp/pts.env && sudo grep -c . /etc/pts/.env && sudo stat -c %a /etc/pts/.env'
```

Expected: `1`, then `1` and `600`. **Stop** if the first prints `0`.

## 9. Install the shadow system and start its timer

Set the image reference from the tag written down at step 6 (a new terminal, or a `git pull`
since then, leaves `$REF` unset or `$COMMIT` pointing at a commit with no image):

```bash
IMAGE_TAG=<the 12-character tag from step 6>
DIGEST=$(gcloud artifacts docker images describe "$REGION-docker.pkg.dev/$PROJECT_ID/pts/pts:$IMAGE_TAG" --format='value(image_summary.digest)')
REF="$REGION-docker.pkg.dev/$PROJECT_ID/pts/pts@$DIGEST"
echo "$REF"
```

**Stop** if the digest in that line is empty or differs from the one written down at step 6.

```bash
scripts/cloud/deploy_ops_shadow.sh "$REF"
scripts/cloud/deploy_ops_shadow.sh "$REF" --apply
vm 'cat /etc/pts/shadow.env; systemctl list-timers pts-shadow.timer --no-pager'
```

With `--apply` the VM pulls the image, runs the ops test files inside it (about 8 minutes on
an e2-small; expect a line ending in `passed`), and enables the timer. One docs check is left out
there, since the image holds no `docs/`. **Stop** if any test fails: the timer is then not enabled.
The last command shows `SHADOW_IMAGE=…@sha256:<your digest>` and the next run at :05 or :35.
**Stop** if the digest differs from step 6.

## 10. Check the first runs

After the next :05 or :35:

```bash
vm 'sudo journalctl -u pts-shadow -n 40 --no-pager'
ops ops-summary
```

Expected before 2027-01-04: a `nothing_to_do` line on every run and, while the latest
session's bars are still missing, a `publication_probe` line. The summary shows runs with
`failed 0`, `Ledger integrity: OK` (no ledger yet before the first session; `ops-summary`
reads the state without changing it and exits 1 on an integrity problem or a hold) and a backup age
under an hour once the first backup has run. In Logs Explorer, the same lines show
`resource.type="gce_instance"` with the JSON in `jsonPayload.message`. **Stop** if the lines
are missing from Logs Explorer or look different: the alert filters in step 11 depend on it.

## 11. Alerts

```bash
scripts/cloud/setup_ops_alerts.sh you@example.com
scripts/cloud/setup_ops_alerts.sh you@example.com --apply
```

Use your own address. The script lists log metrics, email channels, alert policies and budgets
first, checks the address and both policy files, and then prints one line per item:
`already done: …` or `plan: create …`. The dry run ends with `[dry run] N item(s) would be
created`. A listing that fails prints `STOP: could not list …` and `Nothing was created.`:
**Stop** there. With `--apply` it creates the planned items in order; if one fails, it prints
`Created in this run: …` and `Not created: …`, and a rerun creates only what is left.
A log metric made a moment ago can take up to 10 minutes to reach Monitoring; while it is not
visible, the policy create is retried every 30 s for up to 10 minutes.
Run it after step 10, because the heartbeat policy starts only once a run has been logged.
Then test the email path:

```bash
vm 'gcloud logging write pts-shadow-host "PTS_ALERT test" --severity=ERROR'
```

An email should arrive within a few minutes. **Stop** if none arrives within 15 minutes:
check the channel's address in Monitoring > Alerting > Notification channels.

The heartbeat alert can be tested without touching the ledger: `vm 'sudo systemctl stop
pts-shadow.timer'`, wait a little over two hours for the "no timer run logged" email, then
`vm 'sudo systemctl start pts-shadow.timer'`. Do this only before 2027-01-04, when no session
can be missed.

## 12. Backups and a restore rehearsal

```bash
gcloud storage ls "gs://$BUCKET/ops/shadow/snapshots/" | tail -3
gcloud storage ls "gs://$BUCKET/ops/shadow/heartbeats/**" | tail -3
gcloud storage ls "gs://$BUCKET/ops/shadow/no-such-prefix/"
```

Each snapshot holds a `manifest.json`; heartbeats are new objects each run. The last command,
on a folder that does not exist, should print "matched no objects". **Stop** if it prints
anything else: the backup relies on that wording to tell an empty prefix from a failed listing.

Then a restore rehearsal, which only reads (dry run):

```bash
vm 'sudo systemctl stop pts-shadow.timer && sudo /var/pts/ops_shadow_restore.sh; sudo systemctl start pts-shadow.timer'
```

Expected: the report says `already_current` or `kept_local`, with no `download_failed` and
no hold. If a listed snapshot cannot be downloaded the script says
"Restore aborted; nothing changed" and exits non-zero; that is the safe outcome, retry later.

## 13. Publication time, before the start date

The runner fetches nothing before 2027-01-04 except the read-only publication probe, which
notes, for the latest finished session, when each ETF's bar first appears at Tiingo. It writes
only `state/probe/publication.jsonl`, never the ledger. After a few sessions:

```bash
ops probe-report
ops ops-summary
```

Each probe row gives the last check that confirmed the bar absent and the first check that
saw it, in minutes after the close. Failed checks (network, authentication, provider errors)
are counted separately and are unknown, not absent. Compare the first sightings with the first
decision check at close + 120 minutes.

## 14. Record the deploy

Add the date, image digest, git commit and config version to the deploy log in OPERATIONS §6.

## 15. Cost and remaining credit

About $18 a month: e2-small $12.23, 20 GB disk $2.00, external IPv4 $3.65; bucket, logs and
alerts about $0 now (OPERATIONS §5). From a deploy around 2026-12-28 to early March 2027 that
is about $41 of credit. The remaining credit is in the Console under Billing > Credits; the
preflight cannot read it. The $25 budget alert from step 11 emails at 50%, 90% and 100%.

## Emergency stop, rollback and cleanup

| Goal | Command | Keeps |
|---|---|---|
| Stop new decisions, keep running and logging | `ops 'halt --reason "..."'` (undo: `ops 'resume --reason "..."'`) | everything |
| Stop the timer | `vm 'sudo systemctl disable --now pts-shadow.timer'` (undo: `enable --now`) | ledger, VM |
| Stop the VM (the VM charge stops; the disk still costs about $2/month) | `scripts/cloud/stop_all.sh --ops`, then `--ops --apply`; its dry run also lists any Spot job VMs and unattached `pts` disks it would delete | disk, ledger, bucket |
| Roll back the code | `scripts/cloud/deploy_ops_shadow.sh "$REGION-docker.pkg.dev/$PROJECT_ID/pts/pts@<earlier digest>" --apply` | ledger (the ledger never depends on the image) |
| Delete the VM | stop the timer, check step 12 shows a snapshot from the last run, then `gcloud compute instances delete pts-ops --zone="$ZONE" --project="$PROJECT_ID"` | bucket backups; a new VM restores them (OPERATIONS §4) |
| Remove alerts and budget | Monitoring > Alerting (two "PTS shadow" policies, the "PTS alerts" channel), Billing > Budgets ("PTS monthly") | — |

Deleting the VM, the bucket or the service account is a separate decision; nothing in this
runbook deletes the bucket.
