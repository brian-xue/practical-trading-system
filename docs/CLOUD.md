# Running in the cloud (GCP Free Trial now, any VPS later)

Nothing here has been run against a real GCP account yet. Every script is a **dry run unless you add
`--apply`**. The plan and the approved research scope are in the Stage 1 Drive folder
(`GCP_DEPLOYMENT_PLAN_v2_1.md`). Within that scope, routine resource creation and experiment runs need no
further approval; the scripts refuse jobs outside it. Never press "Activate full account" in Billing:
that is a billing upgrade and needs Brian's explicit approval.

## Pieces

| File | What it does |
|---|---|
| `Dockerfile` | One image, built for linux/arm64 (Mac) and linux/amd64 (GCP) from the same `uv.lock`. Carries the clean commit it was built from (`PTS_GIT_COMMIT`) and the ledger history. Data and runs are mounted, never baked in. |
| `scripts/cloud/config.env.example` | Project, region, bucket, and the scope limits. Copy to `config.env` (gitignored). |
| `setup_project.sh` | Project, APIs, budget alerts at 25/50/75/90/100% of the scope, SSH only through IAP, Private Google Access for job VMs. |
| `verify_platform.sh` | One-time checks: real quotas, Spot expiry deletes VM and disk, preempt-and-resume, leftovers. |
| `create_bucket.sh` | Private regional bucket; uploads never overwrite (`--no-clobber`); only `scratch/` expires. |
| `build_image.sh` | Multi-arch build from a clean tree, tagged with the commit, pushed to Artifact Registry. |
| `create_ops_vm.sh` | Always-on e2-small (Debian + Docker) with a weekday cron running `ops_daily.sh`. |
| `ops_daily.sh` | On the ops VM: download Tiingo prices into a new snapshot, validate, add to the bucket. |
| `run_spot_job.sh` | One Spot VM per job, no external IP, own worker shard, outputs copied every 2 minutes, deletes itself when done, preempted or out of time. Refuses jobs outside the scope. |
| `collect_job.sh` | Copy a job's runs and shard back without overwriting, then merge into `ledger/trials.jsonl`. |
| `list_resources.sh` | Read-only list of VMs, disks, IPs and bucket size. |
| `stop_all.sh` | Deletes job VMs and unattached disks; `--ops` also stops the ops VM. Never touches the bucket. |
| `sync_data.sh` | `rclone copy` of `data/` to or from any rclone remote. Never deletes. |

## Parallel workers and the ledger

A job runs with `PTS_WORKER_ID=<job name>`. Its trials go to `ledger/shards/<job>.jsonl` with
provisional ids (`H-1-pending-<run_id>`) and its run folders get the worker in their name, so two
workers never write the same file or claim the same trial number. `scripts/merge_ledger.py` (run by
`collect_job.sh`) appends shard records to `ledger/trials.jsonl` in the order they ran, numbering them
after the existing trials and keeping the provisional id; merging twice changes nothing. Commit the
ledger after merging. GitHub stays the one numbered ledger.

## Preemption and resume

Spot VMs can be stopped at any time. Each job copies finished run folders and its shard to
`gs://BUCKET/jobs/<job>/` every 2 minutes. Run the same `run_spot_job.sh` command again: the new VM
pulls that folder first, and `run_experiment.py --skip-done` skips every variant already logged with the
same config, data snapshot and commit. A variant cut off mid-run simply runs again.

## Mac (ARM64) and GCP (x86-64)

Same Dockerfile, same `uv.lock`, same image tag, built for both platforms. Results can still differ in
the last digits because linear algebra kernels differ by CPU, and a weight sitting exactly on a
trade-band edge could round differently. `scripts/compare_runs.py RUN_A RUN_B` passes when equity
curves agree to 1e-6 relative, Sharpe ratios to 1e-4 and fill counts exactly; `--allow-commit-change`
compares a newer reproduction against an older trial.

## Order of first use

1. `setup_project.sh --apply` (safe to rerun), then `verify_platform.sh quotas` and set `MAX_TOTAL_JOB_VCPU`.
   The Free Trial quotas seen on 2026-12-12 were 12 vCPUs in all regions and 8 N2D vCPUs, with no
   separate Spot quota, so the limit is 10 (12 minus the ops VM) and one n2d-standard-8 job at a time.
   A Free Trial billing account can be linked to only a few projects. If linking fails with
   "Cloud billing quota exceeded", unlink an old project (`gcloud billing projects unlink OLD_ID`)
   and rerun.
2. `create_bucket.sh --apply`, `sync_data.sh push --apply`, `build_image.sh --apply`.
3. `verify_platform.sh spot-expiry --apply`, then `check` after 12 minutes.
4. Reproduce H-1-0010..0013 on GCP (`verify_platform.sh resume` prints the steps, which also test
   preemption), then `compare_runs.py --allow-commit-change` against the Mac runs.
5. `create_ops_vm.sh --apply` and copy `.env` as its header says.
6. Only then larger sweeps.

## Moving off GCP

Code, configs and the ledger are in GitHub. Data snapshots are content-addressed and move with
`sync_data.sh` (or `gcloud storage cp --no-clobber`) to any rclone remote. On a VPS: install Docker,
clone the repo, pull data, pull or build the image, run the same commands.
