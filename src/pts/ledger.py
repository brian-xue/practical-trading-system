"""Experiment ledger: one JSON line per trial, appended to ledger/trials.jsonl (in git).

Every run records the hypothesis, idea source, trial number within that hypothesis,
git commit (and whether the tree was dirty), a hash of the resolved config, the data
snapshot id, and the results. Nothing is ever deleted or rewritten; a bad run is
superseded by a later one, so trial counts stay honest.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

DEFAULT_LEDGER = Path("ledger/trials.jsonl")
SHARD_DIR = Path("ledger/shards")
OUTPUT_DIRS = ("ledger/", "reports/")


def worker_id() -> str | None:
    """Set PTS_WORKER_ID on parallel cloud workers. Each worker then writes its own shard
    (ledger/shards/<worker>.jsonl) with provisional ids; merge_shards() numbers them later,
    so two workers never claim the same trial number."""
    w = os.environ.get("PTS_WORKER_ID", "").strip()
    if w and not all(c.isalnum() or c in "-_." for c in w):
        raise ValueError(f"PTS_WORKER_ID may only use letters, digits, - _ . (got {w!r})")
    return w or None


def git_info(cwd: Path | None = None) -> dict:
    # Inside the container there is no .git: the image is built from a clean commit and
    # carries it in PTS_GIT_COMMIT (see Dockerfile and scripts/cloud/build_image.sh).
    baked = os.environ.get("PTS_GIT_COMMIT")
    if baked:
        return {"commit": baked, "dirty": False, "dirty_files": [], "source": "image"}

    def run(*args: str) -> str:
        try:
            return subprocess.run(
                ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
            ).stdout.strip()
        except FileNotFoundError:
            return ""

    commit = run("rev-parse", "HEAD") or "unknown"
    changed = run("status", "--porcelain", "--untracked-files=no")
    # paths only (no contents), so a dirty run says which tracked files differed. The ledger
    # and reports are outputs written by earlier runs, not code, so they don't count.
    paths = (line.split(maxsplit=1)[1] for line in changed.splitlines() if line.strip())
    dirty_files = sorted(f for f in paths if not f.startswith(OUTPUT_DIRS))
    return {"commit": commit, "dirty": bool(dirty_files), "dirty_files": dirty_files}


def config_hash(config: dict) -> str:
    return hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode()).hexdigest()


def experiment_hash(config: dict) -> str:
    """Hash of the experiment itself: the config without the data snapshot selector.

    config_hash changes when the same experiment is pointed at its data differently
    ("latest:etf_daily_tiingo_v1" vs the resolved snapshot id). The data actually used is
    recorded separately as data_snapshot, so matching runs uses experiment_hash + data_snapshot.
    """
    c = json.loads(json.dumps(config, default=str))
    c.get("data", {}).pop("snapshot", None)
    return config_hash(c)


def record_experiment_hash(record: dict) -> str | None:
    """experiment_hash of a logged trial or run record (older records lack the field)."""
    if record.get("experiment_hash"):
        return record["experiment_hash"]
    return experiment_hash(record["config"]) if isinstance(record.get("config"), dict) else None


def read_trials(path: Path = DEFAULT_LEDGER) -> list[dict]:
    path = Path(path)
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_trial(record: dict, path: Path = DEFAULT_LEDGER) -> dict:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    trials = read_trials(path)
    same = [t for t in trials if t.get("hypothesis") == record.get("hypothesis")]
    entry = {
        "trial_id": f"{record.get('hypothesis', 'X')}-{len(same) + 1:04d}",
        "trial_number_in_hypothesis": len(same) + 1,
        "logged_at": datetime.now(UTC).isoformat(),
        **record,
    }
    with path.open("a") as f:
        f.write(json.dumps(entry, sort_keys=True, default=str) + "\n")
    return entry


def append_shard_record(record: dict, worker: str, shard_dir: Path = SHARD_DIR) -> dict:
    """A worker's trial: provisional id, final number assigned by merge_shards()."""
    shard_dir = Path(shard_dir)
    shard_dir.mkdir(parents=True, exist_ok=True)
    entry = {
        "trial_id": f"{record.get('hypothesis', 'X')}-pending-{record['run_id']}",
        "trial_number_in_hypothesis": None,
        "logged_at": datetime.now(UTC).isoformat(),
        "worker": worker,
        **record,
    }
    with (shard_dir / f"{worker}.jsonl").open("a") as f:
        f.write(json.dumps(entry, sort_keys=True, default=str) + "\n")
    return entry


def merge_shards(shard_paths: list[Path], path: Path = DEFAULT_LEDGER) -> list[dict]:
    """Append shard records to the main ledger in the order they ran, numbering each trial
    after the ones already there. Records already merged (same run_id) are skipped, so
    merging the same shards twice changes nothing. Returns the newly merged entries."""
    path = Path(path)
    known = {t.get("run_id") for t in read_trials(path)}
    pending: list[dict] = []
    for sp in shard_paths:
        for rec in read_trials(Path(sp)):
            if rec.get("run_id") in known:
                continue
            known.add(rec.get("run_id"))
            pending.append(rec)
    pending.sort(key=lambda r: (r.get("logged_at", ""), r.get("run_id", "")))
    merged = []
    for rec in pending:
        rec = dict(rec)
        rec["provisional_trial_id"] = rec.pop("trial_id")
        rec["run_logged_at"] = rec.pop("logged_at", None)
        rec.pop("trial_number_in_hypothesis", None)
        merged.append(append_trial(rec, path))
    return merged


def find_done(config_hash_: str, snapshot_id: str, commit: str, paths: list[Path]) -> dict | None:
    """A trial with this experiment, data and code already logged in any of these ledgers, if
    one exists. Lets a restarted worker skip what it finished before it was preempted.
    config_hash_ may be a config_hash or an experiment_hash; either matches."""
    for p in paths:
        for t in read_trials(Path(p)):
            if (
                config_hash_ in (t.get("config_hash"), record_experiment_hash(t))
                and t.get("data_snapshot") == snapshot_id
                and t.get("git", {}).get("commit") == commit
            ):
                return t
    return None
