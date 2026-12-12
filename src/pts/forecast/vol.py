"""H-3: volatility forecasts for position sizing, from daily bars only.

All forecasts made on day t use bars up to and including t's close. They are forecasts of
the average daily variance over the next ``horizon`` sessions, returned as annualised vol.

Estimators (each one standard in the literature, nothing fitted here beyond HAR's OLS):
- ``sample``: rolling standard deviation of close-to-close returns (what H-1 uses).
- ``ewma``:   RiskMetrics exponentially weighted variance, lambda 0.94 (J.P. Morgan 1996).
- ``har``:    Corsi (2009) heterogeneous autoregression on a daily variance proxy:
              v(t+1..t+h) = b0 + bd * v_t + bw * mean(v_{t-4..t}) + bm * mean(v_{t-21..t}),
              fitted by OLS on an expanding window that only uses targets fully observed by t,
              refitted on each forecast date.

Daily variance proxies for HAR (intraday data would be better; daily ranges are the
standard free substitute):
- ``squared_return``: r_t^2, close-to-close log return.
- ``range``: overnight gap log(O_t/C_{t-1})^2 plus the Garman-Klass (1980) open-to-close
             range estimator. Uses open, high and low as well as close.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

PERIODS = 252
HAR_LAGS = (1, 5, 22)


def log_returns(close: pd.DataFrame) -> pd.DataFrame:
    return np.log(close).diff()


def daily_variance(
    close: pd.DataFrame,
    proxy: str = "squared_return",
    *,
    open_: pd.DataFrame | None = None,
    high: pd.DataFrame | None = None,
    low: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """One variance estimate per asset and session, in daily units."""
    r = log_returns(close)
    if proxy == "squared_return":
        return r**2
    if proxy != "range":
        raise ValueError(f"unknown variance proxy {proxy!r}")
    if open_ is None or high is None or low is None:
        raise ValueError("the range proxy needs open, high and low as well as close")
    o, h, lo, c = (x.reindex_like(close) for x in (open_, high, low, close))
    overnight = np.log(o / c.shift(1)) ** 2
    gk = 0.5 * np.log(h / lo) ** 2 - (2 * np.log(2) - 1) * np.log(c / o) ** 2
    v = overnight + gk
    # Bars that break high >= max(open, close) >= min(open, close) >= low, or give a
    # non-positive estimate, fall back to the squared close-to-close return.
    bad = (h < np.maximum(o, c)) | (lo > np.minimum(o, c)) | (lo <= 0) | ~(v > 0)
    return v.where(~bad, r**2)


def sample_vol(close: pd.DataFrame, window: int = 63) -> pd.DataFrame:
    """Annualised rolling vol of simple returns, exactly as H-1 computes it."""
    return close.pct_change().rolling(window).std() * np.sqrt(PERIODS)


def ewma_vol(close: pd.DataFrame, lam: float = 0.94, min_periods: int = 63) -> pd.DataFrame:
    r2 = log_returns(close) ** 2
    var = r2.ewm(alpha=1 - lam, adjust=False, min_periods=min_periods).mean()
    return np.sqrt(var * PERIODS)


def har_features(v: pd.Series) -> pd.DataFrame:
    d, w, m = HAR_LAGS
    return pd.DataFrame(
        {
            "d": v.rolling(d).mean(),
            "w": v.rolling(w).mean(),
            "m": v.rolling(m).mean(),
        }
    )


def har_vol(
    v: pd.DataFrame,
    dates: pd.DatetimeIndex,
    *,
    horizon: int = 21,
    min_obs: int = 504,
) -> pd.DataFrame:
    """HAR forecasts made on ``dates``: annualised vol over the next ``horizon`` sessions.

    v: daily variance proxy (sessions x assets). On each date t the model is fitted on rows
    s with s + horizon <= t (so the target mean(v_{s+1..s+horizon}) is known at t), then
    applied to the features at t. NaN until ``min_obs`` fitting rows exist. A forecast at or
    below zero (possible with OLS) falls back to the monthly component m_t.
    """
    out = pd.DataFrame(np.nan, index=dates, columns=v.columns)
    pos = {t: i for i, t in enumerate(v.index)}
    for col in v.columns:
        s = v[col]
        x = har_features(s)
        target = s[::-1].rolling(horizon).mean()[::-1].shift(-1)  # mean of v_{s+1..s+h}
        data = pd.concat([x, target.rename("y")], axis=1)
        for t in dates:
            i = pos.get(t)
            if i is None:
                continue
            fit = data.iloc[: max(i - horizon + 1, 0)].dropna()
            xt = x.iloc[i]
            if len(fit) < min_obs or xt.isna().any():
                continue
            a = np.column_stack([np.ones(len(fit)), fit[["d", "w", "m"]].to_numpy()])
            beta, *_ = np.linalg.lstsq(a, fit["y"].to_numpy(), rcond=None)
            f = float(beta[0] + beta[1:] @ xt.to_numpy())
            if not f > 0:
                f = float(xt["m"])
            out.loc[t, col] = np.sqrt(f * PERIODS)
    return out


def forecast_vol(
    close: pd.DataFrame,
    dates: pd.DatetimeIndex,
    estimator: str = "sample",
    *,
    window: int = 63,
    proxy: str = "squared_return",
    ohlc: dict[str, pd.DataFrame] | None = None,
    horizon: int = 21,
    min_obs: int = 504,
) -> pd.DataFrame:
    """Annualised vol forecasts on ``dates`` from one estimator (see module docstring)."""
    if estimator == "sample":
        return sample_vol(close, window).reindex(dates)
    if estimator == "ewma":
        return ewma_vol(close).reindex(dates)
    if estimator == "har":
        ohlc = ohlc or {}
        v = daily_variance(close, proxy, open_=ohlc.get("open"), high=ohlc.get("high"), low=ohlc.get("low"))
        return har_vol(v, dates, horizon=horizon, min_obs=min_obs)
    raise ValueError(f"unknown vol estimator {estimator!r}")


def realized_vol_forward(close: pd.DataFrame, dates: pd.DatetimeIndex, horizon: int = 21):
    """What actually happened: annualised vol from squared log returns over the next
    ``horizon`` sessions after each date (NaN where that window isn't complete)."""
    r2 = log_returns(close) ** 2
    fwd = r2[::-1].rolling(horizon).mean()[::-1].shift(-1)
    return np.sqrt(fwd * PERIODS).reindex(dates)
