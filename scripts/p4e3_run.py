"""Phase 4 Experiment 3 runner.

Modes:
  explore   every policy x every environment on exploration seeds (matched benchmarks calibrated
            on separate seeds, gross runs for the decomposition)
  confirm   the frozen confirmation protocol (docs/phase4/exp3/PROTOCOL.md); refuses to run if the
            protocol hash in the JSON does not match the file
Run: uv run python scripts/p4e3_run.py explore [--paths 600] [--workers 4]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from multiprocessing import Pool
from pathlib import Path

from pts.portfolio.position import exp3 as X
from pts.strict_json import dumps_strict

OUT = Path("docs/phase4/exp3/results")
SEED_EXPLORE, SEED_EXPLORE_CAL = 31001, 31002
MR_ENVS = {"B1_stable_value", "B2_growing_value", "B3_weak_mr", "B4_strong_mr", "B5_time_varying_mr"}


def _one(args):
    name, pols, seed, paths, seed_cal, paths_cal = args
    spec = X.environments()[name]
    t0 = time.time()
    rows = X.evaluate(spec, pols, seed, paths, seed_cal, paths_cal, hl_none=name in MR_ENVS)
    return name, rows, time.time() - t0


def explore(paths, workers, envs=None):
    allp = [p for p in X.policies() if p not in ("BH",)]
    names = envs or list(X.environments())
    jobs = [(n, allp, SEED_EXPLORE, paths, SEED_EXPLORE_CAL, max(200, paths // 2)) for n in names]
    out = {}
    with Pool(workers) as pool:
        for name, rows, dt in pool.imap_unordered(_one, jobs):
            out[name] = rows
            print(f"{name}: {dt:.0f}s", flush=True)
            (OUT / "explore_partial.json").write_text(dumps_strict({"rows": out}))
    meta = {"seed": SEED_EXPLORE, "seed_cal": SEED_EXPLORE_CAL, "paths": paths, "years": 10}
    (OUT / "explore.json").write_text(dumps_strict({"meta": meta, "rows": out}))


def confirm(workers):
    proto = Path("docs/phase4/exp3/PROTOCOL.md")
    spec = json.loads(Path("docs/phase4/exp3/protocol.json").read_text())
    h = hashlib.sha256(proto.read_bytes()).hexdigest()
    if h != spec["protocol_md_sha256"]:
        raise SystemExit(f"protocol hash mismatch: {h}")
    jobs = []
    for env in spec["environments"]:
        jobs.append((env, spec["policies"], spec["seed"], spec["paths"], spec["seed_cal"], spec["paths_cal"]))
    out = {}
    with Pool(workers) as pool:
        for name, rows, dt in pool.imap_unordered(_one, jobs):
            out[name] = rows
            print(f"{name}: {dt:.0f}s", flush=True)
            (OUT / "confirm_partial.json").write_text(dumps_strict({"rows": out}))
    (OUT / "confirm.json").write_text(dumps_strict({"meta": spec, "rows": out}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["explore", "confirm"])
    ap.add_argument("--paths", type=int, default=600)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--envs", nargs="*")
    ap.add_argument("--out", default=None, help="results directory (default: the frozen v1 results)")
    a = ap.parse_args()
    if a.out:
        OUT = Path(a.out)
    OUT.mkdir(parents=True, exist_ok=True)
    if a.mode == "explore":
        explore(a.paths, a.workers, a.envs)
    else:
        confirm(a.workers)
