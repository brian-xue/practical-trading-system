"""Experiment 1, section 7: where the turnover of capped linear weighting comes from.

Phase 3 reported about 41.7x wealth per year (buys plus sells) for g70:lin, the capped linear
signal weight at 70% gross, rebalanced every 5 sessions, 5 bp (stage-1 seed of
scripts/m32_kelly_decomp.py, base cell). This script

1. reproduces that turnover with the Phase 4.0 simulator in Phase 3 compatible sizing;
2. splits every rebalance trade into the part caused by the target moving since the last
   rebalance and the part that undoes price drift since then (an exact two-term identity per
   asset; the L1 norms do not add, the overlap is reported);
3. splits target moves into names entering or leaving the eligible set, the gross changing,
   and re-weighting among names that stay eligible;
4. replays controlled counterfactual targets on the same paths (one change at a time,
   frictionless where noted): no cap, equal weight over the eligible set (membership only),
   top-3, the noise-free latent signal (oracle), persistent forecast errors, correlated errors,
   other signal half-lives, other rebalancing intervals, a variance-scaled target, whole shares
   at small account sizes, and forecast smoothing.

One change at a time is not a unique causal decomposition: effects interact, and the order of
ablation matters. The output says which comparisons are paired on identical paths.

    uv run --frozen python scripts/p4e1_turnover.py --paths 300 --out docs/phase4/exp1/results/turnover.json
"""

from __future__ import annotations

import argparse
import dataclasses
import math
import platform
import time
from pathlib import Path

import numpy as np

from pts.portfolio.harness.dgp import MarketSpec, SignalSpec
from pts.portfolio.position import arrays, sim, targets
from pts.portfolio.position import managers as M
from pts.strict_json import dumps_strict

SEED = 20261225  # scripts/m32_kelly_decomp.py stage-1 seed
BASE_SIG = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
BASE_MK = MarketSpec(n_assets=10, n_days=1008, premium=0.05, signal=BASE_SIG)
YEAR = 252


def turnover(r: sim.RunResult) -> np.ndarray:
    yrs = r.ret.shape[1] / YEAR
    return r.traded.sum(1) / r.wealth.mean(1) / yrs


def stats(x) -> dict:
    x = np.asarray(x, float)
    return {
        "mean": float(x.mean()),
        "se": float(x.std(ddof=1) / math.sqrt(len(x))),
        "median": float(np.median(x)),
    }


def target_path(arr, tf, h, s0=252, use_latent=False, smooth_hl=None):
    """Targets at the decision closes s0, s0+h, ... (P, K, m)."""
    F = arr.latent if use_latent else arr.forecast
    out = []
    s = None
    lam = None if smooth_hl is None else 0.5 ** (h / smooth_hl)
    for t in range(s0, F.shape[1] - 1, h):
        if smooth_hl is not None:
            s = F[:, t].copy() if s is None else lam * s + (1 - lam) * F[:, t]
        w, _ = tf(s if smooth_hl is not None else F[:, t])
        out.append(w)
    return np.stack(out, axis=1)


def target_l1_per_year(W, h):
    """sum_t |w*_t - w*_{t-h}| per year, both sides counted (comparable with turnover)."""
    d = np.abs(np.diff(W, axis=1)).sum(2).sum(1)
    years = (W.shape[1] - 1) * h / YEAR
    return d / years


def decompose(arr, h=5, k_bps=5.0):
    """Per-rebalance trade = target move + drift undo (immediate policy, compat sizing)."""
    tf = targets.CappedLinear()
    r = sim.run(
        arr,
        M.Policy("imm", decide_every=h),
        tf,
        sim.SimConfig(k_real_bps=k_bps, sizing="open", hard_cap=None),
        keep_weights=True,
    )
    Wc = r.extra["weights"]  # (P, N, m) close weights
    Wt = target_path(arr, tf, h)  # (P, K, m)
    K = Wt.shape[1]
    # pre-trade weights at decision close t_k: close weights of session t_k (index k*h - 1 in run)
    idx = np.arange(1, K) * h - 1
    w_pre = Wc[:, idx]  # at decision closes s0+h, s0+2h, ...
    tgt_now, tgt_prev = Wt[:, 1:], Wt[:, :-1]
    move = tgt_now - tgt_prev
    drift = tgt_prev - w_pre
    trade = tgt_now - w_pre
    years = (K - 1) * h / YEAR
    l1 = lambda x: np.abs(x).sum(2).sum(1) / years  # noqa: E731
    # categories of target moves
    in_now, in_prev = tgt_now > 1e-12, tgt_prev > 1e-12
    flip = in_now != in_prev
    stay = in_now & in_prev
    g_now, g_prev = tgt_now.sum(2), tgt_prev.sum(2)
    capped_now, capped_prev = tgt_now >= 0.25 - 1e-12, tgt_prev >= 0.25 - 1e-12
    return {
        "actual_turnover": stats(turnover(r)),
        "trade_l1": stats(l1(trade)),
        "target_move_l1": stats(l1(move)),
        "drift_undo_l1": stats(l1(drift)),
        "overlap_l1": stats(l1(move) + l1(drift) - l1(trade)),
        "move_from_entries_exits_l1": stats(l1(np.where(flip, move, 0.0))),
        "move_among_continuing_l1": stats(l1(np.where(stay, move, 0.0))),
        "move_at_cap_both_l1": stats(l1(np.where(capped_now & capped_prev, move, 0.0))),
        "gross_change_per_year": stats(np.abs(g_now - g_prev).sum(1) / years),
        "share_of_rebalances_with_empty_target": float((g_now <= 1e-12).mean()),
        "mean_names_entering_or_leaving_per_rebalance": float(flip.sum(2).mean()),
        "mean_eligible_names": float(in_now.sum(2).mean()),
        "share_of_eligible_names_at_cap": float((capped_now & in_now).sum() / max(in_now.sum(), 1)),
        "cost_drag_ann": stats(r.cost.sum(1) / r.wealth.mean(1) / years),
        "ann_log_growth": stats(np.log1p(r.ret).sum(1) / (r.ret.shape[1] / YEAR)),
    }


def ablation_rows(P, workers_note=""):
    rows = []
    base = arrays.build(BASE_MK, SEED, range(P))

    def tgt_row(name, arr, tf, h=5, **kw):
        W = target_path(arr, tf, h, **kw)
        rule = M.ForecastEWMA(kw["smooth_hl"]) if kw.get("smooth_hl") else M.Raw()
        r = sim.run(
            arr,
            M.Policy("imm", target=rule, decide_every=h),
            tf,
            sim.SimConfig(k_real_bps=0.0, sizing="open", hard_cap=None),
        )
        rows.append(
            {
                "name": name,
                "target_l1_per_year": stats(target_l1_per_year(W, h)),
                "frictionless_turnover": stats(turnover(r)),
                "pred_capture_ann": stats(r.attr["pred"]),
                "mean_gross_intraday": float(r.gross_id.mean()),
                "paired_with_base_paths": arr is base,
            }
        )

    tgt_row("base capped linear, h=5", base, targets.CappedLinear())
    tgt_row("no cap", base, targets.CappedLinear(cap=None))
    tgt_row("equal weight on eligible (membership only)", base, targets.EqualEligible())
    tgt_row("top 3 equal weight (rank only)", base, targets.TopK(k=3))
    tgt_row("oracle: target from noise-free latent signal", base, targets.CappedLinear(), use_latent=True)
    tgt_row("forecast EWMA half-life 5 then target", base, targets.CappedLinear(), smooth_hl=5.0)
    tgt_row("forecast EWMA half-life 20 then target", base, targets.CappedLinear(), smooth_hl=20.0)
    for h in (1, 21):
        tgt_row(f"rebalance every {h}", base, targets.CappedLinear(), h=h)
    for name, sig in (
        ("forecast errors persistent (AR 0.9)", dataclasses.replace(BASE_SIG, noise_persistence=0.9)),
        ("forecast errors correlated across names (0.5)", dataclasses.replace(BASE_SIG, noise_corr=0.5)),
        ("no forecast noise (noise_ratio 0)", dataclasses.replace(BASE_SIG, noise_ratio=0.0)),
        ("signal half-life 1", SignalSpec.from_half_life(1, pred_vol=0.001, noise_ratio=1.5)),
        ("signal half-life 20", SignalSpec.from_half_life(20, pred_vol=0.001, noise_ratio=1.5)),
        ("signal half-life 120", SignalSpec.from_half_life(120, pred_vol=0.001, noise_ratio=1.5)),
    ):
        a = arrays.build(dataclasses.replace(BASE_MK, signal=sig), SEED, range(P))
        tgt_row(name, a, targets.CappedLinear())
    return rows, base


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--paths", type=int, default=300)
    ap.add_argument("--out", type=Path, default=Path("docs/phase4/exp1/results/turnover.json"))
    a = ap.parse_args()
    t0 = time.time()
    P = a.paths
    base = arrays.build(BASE_MK, SEED, range(P))
    dec = decompose(base)
    rows, _ = ablation_rows(P)
    # the oracle row must use the latent signal in the simulator too
    lat = dataclasses.replace(base, forecast=base.latent)
    r = sim.run(
        lat,
        M.Policy("imm", decide_every=5),
        targets.CappedLinear(),
        sim.SimConfig(k_real_bps=0.0, sizing="open", hard_cap=None),
    )
    for row in rows:
        if row["name"].startswith("oracle"):
            row["frictionless_turnover"] = stats(turnover(r))
            row["pred_capture_ann"] = stats(r.attr["pred"])
    # formal-timeline and account-size effects (daily decisions are a different object: also shown)
    formal = {}
    for label, cfg, every in (
        ("phase3 sizing, h=5, 5bp", sim.SimConfig(k_real_bps=5, sizing="open", hard_cap=None), 5),
        ("formal sizing at close, h=5, 5bp", sim.SimConfig(k_real_bps=5, hard_cap=None), 5),
        (
            "formal, h=5, whole shares, $100k",
            sim.SimConfig(k_real_bps=5, hard_cap=None, integer_shares=True, capital=100_000),
            5,
        ),
        (
            "formal, h=5, whole shares, $10k",
            sim.SimConfig(k_real_bps=5, hard_cap=None, integer_shares=True, capital=10_000),
            5,
        ),
        (
            "formal, h=5, whole shares, $1k",
            sim.SimConfig(k_real_bps=5, hard_cap=None, integer_shares=True, capital=1_000),
            5,
        ),
        ("formal, daily decisions, 5bp", sim.SimConfig(k_real_bps=5, hard_cap=None), 1),
    ):
        rr = sim.run(base, M.Policy("imm", decide_every=every), targets.CappedLinear(), cfg)
        formal[label] = {
            "turnover": stats(turnover(rr)),
            "ann_log_growth": stats(np.log1p(rr.ret).sum(1) / (rr.ret.shape[1] / YEAR)),
            "cost_drag_ann": stats(rr.cost.sum(1) / rr.wealth.mean(1) / (rr.ret.shape[1] / YEAR)),
            "pred_capture_ann": stats(rr.attr["pred"]),
        }
    out = {
        "experiment": "Phase 4 Exp1 section 7 turnover decomposition",
        "seed": SEED,
        "paths": P,
        "market": dataclasses.asdict(BASE_MK),
        "decomposition_h5_5bp": dec,
        "ablations_frictionless_h5": rows,
        "timeline_and_scale": formal,
        "notes": [
            "turnover = (buys + sells) / mean wealth per year, the Phase 3 convention",
            "target_l1_per_year counts |w*_t - w*_{t-h}| summed over names, per year",
            "ablations change one thing at a time; effects interact, so shares do not add",
        ],
        "runtime_s": round(time.time() - t0, 1),
        "python": platform.python_version(),
        "numpy": np.__version__,
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(dumps_strict(out, indent=1))
    print({k: (v["mean"] if isinstance(v, dict) and "mean" in v else v) for k, v in dec.items()})
    for r_ in rows:
        print(
            f"{r_['name']:50s} target L1 {r_['target_l1_per_year']['mean']:6.1f}"
            f"  turnover {r_['frictionless_turnover']['mean']:6.1f}"
            f"  pred {r_['pred_capture_ann']['mean'] * 100:5.2f}%"
        )
    for k, v in formal.items():
        print(
            f"{k:40s} turnover {v['turnover']['mean']:6.1f}"
            f" log growth {v['ann_log_growth']['mean'] * 100:5.2f}%"
            f" cost {v['cost_drag_ann']['mean'] * 100:5.2f}%"
        )


if __name__ == "__main__":
    main()
