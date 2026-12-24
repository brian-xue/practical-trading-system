"""Experiment 1, Stage B: mechanism exploration of position-management policies A-J.

All runs use the Phase 4.0 closed-loop simulator with the formal timeline (order quantities
fixed at close t from information at close t, filled at the open of t+1, sells before buys,
buys scaled to available cash). Policies on one environment and cost see identical paths.
The default target is the Phase 3 research default, capped linear signal weight at 70% gross
with a 25% cap per name. Forecasts update every session; managed policies decide every
session unless named otherwise. Exploration seed 20261227 (confirmation will use other seeds).

Stages (each writes its own block of the JSON):

  b1  every policy on the base environment, costs 0 / 5 / 20 bp;
  b2  adjustment speed x cost x signal half-life (partial adjustment and lower-frequency
      immediate), plus a band-width x cost grid;
  b3  a reduced policy set across market, signal and deterioration environments, 5 and 20 bp;
  b4  execution and estimation realism: stale signal, whole shares and minimum fees at small
      accounts, misestimated costs, stress costs.

    uv run --frozen python scripts/p4e1_explore.py --paths 300 --workers 4 \\
        --out docs/phase4/exp1/results/exploration.json
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import os
import platform
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from pts.portfolio.harness.dgp import MarketSpec, Regime, SignalSpec, StressCorrSpec, VolSpec
from pts.portfolio.position import arrays, metrics, sim, targets
from pts.portfolio.position import managers as M
from pts.strict_json import dumps_strict

SEED = 20261227
BASE_SIG = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
BASE_MK = MarketSpec(n_assets=10, n_days=1008, premium=0.05, signal=BASE_SIG)


# ------------------------------------------------------------------ environments
def env(name: str) -> MarketSpec:
    S = BASE_SIG
    R = dataclasses.replace
    hl = lambda h, **kw: SignalSpec.from_half_life(h, pred_vol=0.001, noise_ratio=1.5, **kw)  # noqa: E731
    table = {
        "base": BASE_MK,
        "zero_info": R(BASE_MK, signal=R(S, coef_before=0.0, coef_after=0.0)),
        "weak": R(BASE_MK, signal=R(S, pred_vol=0.0005)),
        "strong_diag": R(BASE_MK, signal=R(S, pred_vol=0.002)),
        "hl1": R(BASE_MK, signal=hl(1)),
        "hl5": R(BASE_MK, signal=hl(5)),
        "hl20": R(BASE_MK, signal=hl(20)),
        "hl60": R(BASE_MK, signal=hl(60)),
        "hl120": R(BASE_MK, signal=hl(120)),
        "noise_persistent": R(BASE_MK, signal=R(S, noise_persistence=0.9)),
        "noise_correlated": R(BASE_MK, signal=R(S, noise_corr=0.5)),
        "noisier": R(BASE_MK, signal=R(S, noise_ratio=3.0)),
        "signal_vanishes": R(BASE_MK, signal=R(S, coef_after=0.0, change_day=630)),
        "signal_decays": R(BASE_MK, signal=R(S, coef_after=0.0, change_day=504, decay_days=252)),
        "signal_inverts_6m": R(
            BASE_MK,
            regimes=(Regime(0, 0.05), Regime(630, 0.05, signal_scale=-1.0), Regime(756, 0.05)),
        ),
        "edge_drifts": R(BASE_MK, signal=R(S, edge_persistence=0.99, edge_vol=0.7)),
        "high_vol": R(BASE_MK, factor_vol=0.25, idio_vol=0.35),
        "low_vol": R(BASE_MK, factor_vol=0.10, idio_vol=0.12),
        "vol_clustering": R(BASE_MK, vol=VolSpec()),
        "jumps": R(BASE_MK, jump_prob=0.01, jump_mean=-0.01, jump_vol=0.06, common_jump_prob=0.002),
        "duplicates": R(BASE_MK, duplicates=((9, 0), (8, 1))),
        "stress": R(BASE_MK, vol=VolSpec(), stress_corr=StressCorrSpec(extra_corr=0.6)),
    }
    return table[name]


# ------------------------------------------------------------------ policies
def policies(which: str = "all") -> dict:
    P = M.Policy
    out = {
        # A. immediate, at three decision frequencies (A5 is the Phase 3 policy)
        "A1 immediate daily": lambda: P("A1", M.Immediate()),
        "A5 immediate weekly": lambda: P("A5", M.Immediate(), decide_every=5),
        "A21 immediate monthly": lambda: P("A21", M.Immediate(), decide_every=21),
    }
    for a in (0.05, 0.1, 0.2, 0.33, 0.5, 0.75):  # B. constant partial adjustment
        out[f"B partial {a}"] = lambda a=a: P(f"B{a}", M.Partial(a))
    for b in (0.01, 0.02, 0.05):  # C. fixed absolute band, trade to target
        out[f"C band abs {b} to target"] = lambda b=b: P(f"C{b}", M.Band(b, "abs", "target"))
    for b in (0.25, 0.5):  # C. relative band
        out[f"C band rel {b} to target"] = lambda b=b: P(f"Cr{b}", M.Band(b, "rel", "target"))
    for b in (0.01, 0.02, 0.05):  # D. trade to the boundary
        out[f"D band abs {b} to boundary"] = lambda b=b: P(f"D{b}", M.Band(b, "abs", "boundary"))
    for c in (0.05, 0.1, 0.2, 0.4):  # E. cost-aware adaptive band
        out[f"E cost band c={c}"] = lambda c=c: P(f"E{c}", M.CostAwareBand(c))
    for h in (3, 5, 10, 20):  # F. forecast smoothing, then immediate
        out[f"F forecast EWMA {h}"] = lambda h=h: P(f"Ff{h}", M.Immediate(), M.ForecastEWMA(h))
    for h in (3, 5, 10):  # F. target smoothing
        out[f"F target EWMA {h}"] = lambda h=h: P(f"Ft{h}", M.Immediate(), M.TargetEWMA(h))
    out["F target MA 5 (tranching)"] = lambda: P("Fma5", M.Immediate(), M.TargetMA(5))
    out["F target MA 20 (tranching)"] = lambda: P("Fma20", M.Immediate(), M.TargetMA(20))
    for zi, zo in ((0.25, -0.25), (0.5, 0.0), (0.5, -0.5), (0.0, -0.5)):  # G. eligibility hysteresis
        out[f"G hysteresis in {zi} out {zo}"] = lambda zi=zi, zo=zo: P(
            f"G{zi}/{zo}", M.Immediate(), M.Hysteresis(zi, zo)
        )
    out["H asym buy 0.2 sell 1.0"] = lambda: P("H.2/1", M.Asymmetric(0.2, 1.0))
    out["H asym buy 1.0 sell 0.2"] = lambda: P("H1/.2", M.Asymmetric(1.0, 0.2))
    out["H asym buy 0.2 sell 0.5"] = lambda: P("H.2/.5", M.Asymmetric(0.2, 0.5))
    for g in (10, 25, 50, 100):  # I. minimum expected benefit (observable persistence estimate)
        out[f"I benefit gamma={g}"] = lambda g=g: P(f"I{g}", M.BenefitRule(gamma=g))
    out["I benefit gamma=25 ORACLE phi"] = lambda: P("I25o", M.BenefitRule(gamma=25, use_oracle_phi=True))
    # combinations (layering)
    out["F forecast Kalman (observable)"] = lambda: P("Fk", M.Immediate(), M.ForecastKalman())
    out["F forecast Kalman + B partial 0.5"] = lambda: P("Fk+B.5", M.Partial(0.5), M.ForecastKalman())
    out["F forecast Kalman + B partial 0.33"] = lambda: P("Fk+B.33", M.Partial(0.33), M.ForecastKalman())
    out["F forecast Kalman weekly"] = lambda: P("Fk w", M.Immediate(), M.ForecastKalman(), decide_every=5)
    # band rules with full exit when the target is zero (no leftover positions)
    for b in (0.01, 0.02, 0.05):
        out[f"D band abs {b} to boundary, zero exit"] = lambda b=b: P(
            f"D{b}z", M.Band(b, "abs", "boundary", zero_exit=True)
        )
    for c in (0.1, 0.2, 0.4):
        out[f"E cost band c={c}, zero exit"] = lambda c=c: P(f"E{c}z", M.CostAwareBand(c, zero_exit=True))
    for g in (25, 50):
        out[f"I benefit gamma={g}, zero exit"] = lambda g=g: P(
            f"I{g}z", M.BenefitRule(gamma=g, zero_exit=True)
        )
    # exposure benchmarks: Phase 3 weekly policy at higher gross
    for g in (0.85, 1.0):
        out[f"A5 weekly at gross {g}"] = lambda g=g: (
            P(f"A5g{g}", M.Immediate(), decide_every=5),
            targets.CappedLinear(g=g),
        )
    out["F forecast EWMA 5 + B partial 0.5"] = lambda: P("Ff5+B.5", M.Partial(0.5), M.ForecastEWMA(5))
    out["F forecast EWMA 5 + D band 0.02"] = lambda: P(
        "Ff5+D.02", M.Band(0.02, "abs", "boundary"), M.ForecastEWMA(5)
    )
    out["G hysteresis 0.5/0 + B partial 0.2"] = lambda: P("G+B.2", M.Partial(0.2), M.Hysteresis(0.5, 0.0))
    out["band 0.02 then partial 0.5"] = lambda: P("BP", M.BandPartial(0.02, 0.5))
    out["B partial 0.2 weekly"] = lambda: P("B.2w", M.Partial(0.2), decide_every=5)
    if which == "all":
        return out
    keep = {
        "reduced": [
            "A1 immediate daily",
            "A5 immediate weekly",
            "A21 immediate monthly",
            "B partial 0.1",
            "B partial 0.2",
            "B partial 0.33",
            "D band abs 0.02 to boundary",
            "E cost band c=0.1",
            "F forecast EWMA 5",
            "F forecast EWMA 10",
            "F target MA 5 (tranching)",
            "G hysteresis in 0.5 out 0.0",
            "H asym buy 0.2 sell 1.0",
            "I benefit gamma=25",
            "F forecast EWMA 5 + B partial 0.5",
            "F forecast Kalman (observable)",
            "F forecast Kalman + B partial 0.5",
            "D band abs 0.02 to boundary, zero exit",
            "E cost band c=0.2, zero exit",
            "A5 weekly at gross 1.0",
        ],
    }[which]
    return {k: out[k] for k in keep}


# ------------------------------------------------------------------ one task
def task(args):
    stage, env_name, cost_bp, pol_names, paths, cfg_over, label = args
    arr = arrays.build(env(env_name), SEED, range(paths))
    k_real = cost_bp
    cfg = sim.SimConfig(k_real_bps=k_real, **cfg_over)
    est = sim.estimates(arr, cfg)
    oracle = env(env_name).signal.persistence if env(env_name).signal else None
    pols = policies()
    res = {}
    pps = {}
    for name in pol_names:
        made = pols[name]()
        pol, tf = made if isinstance(made, tuple) else (made, targets.CappedLinear())
        r = sim.run(arr, pol, tf, cfg, est=est, oracle_phi=oracle)
        pp = metrics.per_path(r)
        pps[name] = pp
        res[name] = {"summary": metrics.summarise(pp)}
    for base in ("A1 immediate daily", "A5 immediate weekly"):
        if base in pps:
            for name in pol_names:
                if name != base:
                    res[name][f"vs {base}"] = metrics.paired(pps[name], pps[base])
    return {
        "stage": stage,
        "env": env_name,
        "cost_bp": cost_bp,
        "label": label,
        "config": cfg_over,
        "paths": paths,
        "policies": res,
    }


def build_tasks(stages, paths):
    T = []
    allp = list(policies())
    red = list(policies("reduced"))
    if "b1" in stages:
        for c in (0, 5, 20):
            T.append(("b1", "base", c, allp, paths, {}, "base"))
    if "b2" in stages:
        speed = ["A1 immediate daily", "A5 immediate weekly", "A21 immediate monthly"] + [
            k for k in allp if k.startswith("B partial") and "weekly" not in k
        ]
        bands = ["A1 immediate daily", "A5 immediate weekly"] + [
            k for k in allp if k.startswith(("C band abs", "D band abs"))
        ]
        for e in ("hl1", "hl5", "hl20", "hl60", "hl120"):
            for c in (0, 1, 5, 10, 20, 50):
                T.append(("b2", e, c, speed, paths, {}, "speed"))
        for c in (0, 1, 5, 10, 20, 50):
            T.append(("b2", "hl5", c, bands, paths, {}, "bands"))
        smooth = (
            ["A1 immediate daily", "A5 immediate weekly"]
            + [k for k in allp if k.startswith("F forecast EWMA") and "+" not in k]
            + [
                "F forecast Kalman (observable)",
                "F forecast Kalman + B partial 0.5",
                "F forecast Kalman + B partial 0.33",
            ]
        )
        for e in ("hl1", "hl5", "hl20", "hl60", "hl120", "noise_persistent"):
            for c in (0, 5, 20):
                T.append(("b2", e, c, smooth, paths, {}, "smoothing"))
    if "b3" in stages:
        for e in (
            "zero_info",
            "weak",
            "strong_diag",
            "noise_persistent",
            "noise_correlated",
            "noisier",
            "signal_vanishes",
            "signal_decays",
            "signal_inverts_6m",
            "edge_drifts",
            "high_vol",
            "low_vol",
            "vol_clustering",
            "jumps",
            "duplicates",
            "stress",
        ):
            for c in (5, 20):
                T.append(("b3", e, c, red, paths, {}, e))
    if "b4" in stages:
        for c in (5, 20):
            T.append(("b4", "base", c, red, paths, {"signal_lag": 1}, "stale signal (one-session lag)"))
            T.append(("b4", "base", c, red, paths, {"k_est_bps": c * 0.5}, "costs underestimated 2x"))
            T.append(("b4", "base", c, red, paths, {"k_est_bps": c * 2.0}, "costs overestimated 2x"))
            T.append(
                ("b4", "stress", c, red, paths, {"stress_cost_mult": 3.0}, "stress: costs x4 at full stress")
            )
        for cap in (1_000, 10_000, 100_000):
            T.append(
                (
                    "b4",
                    "base",
                    5,
                    red,
                    paths,
                    {"integer_shares": True, "capital": cap, "fee_min": 1.0},
                    f"whole shares, ${cap:,}, $1 minimum fee",
                )
            )
            T.append(
                (
                    "b4",
                    "base",
                    5,
                    red,
                    paths,
                    {"integer_shares": True, "capital": cap},
                    f"whole shares, ${cap:,}, no minimum fee",
                )
            )
    return T


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=300)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 0))
    ap.add_argument("--stages", default="b1,b2,b3,b4")
    ap.add_argument("--out", type=Path, default=Path("docs/phase4/exp1/results/exploration.json"))
    a = ap.parse_args()
    t0 = time.time()
    stages = set(a.stages.split(","))
    tasks = build_tasks(stages, a.paths)
    # warm the cache serially (one build per environment) so workers do not race
    for e in sorted({t[1] for t in tasks}):
        arrays.build(env(e), SEED, range(a.paths))
    out_rows = []
    with ProcessPoolExecutor(a.workers) as ex:
        for i, r in enumerate(ex.map(task, tasks)):
            out_rows.append(r)
            print(
                f"[{i + 1}/{len(tasks)}] {r['stage']} {r['env']} {r['cost_bp']}bp {r['label']}"
                f"  {time.time() - t0:.0f}s",
                flush=True,
            )
    prev = {}
    if a.out.exists():
        try:
            prev = json.loads(a.out.read_text())
        except json.JSONDecodeError:
            prev = {}
    rows = [r for r in prev.get("rows", []) if r["stage"] not in stages] + out_rows
    out = {
        "experiment": "Phase 4 Exp1 Stage B exploration",
        "seed": SEED,
        "paths_per_cell": a.paths,
        "timeline": "formal: decide at close t, fill at next open, sells before buys, buys scaled to cash",
        "target": "capped linear, gross 0.7, cap 0.25 (Phase 3 default)",
        "environments": {e: dataclasses.asdict(env(e)) for e in sorted({r["env"] for r in rows})},
        "policies": {
            k: (v()[0] if isinstance(v(), tuple) else v()).describe() for k, v in policies().items()
        },
        "rows": rows,
        "runtime_s": round(time.time() - t0, 1) + prev.get("runtime_s", 0.0) * 0,
        "python": platform.python_version(),
        "numpy": np.__version__,
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(dumps_strict(out, indent=None))
    print(f"wrote {a.out} ({len(rows)} cells) in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
