"""Check that two runs of the same experiment agree, e.g. the Mac (ARM64) and a GCP worker
(x86-64). Same code, data and dependency versions can still differ in the last digits of
floating point (BLAS kernels differ by CPU), so this compares with tolerances, not bit for bit.

Usage: python scripts/compare_runs.py RUN_DIR_A RUN_DIR_B [--rtol 1e-6] [--sharpe-atol 1e-4]
       [--allow-commit-change]   (reproducing an older trial with newer code: note, don't fail)
Exit code 0 when they agree. Each RUN_DIR holds record.json and equity.parquet.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd


def compare(
    a: Path, b: Path, rtol: float, sharpe_atol: float, allow_commit_change: bool = False
) -> list[str]:
    problems = []
    ra, rb = (json.loads((d / "record.json").read_text()) for d in (a, b))
    for key in ("config_hash", "data_snapshot"):
        if ra.get(key) != rb.get(key):
            problems.append(f"{key} differs: {ra.get(key)} vs {rb.get(key)}")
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


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("a", type=Path)
    p.add_argument("b", type=Path)
    p.add_argument("--rtol", type=float, default=1e-6)
    p.add_argument("--sharpe-atol", type=float, default=1e-4)
    p.add_argument("--allow-commit-change", action="store_true")
    args = p.parse_args()
    problems = compare(args.a, args.b, args.rtol, args.sharpe_atol, args.allow_commit_change)
    for msg in problems:
        print("DIFFERS:", msg)
    print("runs agree within tolerance" if not problems else f"{len(problems)} difference(s)")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
