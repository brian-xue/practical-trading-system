"""H-1: time-series trend with volatility-scaled position sizes (long/flat).

Signal per asset on a decision date t (uses closes up to and including t only):
    s_i = mean over lookbacks L of 1[close_t / close_{t-L} - 1 > 0]        in [0, 1]
Size:
    w_i = s_i * (target_vol / sigma_i) / N,   sigma_i = annualised vol over vol_window
then all weights are scaled down so that sum(w) <= max_gross. Unused weight is cash.

This is the standard multi-lookback trend rule of Moskowitz-Ooi-Pedersen (2012) and
Hurst-Ooi-Pedersen (2017) in its simplest long-only form, with inverse-volatility sizing
(H-3 in its simplest form). Parameters come from that literature, not from fitting here.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def rebalance_dates(index: pd.DatetimeIndex, frequency: str = "ME") -> pd.DatetimeIndex:
    """Last available session of each period (e.g. month-end sessions)."""
    s = pd.Series(index, index=index)
    return pd.DatetimeIndex(s.groupby(index.to_period(frequency[0])).max().to_numpy())


def trend_vol_target_weights(
    close: pd.DataFrame,
    *,
    lookbacks: tuple[int, ...] = (21, 63, 126, 252),
    vol_window: int = 63,
    target_vol: float = 0.10,
    max_gross: float = 1.0,
    rebalance: str = "ME",
) -> pd.DataFrame:
    close = close.sort_index()
    n = close.shape[1]
    signals = sum((close / close.shift(lb) - 1 > 0).astype(float) for lb in lookbacks)
    signals = signals / len(lookbacks)
    enough_history = close.notna() & close.shift(max(lookbacks)).notna()
    sigma = close.pct_change().rolling(vol_window).std() * np.sqrt(252)
    raw = signals * (target_vol / sigma) / n
    raw = raw.where(enough_history, 0.0).fillna(0.0)
    gross = raw.sum(axis=1)
    scale = np.minimum(1.0, max_gross / gross.where(gross > 0, np.inf))
    weights = raw.mul(scale, axis=0)
    dates = rebalance_dates(close.index, rebalance)
    dates = dates[dates >= close.index[max(lookbacks)]] if len(close) > max(lookbacks) else dates[:0]
    return weights.loc[dates]


def buy_and_hold_weights(close: pd.DataFrame, weights: dict[str, float]) -> pd.DataFrame:
    """One decision on the first session; never rebalanced afterwards."""
    w = pd.DataFrame(0.0, index=close.index[:1], columns=close.columns)
    for k, v in weights.items():
        w.loc[:, k] = v
    return w


def fixed_weights(close: pd.DataFrame, weights: dict[str, float], rebalance: str = "ME"):
    """Constant-mix benchmark rebalanced on period ends (e.g. equal weight)."""
    dates = rebalance_dates(close.index, rebalance)
    w = pd.DataFrame(0.0, index=dates, columns=close.columns)
    for k, v in weights.items():
        w.loc[:, k] = v
    first = pd.DataFrame(w.iloc[:1].to_numpy(), index=close.index[:1], columns=close.columns)
    return pd.concat([first, w]).loc[lambda x: ~x.index.duplicated()].sort_index()


def first_decision_aligned(weights: pd.DataFrame, start: pd.Timestamp) -> pd.DataFrame:
    """Drop decisions before ``start`` so strategy and benchmarks share one window."""
    return weights.loc[weights.index >= start]
