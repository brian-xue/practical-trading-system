"""Performance summary for a daily equity curve."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

PERIODS = 252


def summarize(
    equity: pd.Series,
    *,
    rf: pd.Series | None = None,
    costs: pd.Series | None = None,
    trades: pd.DataFrame | None = None,
) -> dict:
    r = equity.pct_change().dropna()
    if r.empty:
        return {}
    excess = r - (rf.reindex(r.index).fillna(0.0) if rf is not None else 0.0)
    years = len(r) / PERIODS
    cagr = (equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1
    vol = r.std() * math.sqrt(PERIODS)
    sharpe = excess.mean() / excess.std() * math.sqrt(PERIODS) if excess.std() > 0 else float("nan")
    drawdown = equity / equity.cummax() - 1
    monthly = equity.resample("ME").last().pct_change().dropna()
    out = {
        "start": str(equity.index[0].date()),
        "end": str(equity.index[-1].date()),
        "years": round(years, 2),
        "cagr": cagr,
        "ann_vol": vol,
        "sharpe": sharpe,
        # Lo (2002) iid standard error of an annualised Sharpe estimated from daily data
        "sharpe_se": math.sqrt((1 + sharpe**2 / (2 * PERIODS)) / years) if years > 0 else None,
        "max_drawdown": float(drawdown.min()),
        "worst_month": float(monthly.min()) if len(monthly) else None,
        "final_equity": float(equity.iloc[-1]),
    }
    out["sharpe_t"] = sharpe * math.sqrt(years)
    mean_eq = float(equity.mean())
    if costs is not None:
        out["cost_drag_ann"] = float(costs.sum()) / mean_eq / years
    if trades is not None and len(trades):
        # one-way turnover: half the traded notional, per year, relative to average equity
        out["turnover_ann_one_way"] = float(trades["notional"].sum()) / 2 / mean_eq / years
        out["n_fills"] = len(trades)
    else:
        out["turnover_ann_one_way"] = 0.0
        out["n_fills"] = 0
    return {k: (float(v) if isinstance(v, (np.floating,)) else v) for k, v in out.items()}
