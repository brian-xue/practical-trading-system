# Running in the cloud (GCP now, any VPS later)

Nothing here has been run against a real GCP account yet. Every script is a **dry run unless you add
`--apply`**, and each gate in the GCP plan (Stage 1 Drive folder, `GCP_DEPLOYMENT_PLAN.md`) waits for
explicit approval before its `--apply` run. No billing upgrade, no charges beyond the promotional credits.

## Pieces

| File | What it does | Costs money |
|---|---|---|
| `Dockerfile` | One image for Mac, GCP and VPS. Carries the clean commit it was built from (`PTS_GIT_COMMIT`) and the ledger history, so trial numbers continue. Data and runs are mounted, never baked in. | no |
| `scripts/cloud/config.env.example` | Project, region, bucket, budget. Copy to `config.env` (gitignored). | no |
| `scripts/cloud/setup_project.sh` | Gate 1: project, APIs, $250 budget with email alerts. | no |
| `scripts/cloud/create_bucket.sh` | Gate 2: private regional bucket; `scratch/` expires after 30 days. | cents |
| `scripts/cloud/build_image.sh` | Builds from a clean tree only, tags with the commit, pushes to Artifact Registry. | cents |
| `scripts/cloud/run_spot_job.sh` | Gate 3+: one Spot VM per job, max run time, copies results to `gs://BUCKET/jobs/NAME/`, deletes itself. | yes, per hour |
| `scripts/cloud/list_resources.sh` | Read-only: every VM, disk, IP and bucket size; warns on unlabelled VMs. | no |
| `scripts/cloud/stop_all.sh` | Stops all `app=pts` VMs; `--delete` also deletes job VMs and unattached disks. | saves money |
| `scripts/cloud/sync_data.sh` | `rclone copy` of `data/` to or from storage (GCS, B2, R2 or a path). Never deletes. | egress |

## Check the image locally first (no cloud needed)

```bash
docker build -t pts:local --build-arg GIT_COMMIT=$(git rev-parse HEAD) .
docker run --rm pts:local                       # runs the test suite
docker run --rm -v "$PWD/data:/app/data" -v "$PWD/runs:/app/runs" -v "$PWD/ledger:/app/ledger" \
  pts:local python scripts/run_experiment.py configs/experiments/h1_trend_long_history.yaml
```

The container's results must match the Mac's exactly on the same snapshot (checked on synthetic data:
identical metrics). Gate 3 repeats this check on GCP with the real Tiingo snapshot.

## Known limits

- Parallel jobs on the same hypothesis would each number their trials from the same ledger, so their
  ledgers need a merge step. It is not built yet; it comes with the first batch of parallel jobs.
- Free Trial accounts cannot use GPUs or raise quotas, so training stays on CPU during the trial.
- Commands passed to `run_spot_job.sh` must not contain single quotes.

## Moving off GCP

Code, configs and the ledger are in GitHub. Data snapshots are content-hashed and move with
`sync_data.sh` to any rclone remote; checksums are compared against each snapshot's manifest. On a VPS:
install Docker, clone the repo, pull data, build the image, run the same commands.
