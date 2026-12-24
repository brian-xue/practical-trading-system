"""Audit of the F2 calibration sweep: paired differences against source 2 alone.

Recomputes selected cells of ``docs/phase3/fusion/fusion_results.json`` with the same seed and path
count (2,000 paths, seed 20261224) and stores, for each fitted rule, its paired difference against
accepting the whole shortlist (to check the stored values) and against source 2 alone (not stored by
``fusion_study.py``). About 10 seconds on four cores.

    uv run python scripts/fusion_audit_pairs.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from pts.fusion.sim import World, simulate

OUT = Path("docs/phase3/fusion")
RULES = ["topk_all", "x2_only", "est_cov", "est_cov_lw", "ols", "nonneg", "ridge_avg", "ivw_indep"]
CELLS = ((1.0, (10, 20, 50, 100, 200)), (3.0, (100, 200, 500, 1000)))


def main() -> None:
    stored = json.loads((OUT / "fusion_results.json").read_text())["F2_calibration_sweep"]
    out: dict = {"meta": {"paths": 2000, "seed": 20261224, "r": 0.9, "reference_stored": "topk_all"}}
    for sy, ns in CELLS:
        for n in ns:
            key = f"r0.9_sy{sy}_n{n}"
            v = simulate(World(r=0.9, sigma_y=sy, n_cal=n), 2000, 20261224, RULES)["value"]
            paths = len(v["topk_all"])
            row = {}
            for r in RULES[1:]:
                d_all, d_x2 = v[r] - v["topk_all"], v[r] - v["x2_only"]
                row[r] = {
                    "vs_all": round(float(d_all.mean()), 4),
                    "vs_all_se": round(float(d_all.std(ddof=1) / math.sqrt(paths)), 4),
                    "vs_x2": round(float(d_x2.mean()), 4),
                    "vs_x2_se": round(float(d_x2.std(ddof=1) / math.sqrt(paths)), 4),
                    "stored_vs_all": round(stored[key][r]["diff_vs_topk_all"], 4),
                }
            out[key] = row
            print(key, flush=True)
    (OUT / "fusion_audit_pairs.json").write_text(json.dumps(out, indent=1) + "\n")


if __name__ == "__main__":
    main()
