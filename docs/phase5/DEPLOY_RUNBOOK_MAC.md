# Phase 5 — Deployment runbook for the Mac (2026-12-25)

The cloud sessions that prepared this branch have no Google Cloud login, so every command that
creates or changes a cloud resource runs on Brian's Mac, signed in to `gcloud` as himself.
Each script is a dry run unless `--apply` is added: run the dry run first, read what it
prints, then run the same line with `--apply`. Run the steps in order from the repository
root. **Stop** marks a point where something is wrong; nothing later should run until it is
sorted out.

Nothing here buys data, upgrades billing or places orders. On the Billing page, never press
"Activate full account". The VM is about $18 a month from Free Trial credit (OPERATIONS §5).

## 0. Settle the configuration first

The first run on the VM writes `configs/ops/shadow_v1.yaml` into the forward ledger as its
`config` record, together with one `init` record per portfolio. After that, changing the
universe, weights, capital, costs or start date under the same version is refused; a change
needs a new config version and a new ledger. So decide these before step 9:

- Universe and weights: SPY / EFA / IEF / GLD at 40 / 20 / 30 / 10.
- Capital: $100,000 per portfolio (P0 buy and hold, P1 monthly fixed weight, P2 12-month DCA).
- First session: 2027-01-04. If the VM first runs after that date, the sessions before the
  first run are recorded MISSED; to avoid that, give the config a new version with a later
  `start_session` before deploying.
- The email address that alerts go to (step 11).

## 1. Switch to the branch

```bash
git fetch origin
git switch feat/phase5-shadow-ops
git pull
git status --short
git log --oneline -1
```

`git status --short` prints nothing and `git log` shows the newest commit of the branch.
**Stop** if `git status` lists changes: the image must be built from one clean commit.

## 2. Check the login, project and config file

```bash
gcloud auth list
gcloud config get-value project
test -f scripts/cloud/config.env && grep -E '^(PROJECT_ID|REGION|ZONE|BUCKET|BILLING_ACCOUNT|OPS_MACHINE)=' scripts/cloud/config.env
```

Expected: your account is marked active, the project is `pts-research-48213`, and the grep
prints six lines with `OPS_MACHINE=e2-small`. **Stop** if `config.env` is missing (copy
`config.env.example` and fill it in) or names another project.

## 3. See what already exists (read-only)

```bash
source scripts/cloud/config.env
scripts/cloud/list_resources.sh
gcloud artifacts repositories list --location="$REGION" --project="$PROJECT_ID"
gcloud storage buckets describe "gs://$BUCKET" --format='value(name,location)'
gcloud compute instances describe pts-ops --zone="$ZONE" --project="$PROJECT_ID" --format='value(status)'
gcloud logging metrics list --project="$PROJECT_ID" --format='value(name)'
gcloud alpha monitoring policies list --project="$PROJECT_ID" --format='value(displayName)'
gcloud iam service-accounts list --project="$PROJECT_ID" --format='value(email)'
```

Write down which of these exist: the `pts` image repository, the bucket, a `pts-ops` VM, the
`pts_shadow_runs` metric, alert policies, a `pts-ops-vm@…` service account. "NOT_FOUND" or an empty list just means "not yet".
**Stop** and tell Claude if a `pts-ops` VM already exists, or if `list_resources.sh` shows a
running instance you don't expect.

## 4. Project and APIs (skip if step 3 showed everything working)

```bash
scripts/cloud/setup_project.sh
scripts/cloud/setup_project.sh --apply
```

It prints `already done: …` for each step that is in place and only does the rest.

## 5. Bucket (only if step 3 found none)

```bash
scripts/cloud/create_bucket.sh
scripts/cloud/create_bucket.sh --apply
```

## 6. Build and push the image

Docker Desktop must be running.

```bash
scripts/cloud/build_image.sh
scripts/cloud/build_image.sh --apply
COMMIT=$(git rev-parse HEAD | cut -c1-12)
gcloud artifacts docker images describe "$REGION-docker.pkg.dev/$PROJECT_ID/pts/pts:$COMMIT" --format='value(image_summary.digest)'
```

The dry run prints `[skip] Artifact Registry repository pts exists` (or the line that would
create it) and the `docker buildx build` line. The last command prints `sha256:…`; the image
reference for step 9 is `$REGION-docker.pkg.dev/$PROJECT_ID/pts/pts@sha256:…`.
**Stop** if the build fails or no digest is printed.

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
Then the VM:

```bash
scripts/cloud/create_ops_vm.sh
scripts/cloud/create_ops_vm.sh --apply
```

The dry run prints the `gcloud compute instances create pts-ops … --machine-type=e2-small`
line with `--service-account=pts-ops-vm@…`. After `--apply`, wait about two minutes for the start-up script, then check:

```bash
gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
  --command='docker --version && ls /etc/pts /var/pts'
```

Expected: a Docker version line and `config.env` in `/etc/pts`. The script also installs the
Stage 1 weekday data refresh (`ops_daily.sh`, 23:45 UTC); it is separate from the shadow
system and uses only the Tiingo key.

## 8. Copy only the Tiingo key to the VM

Shadow mode needs only `TIINGO_API_KEY`. Your `.env` may also hold Alpaca keys, which stay on
the Mac.

```bash
umask 077; KEYF="$(mktemp)"
grep -E '^TIINGO_API_KEY=' .env > "$KEYF"; wc -l < "$KEYF"
gcloud compute scp --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" "$KEYF" pts-ops:/tmp/pts.env
rm -f "$KEYF"
gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
  --command='sudo install -m 600 -o root /tmp/pts.env /etc/pts/.env && rm /tmp/pts.env && sudo grep -c . /etc/pts/.env'
```

Both counts print `1`. **Stop** if the first prints `0`: the line in `.env` is written another
way (for example with `export` or quotes, which Docker's `--env-file` does not accept).

## 9. Install the shadow system and start its timer

```bash
REF="$REGION-docker.pkg.dev/$PROJECT_ID/pts/pts@sha256:<digest from step 6>"
scripts/cloud/deploy_ops_shadow.sh "$REF"
scripts/cloud/deploy_ops_shadow.sh "$REF" --apply
```

The dry run lists the copy and install commands. With `--apply` the VM pulls the image, runs
the ops test files inside it (expect a line ending in `passed`), and enables the timer, whose
next run is listed at the end. **Stop** if any test fails: the timer is then not enabled.

## 10. Check the first runs

Wait for the next :05 or :35, then:

```bash
gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
  --command='sudo journalctl -u pts-shadow -n 40 --no-pager'
```

Expected before 2027-01-04: a `nothing_to_do` line on every run and, while the latest
session's bars are still missing, a `publication_probe` line. In Logs Explorer, the same line
shows `resource.type="gce_instance"` and the JSON in `jsonPayload.message`. **Stop** if the
line is missing from Logs Explorer or looks different: the alert filters in step 11 depend on
that format.

## 11. Alerts

```bash
scripts/cloud/setup_ops_alerts.sh you@example.com
scripts/cloud/setup_ops_alerts.sh you@example.com --apply
```

Use your own address in place of `you@example.com`. Skip any item that step 3 showed already
exists, so it isn't created twice. Run this after step 10: the heartbeat policy only starts
once a run has been logged. Then test the email path:

```bash
gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
  --command='gcloud logging write pts-shadow-host "PTS_ALERT test" --severity=ERROR'
```

An email should arrive within a few minutes.

## 12. Backups

After the next run:

```bash
gcloud storage ls "gs://$BUCKET/ops/shadow/snapshots/" | tail -3
```

Each entry should hold a `manifest.json`. Heartbeats are new objects each run, never replaced,
and the last command, on a folder that does not exist, should print "matched no objects":

```bash
gcloud storage ls "gs://$BUCKET/ops/shadow/heartbeats/**" | tail -3
gcloud storage ls "gs://$BUCKET/ops/shadow/no-such-prefix/"
```

**Stop** and tell Claude if the last command prints anything else: the backup relies on that
wording to tell an empty prefix from a failed listing.

## 13. Publication time, before the start date

The runner fetches nothing before 2027-01-04 except the read-only publication probe, which
notes, for the latest finished session, when each ETF's bar first appears at Tiingo. It writes
only `state/probe/publication.jsonl`, never the ledger, and stops on its own once forward
recording starts. After a few sessions:

```bash
gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
  --command='source /etc/pts/shadow.env && sudo docker run --rm -v /var/pts/state:/app/state "$SHADOW_IMAGE" python scripts/ops_run.py probe-report --state /app/state'
```

Each row gives the last check without the bar and the first check with it, in minutes after
the close. The runner waits until close + 120 minutes and retries until 60 minutes before the
next open, so most bars should appear well inside that window.

## 14. Record the deploy

Add the date, image digest and git commit to the deploy log in OPERATIONS §6.

## To stop it

```bash
gcloud compute ssh pts-ops --tunnel-through-iap --zone="$ZONE" --project="$PROJECT_ID" \
  --command='sudo systemctl disable --now pts-shadow.timer'
```

This stops new runs and keeps the ledger. Deleting the VM is a separate decision.
