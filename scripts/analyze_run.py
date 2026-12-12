"""Analyse saved runs without creating new trials: Sharpe-difference tests against each
benchmark, calendar-year returns and stress-period results.

Reads runs/<run_id>/ (equity curves, kept local) and the run's data snapshot (for the
cash rate), and writes reports/runs/<run_id>.json (committed; returns and statistics only).

Usage:  python scripts/analyze_run.py <run_id> [<run_id> ...]
        python scripts/analyze_run.py --last 4       # the last four ledger entries
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from pts.analysis import STRESS_WINDOWS, calendar_year_returns, sharpe_difference, window_stats
from pts.data.store import load_snapshot, resolve_snapshot
from pts.ledger import DEFAULT_LEDGER, read_trials

ROOT = Path(__file__).resolve().parents[1]


def analyze(run_id: str) -> dict:
    run_dir = Path("runs") / run_id
    record = json.loads((run_dir / "record.json").read_text())
    equity = pd.read_parquet(run_dir / "equity.parquet")
    _, data = load_snapshot(resolve_snapshot(record["data_snapshot"]))
    rf = pd.Series(0.0, index=equity.index)
    if "factors" in data and record.get("config", {}).get("cash_rate") == "ff_rf":
        rf = data["factors"].set_index("session")["rf"].reindex(equity.index).fillna(0.0)
    excess = equity.pct_change().sub(rf, axis=0).dropna()
    tests = {
        bench: sharpe_difference(excess["strategy"], excess[bench])
        for bench in equity.columns
        if bench != "strategy"
    }
    return {
        "run_id": run_id,
        "synthetic_data": bool(record.get("synthetic_data")),
        "trial_id": record.get("trial_id"),
        "experiment": record.get("experiment"),
        "data_snapshot": record["data_snapshot"],
        "git_commit": record["git"]["commit"],
        "window": record["window"],
        "sharpe_difference_vs": tests,
        "calendar_years": calendar_year_returns(equity),
        "stress_windows": {k: window_stats(equity, *v) for k, v in STRESS_WINDOWS.items()},
    }


def main(args: list[str]) -> int:
    if args[:1] == ["--last"]:
        n = int(args[1]) if len(args) > 1 else 1
        args = [t["run_id"] for t in read_trials(DEFAULT_LEDGER)[-n:]]
    out_dir = ROOT / "reports" / "runs"
    out_dir.mkdir(parents=True, exist_ok=True)
    for run_id in args:
        rep = analyze(run_id)
        if rep.pop("synthetic_data", False):
            print(f"{run_id}: synthetic data, report not written")
        else:
            (out_dir / f"{run_id}.json").write_text(json.dumps(rep, indent=2))
        print(f"\n{rep['trial_id']} {rep['experiment']} {rep['window']}")
        for bench, t in rep["sharpe_difference_vs"].items():
            lo, hi = t["bootstrap_ci95"]
            print(
                f"  vs {bench:22s} Sharpe {t['sharpe_a']:.2f} - {t['sharpe_b']:.2f} = "
                f"{t['difference']:+.2f}  bootstrap p={t['bootstrap_p']:.2f} "
                f"95% CI [{lo:+.2f}, {hi:+.2f}]  (JKM p={t['jkm_p']:.2f})"
            )
        crisis = rep["stress_windows"].get("2008_crisis")
        if crisis:
            print("  2008 crisis: " + ", ".join(f"{k} {v['return']:+.1%}" for k, v in crisis.items()))
    print(f"\nreports: {out_dir.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
