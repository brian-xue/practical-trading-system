"""Run an experiment config (or a sensitivity file with variants) and log every trial.

Usage:
  python scripts/run_experiment.py configs/experiments/h1_trend_v0.yaml
  python scripts/run_experiment.py configs/experiments/h1_trend_v0_sensitivity.yaml
  ... --snapshot <id>     override the data snapshot
  ... --skip-done         skip variants already logged with the same config, data and commit
                          (a restarted cloud worker resumes where it stopped)
Commit your code first: the ledger records the git commit and whether the tree was dirty.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _env import deep_merge, read_yaml

from pts import ledger
from pts.data.store import resolve_snapshot
from pts.experiment import format_results, run


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("config")
    p.add_argument("--snapshot")
    p.add_argument("--skip-done", action="store_true")
    a = p.parse_args()
    cfg = read_yaml(a.config)
    if "variants" in cfg:
        # ``common`` (optional) is merged into the base first, so a new hypothesis can reuse
        # an earlier base config; ``name`` (optional) replaces the base name as the prefix.
        base = deep_merge(read_yaml(cfg["base"]), cfg.get("common", {}))
        prefix = cfg.get("name", base["name"])
        configs = [deep_merge(base, {**v, "name": f"{prefix}__{k}"}) for k, v in cfg["variants"].items()]
    else:
        configs = [cfg]
    for c in configs:
        if a.snapshot:
            c = deep_merge(c, {"data": {"snapshot": a.snapshot}})
        if a.skip_done:
            snap_id = resolve_snapshot(c["data"]["snapshot"]).name
            commit = ledger.git_info()["commit"]
            shards = sorted(ledger.SHARD_DIR.glob("*.jsonl"))
            done = ledger.find_done(
                ledger.experiment_hash(c), snap_id, commit, [ledger.DEFAULT_LEDGER, *shards]
            )
            if done:
                print(f"skip {c['name']}: already logged as {done['trial_id']}")
                continue
        rec = run(c)
        flag = "  [SYNTHETIC DATA: pipeline check only]" if rec["synthetic_data"] else ""
        print(
            f"\n{rec['trial_id']} {c['name']} data={rec['data_snapshot']} "
            f"commit={rec['git']['commit'][:10]}{' (dirty)' if rec['git']['dirty'] else ''}{flag}"
        )
        print(f"window {rec['window']['start']} .. {rec['window']['end']}")
        print(format_results(rec))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
