"""Check that two runs of the same experiment agree, e.g. the Mac (ARM64) and a GCP worker
(x86-64). Same code, data and dependency versions can still differ in the last digits of
floating point (BLAS kernels differ by CPU), so this compares with tolerances, not bit for bit.

Usage: python scripts/compare_runs.py RUN_DIR_A RUN_DIR_B [--rtol 1e-6] [--sharpe-atol 1e-4]
       [--allow-commit-change]   (reproducing an older trial with newer code: note, don't fail)
       python scripts/compare_runs.py --worker NAME [--runs runs] [...]
         pairs every run folder of cloud worker NAME with the latest local run (no worker
         suffix) of the same experiment (config minus its snapshot selector) and
         data_snapshot, and compares each pair.
Exit code 0 when they agree. Each RUN_DIR holds record.json and equity.parquet.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from pts.ledger import record_experiment_hash


def compare(
    a: Path, b: Path, rtol: float, sharpe_atol: float, allow_commit_change: bool = False
) -> list[str]:
    problems = []
    ra, rb = (json.loads((d / "record.json").read_text()) for d in (a, b))
    # Same experiment even if one run named its data "latest:..." and the other the snapshot id.
    if record_experiment_hash(ra) != record_experiment_hash(rb):
        problems.append("experiment config differs")
    if ra.get("data_snapshot") != rb.get("data_snapshot"):
        problems.append(f"data_snapshot differs: {ra.get('data_snapshot')} vs {rb.get('data_snapshot')}")
    ca, cb = ra.get("git", {}).get("commit"), rb.get("git", {}).get("commit")
    if ca != cb:
        if allow_commit_change:
            print(f"note: commit differs ({ca} vs {cb}); comparing results only")
        else:
            problems.append(f"commit differs: {ca} vs {cb}")
    ea, eb = (pd.read_parquet(d / "equity.parquet") for d in (a, b))
    if not ea.index.equals(eb.index) or list(ea.columns) != list(eb.columns):
        problems.append("equity curves cover different dates or series")
    else:
        rel = (ea - eb).abs() / eb.abs().clip(lower=1e-12)
        worst = float(np.nanmax(rel.to_numpy()))
        if worst > rtol:
            problems.append(f"equity differs by up to {worst:.2e} relative (limit {rtol:.0e})")
    for name, res in ra["results"].items():
        other = rb["results"].get(name, {})
        sa, sb = res.get("sharpe"), other.get("sharpe")
        if sa is None or sb is None or abs(sa - sb) > sharpe_atol:
            problems.append(f"{name} Sharpe {sa} vs {sb}")
        if res.get("n_fills") != other.get("n_fills"):
            problems.append(f"{name} fill count {res.get('n_fills')} vs {other.get('n_fills')}")
    return problems


def pair_worker_runs(runs: Path, worker: str) -> tuple[list[tuple[Path, Path]], list[Path]]:
    """Pair each run of `worker` with the newest local run of the same config and snapshot."""

    def key(d: Path) -> tuple:
        r = json.loads((d / "record.json").read_text())
        return record_experiment_hash(r), r.get("data_snapshot")

    dirs = sorted(d for d in runs.iterdir() if (d / "record.json").is_file())
    cloud = [d for d in dirs if d.name.endswith(f"-{worker}")]
    # Local run ids are <timestamp>-<hash8>; worker runs add -<worker>.
    local = [d for d in dirs if d.name.count("-") == 1]
    newest_local = {}
    for d in local:  # sorted by timestamp, so later ones win
        newest_local[key(d)] = d
    pairs, unmatched = [], []
    for d in cloud:
        match = newest_local.get(key(d))
        (pairs.append((match, d)) if match else unmatched.append(d))
    return pairs, unmatched


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("a", type=Path, nargs="?")
    p.add_argument("b", type=Path, nargs="?")
    p.add_argument("--worker", help="compare all runs of this cloud worker with local runs")
    p.add_argument("--runs", type=Path, default=Path("runs"))
    p.add_argument("--rtol", type=float, default=1e-6)
    p.add_argument("--sharpe-atol", type=float, default=1e-4)
    p.add_argument("--allow-commit-change", action="store_true")
    args = p.parse_args()
    if args.worker:
        pairs, unmatched = pair_worker_runs(args.runs, args.worker)
        for d in unmatched:
            print(f"NO LOCAL MATCH: {d.name}")
        bad = len(unmatched)
        for a, b in pairs:
            problems = compare(a, b, args.rtol, args.sharpe_atol, args.allow_commit_change)
            for msg in problems:
                print(f"DIFFERS ({b.name}):", msg)
            print(f"{a.name} vs {b.name}: {'agree' if not problems else 'DIFFER'}")
            bad += bool(problems)
        if not pairs and not unmatched:
            print(f"no runs of worker {args.worker} under {args.runs}")
            return 1
        print(f"{len(pairs)} pair(s) compared, {bad} problem(s)")
        return 0 if bad == 0 else 1
    if args.a is None or args.b is None:
        p.error("give two run folders, or --worker NAME")
    problems = compare(args.a, args.b, args.rtol, args.sharpe_atol, args.allow_commit_change)
    for msg in problems:
        print("DIFFERS:", msg)
    print("runs agree within tolerance" if not problems else f"{len(problems)} difference(s)")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
