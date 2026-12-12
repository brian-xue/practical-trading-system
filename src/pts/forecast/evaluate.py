"""Scoring volatility forecasts against what happened.

Losses are on variance (forecast F, realised RV, both annualised variances):
- QLIKE = RV/F - log(RV/F) - 1. Robust to noise in the realised proxy (Patton 2011) and
  the standard loss for comparing vol forecasts; it penalises under-forecasting more.
- MSE   = (RV - F)^2.
Diebold-Mariano (1995) tests whether two forecasts' mean losses differ, using a
Newey-West variance for the loss differences (HAC with ``lag`` lags).
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd


def qlike(realized_var: pd.DataFrame, forecast_var: pd.DataFrame) -> pd.DataFrame:
    ratio = realized_var / forecast_var
    return ratio - np.log(ratio) - 1


def mse(realized_var: pd.DataFrame, forecast_var: pd.DataFrame) -> pd.DataFrame:
    return (realized_var - forecast_var) ** 2


def newey_west_var(x: np.ndarray, lag: int) -> float:
    """Long-run variance of the mean of x (Bartlett kernel)."""
    x = x - x.mean()
    n = len(x)
    s = float(x @ x) / n
    for k in range(1, lag + 1):
        w = 1 - k / (lag + 1)
        s += 2 * w * float(x[k:] @ x[:-k]) / n
    return s / n


def diebold_mariano(loss_a: pd.Series, loss_b: pd.Series, lag: int = 3) -> dict:
    """Test of equal mean loss. Negative mean_diff means forecast a has the lower loss."""
    d = (loss_a - loss_b).dropna().to_numpy()
    n = len(d)
    if n < 10:
        return {"n": n, "mean_diff": float("nan"), "dm_stat": float("nan"), "p_value": float("nan")}
    var = newey_west_var(d, lag)
    stat = float(d.mean() / math.sqrt(var)) if var > 0 else float("nan")
    p = math.erfc(abs(stat) / math.sqrt(2)) if not math.isnan(stat) else float("nan")
    return {"n": n, "mean_diff": float(d.mean()), "dm_stat": stat, "p_value": p}
