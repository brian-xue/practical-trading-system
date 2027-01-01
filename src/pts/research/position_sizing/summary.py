"""Turns per-path metrics into the reported tables: levels, paired gaps and verdicts."""

from __future__ import annotations

import numpy as np
from scipy import stats

from pts.research.position_sizing.engine import GRID, METRICS, matched

IX = {m: i for i, m in enumerate(METRICS)}
MARGIN = 0.0025  # 0.25 points of annual log growth


def verdict(lo: float, hi: float, margin: float = MARGIN) -> str:
    if lo > margin:
        return "better"
    if hi < -margin:
        return "worse"
    if lo > -margin and hi < margin:
        return "equivalent"
    return "inconclusive"


def paired(a: np.ndarray, b: np.ndarray, level: float = 0.95) -> dict:
    d = a - b
    se = d.std(ddof=1) / np.sqrt(len(d))
    z = stats.norm.ppf(0.5 + level / 2)
    m = float(d.mean())
    return {
        "mean": m,
        "se": float(se),
        "lo": float(m - z * se),
        "hi": float(m + z * se),
        "wins": float((d > 0).mean()),
    }


def risk_exposure(res: dict, vol: float) -> float:
    """Equal-weight exposure whose average volatility equals ``vol``."""
    v = np.array([res[f"grid{g:.1f}"][:, IX["vol"]].mean() for g in GRID])
    return float(np.interp(vol, v, GRID))


def levels(a: np.ndarray, ew: np.ndarray, cash_log: float) -> dict:
    g, w, dd = a[:, IX["log_growth"]], a[:, IX["terminal"]], a[:, IX["max_dd"]]
    n = len(g)
    srt = np.sort(w)
    half = 1.96 * np.sqrt(n) / 2
    top = ew[:, IX["log_growth"]] >= np.quantile(ew[:, IX["log_growth"]], 0.75)
    return {
        "growth": float(g.mean()),
        "growth_se": float(g.std(ddof=1) / np.sqrt(n)),
        "median_cagr": float(np.exp(np.median(g)) - 1),
        "arith": float(a[:, IX["arith"]].mean()),
        "vol": float(a[:, IX["vol"]].mean()),
        "sharpe": float(a[:, IX["sharpe"]].mean()),
        "sortino": float(a[:, IX["sortino"]].mean()),
        "w_mean": float(w.mean()),
        "w_median": float(np.median(w)),
        "w_median_ci": [float(srt[int(n / 2 - half)]), float(srt[min(n - 1, int(n / 2 + half))])],
        "w_p1": float(np.quantile(w, 0.01)),
        "w_p5": float(np.quantile(w, 0.05)),
        "w_p25": float(np.quantile(w, 0.25)),
        "w_p75": float(np.quantile(w, 0.75)),
        "w_p95": float(np.quantile(w, 0.95)),
        "max_dd": float(dd.mean()),
        "max_dd_worst5": float(np.quantile(dd, 0.05)),
        "dd_years": float(a[:, IX["dd_years"]].mean()),
        "recovered": float(a[:, IX["recovered"]].mean()),
        "es5_month": float(a[:, IX["es5_month"]].mean()),
        "es1_day": float(a[:, IX["es1_day"]].mean()),
        "p_dd30": float((dd < -0.3).mean()),
        "p_dd50": float((dd < -0.5).mean()),
        "p_half": float((a[:, IX["min_wealth"]] < 0.5).mean()),
        "p_loss": float((w < 1).mean()),
        "p_below_cash": float((g < cash_log).mean()),
        "turnover": float(a[:, IX["turnover"]].mean()),
        "cost": float(a[:, IX["cost"]].mean()),
        "exposure": float(a[:, IX["exposure"]].mean()),
        "missed_upside": float((ew[top, IX["log_growth"]] - g[top]).mean()),
    }


def summarise(res: dict, names: list[str], dev_exposure: dict | None = None) -> dict:
    L, D = IX["log_growth"], IX["max_dd"]
    ew, cash = res["ew"], float(res["cash"][:, L].mean())
    full_dd = ew[:, D].mean()
    out = {}
    for s in names:
        a = res[s]
        row = levels(a, ew, cash)
        row["vs_ew"] = paired(a[:, L], ew[:, L])
        m = matched(res, min(row["exposure"], 1.0))
        row["vs_same_exposure"] = paired(a[:, L], m[:, L])
        row["dd_vs_same_exposure"] = paired(a[:, D], m[:, D])
        mp = matched(res, np.minimum(a[:, IX["exposure"]], 1.0))
        row["vs_path_exposure"] = paired(a[:, L], mp[:, L])
        g = risk_exposure(res, row["vol"])
        r = matched(res, g)
        row["vs_same_risk"] = paired(a[:, L], r[:, L])
        row["dd_vs_same_risk"] = paired(a[:, D], r[:, D])
        row["risk_matched_exposure"] = g
        if dev_exposure and s in dev_exposure:
            f = matched(res, min(dev_exposure[s], 1.0))
            row["vs_dev_exposure"] = paired(a[:, L], f[:, L])
            row["dev_exposure"] = dev_exposure[s]
        cut = row["max_dd"] - full_dd
        row["dd_cut"] = float(cut)
        row["dd_cut_from_exposure"] = float((m[:, D].mean() - full_dd) / cut) if abs(cut) > 0.01 else None
        out[s] = row
    return out
