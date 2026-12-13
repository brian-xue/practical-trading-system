"""Write a synthetic snapshot in the same layout as a real one, for offline dry runs.

Usage:  python scripts/make_synthetic_snapshot.py [--start 2016-01-04] [--end 2026-11-30]
Results on this data prove the pipeline only; they are not evidence about markets.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from pts.data.checks import expected_sessions, validate_bars
from pts.data.store import write_snapshot
from pts.data.synthetic import add_synthetic_edgar, make_synthetic, make_synthetic_members


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--start", default="2016-01-04")
    p.add_argument("--end", default="2026-11-30")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--root", default="data/snapshots")
    p.add_argument("--members", type=int, default=0, help="add N synthetic member stocks (H-2 layout)")
    p.add_argument("--edgar", action="store_true", help="with --members: add H-4 event data")
    a = p.parse_args()
    sessions = expected_sessions(pd.Timestamp(a.start), pd.Timestamp(a.end))
    bars, factors = make_synthetic(sessions, seed=a.seed)
    quality = validate_bars(bars, sessions)
    datasets = {"bars": bars, "factors": factors}
    meta_name = None
    if a.members:
        stock_bars, spells = make_synthetic_members(sessions, a.members, seed=a.seed)
        datasets = {"bars": stock_bars, "factors": factors, "membership": spells}
        meta_name = "sp500_daily_synthetic"
        if a.edgar:
            stock_bars, issuers, events, purchases = add_synthetic_edgar(stock_bars, spells, sessions, a.seed)
            datasets.update(
                bars=stock_bars, issuers=issuers, earnings_events=events, insider_purchases=purchases
            )
            meta_name = "sp500_edgar_synthetic"
    path = write_snapshot(
        datasets,
        {
            **({"config": {"name": meta_name}} if meta_name else {}),
            "synthetic": True,
            "seed": a.seed,
            "quality": quality.to_dict(),
            "window": {"start": a.start, "end": a.end},
        },
        root=Path(a.root),
    )
    print(f"synthetic snapshot: {path.name} (quality valid: {quality.valid})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
