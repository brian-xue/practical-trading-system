"""Can the second-stage selection be had without Kelly? (Phase 3 closeout, synthetic only.)

    uv run --frozen python scripts/m32_selection_standalone.py

Scope fixed before running (2026-12-24): BASE_MK / BASE_EX, seed 48719, paths 0-199 (the same
paths as scripts/m32_support_followup.py), one cell, exploratory. Rules that use only
forecasts, at two gross schedules:

    gross   Kelly's endogenous gross (borrowed; diagnostic) and a constant 70% (independent)
    q       eq (all eligible), abovemean (eligible with mu >= mean eligible mu, equal),
            abovemean_lin (same set, weights proportional to mu), top2, top3 (equal over the
            2 or 3 highest forecasts), lin (capped linear over all eligible)

plus raw half Kelly and eligible equal weight fully invested for reference. Cap 0.25 for all.
No parameter here is chosen from results: the mean threshold and k in {2, 3} bracket Kelly's
average 3.3 holdings out of about 5 eligible, which the support follow-up reports.

Writes docs/phase3/m32/selection_standalone.json.
"""

from __future__ import annotations

import hashlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from m32_kelly_decomp import compact, dd_probs, kelly_ref, paired_table  # noqa: E402
from m32_sizing_study import BASE_EX, BASE_MK  # noqa: E402

from pts.portfolio.harness.dgp import generate  # noqa: E402
from pts.portfolio.harness.gq import (  # noqa: E402
    GConst,
    GKelly,
    GQPolicy,
    QAboveMean,
    QEqual,
    QLinear,
    QTopFixed,
)
from pts.portfolio.harness.runner import decide_path, evaluate_path, execute, summarize  # noqa: E402
from pts.portfolio.harness.sizing import (  # noqa: E402
    EdgeAbove,
    EqualWeightSizer,
    ForecastEstimator,
    KellySizer,
    SizedPolicy,
)

OUT = ROOT / "docs" / "phase3" / "m32"
SEED = 48719
QS = {
    "eq": QEqual,
    "abovemean": lambda: QAboveMean("equal"),
    "abovemean_lin": lambda: QAboveMean("linear"),
    "top2": lambda: QTopFixed(2),
    "top3": lambda: QTopFixed(3),
    "lin": QLinear,
}


def policies(h: int = 5) -> list:
    raw, el = ForecastEstimator(), EdgeAbove(0.0)
    P = [
        SizedPolicy("kelly_raw_0.5", raw, el, KellySizer(0.5), rebalance_every=h),
        SizedPolicy("ew_elig", raw, el, EqualWeightSizer(), rebalance_every=h),
    ]
    for gname, gfn in (("gk", lambda: GKelly(kelly_ref())), ("g70", lambda: GConst(0.7))):
        P += [GQPolicy(f"{gname}:{qn}", qf(), gfn(), rebalance_every=h) for qn, qf in QS.items()]
    return P


def run_path(path: int) -> list[dict]:
    world = generate(BASE_MK, SEED, path)
    rows = []
    for p in policies(BASE_EX.rebalance_every):
        tg = decide_path(world, p, BASE_EX)
        run = execute(world, tg, BASE_EX)
        row = {"policy": p.name, "path": path, **evaluate_path(world, run, tg, BASE_EX)}
        if isinstance(p, GQPolicy) and p.diag:
            d = pd.DataFrame(p.diag)
            row["mean_g_set"] = float(d.g_set.mean())
            row["mean_n_nonzero"] = float(d.n_nonzero.mean())
            row["shortfall_share"] = float((d.shortfall > 1e-9).mean())
        rows.append(row)
    return rows


def main() -> None:
    t0 = time.perf_counter()
    rows: list[dict] = []
    with ProcessPoolExecutor(4) as pool:
        for r in pool.map(run_path, range(200), chunksize=4):
            rows += r
    pp = pd.DataFrame(rows)
    pairs = []
    for g in ("gk", "g70"):
        pairs += [(f"{g}:{q}", f"{g}:eq") for q in QS if q != "eq"]
        pairs += [(f"{g}:lin", f"{g}:{q}") for q in ("abovemean", "abovemean_lin", "top2", "top3")]
    pairs += [("kelly_raw_0.5", f"gk:{q}") for q in QS]
    ecols = ["mean_g_set", "mean_n_nonzero", "shortfall_share"]
    extra = pp.groupby("policy")[ecols].mean().to_dict(orient="index")
    res = {
        "seed": SEED,
        "paths": [0, 199],
        "summary": compact(summarize(pp.drop(columns=ecols))),
        "extra": extra,
        "drawdown": dd_probs(pp),
        "paired": paired_table(pp, pairs),
        "runtime_s": time.perf_counter() - t0,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    (OUT / "selection_standalone.json").write_text(json.dumps(res, indent=1, default=float))
    g = pp.pivot(index="path", columns="policy", values="ann_log_growth")
    for c in sorted(g, key=lambda c: -g[c].mean()):
        gs = extra.get(c, {}).get("mean_g_set", float("nan"))
        print(f"{c:18s} {100 * g[c].mean():6.3f}%  gross {gs:.3f}")
    for k, v in res["paired"].items():
        x = v["ann_log_growth"]
        print(f"{k:28s} {100 * x['mean']:+.3f} se {100 * x['se']:.3f}  dd20 {100 * v['p_dd20']['mean']:+.1f}")


if __name__ == "__main__":
    main()
