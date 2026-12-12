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
OUTPUT_DIRS = ("ledger/", "reports/")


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
