"""Phase 4 Experiment 3: turn the mechanism outputs (results/mech_*.json) into Markdown tables.

Writes docs/phase4/exp3/MECHANISM_TABLES.md. Every number is read from the JSON files; nothing
is recomputed. Differences in annualized mean log growth are shown in percentage points a year
(pp), with the paired standard error where the file has one.

    uv run --frozen python scripts/p4e3_tables.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/phase4/exp3/results"
OUT = ROOT / "docs/phase4/exp3/MECHANISM_TABLES.md"


def load(name):
    return json.loads((RES / f"mech_{name}.json").read_text())


def pp(x, nd=2):
    return "n/a" if x is None else f"{100 * x:+.{nd}f}"


def tbl(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def order_section():
    d = load("order")
    r = d["result"]
    pols = ["BH", "CM60_monthly", "DIP_peak_dollar", "GRID_geo_fixed", "CORE70_grid", "DEV_linear"]
    rows = []
    for k, v in r.items():
        if k == "shuffle_spread":
            continue
        rows.append([k] + [f"{v[p]['mean_W']:.3f}" for p in pols])
    s = r["shuffle_spread"]
    rows.append(
        ["SD across 10 shuffles of the same returns"] + [f"{s[p]['sd_within_multiset']:.3f}" for p in pols]
    )
    real = []
    for k in ("rally_then_late_crash", "alternating", "clustered_runs", "other_returns_steady_down_40pct"):
        v = r[k]
        real.append([k] + [f"{v[p]['realized']:+.2f} / {v[p]['unrealized']:+.2f}" for p in pols[1:]])
    return (
        "## 6.1 Same terminal price, different paths\n\n"
        f"Seed {d['seed']}. Every path starts and ends at the same price (buy-and-hold wealth 1.000), "
        "except the four `other_returns_*` rows, which use different returns and say so. The first "
        "six rows reorder one multiset of returns. Wealth is terminal wealth over starting wealth, "
        "after costs and with 2% cash interest on idle cash.\n\n"
        + tbl(["path", *pols], rows)
        + "\n\nRealized trading P&L / unrealized inventory P&L at the end, as a fraction of starting "
        "capital:\n\n" + tbl(["path", *pols[1:]], real) + "\n"
    )


def volpred_section():
    d = load("volpred")
    pols = ["DEV_linear", "GRID_geo_fixed", "DIP_peak_dollar", "CORE70_grid", "CM60_monthly"]
    rows = []
    for c in d["result"]:
        rows.append(
            [f"{c['sig']:.2f}", f"{c['mu']:.2f}", c["pred"]]
            + [f"{pp(c[p]['cost5bp']['d_lg'])} ({pp(c[p]['cost20bp']['d_lg'])})" for p in pols]
        )
    return (
        "## 6.2 Volatility versus predictability\n\n"
        f"Seed {d['seed']}, calibration seed {d['seed_cal']}. Each cell is the policy minus its "
        "exposure-matched constant mix (EM), mean log growth in pp a year, at 5 bp one-way cost "
        "(20 bp in brackets). `sig` sets the size of the price shocks, `mu` the excess drift. "
        "Structure: none (IID returns); weak or strong mean reversion of the log price around a "
        "fair value that is itself a random walk (half-life 120 or 20 sessions); momentum (a hidden "
        "drift that persists, AR coefficient 0.995 a session, which makes returns positively "
        "autocorrelated). Realized buy-and-hold volatility per cell is in results/mech_volpred.json.\n\n"
        + tbl(["sig", "mu", "structure", *pols], rows)
        + "\n"
    )


def freq_section():
    d = load("freq")
    rows = []
    for env, v in d["result"].items():
        for p, r in v.items():
            be = r["breakeven_one_way_bp"]
            rows.append(
                [
                    env,
                    p,
                    pp(r["gross_vs_em"]),
                    pp(r["net5_vs_em"]),
                    pp(r["net20_vs_em"]),
                    "none" if be is None or be < 0 else f"{be:.0f}",
                    f"{r['turnover']:.2f}",
                    f"{r['fills_per_year']:.0f}",
                ]
            )
    return (
        "## 6.3 Trading frequency\n\n"
        f"Seed {d['seed']}. Gross and net (5 and 20 bp one-way) difference to the exposure-matched "
        "mix in pp a year; break-even one-way cost in bp (none: negative even before costs); "
        "turnover is one-way traded value over wealth per year.\n\n"
        + tbl(
            ["market", "policy", "gross", "net 5 bp", "net 20 bp", "break-even bp", "turnover", "fills/yr"],
            rows,
        )
        + "\n"
    )


def capital_section():
    d = load("capital")
    r = d["result"]
    rows = []
    for c in r["cells"]:
        for p, v in c.items():
            if not isinstance(v, dict):
                continue
            yrs = v["median_years_to_cash_out"]
            rows.append(
                [
                    c["env"],
                    f"{int(c['capital']):,}",
                    "whole" if c["integer"] else "fractional",
                    f"{c['fee_min']:.0f}",
                    p,
                    f"{100 * v['lg']:.2f}",
                    pp(v["lg_minus_fractional_nofee"]),
                    f"{v['p_cash_exhausted']:.2f}",
                    "never" if yrs is None else f"{yrs:.1f}",
                ]
            )
    dd = r["price_drawdowns"]
    rows2 = [
        [
            k,
            f"{v['q50']:.0%}",
            f"{v['q90']:.0%}",
            f"{v['q95']:.0%}",
            f"{v['q99']:.0%}",
            f"{v['p_below_5x5pct_grid']:.2f}",
        ]
        for k, v in dd.items()
    ]
    return (
        "## 6.4 Finite capital\n\n"
        f"Seed {d['seed']}. `lg` is mean log growth in % a year; the next column is the change from "
        "fractional shares without a minimum fee at the same capital; `p cash out` is the share of "
        "paths where cash fell below 1% of wealth at least once; `years` is the median time to that "
        "point among those paths. Minimum fee in dollars per order. With whole shares a grid unit "
        "cannot be smaller than one share: at $1,000 and a $100 start price the intended unit of "
        "$30 (grid weight 30% over 10 units) becomes one share, about $100, so the grid holds 3.3 "
        "times its intended inventory, starts almost fully invested and runs out of cash. That, not"
        " an accounting error, is what the $1,000 cash-out rates for the grids show.\n\n"
        + tbl(
            [
                "market",
                "capital $",
                "shares",
                "min fee",
                "policy",
                "lg %",
                "vs fractional",
                "p cash out",
                "years",
            ],
            rows,
        )
        + "\n\nMaximum price drawdown over the 10-year horizon (quantiles across paths) and the share of "
        "paths that fall below the bottom of a five-level grid with 5% spacing (about 23% under the "
        "start):\n\n" + tbl(["market", "q50", "q90", "q95", "q99", "p below grid"], rows2) + "\n"
    )


def impair_section():
    d = load("impair")
    r = d["result"]
    rows = []
    for row in r["rows"]:
        for p, v in row.items():
            if p == "L":
                continue
            y = v["years_of_excess_lost"]
            rows.append(
                [
                    f"{row['L']:.0%}",
                    p,
                    pp(v["pre_break_excess_per_year"]),
                    pp(v["excess_change_at_break"]),
                    "n/a" if y is None else f"{-y:.1f}",
                    pp(v["final_d_lg_vs_em"]),
                ]
            )
    be = r["breakeven_break_probability_over_10y"]
    rows2 = [
        [p]
        + [
            ("not reached" if v[k] is None else (">1" if v[k] > 1 else f"{v[k]:.2f}"))
            for k in ("0.2", "0.4", "0.6", "0.8")
        ]
        for p, v in be.items()
    ]
    return (
        "## 6.5 Inventory impairment\n\n"
        f"Seed {d['seed']}. Mean-reverting market around a growing fair value (fair value a random "
        "walk with 12% volatility, 6% excess drift, deviation half-life 60 sessions, innovation "
        "volatility x_vol 20%, stationary SD 8.3%) with one permanent repricing of size L at 70% "
        "of the path, about 6.7 years into the 10-year horizon, falling over 5 sessions and never "
        "recovering. The benchmark is "
        "the mix matched to the policy's exposure in the market without a break. `pre-break / yr` "
        "is the mean log excess over that mix accumulated per year before the break (pp); `at "
        "break` is the change in log excess from the month before the break to three months after "
        "(pp); `years lost` is that change divided by the pre-break rate (positive: years of "
        "accumulated excess removed, negative: the break added to the excess); `final` is the "
        "10-year mean log-growth difference in pp a year. A `years lost` above 6.7 means the break "
        "removed more than all the excess accumulated before it; it is a ratio of two means, not a "
        "count of calendar years.\n\n"
        + tbl(["L", "policy", "pre-break / yr", "at break", "years lost", "final pp/yr"], rows)
        + "\n\nBreak probability over the 10 years at which the expected excess terminal wealth over "
        "the mix reaches zero, mixing the no-break and the certain-break worlds linearly (above 1: "
        "even a certain break leaves the policy ahead in expected wealth; not reached: the policy "
        "was not ahead even without a break):\n\n"
        + tbl(["policy", "L 20%", "L 40%", "L 60%", "L 80%"], rows2)
        + "\n"
    )


def estim_section():
    d = load("estim")
    r = d["result"]
    pols = list(next(iter(r.values())).keys())
    rows = [[env] + [pp(v[p]["d_lg"]) for p in pols] for env, v in r.items()]
    return (
        "## 6.6 Estimation uncertainty\n\n"
        f"Seed {d['seed']}. Difference to the exposure-matched mix, pp a year. ORACLE rows know the "
        "true model and hidden fair value; `ORACLE_stale_params` keeps the parameters of the first "
        "regime; `KELLY_estimated` fits the model from past prices only; the DEV rows use a fair "
        "value estimated from past prices with the default, slow or fast moving average.\n\n"
        + tbl(["market", *pols], rows)
        + "\n"
    )


def invalid_section():
    d = load("invalid")
    r = d["result"]
    rows = []
    for env, v in r.items():
        cells = []
        for k in ("None", "0.25", "0.35", "0.45", "0.6"):
            x = v[k]
            cells.append(f"{pp(x['d_lg_vs_em_of_no_invalidation_rule'][0])} [{x['p_triggered']:.2f}]")
        rows.append(
            [
                env,
                *cells,
                f"{100 * v['no_gate']['lg']:.2f} -> {100 * v['trend_gate']['lg']:.2f}",
                f"{100 * v['grid_no_inval']['lg']:.2f} -> {100 * v['grid_inval10']['lg']:.2f}",
            ]
        )
    return (
        "## 7 Invalidation\n\n"
        f"Seed {d['seed']}. Dip buying (base 50%, tranches of 15% at 10, 20 and 30% under the peak) with no "
        "invalidation and with a rule that sells all tactical tranches once the price is 25, 35, 45 "
        "or 60% under its peak and buys none until it is back at the peak. "
        "Cells: difference to the exposure-matched mix of the no-rule policy, pp a year, and in "
        "brackets the share of paths where the rule fired. The last two columns are mean log growth "
        "in % a year without and with a trend gate on buying (no new tranche while the 252-session "
        "return is negative), and of a 5-level 5% grid without and with a rule that sells all "
        "units once the close is 10% under the lowest level, pauses 63 sessions and rebuilds the "
        "grid around the close.\n\n"
        + tbl(
            ["market", "no rule", "25%", "35%", "45%", "60%", "dip: trend gate", "grid: invalidation"], rows
        )
        + "\n"
    )


def bounds_section():
    d = load("bounds")
    r = d["result"]
    pols = [
        "DIP_peak_dollar",
        "DIP_fair_value",
        "GRID_geo_fixed",
        "CORE70_grid",
        "DEV_linear",
        "ORACLE_kelly",
    ]
    mr = sorted(r["mr_strength"], key=lambda c: (c["hl"] is None, c["hl"] or 0, c["x_vol"]))
    rows = [
        ["none" if c["hl"] is None else c["hl"], f"{c['x_vol']:.0%}"] + [pp(c[p]["d_lg"]) for p in pols]
        for c in mr
    ]
    fv = sorted(r["fundamental_vol"], key=lambda c: c["f_vol"])
    rows2 = [
        [f"{c['f_vol']:.0%}"]
        + [pp(c[p]["d_lg"]) for p in ("DIP_peak_dollar", "GRID_geo_fixed", "CORE70_grid", "DEV_linear")]
        for c in fv
    ]
    cs = sorted(r["cost_spacing"], key=lambda c: (c["spacing"], c["one_way_bp"]))
    rows3 = [
        [f"{c['spacing']:.0%}", f"{c['one_way_bp']:.0f}"]
        + [pp(c[p]["d_lg"]) for p in ("grid_limit", "grid_close", "dev_band")]
        for c in cs
    ]
    rows4 = []
    for c in r["core_vs_grid"]:
        for p, v in c.items():
            if p == "env":
                continue
            rows4.append(
                [
                    c["env"],
                    p,
                    pp(v["d_lg_vs_bh"][0]),
                    pp(v["d_lnEW_vs_bh"][0]),
                    f"{v['exp_mean']:.2f}",
                    f"{v['p_under_bh']:.2f}",
                    pp(v["vs_em"]["d_lg"]),
                ]
            )
    return (
        "## 10 Decision boundaries\n\n"
        f"Seed {d['seed']}. All cells: difference to the exposure-matched mix, pp a year, unless "
        "marked otherwise.\n\n"
        "### Mean-reversion strength: half-life (sessions) by innovation volatility x_vol\n\n"
        "Fair value a random walk with 12% volatility and 6% excess drift; `none` is no mean "
        "reversion. `dev vol` is the annualized innovation volatility x_vol of the AR(1) deviation, "
        "not its stationary SD, which is x_vol / sqrt(252 (1 - phi^2)) (for x_vol 20%: 3.5% at "
        "half-life 10, 19.2% at 320; corrected 2026-12-28, see BOUNDARIES_V2.md).\n\n"
        + tbl(["half-life", "dev vol", *pols], rows)
        + "\n\n### Stability of fair value: volatility of the fundamental random walk "
        "(half-life 60, innovation vol 20%, stationary SD 8.3%)\n\n"
        + tbl(["fundamental vol", "DIP_peak_dollar", "GRID_geo_fixed", "CORE70_grid", "DEV_linear"], rows2)
        + "\n\n### Cost by spacing (growing-value market B2)\n\n"
        + tbl(["spacing", "one-way bp", "limit grid", "close grid", "deviation band"], rows3)
        + "\n\n### Core plus tactical versus a full grid, against buy-and-hold\n\n"
        "`vs BH` columns are differences to buy-and-hold in mean log growth and in log of mean "
        "wealth (pp a year); `p under BH` is the share of paths that end below buy-and-hold.\n\n"
        + tbl(
            ["market", "policy", "lg vs BH", "ln E[W] vs BH", "mean exposure", "p under BH", "vs EM"], rows4
        )
        + "\n"
    )


def multi_section():
    d = load("multi")
    rows = []
    for c in d["result"]:
        cfg = c["cfg"]
        name = f"n={cfg['n']} rho={cfg['rho']} risky={cfg.get('total', 0.6):.0%}"
        if cfg.get("crisis"):
            name += " crisis"
        if cfg.get("rel_hl"):
            name += f" rel-MR hl={cfg['rel_hl']}"
        cells = []
        for k in ("const_monthly", "sleeve_rebalance_monthly", "threshold5", "relative_value"):
            v = c[k]["d_lg_vs_bh"]
            cells.append(f"{pp(v[0])} ± {100 * v[1]:.2f}")
        ex = c.get("no_rel_mr_same_common_shocks")
        rows.append(
            [name, f"{100 * c['buy_and_hold']['lg']:.2f}", *cells, pp(ex["relval_minus_bh"]) if ex else ""]
        )
    return (
        "## 11 Multiple assets\n\n"
        f"Seed {d['seed']}. 500 paths, 10 years, equal drift (6% excess) and 20% volatility for each "
        "asset, 5 bp proportional cost. Differences to buy-and-hold of the same assets in pp a year "
        "± paired SE. `risky 60%` holds 40% cash at the start; `risky 100%` holds no cash. "
        "`sleeve` equalizes weights inside the risky sleeve monthly but leaves the risky total to "
        "drift as buy-and-hold does. The last column repeats the relative-value rule on the same "
        "common shocks without relative mean reversion.\n\n"
        + tbl(
            [
                "configuration",
                "BH lg %",
                "constant monthly",
                "sleeve monthly",
                "threshold 5%",
                "relative value",
                "rel. value, no rel. MR",
            ],
            rows,
        )
        + "\n"
    )


def exec_section():
    d = load("exec")
    rows = []
    for env, v in d["result"].items():
        for p, r in v.items():
            rows.append(
                [env, p]
                + [
                    pp(r[k]["d_lg"]) if k in r else ""
                    for k in (
                        "conservative_pen25_steps8",
                        "conservative_pen10_steps8",
                        "conservative_pen0_steps8",
                        "path_pen10_steps8",
                        "path_pen10_steps64",
                        "path_pen0_steps64",
                    )
                ]
            )
    return (
        "## 8 Intraday execution bounds for limit-order grids\n\n"
        f"Seed {d['seed']}. Difference to the exposure-matched mix, pp a year. `conservative`: at "
        "most one fill per session, and only if the bar's range passes the limit by the penetration "
        "(25, 10 or 0 bp); `path`: a synthetic intraday path of 8 or 64 steps consistent with the "
        "bar, which allows several fills in a session. `GRID_geo_close` trades at the next open on "
        "close signals and is shown once.\n\n"
        + tbl(
            [
                "market",
                "policy",
                "cons. 25 bp",
                "cons. 10 bp (default)",
                "cons. 0 bp",
                "path 10 bp/8",
                "path 10 bp/64",
                "path 0 bp/64",
            ],
            rows,
        )
        + "\n"
    )


def traj_section():
    d = load("traj")
    rows = []
    for env, v in d["result"].items():
        for p, q in v.items():
            if p == "BH":
                continue
            rel = q["rel_to_bh"]
            rows.append(
                [
                    env,
                    p,
                    f"{min(rel):.2f}",
                    f"{sorted(rel)[len(rel) // 2]:.2f}",
                    f"{max(rel):.2f}",
                    f"{min(q['realized']):+.2f} to {max(q['realized']):+.2f}",
                    f"{min(q['unrealized']):+.2f} to {max(q['unrealized']):+.2f}",
                ]
            )
    return (
        "## Representative trajectories\n\n"
        f"Seed {d['seed']}. Six recorded paths per market. Terminal wealth relative to buy-and-hold "
        "on the same path (lowest, median, highest of six) and the range of realized and unrealized "
        "P&L as a fraction of starting capital. The full monthly series are in "
        "results/mech_traj.json and drawn in figures/.\n\n"
        + tbl(["market", "policy", "lowest", "median", "highest", "realized", "unrealized"], rows)
        + "\n"
    )


def main():
    parts = [
        "# Phase 4 Experiment 3: mechanism tables\n\n"
        "Generated by scripts/p4e3_tables.py from results/mech_*.json. Exploration and mechanism "
        "runs use seeds 31001-32002 and are not the frozen confirmation (see "
        "CONFIRMATION_RESULTS.md). Exposure-matched benchmarks are calibrated on a separate seed. "
        "Synthetic markets only.\n",
        order_section(),
        volpred_section(),
        freq_section(),
        capital_section(),
        impair_section(),
        estim_section(),
        invalid_section(),
        bounds_section(),
        multi_section(),
        exec_section(),
        traj_section(),
    ]
    OUT.write_text("\n".join(parts))
    print(f"wrote {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
