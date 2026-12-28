"""Phase 4 Experiment 3: figures from the stored results (nothing is re-simulated).

Writes PNG files to docs/phase4/exp3/figures/:
  mr_boundary.png      d vs matched constant mix over mean-reversion half-life and deviation size
  cost_spacing.png     d vs one-way cost for three spacings (growing-value market B2)
  trajectories.png     wealth relative to buy-and-hold on six paths in four markets
  confirmation.png     primary confirmation estimates with 95% intervals and the margin
  impairment.png       one permanent break: years of pre-break excess removed by its size

    uv run --frozen python scripts/p4e3_figures.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "docs/phase4/exp3/results"
FIG = ROOT / "docs/phase4/exp3/figures"
S = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]  # validated default slots
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"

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


def mr_boundary():
    r = load("mech_bounds.json")["result"]["mr_strength"]
    hls = sorted({c["hl"] for c in r if c["hl"] is not None})
    xv = sorted({c["x_vol"] for c in r})
    pols = [
        ("DEV_linear", "Deviation target"),
        ("DIP_peak_dollar", "Dip buying"),
        ("GRID_geo_fixed", "Fixed grid"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(10, 3.2), sharey=True)
    for ax, (p, title) in zip(axes, pols, strict=True):
        m = np.full((len(xv), len(hls)), np.nan)
        for c in r:
            if c["hl"] is None:
                continue
            m[xv.index(c["x_vol"]), hls.index(c["hl"])] = 100 * c[p]["d_lg"]
        lim = 3.0
        im = ax.imshow(m, cmap="RdBu", vmin=-lim, vmax=lim, aspect="auto", origin="lower")
        for i in range(len(xv)):
            for j in range(len(hls)):
                if not np.isnan(m[i, j]):
                    ax.text(
                        j,
                        i,
                        f"{m[i, j]:+.1f}",
                        ha="center",
                        va="center",
                        fontsize=7,
                        color=INK if abs(m[i, j]) < 2 else "white",
                    )
        ax.set_xticks(range(len(hls)), [str(h) for h in hls])
        ax.set_yticks(range(len(xv)), [f"{v:.0%}" for v in xv])
        ax.set_title(title, color=INK, fontsize=9)
        ax.set_xlabel("half-life of deviations (sessions)")
        ax.grid(False)
    axes[0].set_ylabel("size of deviations (annual vol)")
    cb = fig.colorbar(im, ax=axes, shrink=0.85, pad=0.02)
    cb.set_label("vs matched constant mix, pp a year (capped at ±3)")
    fig.suptitle(
        "Gain from trading depends on how fast and how far the price reverts (synthetic, 5 bp)",
        x=0.02,
        ha="left",
        fontsize=10,
        color=INK,
    )
    fig.savefig(FIG / "mr_boundary.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def cost_spacing():
    r = load("mech_bounds.json")["result"]["cost_spacing"]
    sp = sorted({c["spacing"] for c in r})
    fig, axes = plt.subplots(1, 2, figsize=(8, 3), sharey=True)
    for ax, (p, title) in zip(
        axes, [("grid_limit", "Limit-order grid"), ("dev_band", "Deviation target with band")], strict=True
    ):
        for k, s_ in enumerate(sp):
            cs = sorted([c for c in r if c["spacing"] == s_], key=lambda c: c["one_way_bp"])
            x = [c["one_way_bp"] for c in cs]
            y = [100 * c[p]["d_lg"] for c in cs]
            ax.plot(x, y, color=S[k], marker="o", ms=4, label=f"spacing / band {s_:.0%}")
            ax.annotate(
                f"{s_:.0%}",
                (x[-1], y[-1]),
                xytext=(4, 0),
                textcoords="offset points",
                color=INK2,
                fontsize=8,
                va="center",
            )
        ax.axhline(0, color=INK2, lw=0.8)
        ax.set_title(title, color=INK, fontsize=9)
        ax.set_xlabel("one-way cost (bp)")
    axes[0].set_ylabel("vs matched constant mix, pp a year")
    axes[0].legend(loc="lower left", fontsize=8)
    fig.suptitle(
        "Growing-value market B2: wider spacing survives higher costs",
        x=0.02,
        ha="left",
        fontsize=10,
        color=INK,
    )
    fig.savefig(FIG / "cost_spacing.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def trajectories():
    t = load("mech_traj.json")["result"]
    envs = list(t)
    pols = [
        ("DIP_peak_dollar", "Dip buying"),
        ("GRID_geo_fixed", "Fixed grid"),
        ("DEV_linear", "Deviation target"),
    ]
    fig, axes = plt.subplots(2, len(envs), figsize=(12, 5), sharex=True)
    for j, env in enumerate(envs):
        bh = np.array(t[env]["BH"]["traj"]["W"])
        px = np.array(t[env]["BH"]["traj"]["close"])
        x = np.arange(bh.shape[1]) / 12
        ax = axes[0, j]
        for i in range(px.shape[0]):
            ax.plot(x, px[i] / px[i, 0], color=INK2, lw=0.8, alpha=0.6)
        ax.set_yscale("log")
        ax.set_title(env, color=INK, fontsize=9)
        ax = axes[1, j]
        for k, (p, lab) in enumerate(pols):
            if p not in t[env]:
                continue
            w = np.array(t[env][p]["traj"]["W"])
            rel = w / bh
            for i in range(rel.shape[0]):
                ax.plot(x, rel[i], color=S[k], lw=1.0, alpha=0.75, label=lab if i == 0 else None)
        ax.axhline(1, color=INK2, lw=0.8)
        ax.set_xlabel("years")
    axes[0, 0].set_ylabel("price / start (log)")
    axes[1, 0].set_ylabel("wealth / buy-and-hold")
    axes[1, 0].legend(fontsize=8, loc="upper left")
    fig.suptitle(
        "Six paths per market: the same rules win where prices revert and lose in breaks and trends",
        x=0.02,
        ha="left",
        fontsize=10,
        color=INK,
    )
    fig.savefig(FIG / "trajectories.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def confirmation():
    v = load("confirm_verdicts.json")["families"]
    m = load("confirm.json")["meta"]["margin"] * 100
    fams = [
        ("F2", "F2 mean reversion (vs EM)"),
        ("F3", "F3 trends and declines (vs EM)"),
        ("F4", "F4 hidden regimes (vs EM)"),
        ("F5", "F5 trading around a core (vs BH)"),
    ]
    fig, axes = plt.subplots(1, 4, figsize=(13, 5.2))
    for ax, (f, title) in zip(axes, fams, strict=True):
        cells = v[f]
        y = np.arange(len(cells))[::-1]
        d = np.array([100 * c["d"] for c in cells])
        se = np.array([100 * c["se"] for c in cells])
        ax.errorbar(d, y, xerr=1.96 * se, fmt="o", ms=4, color=S[0], ecolor=S[0], elinewidth=1.2)
        ax.axvline(0, color=INK2, lw=0.8)
        ax.axvspan(-m, m, color=GRID, alpha=0.7, lw=0)
        ax.set_yticks(y, [f"{c['env'].split('_')[0]} {c['policy']}" for c in cells], fontsize=7)
        ax.set_title(title, color=INK, fontsize=9)
        ax.set_xlabel("pp a year (shaded: ±0.25 margin)")
        ax.set_xlim(max(-8.5, d.min() - 1), min(9, d.max() + 1))
    fig.suptitle(
        "Frozen confirmation, 2,000 paired paths per market (95% intervals)",
        x=0.02,
        ha="left",
        fontsize=10,
        color=INK,
    )
    fig.tight_layout()
    fig.savefig(FIG / "confirmation.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def impairment():
    rows = load("mech_impair.json")["result"]["rows"]
    pols = [
        ("DIP_peak_dollar", "Dip buying"),
        ("DEV_linear", "Deviation target"),
        ("CORE70_grid", "Core 70% + grid"),
        ("GRID_geo_fixed", "Fixed grid"),
    ]
    fig, ax = plt.subplots(figsize=(6, 3.2))
    for k, (p, lab) in enumerate(pols):
        xs, ys = [], []
        for r in rows:
            if p in r and r[p].get("years_of_excess_lost") is not None and r["L"] > 0:
                xs.append(100 * r["L"])
                ys.append(r[p]["years_of_excess_lost"])
        if xs:
            ax.plot(xs, ys, color=S[k], marker="o", ms=4, label=lab)
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_xlabel("size of the permanent repricing (% of fair value)")
    ax.set_ylabel("years of pre-break excess removed")
    ax.legend(fontsize=8)
    ax.set_title(
        "One permanent break can erase years of trading gains (synthetic)", color=INK, fontsize=10, loc="left"
    )
    fig.savefig(FIG / "impairment.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    for f in (mr_boundary, cost_spacing, trajectories, confirmation, impairment):
        f()
        print("wrote", f.__name__)


if __name__ == "__main__":
    main()
