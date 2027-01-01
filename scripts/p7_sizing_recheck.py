"""Rerun the earnings-sizing evidence with the calculator's own rule. Synthetic only, a few minutes.

python scripts/p7_sizing_recheck.py --out docs/phase7/results/sizing_recheck.json
"""

from __future__ import annotations

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from pts.research.options_info import sizing_sims as s


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--paths", type=int, default=4_000)
    a = ap.parse_args()
    calib = s.calibrate()
    with ProcessPoolExecutor(4) as pool:
        worlds = {
            k: pool.submit(s.compare, w, calib, seed=1000 + 10 * i, paths=a.paths)
            for i, (k, w) in enumerate(s.WORLDS.items())
        }
        bell = s.with_(s.WORLDS["strong"], nu=float("inf"))
        one = {
            "strong, normal shocks": pool.submit(s.compare, bell, calib, seed=2000, paths=a.paths),
            "budget meaning": pool.submit(s.budget_meaning),
            "conversions": pool.submit(s.conversions),
            "size threshold": pool.submit(s.size_threshold),
            "sample sizes, old table": pool.submit(s.old_sample_sizes),
        }
        sizes = {
            k: pool.submit(s.sample_sizes, s.WORLDS[k], seed=3000 + i, paths=a.paths)
            for i, k in enumerate(("strong", "weak", "none"))
        }
        out = {
            "what": "synthetic; calculator rule on cent-rounded quotes; budget 1% of the account per report",
            "seeds": {"development": 101, "evaluation": "1000 + 10 x index"},
            "paths": a.paths,
            "calibration": calib,
            "worlds": {k: f.result() for k, f in worlds.items()},
            **{k: f.result() for k, f in one.items()},
            "sample sizes, calculator": {k: f.result() for k, f in sizes.items()},
        }
    a.out.write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
