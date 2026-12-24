"""A3: fixed-capital selection experiments (exploratory). Writes docs/phase3/m32/capital_results.json.

uv run python scripts/m32_capital_study.py [--paths 4000] [--seed 20261224]
"""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import replace
from pathlib import Path

from pts.selection.capital import CapitalSpec, run
from pts.selection.model import Quality, Research, Setting

POL = [
    "cash",
    "random_k",
    "all",
    "top1",
    "topk",
    "threshold",
    "lcb",
    "eb_threshold",
    "eb_topk",
    "eb_top1_abstain",
    "oracle_topk",
    "oracle_all",
]


def settings(paths: int, seed: int):
    base = Setting(
        "C1_baseline",
        n=100,
        quality=Quality("gaussian"),
        research=Research(s=1.0),
        trade_cost=0.25,
        k=5,
        n_paths=paths,
        seed=seed,
    )
    cs = CapitalSpec()
    yield "C1_baseline", base, cs
    for n in (20, 500):
        yield f"C2_universe_{n}", replace(base, name=f"C2_{n}", n=n), cs
    dup = replace(base, name="C3_duplicates", quality=Quality("gaussian", n_clusters=10, within_corr=0.9))
    yield "C3_drivers_duplicates", dup, replace(cs, dup=0.8)
    yield (
        "C3b_drivers_only",
        replace(base, name="C3b", quality=Quality("gaussian", n_clusters=10, within_corr=0.0)),
        cs,
    )
    het = replace(base, name="C4_hetero", research=Research(s=1.0, hetero=0.8))
    yield "C4_hetero_no_vol_link", het, cs
    yield "C4b_hetero_vol_link", het, replace(cs, vol_link=1.0)
    yield "C5_sparse", replace(base, name="C5", quality=Quality("sparse", p_good=0.05, good=2.5, bad=0.0)), cs
    yield "C6_zero", replace(base, name="C6", quality=Quality("zero")), cs


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=4000)
    ap.add_argument("--seed", type=int, default=20261224)
    ap.add_argument("--confirm-seed", type=int, default=99991231)
    ap.add_argument("--out", default="docs/phase3/m32/capital_results.json")
    a = ap.parse_args()
    t0 = time.time()
    res = {"paths": a.paths, "seed": a.seed, "experiments": {}}
    for key, st, cs in settings(a.paths, a.seed):
        res["experiments"][key] = run(st, cs, POL)
        print(f"{key} done {time.time() - t0:.0f}s", flush=True)
    # independent confirmation seed for the settings whose conclusions the report leans on
    res["confirmation"] = {"seed": a.confirm_seed, "experiments": {}}
    for key, st, cs in settings(a.paths, a.confirm_seed):
        if key in ("C1_baseline", "C3_drivers_duplicates", "C4b_hetero_vol_link"):
            res["confirmation"]["experiments"][key] = run(st, cs, POL)
    res["runtime_s"] = time.time() - t0
    Path(a.out).write_text(json.dumps(res, indent=1, default=float))
    print("wrote", a.out, f"{res['runtime_s']:.0f}s")


if __name__ == "__main__":
    main()
