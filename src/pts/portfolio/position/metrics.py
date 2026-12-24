"""Summary metrics and paired comparisons for closed-loop runs (Phase 4, Experiment 1).

Every per-path quantity is computed from marked-to-market wealth. Annualised log growth is the
primary wealth metric (it is what compounds); arithmetic return, volatility, drawdowns and
trading statistics are secondary. Paired comparisons use identical paths, so the standard error
of a difference is the cross-path standard error of the per-path difference."""

from __future__ import annotations

import math

import numpy as np

from .sim import RunResult

YEAR = 252


def per_path(r: RunResult) -> dict[str, np.ndarray]:
    """Per-path metrics (P,). Annualised where it makes sense."""
    W = r.wealth
    P, N1 = W.shape
    years = (N1 - 1) / YEAR
    ret = r.ret
    lr = np.log1p(np.maximum(ret, -0.999999))
    peak = np.maximum.accumulate(W, axis=1)
    dd = 1.0 - W / peak
    mean_w = W.mean(1)
    gross_ret = r.attr["total"] - r.attr["cost"]  # annualised arithmetic return before costs
    q05 = np.quantile(ret, 0.05, axis=1)
    es05 = np.array([ret[i][ret[i] <= q05[i]].mean() for i in range(P)])
    out = {
        "log_growth": lr.sum(1) / years,
        "arith": ret.mean(1) * YEAR,
        "vol": ret.std(1, ddof=1) * math.sqrt(YEAR),
        "max_dd": dd.max(1),
        "underwater_frac": (dd > 1e-12).mean(1),
        "es05_daily": es05,
        "terminal": W[:, -1] / W[:, 0],
        "turnover": r.traded.sum(1) / mean_w / years,
        "cost_drag": r.cost.sum(1) / mean_w / years,
        "gross_return": gross_ret,
        "pred_capture": r.attr["pred"],
        "base_capture": r.attr["base"],
        "gap_capture": r.attr["gap"],
        "gross_intraday": r.gross_id.mean(1),
        "track_l1": r.counts["track_l1"],
        "orders_per_year": r.counts["orders"] / years,
        "reversals_per_year": r.counts["reversals"] / years,
        "unfilled_per_year": r.counts["unfilled_events"] / years,
        "holding_days": np.divide(
            r.counts["held_asset_days"],
            r.counts["entries"],
            out=np.full(P, np.nan),
            where=r.counts["entries"] > 0,
        ),
    }
    out["sharpe"] = np.divide(out["arith"], out["vol"], out=np.zeros(P), where=out["vol"] > 0)
    return out


def summarise(pp: dict[str, np.ndarray]) -> dict:
    s: dict = {}
    for k, v in pp.items():
        v = np.asarray(v, float)
        s[k] = float(np.nanmean(v)) if np.isfinite(v).any() else None
    s["log_growth_se"] = float(pp["log_growth"].std(ddof=1) / math.sqrt(len(pp["log_growth"])))
    s["log_growth_median"] = float(np.median(pp["log_growth"]))
    s["p_dd_gt_20"] = float((pp["max_dd"] > 0.20).mean())
    s["p_loss"] = float((pp["terminal"] < 1.0).mean())
    s["terminal_q01"] = float(np.quantile(pp["terminal"], 0.01))
    s["terminal_q05"] = float(np.quantile(pp["terminal"], 0.05))
    s["terminal_median"] = float(np.median(pp["terminal"]))
    g = s["gross_return"]
    s["cost_over_gross"] = float(s["cost_drag"] / g) if abs(g) > 0.005 else None  # flag near-zero
    return s


def paired(
    a: dict[str, np.ndarray],
    b: dict[str, np.ndarray],
    keys=("log_growth", "arith", "cost_drag", "pred_capture", "base_capture", "max_dd", "turnover", "vol"),
) -> dict:
    """a minus b on identical paths."""
    out = {}
    n = len(a["log_growth"])
    for k in keys:
        d = np.asarray(a[k], float) - np.asarray(b[k], float)
        out[k] = {"mean": float(d.mean()), "se": float(d.std(ddof=1) / math.sqrt(n))}
    d = a["log_growth"] - b["log_growth"]
    out["p_worse_log_growth"] = float((d < 0).mean())
    return out
