"""Selection versus sizing inside raw half Kelly (Phase 3 closeout, synthetic only).

    uv run --frozen python scripts/m32_support_followup.py            # 200 paths, seed 48719

Reproduces an independent reviewer's follow-up (BASE_MK / BASE_EX, seed 48719, paths 0-199):

    A  kelly_raw_0.5        raw half Kelly (existing sizer, cap 0.25)
    B  gk:eq                equal weight over all eligible assets at Kelly's target gross
    C  gk:ksup              equal weight over Kelly's non-zero targets at Kelly's gross
    D  gk:kssr              Kelly's weights reassigned only within Kelly's held set, persistent
                            priorities from numpy default_rng(48720 + path).random(n_assets)
                            (the reviewer's construction)
    E  gk:topk              equal weight over the k highest-forecast eligible assets, k = Kelly's
                            number of holdings, at Kelly's gross

plus three more within-support shuffles with priorities from the policy's own stream (seed
sensitivity), capped linear weighting at Kelly's gross, and eligible equal weight fully
invested. B to E all borrow Kelly's gross; C to E also borrow Kelly's k or support. They are
diagnostics, not policies that stand alone.

Per decision it also records, from observable estimates only, whether Kelly's support equals
the top-k-by-forecast set and why it might (empty or full selection, every holding at the cap).

Writes docs/phase3/m32/support_followup.json and runs/m32/support_followup_per_path.csv
(gitignored).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from m32_kelly_decomp import compact, dd_probs, kelly_ref, paired_table  # noqa: E402
from m32_sizing_study import BASE_EX, BASE_MK  # noqa: E402

from pts.portfolio.harness.dgp import generate  # noqa: E402
from pts.portfolio.harness.gq import (  # noqa: E402
    GKelly,
    GQPolicy,
    QEqual,
    QLinear,
    QSupportEqual,
    QSupportShuffled,
    QTopK,
)
from pts.portfolio.harness.runner import (  # noqa: E402
    _observation,
    decide_path,
    decision_positions,
    evaluate_path,
    execute,
    summarize,
)
from pts.portfolio.harness.sizing import (  # noqa: E402
    EdgeAbove,
    EqualWeightSizer,
    ForecastEstimator,
    KellySizer,
    SizedPolicy,
)

OUT = ROOT / "docs" / "phase3" / "m32"
RUNS = ROOT / "runs" / "m32"
SEED = 48719
PRIO_BASE = 48720
EPS = 1e-12


def policies(path: int, n_assets: int, h: int = 5) -> list:
    raw, el = ForecastEstimator(), EdgeAbove(0.0)
    k = kelly_ref()
    prio = np.random.default_rng(PRIO_BASE + path).random(n_assets)
    P = [
        SizedPolicy("kelly_raw_0.5", raw, el, KellySizer(0.5), rebalance_every=h),
        GQPolicy("gk:eq", QEqual(), GKelly(k), rebalance_every=h),
        GQPolicy("gk:ksup", QSupportEqual(k), GKelly(k), rebalance_every=h),
        GQPolicy("gk:kssr", QSupportShuffled(k, prio=prio), GKelly(k), rebalance_every=h),
        GQPolicy("gk:topk", QTopK(k), GKelly(k), rebalance_every=h),
        GQPolicy("gk:lin", QLinear(), GKelly(k), rebalance_every=h),
        SizedPolicy("ew_elig", raw, el, EqualWeightSizer(), rebalance_every=h),
    ]
    # seed sensitivity: same construction, priorities from each policy's own named stream
    P += [GQPolicy(f"gk:kss_s{s}", QSupportShuffled(k), GKelly(k), rebalance_every=h) for s in (1, 2, 3)]
    return P


def support_diag(world, ex) -> list[dict]:
    """Per decision: does Kelly's support equal the top-k-by-forecast set? Observable only."""
    est_fn, rule, sizer = ForecastEstimator(), EdgeAbove(0.0), KellySizer(0.5)
    diag_sizer = KellySizer(0.5, use_cov=False)
    h = ex.rebalance_every
    rows = []
    for t in decision_positions(world.spec.n_days, ex):
        est = est_fn(_observation(world, t), None, h)
        ok = rule(est, h)
        w = sizer(est, ok)
        held = w > EPS
        k, n_el = int(held.sum()), int(ok.sum())
        idx = np.nonzero(ok & np.isfinite(est.mu))[0]
        top = np.zeros(len(ok), bool)
        if k and len(idx):
            top[idx[np.lexsort((idx, -est.mu[idx]))][:k]] = True
        wd = diag_sizer(est, ok)
        # top-k by mu / var (the diagonal Kelly ordering)
        topd = np.zeros(len(ok), bool)
        if k and len(idx):
            r = est.mu[idx] / np.maximum(est.var[idx], EPS)
            topd[idx[np.lexsort((idx, -r))][:k]] = True
        v = est.var[idx] if len(idx) else np.array([np.nan])
        rows.append(
            {
                "t": t,
                "n_eligible": n_el,
                "k": k,
                "same_support": bool((held == top).all()),
                "same_support_diagorder": bool((held == topd).all()),
                "diag_kelly_same_support": bool(((wd > EPS) == held).all()),
                "no_eligible": n_el == 0,
                "all_selected": k == n_el and n_el > 0,
                "nontrivial": 0 < k < n_el,
                "all_at_cap": bool(k > 0 and np.all(w[held] >= 0.25 - 1e-9)),
                "var_cv": float(np.std(v) / np.mean(v)) if len(idx) > 1 else float("nan"),
            }
        )
    return rows


def run_path(args) -> tuple[list[dict], list[dict]]:
    market, ex, seed, path = args
    world = generate(market, seed, path)
    rows = []
    for p in policies(path, market.n_assets, ex.rebalance_every):
        tg = decide_path(world, p, ex)
        run = execute(world, tg, ex)
        rows.append({"policy": p.name, "path": path, **evaluate_path(world, run, tg, ex)})
    d = support_diag(world, ex)
    for r in d:
        r["path"] = path
    return rows, d


def agreement(d: pd.DataFrame) -> dict:
    def share(x: pd.DataFrame, col: str = "same_support") -> dict:
        return {"share": float(x[col].mean()) if len(x) else float("nan"), "n": len(x)}

    nt = d[d.nontrivial]
    return {
        "overall": share(d),
        "excluding_empty": share(d[~d["no_eligible"]]),
        "nontrivial_selection": share(nt),
        "nontrivial_not_all_at_cap": share(nt[~nt.all_at_cap]),
        "nontrivial_diag_order": share(nt, "same_support_diagorder"),
        "nontrivial_diag_kelly_same_support": share(nt, "diag_kelly_same_support"),
        "decision_mix": {
            "no_eligible": float(d["no_eligible"].mean()),
            "all_eligible_selected": float(d.all_selected.mean()),
            "nontrivial": float(d.nontrivial.mean()),
            "all_holdings_at_cap": float(d.all_at_cap.mean()),
            "all_at_cap_given_held": float(d[d.k > 0].all_at_cap.mean()),
            "mean_k_given_held": float(d[d.k > 0].k.mean()),
            "mean_n_eligible_given_any": float(d[d.n_eligible > 0].n_eligible.mean()),
            "median_var_cv": float(d.var_cv.median()),
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=200)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    paths = list(range(a.first, a.first + a.paths))
    t0 = time.perf_counter()
    args = [(BASE_MK, BASE_EX, SEED, i) for i in paths]
    rows, drows = [], []
    with ProcessPoolExecutor(a.workers) as pool:
        for r, d in pool.map(run_path, args, chunksize=4):
            rows += r
            drows += d
    pp, dd = pd.DataFrame(rows), pd.DataFrame(drows)
    RUNS.mkdir(parents=True, exist_ok=True)
    pp.to_csv(RUNS / "support_followup_per_path.csv", index=False)
    pairs = [
        ("kelly_raw_0.5", "gk:eq"),
        ("gk:ksup", "gk:eq"),
        ("kelly_raw_0.5", "gk:ksup"),
        ("kelly_raw_0.5", "gk:kssr"),
        ("gk:ksup", "gk:kssr"),
        ("gk:topk", "gk:eq"),
        ("kelly_raw_0.5", "gk:topk"),
        ("gk:ksup", "gk:topk"),
        ("kelly_raw_0.5", "gk:lin"),
        ("gk:lin", "gk:topk"),
    ] + [("kelly_raw_0.5", f"gk:kss_s{s}") for s in (1, 2, 3)]
    g = pp.pivot(index="path", columns="policy", values="ann_log_growth")
    med = {c: float(g[c].median()) for c in g}
    res = {
        "seed": SEED,
        "priority_seed_base": PRIO_BASE,
        "paths": [paths[0], paths[-1]],
        "n_paths": len(paths),
        "summary": compact(summarize(pp)),
        "median_ann_log_growth": med,
        "drawdown": dd_probs(pp),
        "paired": paired_table(pp, pairs),
        "support_agreement": agreement(dd),
        "runtime_s": time.perf_counter() - t0,
        "script_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }
    (OUT / "support_followup.json").write_text(json.dumps(res, indent=1, default=float))
    mean = {c: float(g[c].mean()) for c in g}
    for c in sorted(mean, key=mean.get, reverse=True):
        print(f"{c:16s} mean {100 * mean[c]:6.3f}%  median {100 * med[c]:6.3f}%")
    print(json.dumps(res["support_agreement"], indent=1))
    per = math.ceil(len(paths) / a.workers)
    print(f"{len(paths)} paths in {time.perf_counter() - t0:.0f}s ({per} per worker)")


if __name__ == "__main__":
    main()
