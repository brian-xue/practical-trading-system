"""Track B: information fusion under uncertainty (synthetic only).

Stages
  F0  closed forms: weights, information and value against the error correlation
  F1  exact reproduction of the selection study's S6 cell with the correct posterior
      (same generator and seed as the review: 20,000 paths, seed 99991231)
  F2  calibration-sample sweep: rules that must learn the fusion weights from resolved outcomes
  F3  departures from the known-covariance model, one at a time
  F4  sensitivity of the textbook posterior to a wrongly stated correlation or variance

Usage
    uv run --frozen python scripts/fusion_study.py all [--paths 2000] [--seed 20261224]
    uv run --frozen python scripts/fusion_study.py plots

Outputs go to docs/phase3/fusion/ (compact JSON and PNG figures).
"""

from __future__ import annotations

import argparse
import json
import math
import platform
import time
from pathlib import Path

import numpy as np

from pts.fusion import analytics as an
from pts.fusion.sim import RULES, World, simulate, summarize
from pts.selection.model import Quality, Research, Setting, _topk_mask, draw

OUT = Path(__file__).resolve().parents[1] / "docs" / "phase3" / "fusion"
REVIEW_SEED = 99991231


def _compact(x):
    if isinstance(x, float):
        return float(f"{x:.6g}") if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: _compact(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_compact(v) for v in x]
    return x


def stage_f0() -> dict:
    rs = [round(r, 2) for r in np.arange(-0.9, 0.96, 0.05)]
    out = {
        "unequal_s1_1_s2_0.5": an.two_source_table(1.0, 0.5, 1.0, 0.25, rs),
        "equal_s1_1_s2_1": an.two_source_table(1.0, 1.0, 1.0, 0.25, rs),
        "negative_weight_threshold_unequal": an.negative_weight_threshold(1.0, 0.5),
    }
    # equal-loading shared error never produces a negative weight; unequal loading can
    shared = []
    for a2 in (1.0, 0.45, 0.0):
        S = an.loading_cov([1.0, a2], 1.0, [0.0001, 0.218])
        w = an.gls_weights(S)
        thru = an.common_error_passthrough(w, [1, a2])
        shared.append({"loading_2": a2, "w": w.tolist(), "passthrough": thru})
    out["loading_examples"] = shared
    # efficiency of weights computed from a wrong correlation, truth r = 0.9
    S_true = an.error_cov([1.0, 0.5], 0.9)
    eff = []
    for r_assumed in [0.0, 0.3, 0.5, 0.6, 0.7, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97]:
        w = an.gls_weights(an.error_cov([1.0, 0.5], r_assumed))
        eff.append({"r_assumed": r_assumed, "w1": float(w[0]), "efficiency": an.efficiency(w, S_true)})
    out["efficiency_truth_0.9"] = eff
    out["efficiency_x2_only_truth_0.9"] = an.efficiency([0.0, 1.0], S_true)
    # a third measurement: independent, SD 1
    third = []
    for r in (0.0, 0.5, 0.9):
        S2 = an.error_cov([1.0, 0.5], r)
        S3 = np.zeros((3, 3))
        S3[:2, :2] = S2
        S3[2, 2] = 1.0
        third.append({"r12": r, "info_2": an.error_information(S2), "info_3": an.error_information(S3)})
    out["third_source_independent_sd1"] = third
    return out


def stage_f1(paths: int = 20000) -> dict:
    rows = {}
    for r12 in (0.0, 0.3, 0.6, 0.9):
        rs = Research(s=1.0, s2=0.5, r12=r12)
        st = Setting(f"r12_{r12}", 100, Quality(), rs, 0.25, 10, n_paths=paths, seed=REVIEW_SEED)
        c = draw(st)
        short = _topk_mask(c.x, 10)
        net = c.theta - 0.25
        p = an.posterior(an.error_cov([1.0, 0.5], r12), 1.0)
        post = p["c"][0] * c.x + p["c"][1] * c.x2
        pols = {
            "screen_only": short,
            "stage2_raw": short & (c.x2 > 0.25),
            "stage2_posterior": short & (c.x2 / 1.25 > 0.25),
            "naive_pooling": short & ((c.x + 4 * c.x2) / 5 > 0.25),
            "correct_posterior": short & (post > 0.25),
            "oracle_theta_in_shortlist": short & (net > 0),
        }
        vals = {k: (net * m).sum(axis=1) for k, m in pols.items()}
        ref = vals["screen_only"]
        z = np.column_stack([np.ones(short.sum()), c.x[short], c.x2[short]])
        b = np.linalg.lstsq(z, c.theta[short], rcond=None)[0]
        rows[f"r12_{r12}"] = {
            "coef": p["c"].tolist(),
            "gls_w": p["w"].tolist(),
            "info": p["info"],
            "values": {k: float(v.mean()) for k, v in vals.items()},
            "diff_vs_screen": {k: float((v - ref).mean()) for k, v in vals.items()},
            "diff_se_vs_screen": {
                k: float((v - ref).std(ddof=1) / math.sqrt(paths)) for k, v in vals.items()
            },
            "regression_in_shortlist": b.tolist(),
            "screen_false_share": float((c.theta[short] <= 0.25).mean()),
        }
    return rows


def _run(world: World, paths: int, seed: int) -> dict:
    return summarize(simulate(world, paths, seed))


def stage_f2(paths: int, seed: int) -> dict:
    out = {}
    for r in (0.9, 0.6, 0.0):
        for sy in (0.0, 1.0, 3.0):
            for n_cal in (10, 20, 50, 100, 200, 500, 1000):
                out[f"r{r}_sy{sy}_n{n_cal}"] = _run(World(r=r, sigma_y=sy, n_cal=n_cal), paths, seed)
    return out


DEPARTURES = {
    "base": {},
    "time_varying_r_cal0.9_now0.6": {"r_cal": 0.9, "r": 0.6},
    "time_varying_r_cal0.9_now0.3": {"r_cal": 0.9, "r": 0.3},
    "time_varying_r_cal0.3_now0.9": {"r_cal": 0.3, "r": 0.9},
    "shared_equal_loading_0.5": {"shared_sd": 0.5},
    "shared_equal_loading_1.0": {"shared_sd": 1.0},
    "round_bias_0.5": {"round_bias_sd": 0.5},
    "round_bias_1.0": {"round_bias_sd": 1.0},
    "heavy_tails_df3": {"df": 3.0},
    "heavy_tails_df5": {"df": 5.0},
    "different_quantity_0.25": {"delta_sd": 0.25},
    "different_quantity_0.5": {"delta_sd": 0.5},
    "hetero_0.6_cal_shortlist": {"hetero": 0.6},
    "hetero_0.6_cal_random": {"hetero": 0.6, "cal_from": "random"},
    "regime_b_p0.3": {"p_regime_b": 0.3},
    "regime_b_p0.5": {"p_regime_b": 0.5},
}


def stage_f3(paths: int, seed: int) -> dict:
    out = {}
    for n_cal in (30, 100, 1000):
        for name, kw in DEPARTURES.items():
            out[f"{name}_n{n_cal}"] = _run(World(n_cal=n_cal, **kw), paths, seed)
    return out


def stage_f4(paths: int, seed: int) -> dict:
    out = {}
    for rs in (0.0, 0.5, 0.6, 0.8, 0.85, 0.95):
        out[f"r_stated_{rs}"] = _run(World(r_stated=rs), paths, seed)
    for sc in (0.5, 0.75, 1.25, 1.5, 2.0):
        out[f"s2_stated_scale_{sc}"] = _run(World(s2_stated_scale=sc), paths, seed)
    return out


def run_all(paths: int, seed: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    res = {
        "meta": {
            "paths": paths,
            "seed": seed,
            "review_seed": REVIEW_SEED,
            "python": platform.python_version(),
            "numpy": np.__version__,
            "rules": list(RULES),
            "world_defaults": World().__dict__,
        },
        "F0_closed_forms": stage_f0(),
        "F1_reproduction": stage_f1(),
    }
    print(f"F0-F1 done {time.time() - t0:.0f}s", flush=True)
    res["F2_calibration_sweep"] = stage_f2(paths, seed)
    print(f"F2 done {time.time() - t0:.0f}s", flush=True)
    res["F3_departures"] = stage_f3(paths, seed)
    print(f"F3 done {time.time() - t0:.0f}s", flush=True)
    res["F4_stated_parameters"] = stage_f4(paths, seed)
    res["meta"]["runtime_s"] = time.time() - t0
    (OUT / "fusion_results.json").write_text(json.dumps(_compact(res), separators=(",", ":")))
    print(f"all done {time.time() - t0:.0f}s", flush=True)


def plots() -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    d = json.loads((OUT / "fusion_results.json").read_text())
    ink, muted, grid = "#1f2328", "#59636e", "#d1d9e0"
    blue, orange, green, purple, gray = "#2a6fdb", "#d9731a", "#2f9e5b", "#8250df", "#8c959f"

    def style(ax):
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        ax.spines["left"].set_color(grid)
        ax.spines["bottom"].set_color(grid)
        ax.tick_params(colors=muted)
        ax.grid(True, color=grid, linewidth=0.6, alpha=0.7)

    # 1. weights and information against the correlation
    f0 = d["F0_closed_forms"]
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8))
    curves = (("unequal_s1_1_s2_0.5", blue, "SDs 1 and 0.5"), ("equal_s1_1_s2_1", orange, "SDs 1 and 1"))
    for key, col, lab in curves:
        t = f0[key]
        r = [row["r"] for row in t]
        axs[0].plot(r, [row["w1"] for row in t], color=col, lw=2, label=f"{lab}: weight on source 1")
        axs[1].plot(r, [row["info"] for row in t], color=col, lw=2, label=lab)
    axs[0].axhline(0, color=muted, lw=1)
    axs[0].axvline(0.5, color=gray, lw=1, ls="--")
    axs[0].set_xlabel("error correlation", color=muted)
    axs[0].set_ylabel("GLS weight on the noisier source", color=muted)
    axs[1].set_yscale("log")
    axs[1].set_xlabel("error correlation", color=muted)
    axs[1].set_ylabel("information 1'S⁻¹1 (log scale)", color=muted)
    for ax in axs:
        style(ax)
        ax.legend(frameon=False, fontsize=8)
    fig.suptitle("Two measurements of one quantity: weights and information", color=ink)
    fig.tight_layout()
    fig.savefig(OUT / "fusion_weights_information.png", dpi=130)
    plt.close(fig)

    # 2. value against calibration sample size, r = 0.9, outcome noise 1
    f2 = d["F2_calibration_sweep"]
    ns = [10, 20, 50, 100, 200, 500, 1000]
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    rules = [
        ("ols", blue, "regression on both (weights free)"),
        ("nonneg", green, "regression, weights ≥ 0"),
        ("ridge_avg", purple, "ridge toward the average"),
        ("x2_only", orange, "confirmation alone"),
        ("conservative", gray, "regression minus 1.645 SE"),
    ]
    for ax, sy in zip(axs, (1.0, 3.0), strict=True):
        for rule, col, lab in rules:
            m = [f2[f"r0.9_sy{sy}_n{n}"][rule]["diff_vs_topk_all"] for n in ns]
            se = [f2[f"r0.9_sy{sy}_n{n}"][rule]["diff_se_vs_topk_all"] for n in ns]
            ax.errorbar(ns, m, yerr=[2 * s for s in se], color=col, lw=2, capsize=2, label=lab)
        orc = f2[f"r0.9_sy{sy}_n100"]["oracle_bayes"]["diff_vs_topk_all"]
        ax.axhline(orc, color=ink, lw=1, ls="--", label="known-covariance posterior (oracle)")
        ax.axhline(0, color=muted, lw=1)
        ax.set_xscale("log")
        ax.set_ylim(-0.4, 0.3)
        ax.set_xlabel("resolved calibration cases", color=muted)
        ax.set_title(f"outcome noise SD {sy}", color=ink, fontsize=10)
        style(ax)
    axs[0].set_ylabel("value gain over accepting the whole shortlist", color=muted)
    axs[0].legend(frameon=False, fontsize=7, loc="lower right")
    fig.suptitle("Error correlation 0.9: learning fusion weights from resolved outcomes (±2 SE)", color=ink)
    fig.tight_layout()
    fig.savefig(OUT / "fusion_calibration_sweep.png", dpi=130)
    plt.close(fig)

    # 3. efficiency of weights from a wrong correlation
    e = f0["efficiency_truth_0.9"]
    fig, ax = plt.subplots(figsize=(5.5, 3.6))
    ax.plot([x["r_assumed"] for x in e], [x["efficiency"] for x in e], color=blue, lw=2, marker="o", ms=4)
    ax.axhline(f0["efficiency_x2_only_truth_0.9"], color=orange, lw=1.5, ls="--", label="confirmation alone")
    ax.set_xlabel("correlation assumed when computing the weights (truth 0.9)", color=muted)
    ax.set_ylabel("precision relative to the optimum", color=muted)
    ax.legend(frameon=False, fontsize=8)
    style(ax)
    fig.tight_layout()
    fig.savefig(OUT / "fusion_efficiency_wrong_r.png", dpi=130)
    plt.close(fig)
    print("plots written")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("all")
    a.add_argument("--paths", type=int, default=2000)
    a.add_argument("--seed", type=int, default=20261224)
    sub.add_parser("plots")
    args = ap.parse_args()
    if args.cmd == "all":
        run_all(args.paths, args.seed)
        plots()
    else:
        plots()


if __name__ == "__main__":
    main()
