"""Opportunity Selection under Uncertainty: staged exploratory experiments.

Units: edges are in units of the cross-sectional SD of true edge in the reference world
(tau = 1); research error SDs are in the same units. Every selected candidate gets one unit
of capital and pays ``trade_cost`` (0.25 by default), so "net value" is the sum over
selected candidates of (true edge - cost), minus research spending where it is priced.

Stages (each with a pre-stated hypothesis, see SELECTION_EXPERIMENTS.md):
  S1 breadth with fixed research per candidate
  S2 opportunity quality
  S3 estimation noise: level, heterogeneity, bias, common error, overconfidence
  S4 dependence: near-duplicates and shared drivers
  S5 fixed total research budget
  S6 two-stage confirmation with correlated evidence
  S7 decay and delay

    uv run --frozen python scripts/selection_study.py explore            # 2,000 paths
    uv run --frozen python scripts/selection_study.py confirm            # 20,000 paths, new seed
    uv run --frozen python scripts/selection_study.py plot
"""

from __future__ import annotations

import argparse
import json
import platform
import time
from dataclasses import replace
from pathlib import Path

import numpy as np

from pts.selection import (
    Quality,
    Research,
    Setting,
    gaussian_threshold,
    gaussian_top1,
    optimal_breadth_fixed_budget,
    run_setting,
)

OUT = Path("docs/phase3/selection")
COST = 0.25
BASE_Q = Quality("gaussian", 0.0, 1.0)
CORE = [
    "cash",
    "random_k",
    "all",
    "top1",
    "topk",
    "threshold",
    "significance",
    "lcb",
    "threshold_topk",
    "lcb_topk",
]
CORE += ["eb_threshold", "eb_topk", "eb_top1_abstain", "oracle_topk", "oracle_all"]
TWO = [*CORE, "two_stage", "two_stage_pooled"]


def S(name, n, q=BASE_Q, r=None, k=5, **kw) -> Setting:
    return Setting(name, n, q, r or Research(s=1.0), trade_cost=COST, k=k, **kw)


def stages() -> dict[str, list[tuple[Setting, list[str]]]]:
    st: dict[str, list] = {}
    st["S1_breadth_fixed_effort"] = [(S(f"N{n}", n), CORE) for n in (5, 20, 50, 100, 500)]
    quals = {
        "zero": Quality("zero"),
        "homogeneous_0.3": Quality("homogeneous", mean=0.3),
        "gaussian": BASE_Q,
        "gaussian_negative_mean": Quality("gaussian", -0.5, 1.0),
        "sparse_5pct": Quality("sparse", p_good=0.05, good=2.0, bad=0.0),
        "sparse_harmful": Quality("sparse", p_good=0.05, good=2.0, bad=-0.3),
        "heavy_t3": Quality("heavy", 0.0, 1.0, df=3.0),
    }
    st["S2_quality"] = [(S(f"{q}_N{n}", n, quals[q]), CORE) for q in quals for n in (20, 100)]
    noise = {
        "s0.25": Research(s=0.25),
        "s0.5": Research(s=0.5),
        "s1": Research(s=1.0),
        "s2": Research(s=2.0),
        "s4": Research(s=4.0),
        "hetero0.75": Research(s=1.0, hetero=0.75),
        "bias+0.5": Research(s=1.0, bias=0.5),
        "common0.5": Research(s=1.0, common=0.5),
        "overconfident_x0.5": Research(s=1.0, s_stated_scale=0.5),
        "hetero0.75_overconfident": Research(s=1.0, hetero=0.75, s_stated_scale=0.5),
    }
    st["S3_noise"] = [(S(f"{k}_N100", 100, r=v), CORE) for k, v in noise.items()]
    dep = []
    for kcl in (5, 20, 100):
        q = Quality("gaussian", 0.0, 1.0, n_clusters=kcl, within_corr=0.9 if kcl < 100 else 0.0)
        dep.append((S(f"K{kcl}_dup0.9_N100", 100, q), CORE))
    dep.append(
        (
            S(
                "K20_cluster_err0.5_N100",
                100,
                Quality("gaussian", 0, 1, n_clusters=20),
                Research(s=1.0, cluster_err=0.5),
            ),
            CORE,
        )
    )
    dep.append((S("K100_N100_ref", 100), CORE))
    dep.append((S("K20_indep_N20", 20), CORE))
    st["S4_dependence"] = dep
    bud = []
    for floor in (0.0, 0.5):
        for n in (5, 10, 20, 50, 100, 500):
            r = Research(s=1.0, budget=20.0, floor=floor, cost_per_unit=0.0)
            bud.append((S(f"B20_floor{floor}_N{n}", n, r=r), CORE))
    st["S5_fixed_budget"] = bud
    st["S6_confirmation"] = [
        (S(f"r12_{r12}_N100", 100, r=Research(s=1.0, s2=0.5, r12=r12), k=10), TWO)
        for r12 in (0.0, 0.3, 0.6, 0.9)
    ]
    dec = []
    for lam in (0.0, 0.1, 0.3):
        r = Research(s=1.0, s2=0.5, decay=lam, delay_per_unit=1.0)
        dec.append((S(f"decay{lam}_N100", 100, r=r, k=10), TWO))
    for eff in (1.0, 4.0):  # more research per candidate: less noise but more delay
        r = Research(s=1.0 / np.sqrt(eff), decay=0.1, delay_per_unit=eff)
        dec.append((S(f"decay0.1_effort{eff}_N100", 100, r=r, k=10), CORE))
    st["S7_decay_delay"] = dec
    # S8 (added after S1-S7 exploration, before confirmation): an explicit cost per candidate examined.
    st["S8_research_cost"] = [
        (S(f"cost0.02_N{n}", n, r=Research(s=1.0, cost_per_unit=0.02)), CORE) for n in (5, 20, 50, 100, 500)
    ]
    return st


def analytics() -> dict:
    out = {"top1": {}, "threshold": {}, "fixed_budget": {}}
    for n in (5, 20, 50, 100, 500):
        out["top1"][n] = gaussian_top1(n, 0.0, 1.0, 1.0, cost=COST)
    for s in (0.25, 0.5, 1.0, 2.0, 4.0):
        out["threshold"][s] = gaussian_threshold(0.0, 1.0, s, c=COST, cost=COST)
    out["fixed_budget"] = optimal_breadth_fixed_budget(
        20.0, 0.0, 1.0, 1.0, n_grid=(2, 5, 10, 20, 50, 100, 500)
    )
    return out


def run(paths: int, seed: int, tag: str) -> None:
    t0 = time.perf_counter()
    res: dict = {
        "meta": {
            "paths": paths,
            "seed": seed,
            "trade_cost": COST,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "generated_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
        "analytics": analytics(),
        "stages": {},
    }
    for stage, items in stages().items():
        res["stages"][stage] = {}
        for st, pols in items:
            st = replace(st, n_paths=paths, seed=seed)
            r = run_setting(st, pols)
            res["stages"][stage][st.name] = r
            p = r["policies"]
            show = ["top1", "topk", "threshold_topk", "lcb_topk", "eb_topk", "eb_top1_abstain"] + (
                ["two_stage", "two_stage_pooled"] if "two_stage" in p else []
            )
            line = " ".join(f"{k}={p[k]['net_value']['mean']:+.3f}" for k in show)
            print(f"{stage:24s} {st.name:30s} {line}")
    res["meta"]["seconds"] = time.perf_counter() - t0
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"selection_{tag}.json").write_text(json.dumps(_compact(res), separators=(",", ":")))
    print(f"done in {res['meta']['seconds']:.1f}s")


def _compact(x):
    """Round floats to 6 significant digits so the committed JSON stays small."""
    if isinstance(x, dict):
        return {k: _compact(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_compact(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return float(f"{float(x):.6g}")
    if isinstance(x, np.integer):
        return int(x)
    return x


def cmd_plot(a) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # Plots use the 20,000-path confirmation run when it exists, else the exploratory run.
    src = OUT / "selection_confirm.json"
    if not src.exists():
        src = OUT / "selection_explore.json"
    d = json.loads(src.read_text())
    print("plotting from", src.name)
    ink, muted, grid = "#1f2328", "#59636e", "#d1d9e0"
    blue, orange, green, purple = "#2a6fdb", "#d9822b", "#18a058", "#8250df"

    def style(ax):
        ax.grid(axis="y", color=grid, lw=0.6)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)

    # 1. breadth: selected edge and curse, fixed effort vs fixed budget
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    s1 = d["stages"]["S1_breadth_fixed_effort"]
    ns = [5, 20, 50, 100, 500]
    an = d["analytics"]["top1"]
    ax = axes[0]
    ax.plot(ns, [an[str(n)]["e_theta_sel"] for n in ns], color=blue, lw=2, label="true edge of pick (theory)")
    ax.plot(ns, [an[str(n)]["e_curse"] for n in ns], color=orange, lw=2, label="winner's curse (theory)")
    ax.scatter(
        ns,
        [s1[f"N{n}"]["policies"]["top1"]["theta_selected"]["mean"] for n in ns],
        color=blue,
        s=30,
        zorder=3,
    )
    ax.scatter(
        ns, [s1[f"N{n}"]["policies"]["top1"]["curse"]["mean"] for n in ns], color=orange, s=30, zorder=3
    )
    ax.set_xscale("log")
    ax.set_title("Top-1, one unit of research each", color=ink, fontsize=11)
    ax.set_xlabel("candidates examined (log scale)", color=muted)
    ax.set_ylabel("edge units (tau = 1)", color=muted)
    ax.legend(frameon=False, fontsize=8)
    style(ax)
    ax = axes[1]
    s5 = d["stages"]["S5_fixed_budget"]
    nb = [5, 10, 20, 50, 100, 500]
    for floor, col in (("0.0", blue), ("0.5", purple)):
        ax.plot(
            nb,
            [s5[f"B20_floor{floor}_N{n}"]["policies"]["top1"]["theta_selected"]["mean"] for n in nb],
            marker="o",
            ms=5,
            lw=2,
            color=col,
            label=f"true edge of pick, error floor {floor}",
        )
        ax.plot(
            nb,
            [s5[f"B20_floor{floor}_N{n}"]["policies"]["top1"]["curse"]["mean"] for n in nb],
            marker="o",
            ms=5,
            lw=1.5,
            ls="--",
            color=col,
            label=f"winner's curse, error floor {floor}",
        )
    ax.set_xscale("log")
    ax.set_title("Top-1, fixed total budget of 20 research units", color=ink, fontsize=11)
    ax.set_xlabel("candidates examined (log scale)", color=muted)
    ax.legend(frameon=False, fontsize=8)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "breadth.png", dpi=130)

    # 2. confirmation: FDP and net value vs r12
    s6 = d["stages"]["S6_confirmation"]
    rs = ["0.0", "0.3", "0.6", "0.9"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for pol, col, lab in (
        ("topk", muted, "top-10 by screen"),
        ("two_stage", green, "confirm with stage 2 alone"),
        ("two_stage_pooled", orange, "pool both as if independent"),
    ):
        axes[0].plot(
            [float(r) for r in rs],
            [s6[f"r12_{r}_N100"]["policies"][pol]["pooled_fdp"] for r in rs],
            marker="o",
            lw=2,
            color=col,
            label=lab,
        )
        axes[1].plot(
            [float(r) for r in rs],
            [s6[f"r12_{r}_N100"]["policies"][pol]["net_value"]["mean"] for r in rs],
            marker="o",
            lw=2,
            color=col,
            label=lab,
        )
    axes[0].set_ylabel("share of picks not worth the cost", color=muted)
    axes[1].set_ylabel("net value per path (edge units)", color=muted)
    for ax in axes:
        ax.set_xlabel("correlation of confirmation error with screening error", color=muted)
        style(ax)
    axes[0].legend(frameon=False, fontsize=8)
    fig.suptitle("Two-stage research: N = 100, shortlist 10, confirmation SD 0.5", color=ink)
    fig.tight_layout()
    fig.savefig(OUT / "confirmation.png", dpi=130)

    # 3. policy comparison in key worlds (net value)
    worlds = [
        ("S3_noise", "s1_N100", "reference"),
        ("S3_noise", "hetero0.75_N100", "uneven precision"),
        ("S3_noise", "bias+0.5_N100", "optimistic bias"),
        ("S2_quality", "zero_N100", "no edge anywhere"),
        ("S2_quality", "sparse_harmful_N100", "sparse, rest harmful"),
    ]
    pols = [("topk", muted), ("lcb", blue), ("eb_topk", green), ("eb_top1_abstain", purple)]
    fig, ax = plt.subplots(figsize=(10, 3.8))
    w = 0.2
    for j, (pol, col) in enumerate(pols):
        vals = [d["stages"][s][n]["policies"][pol]["net_value"]["mean"] for s, n, _ in worlds]
        ax.bar(np.arange(len(worlds)) + (j - 1.5) * w, vals, w * 0.9, color=col, label=pol)
    ax.axhline(0, color=muted, lw=1)
    ax.set_xticks(np.arange(len(worlds)), [lab for _, _, lab in worlds])
    ax.set_ylabel("net value per path (edge units)", color=muted)
    ax.set_title("Simple policies, N = 100, k = 5, trade cost 0.25", color=ink, fontsize=11)
    ax.legend(frameon=False, fontsize=8, ncol=4)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "policies.png", dpi=130)
    print("plots written")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("explore")
    e.add_argument("--paths", type=int, default=2000)
    e.add_argument("--seed", type=int, default=20261224)
    c = sub.add_parser("confirm")
    c.add_argument("--paths", type=int, default=20000)
    c.add_argument("--seed", type=int, default=99991231)
    sub.add_parser("plot")
    a = ap.parse_args()
    if a.cmd == "explore":
        run(a.paths, a.seed, "explore")
    elif a.cmd == "confirm":
        run(a.paths, a.seed, "confirm")
    else:
        cmd_plot(a)


if __name__ == "__main__":
    main()
