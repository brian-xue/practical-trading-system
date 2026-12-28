"""Phase 4 Experiment 4: figures from the stored results (nothing is re-simulated).

Writes PNG files to docs/phase4/exp4/figures/:
  lump_vs_dca.png         distributions of lump sum vs scheduled deployment (A1 and A2, 5 years)
  dip_waiting.png         cost of waiting for a 5-20% dip, chance it comes, price actually paid
  deployment_duration.png deployment length vs mean outcome and downside, three premium levels
  tactical_cash.png       tactical cash reserve 0-30%: mean cost and change in the 5th percentile
  contribution_ratio.png  annual contribution / portfolio size vs drift control without selling
  information.png         forecast quality needed before conditional deployment pays
  trajectories.png        account wealth on three paths with identical deposits
  confirmation.png        the 18 frozen confirmation estimates with simultaneous intervals

    uv run --frozen python scripts/p4e4_figures.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / os.environ.get("P4E4_RESULTS", "docs/phase4/exp4/results_v2")
FIG = ROOT / "docs/phase4/exp4/figures"
S = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]  # validated default slots
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
POS, NEG, NEU = "#008a17", "#ec4647", "#9c9c9c"

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.edgecolor": INK2,
        "axes.labelcolor": INK,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "lines.linewidth": 2,
        "legend.frameon": False,
    }
)


def load(name):
    return json.loads((RES / name).read_text())


def save(fig, name):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / name, dpi=160, bbox_inches="tight")
    plt.close(fig)


# ----------------------------------------------------------------------------- 1


def lump_vs_dca():
    d = load("mech_dist.json")
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.6))
    ax = axes[0]
    blk = d["A1_iid_pos_lump_5y"]
    e = np.array(blk["edges_d_log"])
    mid = 100 * (e[:-1] + e[1:]) / 2
    for k, c, lab in (
        ("sched3", S[0], "Over 3 months"),
        ("sched12", S[1], "Over 12 months"),
        ("sched24", S[2], "Over 24 months"),
    ):
        h = np.array(blk[k]["hist_d_log"], float)
        ax.plot(mid, h / h.sum() / (mid[1] - mid[0]), color=c, label=lab)
    ax.axvline(0, color=INK2, lw=1)
    ax.set_xlabel("Terminal wealth vs investing at once (log %)")
    ax.set_ylabel("Density")
    ax.set_title("A1, 5% premium: gap to investing at once\n$100k over 5 years", fontsize=8)
    ax.legend(fontsize=8)
    for ax, key, title in (
        (axes[1], "A1_iid_pos_lump_5y", "A1, 5% premium"),
        (axes[2], "A2_iid_zero_lump_5y", "A2, zero premium"),
    ):
        blk = d[key]
        pols = [
            ("immediate", "At once"),
            ("sched3", "3 mo"),
            ("sched6", "6 mo"),
            ("sched12", "12 mo"),
            ("sched24", "24 mo"),
        ]
        for i, (k, _lab) in enumerate(pols):
            q = blk[k]["q_liq_over_contrib"]
            ax.plot([i, i], [q["0.05"], q["0.95"]], color=S[0], lw=2, solid_capstyle="round")
            ax.plot([i, i], [q["0.25"], q["0.75"]], color=S[0], lw=7, solid_capstyle="round")
            ax.plot(i, q["0.5"], "o", color="white", ms=4, zorder=3)
            ax.plot(i, blk[k]["mean_liq_over_contrib"], "D", color=S[1], ms=5, zorder=4)
        ax.set_xticks(range(len(pols)), [p[1] for p in pols])
        ax.set_ylabel("Terminal wealth / $100k")
        ax.set_title(
            f"{title}: terminal wealth\n5-95% (thin), 25-75% (thick), median (dot), mean (diamond)",
            fontsize=8,
        )
        ax.grid(axis="x", visible=False)
    save(fig, "lump_vs_dca.png")


# ----------------------------------------------------------------------------- 2


def dip_waiting():
    d = load("explore_dip.json")
    envs = [
        ("A1_iid_pos", "A1, 5% premium", S[0]),
        ("A5_high_vol", "A5, high volatility", S[1]),
        ("MR2_fast", "MR2, fast reversion", S[2]),
    ]
    sizes = (5, 10, 15, 20)
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.3))
    for key, lab, c in envs:
        y = [100 * d[key][f"dip{s}_start"]["vs_immediate"]["d_log"] for s in sizes]
        ym = [100 * d[key][f"dip{s}_start_mw12"]["vs_immediate"]["d_log"] for s in sizes]
        axes[0].plot(sizes, y, "o-", color=c, label=lab)
        axes[0].plot(sizes, ym, "o--", color=c, lw=1.2, ms=3)
        p = [d[key][f"dip{s}_start"]["dip_diag"]["p_arrive"] for s in sizes]
        axes[1].plot(sizes, p, "o-", color=c, label=lab)
        pp = [d[key][f"dip{s}_peak"]["dip_diag"]["price_paid_rel_today_mean"] for s in sizes]
        axes[2].plot(sizes, pp, "o-", color=c, label=lab)
    axes[0].axhline(0, color=INK2, lw=1)
    axes[0].set_title(
        "Gap to investing at once (solid: wait forever;\ndashed: invest after 12 months anyway)", fontsize=8
    )
    axes[0].set_ylabel("Terminal wealth, log %")
    axes[1].set_title("Chance the dip (from today's price) comes\nwithin 5 years", fontsize=8)
    axes[1].set_ylim(0, 1.02)
    axes[2].axhline(1, color=INK2, lw=1)
    axes[2].set_title("Price paid / today's price when the dip is\nmeasured from the next high", fontsize=8)
    for ax in axes:
        ax.set_xlabel("Dip size waited for (%)")
        ax.set_xticks(sizes)
    axes[0].legend(fontsize=7)
    save(fig, "dip_waiting.png")


# ----------------------------------------------------------------------------- 3


def deployment_duration():
    d = load("explore_delay.json")
    months = (0, 3, 6, 12, 24)
    keys = ("immediate", "sched3", "sched6", "sched12", "sched24")
    envs = [
        ("A1_iid_pos_5y", "5% premium", S[0]),
        ("A2_iid_zero_5y", "zero premium", S[1]),
        ("A3_iid_neg_5y", "-3% premium", S[2]),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.3))
    for key, lab, c in envs:
        blk = d[key]
        dl = [0.0] + [100 * blk[k]["vs_immediate"]["d_log"] for k in keys[1:]]
        se = [0.0] + [100 * 1.96 * blk[k]["vs_immediate"]["se"] for k in keys[1:]]
        axes[0].errorbar(months, dl, yerr=se, fmt="o-", color=c, label=lab, capsize=2)
        axes[1].plot(months, [blk[k]["summary"]["q05"] for k in keys], "o-", color=c, label=lab)
        axes[2].plot(months, [100 * blk[k]["summary"]["nav_maxdd"] for k in keys], "o-", color=c, label=lab)
    axes[0].axhline(0, color=INK2, lw=1)
    axes[0].set_ylabel("Mean gap to lump sum, log % (95% CI)")
    axes[1].set_ylabel("5th percentile of terminal wealth / $100k")
    axes[2].set_ylabel("Mean maximum drawdown of unit value (%)")
    for ax in axes:
        ax.set_xlabel("Months over which $100k is invested")
        ax.set_xticks(months)
    axes[0].legend(fontsize=8)
    fig.suptitle("Spreading a lump sum: mean cost, lower tail and drawdown (5 years)", fontsize=9)
    save(fig, "deployment_duration.png")


# ----------------------------------------------------------------------------- 4


def tactical_cash():
    d = load("explore_reserve.json")
    rs = (0, 5, 10, 20, 30)
    envs = [
        ("A1_iid_pos_B_1k", "A1, 5% premium", S[0]),
        ("A7_hidden_regimes_B_1k", "A7, hidden regimes", S[1]),
        ("MR2_fast_B_1k", "MR2, fast reversion", S[2]),
        ("A2_iid_zero_B_1k", "A2, zero premium", S[3]),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.3))
    for key, lab, c in envs:
        blk = d[key]
        g = lambda f, r, blk=blk: 0.0 if r == 0 else blk[f"tactical{r}"]["vs_immediate"][f]  # noqa: E731
        axes[0].plot(rs, [100 * g("d_log", r) for r in rs], "o-", color=c, label=lab)
        axes[1].plot(rs, [100 * g("d_q05", r) for r in rs], "o-", color=c, label=lab)
        axes[2].plot(rs, [-100 * g("d_nav_maxdd", r) for r in rs], "o-", color=c, label=lab)
    axes[0].set_ylabel("Mean gap to investing at once, log %")
    axes[1].set_ylabel("Change in 5th percentile, % of deposits")
    axes[2].set_ylabel("Reduction in mean max drawdown, points")
    for ax in axes:
        ax.axhline(0, color=INK2, lw=1)
        ax.set_xlabel("Tactical reserve (% of account)")
        ax.set_xticks(rs)
    axes[0].legend(fontsize=7)
    fig.suptitle("A cash reserve for buying dips, $1,000 a month for 10 years", fontsize=9)
    save(fig, "tactical_cash.png")


# ----------------------------------------------------------------------------- 5


def contribution_ratio():
    d = load("explore_rebal.json")
    Hs = (12000, 40000, 120000, 400000, 1200000)
    ratio = [12000 / H for H in Hs]
    pols = [
        ("buyhold", "Never rebalance", NEU),
        ("contrib_waterfill", "Contributions only", S[0]),
        ("contrib_first_band5", "Contributions, sell past 5%", S[1]),
        ("monthly", "Monthly full rebalance", S[2]),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.3))
    for k, lab, c in pols:
        te = [100 * d[f"M1_four_asset_H{H}"][k]["summary"]["te_cov"] for H in Hs]
        sold = [100 * d[f"M1_four_asset_H{H}"][k]["summary"]["sold_over_contrib"] for H in Hs]
        cost = [1e4 * d[f"M1_four_asset_H{H}"][k]["summary"]["costs_over_contrib"] for H in Hs]
        axes[0].plot(ratio, te, "o-", color=c, label=lab)
        axes[1].plot(ratio, sold, "o-", color=c, label=lab)
        axes[2].plot(ratio, cost, "o-", color=c, label=lab)
    axes[0].set_ylabel("Mean tracking error to target (% a year)")
    axes[1].set_ylabel("Sold over 10 years, % of deposits")
    axes[2].set_ylabel("Trading costs, bp of deposits")
    for ax in axes:
        ax.set_xscale("log")
        ax.set_xlabel("Starting annual contribution / portfolio")
        ax.set_xticks(ratio, ["1", "0.3", "0.1", "0.03", "0.01"])
    axes[0].legend(fontsize=7)
    fig.suptitle("Four-asset portfolio, $1,000 a month: how far contributions alone hold the mix", fontsize=9)
    save(fig, "contribution_ratio.png")


# ----------------------------------------------------------------------------- 6


def information():
    d = load("explore_info.json")
    c = load("confirm.json")
    acc = (0.5, 0.52, 0.55, 0.6, 0.7)
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.3))
    ax = axes[0]
    for fk, lab, col in (("monthly", "$1k a month", S[0]), ("lump", "$100k lump sum", S[1])):
        y = [100 * d[f"A7_{fk}_acc{a}"]["gate_signal"]["vs_immediate"]["d_log"] for a in acc]
        ax.plot(acc, y, "o-", color=col, label=f"Exploration, {lab}")
    for hid in ("H8a", "H8c", "H8b"):
        h = c[hid]
        a = {"H8a": 0.5, "H8c": 0.55, "H8b": 0.6}[hid]
        v = h["verdict"]
        ax.errorbar(
            a,
            100 * h["paired"]["d_log"],
            yerr=[[100 * (h["paired"]["d_log"] - v["lo"])], [100 * (v["hi"] - h["paired"]["d_log"])]],
            fmt="s",
            color=INK,
            capsize=3,
            ms=4,
        )
    ax.axhspan(-0.5, 0.5, color=GRID, zorder=0)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xlabel("Daily accuracy of the regime signal (0.5 = no skill)")
    ax.set_ylabel("Gap to investing at once, log %")
    ax.set_title(
        "Hidden regimes: gate on a noisy signal\n(squares: confirmation, simultaneous 95%;"
        " band: ±0.5% margin)",
        fontsize=8,
    )
    ax.legend(fontsize=7)
    ax = axes[1]
    noise = (0.0, 0.5, 1.0, 2.0, 5.0)
    for env, lab, col in (
        ("MR1_slow", "MR1, slow reversion", S[0]),
        ("MR2_fast", "MR2, fast reversion", S[2]),
    ):
        y = [
            100 * d[f"{env}_monthly_value_noise{n}"]["gate_value_signal"]["vs_immediate"]["d_log"]
            for n in noise
        ]
        ax.plot(noise, y, "o-", color=col, label=lab)
    ax.axhspan(-0.5, 0.5, color=GRID, zorder=0)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xlabel("Noise in the value estimate (x deviation SD)")
    ax.set_title("Mean reversion: gate on a noisy value estimate,\n$1k a month", fontsize=8)
    ax.legend(fontsize=7)
    save(fig, "information.png")


# ----------------------------------------------------------------------------- 7


def trajectories():
    d = load("mech_traj.json")
    rows = [
        (
            "A1_iid_pos_monthly_1k_10y",
            "A1, $1k a month",
            [
                ("immediate", "Invest at once", S[0]),
                ("tactical10", "10% dip reserve", S[1]),
                ("buffer10", "10% permanent cash", S[2]),
            ],
        ),
        (
            "C2_early_crash_slow_monthly_1k_10y",
            "C2, early crash, slow recovery",
            [
                ("immediate", "Invest at once", S[0]),
                ("tactical10", "10% dip reserve", S[1]),
                ("buffer10", "10% permanent cash", S[2]),
            ],
        ),
        (
            "A1_iid_pos_lump_100k_5y",
            "A1, $100k lump sum",
            [
                ("immediate", "Invest at once", S[0]),
                ("sched12", "Over 12 months", S[1]),
                ("dip10_start", "Wait for a 10% dip", S[2]),
            ],
        ),
    ]
    fig, axes = plt.subplots(3, 3, figsize=(12.5, 8.2))
    for r, (key, title, pols) in enumerate(rows):
        blk = d[key]
        cc = np.array(blk["cum_contrib"]) / 1000
        m = np.arange(len(cc)) / 12
        for j, lab in enumerate(("p10", "p50", "p90")):
            ax = axes[r, j]
            ax.plot(m, cc, color=NEU, lw=1.2, ls="--", label="Deposits to date")
            for k, name, col in pols:
                ax.plot(m, np.array(blk["paths"][lab][k]) / 1000, color=col, lw=1.4, label=name)
            ax.set_title(f"{title}: path at the {lab[1:]}th percentile", fontsize=8)
            if j == 0:
                ax.set_ylabel("Account wealth ($ thousands)")
            if r == 2:
                ax.set_xlabel("Years")
        axes[r, 2].legend(fontsize=7, loc="upper left", bbox_to_anchor=(1.02, 1.0))
    fig.tight_layout()
    save(fig, "trajectories.png")


# ----------------------------------------------------------------------------- 8


def confirmation():
    c = load("confirm.json")
    ids = [k for k in c if isinstance(c[k], dict) and "verdict" in c[k]]
    fig, ax = plt.subplots(figsize=(7.5, 5.8))
    col = {"Better": POS, "Worse": NEG, "Equivalent": S[0], "Inconclusive": NEU}
    for i, k in enumerate(ids):
        h = c[k]
        v = h["verdict"]
        y = len(ids) - 1 - i
        ax.plot([100 * v["lo"], 100 * v["hi"]], [y, y], color=col[v["verdict"]], lw=3, solid_capstyle="round")
        ax.plot(100 * h["paired"]["d_log"], y, "o", color="white", mec=col[v["verdict"]], ms=4)
        ax.text(1.6, y, f"{v['verdict']} (pred. {v['prediction']})", va="center", fontsize=7, color=INK2)
    ax.axvspan(-0.5, 0.5, color=GRID, zorder=0)
    ax.axvline(0, color=INK2, lw=1)
    ax.set_yticks(range(len(ids)), list(reversed(ids)))
    ax.set_xlim(-9.5, 4.5)
    ax.set_xlabel("Terminal wealth vs benchmark, log % (simultaneous 95% interval; band = ±0.5% margin)")
    ax.grid(axis="y", visible=False)
    save(fig, "confirmation.png")


def main():
    for f in (
        lump_vs_dca,
        dip_waiting,
        deployment_duration,
        tactical_cash,
        contribution_ratio,
        information,
        trajectories,
        confirmation,
    ):
        f()
        print("wrote", f.__name__)


if __name__ == "__main__":
    main()
