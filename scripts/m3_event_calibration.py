"""Paired probability-calibration experiments (M3 review of 2026-12-24, Part 2).

Question: when does miscalibration of stated event probabilities change which events a
fixed-size rule selects? (Not how large positions are: sizes are fixed throughout.)

Two levels, both with common random numbers:

1. Event level (``events``): N independent binary events. True p, outcomes and the
   standard-normal draw behind estimation noise are drawn once per payoff environment;
   every variant transforms the same p into a stated probability
       p_s = clip(0.5 + slope (p - 0.5) + bias + noise_sd z, 0.01, 0.99)
   and takes the event if p_s up - (1 - p_s) down - cost > hurdle. Differences between
   variants are therefore paired event by event. With no noise the selected set is
   {p > p_t}, p_t = 0.5 + (b - 0.5 - bias) / slope, b = (down + cost + hurdle) / (up + down),
   against the correct cut b; the script checks the simulated loss of true expected value
   against this closed form.
2. Portfolio level (``portfolio``): the M3.0 harness with the same market seed for every
   variant (the event schedule, true p, outcomes and noise draws come from named streams,
   so only the stated probabilities differ), a fixed 25% weight per selected event,
   daily decisions and 5 bp one-way costs.

    uv run --frozen python scripts/m3_event_calibration.py events
    uv run --frozen python scripts/m3_event_calibration.py portfolio --paths 300
    uv run --frozen python scripts/m3_event_calibration.py plot

Summaries go to docs/phase3/m3/event_calibration*.json and PNG plots beside them.
"""

from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

OUT = Path("docs/phase3/m3")


@dataclass(frozen=True)
class Env:
    name: str
    up: float
    down: float
    p_low: float
    p_high: float


ENVS = (
    Env("symmetric_15_15", 0.15, 0.15, 0.30, 0.70),  # break-even p = 0.5
    Env("asymmetric_10_20", 0.10, 0.20, 0.45, 0.90),  # break-even p = 2/3
)


@dataclass(frozen=True)
class Variant:
    slope: float = 1.0
    bias: float = 0.0
    noise: float = 0.0
    cost: float = 0.0  # round trip, per unit of position
    hurdle: float = 0.0

    def label(self) -> str:
        return (
            f"slope={self.slope} bias={self.bias:+} noise={self.noise} cost={self.cost} hurdle={self.hurdle}"
        )


def sweeps() -> list[tuple[str, Variant]]:
    """One factor at a time around a calibrated base, plus the two interactions that the
    closed form says matter (slope with a cost or a hurdle)."""
    out: list[tuple[str, Variant]] = []
    for s in (0.5, 0.75, 1.0, 1.5, 2.0):
        out.append(("slope", Variant(slope=s)))
        out.append(("slope|cost=1%", Variant(slope=s, cost=0.01)))
        out.append(("slope|hurdle=2%", Variant(slope=s, hurdle=0.02)))
    for b in (-0.10, -0.05, 0.0, 0.05, 0.10):
        out.append(("bias", Variant(bias=b)))
    for n in (0.0, 0.05, 0.10, 0.20):
        out.append(("noise", Variant(noise=n)))
    for c in (0.0, 0.005, 0.01, 0.02):
        out.append(("cost", Variant(cost=c)))
    for h in (0.0, 0.01, 0.02):
        out.append(("hurdle", Variant(hurdle=h)))
    return out


def baseline_for(v: Variant) -> Variant:
    """The calibrated, noise-free variant with the same cost and hurdle: the pairing partner."""
    return Variant(cost=v.cost, hurdle=v.hurdle)


def closed_form(env: Env, v: Variant) -> dict:
    """Noise-free selection cut and expected net value per event, p ~ U[p_low, p_high]."""
    a, b_ = env.up + env.down, env.down + v.cost
    b = (env.down + v.cost + v.hurdle) / a
    pt = 0.5 + (b - 0.5 - v.bias) / v.slope

    def value(lo: float) -> float:
        lo = min(max(lo, env.p_low), env.p_high)
        hi = env.p_high
        # integral of (a p - b_) over [lo, hi], divided by the range
        return (a * (hi**2 - lo**2) / 2 - b_ * (hi - lo)) / (env.p_high - env.p_low)

    return {
        "p_cut_stated_rule": pt,
        "p_cut_correct": b,
        "value_per_event": value(pt),
        "value_correct": value(b),
    }


def ece(stated: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    edges = np.linspace(0, 1, bins + 1)
    k = np.clip(np.digitize(stated, edges) - 1, 0, bins - 1)
    tot = 0.0
    for i in range(bins):
        m = k == i
        if m.any():
            tot += m.mean() * abs(stated[m].mean() - y[m].mean())
    return float(tot)


def cmd_events(a) -> None:
    rows = []
    for e_i, env in enumerate(ENVS):
        rng = np.random.default_rng([a.seed, e_i])
        u_p, u_y, z = rng.random(a.n), rng.random(a.n), rng.standard_normal(a.n)
        p = env.p_low + (env.p_high - env.p_low) * u_p
        y = (u_y < p).astype(float)
        payoff = np.where(y > 0, env.up, -env.down)
        cache: dict[Variant, np.ndarray] = {}

        def select(v: Variant, p=p, z=z, env=env, cache=cache) -> tuple[np.ndarray, np.ndarray]:
            ps = np.clip(0.5 + v.slope * (p - 0.5) + v.bias + v.noise * z, 0.01, 0.99)
            if v not in cache:
                cache[v] = ps * env.up - (1 - ps) * env.down - v.cost > v.hurdle
            return cache[v], ps

        for sweep, v in sweeps():
            sel, ps = select(v)
            base, _ = select(baseline_for(v))
            true_net = p * env.up - (1 - p) * env.down - v.cost
            real_net = payoff - v.cost
            prof = true_net > 0
            n_sel = int(sel.sum())
            d_real = (sel.astype(float) - base) * real_net  # paired, event by event
            d_true = (sel.astype(float) - base) * true_net
            slope_fit = float(np.polyfit(ps, y, 1)[0]) if np.ptp(ps) > 0 else float("nan")
            r = {
                "env": env.name,
                "sweep": sweep,
                **v.__dict__,
                "n_events": a.n,
                "brier": float(np.mean((ps - y) ** 2)),
                "brier_true_p": float(np.mean((p - y) ** 2)),
                "calibration_slope": slope_fit,
                "ece": ece(ps, y),
                "select_rate": n_sel / a.n,
                "changed_vs_calibrated": float((sel != base).mean()),
                "false_discovery_rate": float((sel & ~prof).mean()),
                "fdp_among_selected": float((sel & ~prof).sum() / n_sel) if n_sel else float("nan"),
                "missed_profitable_rate": float((~sel & prof).mean()),
                "true_ev_selected_mean": float(true_net[sel].mean()) if n_sel else float("nan"),
                "true_ev_per_event": float((true_net * sel).mean()),
                "realized_per_event": float((real_net * sel).mean()),
                "realized_per_event_se": float((real_net * sel).std(ddof=1) / math.sqrt(a.n)),
                "paired_true_ev_diff": float(d_true.mean()),
                "paired_realized_diff": float(d_real.mean()),
                "paired_realized_diff_se": float(d_real.std(ddof=1) / math.sqrt(a.n)),
            }
            if v.noise == 0:
                cf = closed_form(env, v)
                r["closed_form"] = cf
                r["closed_form_abs_error"] = abs(cf["value_per_event"] - r["true_ev_per_event"])
            rows.append(r)
            print(
                f"{env.name:17s} {sweep:16s} {v.label():52s} sel {r['select_rate']:.3f} "
                f"chg {r['changed_vs_calibrated']:.3f} FD {r['false_discovery_rate']:.3f} "
                f"miss {r['missed_profitable_rate']:.3f} EV/evt {r['true_ev_per_event'] * 1e4:7.1f}bp "
                f"dEV {r['paired_true_ev_diff'] * 1e4:+6.1f}bp"
            )
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {
        "seed": a.seed,
        "n_events": a.n,
        "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    (OUT / "event_calibration_events.json").write_text(json.dumps({"meta": meta, "rows": rows}, indent=1))


def cmd_portfolio(a) -> None:
    from pts.portfolio.harness import (
        Cash,
        EqualWeight,
        EventSpec,
        ExecutionSpec,
        ExperimentConfig,
        MarketSpec,
        StatedEventEW,
        run_experiment,
    )

    ex = ExecutionSpec(cost_bps=5.0, rebalance_every=1, warmup=63)
    variants = {
        "calibrated": {},
        "slope_0.6": {"stated_slope": 0.6},
        "slope_1.5": {"stated_slope": 1.5},
        "bias_+0.05": {"stated_bias": 0.05},
        "bias_-0.05": {"stated_bias": -0.05},
        "noise_0.10": {"stated_noise": 0.10},
    }
    out: dict = {"meta": {"paths": a.paths, "seed": a.seed, "cost_bps_one_way": 5.0, "weight_each": 0.25}}
    for env in ENVS:
        per: dict = {}
        res_env: dict = {}
        for name, kw in variants.items():
            ev = EventSpec(per_year=6, p_low=env.p_low, p_high=env.p_high, up=env.up, down=env.down, **kw)
            m = MarketSpec(n_assets=5, n_days=504, cash_rate=0.02, events=ev)
            cfg = ExperimentConfig(f"evcal_{env.name}_{name}", m, ex, n_paths=a.paths, seed=a.seed)
            pols = [StatedEventEW(weight_each=0.25)]
            if name == "calibrated":
                pols = [Cash(), EqualWeight(), *pols]
            t = time.perf_counter()
            res = run_experiment(cfg, pols, references=())
            pp = res.per_path
            per[name] = pp[pp.policy == "stated_event"].set_index("path")
            s = res.summary["stated_event"]
            res_env[name] = {
                "experiment_id": cfg.experiment_id,
                "growth": s["ann_log_growth"]["mean"],
                "growth_se": s["ann_log_growth"]["se"],
                "p_ruin": s["ruin"]["p_ruin"],
                "max_drawdown": s["max_drawdown"]["mean"],
                "mean_gross": s["mean_gross"]["mean"],
                "sel_precision": s["sel_precision"].get("mean"),
                "sel_true_edge_selected": s["sel_true_edge_selected"].get("mean"),
                "cost_drag": s["cost_drag_ann"]["mean"],
                "seconds": time.perf_counter() - t,
            }
            if name == "calibrated":
                for ref in ("cash", "equal_weight"):
                    res_env[f"_{ref}"] = {
                        "growth": res.summary[ref]["ann_log_growth"]["mean"],
                        "growth_se": res.summary[ref]["ann_log_growth"]["se"],
                    }
            print(f"{env.name} {name}: {res_env[name]}")
        base = per["calibrated"]
        for name in variants:
            if name == "calibrated":
                continue
            d = (per[name]["ann_log_growth"] - base["ann_log_growth"]).to_numpy()
            dd = (per[name]["max_drawdown"] - base["max_drawdown"]).to_numpy()
            ok = np.isfinite(d)
            res_env[name]["paired_growth_vs_calibrated"] = float(d[ok].mean())
            res_env[name]["paired_growth_vs_calibrated_se"] = float(d[ok].std(ddof=1) / math.sqrt(ok.sum()))
            res_env[name]["paired_max_dd_vs_calibrated"] = float(dd[ok].mean())
            res_env[name]["paths_identical_to_calibrated"] = int((np.abs(d) < 1e-12).sum())
        out[env.name] = res_env
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "event_calibration_portfolio.json").write_text(json.dumps(out, indent=1))


def cmd_plot(a) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    rows = json.loads((OUT / "event_calibration_events.json").read_text())["rows"]
    ink, muted, grid = "#1f2328", "#59636e", "#d1d9e0"
    colors = {"slope": "#2a6fdb", "slope|cost=1%": "#d9822b", "slope|hurdle=2%": "#18a058"}
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8), sharey=False)
    for ax, env in zip(axes, [e.name for e in ENVS], strict=True):
        for sweep, col in colors.items():
            r = [x for x in rows if x["env"] == env and x["sweep"] == sweep]
            ax.plot(
                [x["slope"] for x in r],
                [x["paired_true_ev_diff"] * 1e4 for x in r],
                marker="o",
                ms=5,
                lw=2,
                color=col,
                label=sweep.replace("slope|", "with ").replace("slope", "no cost, no hurdle"),
            )
        ax.axhline(0, color=muted, lw=1)
        ax.axvline(1, color=grid, lw=1)
        ax.set_title(env.replace("_", " "), color=ink, fontsize=11)
        ax.set_xlabel("calibration slope of stated p (1 = calibrated)", color=muted)
        ax.grid(axis="y", color=grid, lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0].set_ylabel("change in true EV per event vs calibrated (bp)", color=muted)
    axes[0].legend(frameon=False, fontsize=8, loc="lower left")
    fig.suptitle("Fixed-size event rule: when does a miscalibrated slope change selection?", color=ink)
    fig.tight_layout()
    fig.savefig(OUT / "event_calibration_slope.png", dpi=130)
    print("wrote", OUT / "event_calibration_slope.png")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("events")
    e.add_argument("--n", type=int, default=400_000)
    e.add_argument("--seed", type=int, default=20261224)
    p = sub.add_parser("portfolio")
    p.add_argument("--paths", type=int, default=300)
    p.add_argument("--seed", type=int, default=20261224)
    sub.add_parser("plot")
    a = ap.parse_args()
    {"events": cmd_events, "portfolio": cmd_portfolio, "plot": cmd_plot}[a.cmd](a)


if __name__ == "__main__":
    main()
