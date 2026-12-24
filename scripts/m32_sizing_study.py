"""A4: staged exploratory sizing experiments on the M3.0 harness (synthetic only).

    uv run python scripts/m32_sizing_study.py [--paths 500] [--workers 4] [--only E_A,E_C]

Writes docs/phase3/m32/sizing_results.json (summaries, paired differences vs equal-weight-of-
eligible, and effect-size feasibility) and runs/m32/<exp>_per_path.csv (gitignored).
Every policy in an experiment sees the same paths (common random numbers).
"""

from __future__ import annotations

import argparse
import json
import math
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from pts.portfolio.harness.dgp import (
    EventSpec,
    MarketSpec,
    Regime,
    RegimeChain,
    SignalSpec,
    StressCorrSpec,
    VolSpec,
)
from pts.portfolio.harness.policies import Cash, EqualWeight
from pts.portfolio.harness.runner import ExecutionSpec, ExperimentConfig, run_experiment, summarize
from pts.portfolio.harness.sizing import (
    EdgeAbove,
    EqualWeightSizer,
    EventEstimator,
    FixedFractionSizer,
    ForecastEstimator,
    InverseVolSizer,
    KellySizer,
    OracleMeanEstimator,
    ScenarioLossSizer,
    SizedPolicy,
)

FLOORS = (0.20, 0.35, 0.50, 0.75, 1.00)
REF = "ew_elig"
SEED = 20261224

BASE_SIG = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
BASE_MK = MarketSpec(n_assets=10, n_days=1008, premium=0.05, signal=BASE_SIG)
BASE_EX = ExecutionSpec(cost_bps=5.0, rebalance_every=5, warmup=252)


def full_policies(h: int = 5) -> list:
    raw, shr = ForecastEstimator(), ForecastEstimator(mode="shrunk")
    el = EdgeAbove(0.0)
    P = [Cash(), EqualWeight()]
    P += [SizedPolicy("ew_elig", raw, el, EqualWeightSizer(), rebalance_every=h)]
    P += [SizedPolicy("iv_elig", raw, el, InverseVolSizer(), rebalance_every=h)]
    P += [SizedPolicy("ff10", raw, el, FixedFractionSizer(0.10), rebalance_every=h)]
    P += [
        SizedPolicy(f"slb{int(f * 100)}", raw, el, ScenarioLossSizer(floor=f), rebalance_every=h)
        for f in FLOORS
    ]
    P += [
        SizedPolicy(f"kelly_raw_{lam}", raw, el, KellySizer(lam), rebalance_every=h)
        for lam in (0.25, 0.5, 1.0)
    ]
    P += [
        SizedPolicy(f"kelly_shr_{lam}", raw, el, KellySizer(lam), size_est=shr, rebalance_every=h)
        for lam in (0.5, 1.0)
    ]
    P += [
        SizedPolicy(
            "kelly_shr_over2", raw, el, KellySizer(0.5), size_est=replace(shr, scale=2.0), rebalance_every=h
        )
    ]
    P += [
        SizedPolicy(
            "kelly_shr_under05", raw, el, KellySizer(0.5), size_est=replace(shr, scale=0.5), rebalance_every=h
        )
    ]
    P += [
        SizedPolicy(
            "kelly_shr_bias", raw, el, KellySizer(0.5), size_est=replace(shr, bias=0.002), rebalance_every=h
        )
    ]
    P += [
        SizedPolicy(
            "ORACLE_kelly_0.5", raw, el, KellySizer(0.5), size_est=OracleMeanEstimator(), rebalance_every=h
        )
    ]
    P += [SizedPolicy("ORACLE_elig_kelly_0.5", OracleMeanEstimator(), el, KellySizer(0.5), rebalance_every=h)]
    return P


def short_policies(h: int = 5) -> list:
    keep = {
        "cash",
        "equal_weight",
        "ew_elig",
        "ff10",
        "slb50",
        "slb20",
        "kelly_raw_0.5",
        "kelly_shr_0.5",
        "ORACLE_kelly_0.5",
    }
    return [p for p in full_policies(h) if p.name in keep]


def event_policies(h: int = 1) -> list:
    ev = EventEstimator()
    el = EdgeAbove(0.0)
    return [
        Cash(),
        SizedPolicy("ev_ff10", ev, el, FixedFractionSizer(0.10), rebalance_every=1),
        SizedPolicy("ev_ff25", ev, el, FixedFractionSizer(0.25), rebalance_every=1),
        SizedPolicy("ev_slb50", ev, el, ScenarioLossSizer(floor=0.5), rebalance_every=1),
        SizedPolicy("ev_slb20", ev, el, ScenarioLossSizer(floor=0.2), rebalance_every=1),
        SizedPolicy("ev_kelly_bin_0.5", ev, el, KellySizer(0.5, cap=None, model="binary"), rebalance_every=1),
        SizedPolicy("ev_kelly_bin_1.0", ev, el, KellySizer(1.0, cap=None, model="binary"), rebalance_every=1),
        SizedPolicy(
            "ev_kelly_bin_0.5_cap25", ev, el, KellySizer(0.5, cap=0.25, model="binary"), rebalance_every=1
        ),
    ]


def experiments(paths: int) -> dict:
    E = {}
    E["E_A_base"] = (ExperimentConfig("E_A_base", BASE_MK, BASE_EX, paths, SEED), full_policies)
    rough = replace(
        BASE_MK, tails="t", t_dof=4.0, vol=VolSpec(0.06, 0.88, 0.10), stress_corr=StressCorrSpec()
    )
    E["E_B_rough"] = (ExperimentConfig("E_B_rough", rough, BASE_EX, paths, SEED), full_policies)
    zero = replace(BASE_MK, signal=replace(BASE_SIG, coef_before=0.0, coef_after=0.0))
    E["E_C_zero_ic"] = (ExperimentConfig("E_C_zero_ic", zero, BASE_EX, paths, SEED), full_policies)
    chain = RegimeChain(
        (Regime(0, 0.05, signal_scale=1.0), Regime(0, 0.05, signal_scale=0.0)), (250.0, 120.0)
    )
    E["E_D_switching"] = (
        ExperimentConfig("E_D_switching", replace(BASE_MK, regime_chain=chain), BASE_EX, paths, SEED),
        short_policies,
    )
    death = replace(BASE_SIG, coef_before=1.0, coef_after=0.0, change_day=504, decay_days=0)
    E["E_D_signal_dies"] = (
        ExperimentConfig("E_D_signal_dies", replace(BASE_MK, signal=death), BASE_EX, paths, SEED),
        short_policies,
    )
    for hl in (2, 60):
        sig = SignalSpec.from_half_life(hl, pred_vol=0.001, noise_ratio=1.5)
        for bps in (5.0, 20.0):
            key = f"E_E_hl{hl}_{int(bps)}bp"
            E[key] = (
                ExperimentConfig(
                    key, replace(BASE_MK, signal=sig), replace(BASE_EX, cost_bps=bps), paths, SEED
                ),
                short_policies,
            )
    # follow-up cell (added after the first 13 ran): slow signal whose forecast error is also
    # persistent, to test whether turnover follows estimation-error persistence (report 4.5)
    sig = SignalSpec.from_half_life(60, pred_vol=0.001, noise_ratio=1.5, noise_persistence=0.98)
    E["E_E_hl60_pnoise_5bp"] = (
        ExperimentConfig("E_E_hl60_pnoise_5bp", replace(BASE_MK, signal=sig), BASE_EX, paths, SEED),
        short_policies,
    )
    ev_ex = ExecutionSpec(cost_bps=5.0, rebalance_every=1, warmup=63)
    ev_mk = MarketSpec(
        n_assets=10,
        n_days=567,
        premium=0.05,
        events=EventSpec(per_year=6, up=0.10, down=0.20, p_low=0.55, p_high=0.85),
    )
    for tag, kw in (
        ("calibrated", {}),
        ("overconf", {"stated_slope": 1.6}),
        ("optimistic", {"stated_bias": 0.08}),
        ("noisy", {"stated_noise": 0.10}),
    ):
        mk = replace(ev_mk, events=replace(ev_mk.events, **kw))
        E[f"E_F_events_{tag}"] = (
            ExperimentConfig(f"E_F_events_{tag}", mk, ev_ex, max(paths // 5, 20), SEED),
            event_policies,
        )
    return E


def _chunk(args):
    cfg, pol_fn, path_ids = args
    r = run_experiment(cfg, pol_fn(), references=(), paths=path_ids)
    return r.per_path, r.timing


def paired_stats(pp: pd.DataFrame, ref: str) -> dict:
    out = {}
    g = pp.pivot(index="path", columns="policy", values="ann_log_growth")
    dd = pp.pivot(index="path", columns="policy", values="max_drawdown")
    for pol in g.columns:
        d = (g[pol] - g[ref]).replace([np.inf, -np.inf], np.nan).dropna()
        ev20 = (dd[pol] <= -0.20).astype(float) - (dd[ref] <= -0.20).astype(float)
        n = len(d)
        sd = float(d.std(ddof=1)) if n > 1 else float("nan")
        sd_e = float(ev20.std(ddof=1))
        out[pol] = {
            "d_growth": float(d.mean()),
            "se": sd / math.sqrt(n) if n > 1 else None,
            "sd_paired": sd,
            "n_for_0.25pp": math.ceil((2.8 * sd / 0.0025) ** 2) if sd == sd else None,
            "d_p_dd20": float(ev20.mean()),
            "se_p_dd20": sd_e / math.sqrt(len(ev20)),
            "n_for_2pp_dd20": math.ceil((2.8 * sd_e / 0.02) ** 2) if sd_e > 0 else None,
        }
    # expected shortfall of annual log growth: bootstrap the paired difference of the 5% tail mean
    rng = np.random.default_rng(1)
    idx = np.arange(len(g))
    for pol in g.columns:
        a, b = g[pol].to_numpy(), g[ref].to_numpy()
        if not (np.isfinite(a).all() and np.isfinite(b).all()):
            continue
        k = max(1, int(0.05 * len(a)))
        diffs = []
        for _ in range(400):
            s = rng.choice(idx, len(idx))
            diffs.append(np.sort(a[s])[:k].mean() - np.sort(b[s])[:k].mean())
        se = float(np.std(diffs, ddof=1))
        out[pol]["d_es05"] = float(np.sort(a)[:k].mean() - np.sort(b)[:k].mean())
        out[pol]["se_es05"] = se
        out[pol]["n_for_1pp_es05"] = math.ceil(len(a) * (2.8 * se / 0.01) ** 2) if se > 0 else None
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=500)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default="")
    ap.add_argument("--out", default="docs/phase3/m32/sizing_results.json")
    a = ap.parse_args()
    outp = Path(a.out)
    res = json.loads(outp.read_text()) if (a.only and outp.exists()) else {"experiments": {}}
    Path("runs/m32").mkdir(parents=True, exist_ok=True)
    t_all = time.time()
    with ProcessPoolExecutor(a.workers) as ex:
        for key, (cfg, pol_fn) in experiments(a.paths).items():
            if a.only and key not in a.only.split(","):
                continue
            t0 = time.time()
            ids = np.array_split(np.arange(cfg.n_paths), a.workers)
            parts = list(ex.map(_chunk, [(cfg, pol_fn, [int(i) for i in c]) for c in ids if len(c)]))
            pp = pd.concat([p for p, _ in parts], ignore_index=True)
            pp.to_csv(f"runs/m32/{key}_per_path.csv", index=False)
            ref = REF if REF in set(pp["policy"]) else "cash"
            pols = [p for p in pol_fn()]
            res["experiments"][key] = {
                "experiment_id": cfg.experiment_id,
                "n_paths": cfg.n_paths,
                "seed": cfg.seed,
                "policies": {
                    p.name: {"class": type(p).__name__, "access": p.access, "params": p.params()}
                    for p in pols
                },
                "summary": summarize(pp),
                "reference": ref,
                "paired": paired_stats(pp, ref),
                "runtime_s": time.time() - t0,
                "decide_s": sum(t["decide"] for _, t in parts),
            }
            print(f"{key}: {time.time() - t0:.0f}s", flush=True)
            outp.write_text(json.dumps(res, separators=(",", ":"), default=float))
    res["total_runtime_s"] = time.time() - t_all
    outp.write_text(json.dumps(res, separators=(",", ":"), default=float))
    print("wrote", outp)


if __name__ == "__main__":
    main()
