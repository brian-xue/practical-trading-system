"""M3.0 smoke grid, selection grid and scaling measurement (synthetic data only).

Usage:
    uv run python scripts/m3_smoke.py smoke   [--paths 500] [--out runs/m3_smoke]
    uv run python scripts/m3_smoke.py select  [--paths 200] [--out runs/m3_smoke]
    uv run python scripts/m3_smoke.py scale   [--out runs/m3_smoke]
    uv run python scripts/m3_smoke.py calib   [--paths 200] [--seed 20261223]

Writes per-experiment results (result.json, per_path.csv) under --out (git-ignored) and a
compact summary JSON next to them. Exploratory runs only: no confirmation grid, no sizing
rule, no real-market data. Every environment uses its own fixed seed; market paths do not
depend on which policies run (common random numbers).
"""

from __future__ import annotations

import argparse
import json
import platform
import resource
import time
import tracemalloc
from dataclasses import replace
from pathlib import Path

from pts.portfolio.harness import (
    BuyAndHold,
    Cash,
    EqualWeight,
    EventSpec,
    ExecutionSpec,
    ExperimentConfig,
    ForecastThresholdEW,
    ForecastTopKEW,
    InverseVol,
    LiquiditySpec,
    MarketSpec,
    ParameterOracleThresholdEW,
    PerfectForesightBest,
    Regime,
    SignalSpec,
    StatedEventEW,
    StressWindow,
    run_experiment,
)
from pts.portfolio.harness.calibration import run_calibration

EX = ExecutionSpec(cost_bps=5.0, rebalance_every=5, warmup=63)
SIG = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.0)


def base(**kw) -> MarketSpec:
    d = {"n_assets": 5, "n_days": 504, "cash_rate": 0.02, "premium": 0.0}
    d.update(kw)
    return MarketSpec(**d)


def market_policies(signal: bool) -> list:
    p = [Cash(), EqualWeight(), BuyAndHold(), InverseVol()]
    if signal:
        p += [ForecastThresholdEW(), ParameterOracleThresholdEW()]
    return [*p, PerfectForesightBest()]


def environments() -> list[tuple[str, MarketSpec, ExecutionSpec, list]]:
    envs = [
        ("e01_zero_premium_zero_alpha", base(signal=replace(SIG, coef_before=0.0, coef_after=0.0)), EX, True),
        (
            "e02_pos_premium_zero_alpha",
            base(premium=0.05, signal=replace(SIG, coef_before=0.0, coef_after=0.0)),
            EX,
            True,
        ),
        ("e03_pos_premium_pos_alpha", base(premium=0.05, signal=SIG), EX, True),
        ("e04_neg_premium_pos_alpha", base(premium=-0.05, signal=SIG), EX, True),
        (
            "e05_time_varying_premium",
            base(regimes=(Regime(0, 0.10), Regime(252, -0.05, factor_vol=0.25)), regime_jitter=40),
            EX,
            False,
        ),
        (
            "e06_alpha_then_zero",
            base(premium=0.05, signal=replace(SIG, change_day=252, coef_after=0.0)),
            EX,
            True,
        ),
        (
            "e07_alpha_then_negative",
            base(premium=0.05, signal=replace(SIG, change_day=252, coef_after=-0.5)),
            EX,
            True,
        ),
        (
            "e08_negative_ic",
            base(premium=0.05, signal=replace(SIG, coef_before=-1.0, coef_after=-1.0)),
            EX,
            True,
        ),
        ("e09_duplicate_assets", base(premium=0.05, duplicates=((4, 0), (3, 0))), EX, False),
        (
            "e10_heavy_tails_jumps",
            base(premium=0.05, tails="t", t_dof=3.0, jump_prob=0.004, jump_mean=-0.05, jump_vol=0.08),
            EX,
            False,
        ),
        (
            "e11_high_cost_noise",
            base(premium=0.05, signal=replace(SIG, noise_ratio=4.0)),
            replace(EX, cost_bps=25.0),
            True,
        ),
    ]
    out = [(n, m, e, market_policies(s)) for n, m, e, s in envs]
    ev = EventSpec(per_year=6, p_low=0.35, p_high=0.65)
    # Event bets resolve on the next session, so these environments decide daily; with the
    # 5-day cadence the policy would see only events that follow a rebalance date.
    daily = replace(EX, rebalance_every=1)
    out.append(
        (
            "e12_events_calibrated",
            base(events=ev),
            daily,
            [Cash(), EqualWeight(), StatedEventEW(), PerfectForesightBest()],
        )
    )
    out.append(
        (
            "e13_events_overconfident",
            base(events=replace(ev, stated_slope=2.0, stated_noise=0.05)),
            daily,
            [Cash(), EqualWeight(), StatedEventEW(), PerfectForesightBest()],
        )
    )
    liq = LiquiditySpec(adv_shares=4_000.0, volume_vol=0.2, stress=(StressWindow(250, 40, 0.05, -0.15),))
    out.append(
        (
            "e14_liquidity_shock_engine",
            base(premium=0.05, liquidity=liq),
            replace(EX, mode="engine", participation=0.05, round_shares=True),
            [Cash(), EqualWeight(), BuyAndHold(), InverseVol()],
        )
    )
    return out


KEYS = (
    "ann_log_growth",
    "excess_log_growth",
    "excess_vs_exposure_matched",
    "excess_vs_implementable",
    "terminal_wealth_multiple",
    "ann_vol",
    "max_drawdown",
    "mean_gross",
    "turnover_ann",
    "round_trips_ann",
    "cost_drag_ann",
    "mean_gross_overnight",
    "mean_gross_intraday",
    "attr_premium",
    "attr_alpha",
    "attr_predictive",
    "attr_gap_expected",
    "attr_noise",
    "sel_precision",
    "sel_fp_rate",
    "sel_fn_rate",
    "sel_winners_curse",
    "sel_true_edge_selected",
    "sel_true_edge_session_selected",
)


def compact(res) -> dict:
    out = {"experiment_id": res.config.experiment_id, "n_paths": res.config.n_paths, "seed": res.config.seed}
    pol = {}
    for p, s in res.summary.items():
        row = {k: {"mean": s[k]["mean"], "se": s[k]["se"]} for k in KEYS if k in s and s[k].get("n")}
        row["tails"] = s["tails"]
        row["ruin"] = s["ruin"]
        pol[p] = row
    out["policies"] = pol
    out["paired"] = res.paired
    out["timing"] = res.timing
    return out


def cmd_smoke(a) -> None:
    out = Path(a.out)
    path = out / "smoke_summary.json"
    summary = json.loads(path.read_text()) if a.only and path.exists() else {}
    for i, (name, m, ex, pols) in enumerate(environments()):
        if a.only and not any(name.startswith(o) for o in a.only):
            continue
        n = a.paths if ex.mode == "fast" else max(50, a.paths // 5)
        cfg = ExperimentConfig(name, m, ex, n_paths=n, seed=1000 + i)
        t = time.perf_counter()
        res = run_experiment(cfg, pols, references=("cash", "equal_weight"))
        res.save(out)
        summary[name] = compact(res)
        print(f"{name}: {n} paths x {len(pols)} policies in {time.perf_counter() - t:.1f}s")
        for p, s in res.summary.items():
            g = s["ann_log_growth"]
            pr = res.paired.get("equal_weight", {}).get(p)
            extra = f" vs EW {pr['mean_diff']:+.4f}+-{pr['se']:.4f}" if pr else ""
            print(f"   {p:22s} growth {g['mean']:+.4f}+-{g['se']:.4f}{extra}")
    path.write_text(json.dumps(summary, indent=1, sort_keys=True))


def cmd_select(a) -> None:
    """False discoveries under noisy estimates: vary candidates, noise and error correlation,
    with a true edge and with none (loading 0: every selection is a false discovery)."""
    out = Path(a.out)
    rows = []
    k = 0
    for edge in (1.0, 0.0):
        for n_assets in (5, 20, 50):
            for nr in (0.5, 1.0, 2.0, 4.0):
                for rho in (0.0, 0.5):
                    sig = replace(SIG, noise_ratio=nr, noise_corr=rho, coef_before=edge, coef_after=edge)
                    m = base(n_assets=n_assets, n_days=378, signal=sig)
                    cfg = ExperimentConfig(
                        f"sel_e{edge}_n{n_assets}_nr{nr}_rho{rho}", m, EX, n_paths=a.paths, seed=5000 + k
                    )
                    k += 1
                    res = run_experiment(
                        cfg,
                        [Cash(), EqualWeight(), ForecastThresholdEW(), ForecastTopKEW(k=1)],
                        references=("cash", "equal_weight"),
                    )
                    for pol in ("forecast_threshold", "forecast_topk"):
                        s = res.summary[pol]
                        pe = res.paired["equal_weight"][pol]
                        r = {
                            "rule": pol,
                            "edge_loading": edge,
                            "n_assets": n_assets,
                            "noise_ratio": nr,
                            "noise_corr": rho,
                            "n_paths": a.paths,
                            "precision": s["sel_precision"].get("mean"),
                            "fp_rate": s["sel_fp_rate"].get("mean"),
                            "fn_rate": s["sel_fn_rate"].get("mean"),
                            "winners_curse": s["sel_winners_curse"].get("mean"),
                            "true_edge_selected_ann": s["sel_true_edge_selected"].get("mean"),
                            "true_edge_session_selected_ann": s["sel_true_edge_session_selected"].get("mean"),
                            "growth": s["ann_log_growth"]["mean"],
                            "growth_se": s["ann_log_growth"]["se"],
                            "cost_drag": s["cost_drag_ann"]["mean"],
                            "turnover_one_way": s["turnover_ann"]["mean"],
                            "vs_ew": pe["mean_diff"],
                            "vs_ew_se": pe["se"],
                            "experiment_id": cfg.experiment_id,
                        }
                        rows.append(r)
                        print(
                            f"{pol[9:]:9s} edge {edge} n {n_assets:2d} nr {nr} rho {rho}: "
                            f"prec {r['precision']:.3f} fp {r['fp_rate']:.3f} "
                            f"curse {r['winners_curse']:.2e} "
                            f"vsEW {r['vs_ew']:+.4f}+-{r['vs_ew_se']:.4f} cost {r['cost_drag']:.4f}"
                        )
    out.mkdir(parents=True, exist_ok=True)
    (out / "selection_grid.json").write_text(json.dumps(rows, indent=1))


def cmd_scale(a) -> None:
    out = Path(a.out)
    m = base(premium=0.05, signal=SIG)
    pols = [*market_policies(True)]
    rows = []
    for mode, n_paths in (
        ("fast", 50),
        ("fast", 100),
        ("fast", 200),
        ("fast", 400),
        ("engine", 20),
        ("engine", 40),
    ):
        ex = replace(EX, mode=mode)
        cfg = ExperimentConfig(f"scale_{mode}_{n_paths}", m, ex, n_paths=n_paths, seed=9)
        # time without tracemalloc (it slows Python several times), memory in a second run
        t = time.perf_counter()
        res = run_experiment(cfg, pols)
        dt = time.perf_counter() - t
        peak = float("nan")
        if n_paths in (100, 20):
            tracemalloc.start()
            run_experiment(cfg, pols)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
        per = dt / (n_paths * len(pols))
        rows.append(
            {
                "mode": mode,
                "n_paths": n_paths,
                "n_policies": len(pols),
                "n_assets": m.n_assets,
                "n_days": m.n_days,
                "seconds": dt,
                "seconds_per_path_policy": per,
                "peak_traced_mb": peak / 2**20,
                "timing": res.timing,
            }
        )
        print(f"{mode} {n_paths}: {dt:.1f}s, {per * 1e3:.1f} ms per path-policy, peak {peak / 2**20:.0f} MB")
    for n_assets, n_days in ((20, 504), (50, 504), (5, 2520)):
        mm = base(n_assets=n_assets, n_days=n_days, premium=0.05, signal=SIG)
        cfg = ExperimentConfig(f"scale_fast_a{n_assets}_d{n_days}", mm, EX, n_paths=40, seed=9)
        t = time.perf_counter()
        run_experiment(cfg, pols)
        dt = time.perf_counter() - t
        rows.append(
            {
                "mode": "fast",
                "n_paths": 40,
                "n_policies": len(pols),
                "n_assets": n_assets,
                "n_days": n_days,
                "seconds": dt,
                "seconds_per_path_policy": dt / (40 * len(pols)),
            }
        )
        print(f"fast a{n_assets} d{n_days}: {dt / (40 * len(pols)) * 1e3:.1f} ms per path-policy")
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024  # KiB on Linux
    print(f"max resident set size of this process: {rss:.0f} MB")
    rows.append({"max_rss_mb": rss, "cpu": platform.processor() or platform.machine()})
    out.mkdir(parents=True, exist_ok=True)
    (out / "scaling.json").write_text(json.dumps(rows, indent=1))


def cmd_calib(a) -> None:
    t = time.perf_counter()
    checks = run_calibration(n_paths=a.paths, seed=a.seed)
    for c in checks:
        print(json.dumps(c.as_dict()))
    bad = [c for c in checks if not c.passed]
    print(f"{len(checks) - len(bad)}/{len(checks)} passed in {time.perf_counter() - t:.1f}s")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=("smoke", "select", "scale", "calib"))
    ap.add_argument("--paths", type=int, default=500)
    ap.add_argument("--out", default="runs/m3_smoke")
    ap.add_argument("--seed", type=int, default=20261223, help="calib: generator seed")
    ap.add_argument(
        "--only", nargs="*", default=[], help="smoke: rerun environments with these name prefixes"
    )
    a = ap.parse_args()
    {"smoke": cmd_smoke, "select": cmd_select, "scale": cmd_scale, "calib": cmd_calib}[a.cmd](a)


if __name__ == "__main__":
    main()
