"""D-0: variance risk premium (VRP) overlays on an existing sleeve (plan rev 4, Track D-0).

Signals, all computed on month-end sessions from data public by that day's 16:15 New York
(VIX closes after the 16:00 stock close; the simulator fills on the next session's open):

- ``vrp_har`` (the hypothesis, Bekaert and Hoerova 2014): implied variance for the horizon
  minus the HAR forecast of realised variance over the same horizon. Implied variance is
  VIX^2/12 for 1 month and VIX3M^2/4 for 3 months (VIX3M is Cboe's 3-month index).
- ``vrp_trailing`` (control 1, Bollerslev, Tauchen and Zhou 2009): the same implied variance
  minus realised variance over the past 21 (or 63) sessions.
- ``har_vol`` (control 2): minus the HAR forecast variance, with no options input; it
  isolates what implied volatility adds beyond our own volatility forecast.
- ``none`` (control 3): the unmodified sleeve.

Realised variance: squared daily log returns of SPY (``spy_history``, the full SPY history
in the snapshot, so HAR and the ranks have a burn-in before the evaluation window).

Mapping to exposure (fixed before any run, docs/prereg/D0_VRP.md): on each month end the
signal's percentile rank among all month-end values so far (itself included, at least
``min_history_months``) is the exposure, 0 to 1; a higher VRP means a higher expected equity
premium, so more exposure. For the 3-month horizon the exposure is the mean of the last three
monthly exposures (three overlapping tranches). The sleeve's own weights are multiplied by the
exposure, so gross never exceeds the sleeve's. Before the rank has enough history the sleeve
runs at exposure 0.5 (the rank's mean), and the evaluation window starts later than that.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pts.data.store import pivot_field
from pts.forecast.vol import PERIODS, har_vol
from pts.strategies import trend

SIGNALS = ("none", "vrp_har", "vrp_trailing", "har_vol")
HORIZON_DAYS = {1: 21, 3: 63}
IMPLIED = {1: ("VIX", 12.0), 3: ("VIX3M", 4.0)}  # index, periods per year of that tenor


def _cboe_close(cboe_indices: pd.DataFrame, symbol: str) -> pd.Series:
    c = cboe_indices[cboe_indices["symbol"] == symbol].set_index("session")["close"].sort_index()
    return c[~c.index.duplicated(keep="last")].astype(float)


def spy_close(spy_history: pd.DataFrame) -> pd.Series:
    return pivot_field(spy_history, "close")["SPY"].dropna().sort_index()


def signals(
    spy: pd.Series,
    cboe_indices: pd.DataFrame,
    dates: pd.DatetimeIndex,
    horizon_months: int,
    har_min_obs: int = 504,
) -> pd.DataFrame:
    """The three signals (and their parts) on ``dates``, in variance units over the horizon."""
    h = HORIZON_DAYS[horizon_months]
    sym, per_year = IMPLIED[horizon_months]
    iv = (_cboe_close(cboe_indices, sym) / 100.0) ** 2 / per_year
    r2 = np.log(spy).diff() ** 2
    dates = pd.DatetimeIndex([d for d in dates if d in r2.index])
    har = har_vol(r2.to_frame("SPY"), dates, horizon=h, min_obs=har_min_obs)["SPY"]
    har_var = har**2 / PERIODS * h
    trailing = r2.rolling(h).sum().reindex(dates)
    implied = iv.reindex(dates)  # the same session's close only
    return pd.DataFrame(
        {
            "implied_var": implied,
            "har_var": har_var,
            "trailing_var": trailing,
            "vrp_har": implied - har_var,
            "vrp_trailing": implied - trailing,
            "har_vol": -har_var,
        },
        index=dates,
    )


def expanding_rank(x: pd.Series, min_history: int) -> pd.Series:
    """Percentile rank of each value among all values up to and including it (0 to 1)."""
    out = pd.Series(np.nan, index=x.index)
    vals = x.to_numpy(dtype=float)
    seen: list[float] = []
    for i, v in enumerate(vals):
        if np.isnan(v):
            continue
        seen.append(v)
        if len(seen) >= min_history:
            a = np.asarray(seen)
            out.iloc[i] = ((a < v).sum() + 0.5 * ((a == v).sum() - 1)) / (len(a) - 1)
    return out


def exposure(sig: pd.Series, horizon_months: int, min_history_months: int = 36) -> pd.Series:
    e = expanding_rank(sig, min_history_months)
    if horizon_months == 3:
        e = e.rolling(3, min_periods=3).mean()
    return e


# Predictive regression used by the D-0 locked test and the forward record
# (docs/prereg/D0_VRP_LOCKED.md).


def monthly_excess(spy: pd.Series, rf_daily: pd.Series) -> pd.DataFrame:
    """Monthly SPY return and risk-free return, month-end session to month-end session. The
    risk-free return is NaN for any month whose last session the series doesn't reach."""
    r = spy.resample("ME").last().pct_change()
    last_session = pd.Series(spy.index, index=spy.index).resample("ME").last()
    rf = (1 + rf_daily).resample("ME").prod() - 1
    rf = rf.reindex(r.index)
    rf[last_session.reindex(r.index) > rf_daily.index.max()] = np.nan
    return pd.DataFrame({"spy": r, "rf": rf})


def excess_targets(m: pd.DataFrame, h: int) -> pd.Series:
    """Excess return over months t+1..t+h, indexed by month-end t; NaN unless complete."""
    gross = (1 + m["spy"]).rolling(h).apply(np.prod, raw=True) / (1 + m["rf"]).rolling(h).apply(
        np.prod, raw=True
    )
    return (gross - 1).shift(-h)


def expanding_forecasts(
    y: pd.Series,
    x: pd.Series,
    eval_start: pd.Timestamp,
    eval_end: pd.Timestamp,
    h: int,
    fit_start: pd.Timestamp,
) -> pd.DataFrame:
    """One forecast per month-end in [eval_start, eval_end]: OLS on pairs whose target was
    complete at the forecast date (forecast month at most t - h months), and the mean."""
    df = pd.concat([y.rename("y"), x.rename("x")], axis=1).dropna(subset=["x"])
    df = df[df.index >= fit_start]
    rows = []
    for t in df.index[(df.index >= eval_start) & (df.index <= eval_end)]:
        cutoff = (t.to_period("M") - h).to_timestamp("M")
        train = df[(df.index <= cutoff)].dropna(subset=["y"])
        b = np.polyfit(train["x"], train["y"], 1)
        rows.append(
            {
                "t": t,
                "x": df.at[t, "x"],
                "y": df.at[t, "y"],
                "f_vrp": b[0] * df.at[t, "x"] + b[1],
                "f_mean": train["y"].mean(),
                "n_train": len(train),
            }
        )
    return pd.DataFrame(rows).set_index("t")


def _base_weights(close: pd.DataFrame, base: dict, ohlc: dict | None) -> pd.DataFrame:
    name = base.get("name", "fixed")
    if name == "fixed":
        return trend.fixed_weights(close, base["weights"], base.get("rebalance", "ME"))
    if name == "trend_vol_target":
        return trend.trend_vol_target_weights(close, **base.get("params", {}), ohlc=ohlc)
    raise ValueError(f"unknown base sleeve {name!r}")


def vrp_overlay_weights(
    close: pd.DataFrame,
    *,
    base: dict,
    signal: str = "none",
    horizon_months: int = 1,
    min_history_months: int = 36,
    har_min_obs: int = 504,
    spy_history: pd.DataFrame | None = None,
    cboe_indices: pd.DataFrame | None = None,
    ohlc: dict | None = None,
) -> pd.DataFrame:
    if signal not in SIGNALS:
        raise ValueError(f"unknown signal {signal!r}")
    if horizon_months not in HORIZON_DAYS:
        raise ValueError("horizon_months must be 1 or 3")
    w = _base_weights(close, base, ohlc)
    if signal == "none":
        return w
    if spy_history is None or cboe_indices is None:
        raise ValueError("VRP overlays need spy_history and cboe_indices in the snapshot")
    spy = spy_close(spy_history)
    month_ends = trend.rebalance_dates(spy.index, "ME")
    month_ends = month_ends[month_ends <= close.index[-1]]
    sig = signals(spy, cboe_indices, month_ends, horizon_months, har_min_obs)[signal]
    e = exposure(sig, horizon_months, min_history_months)
    # each decision uses the latest month-end exposure on or before it; 0.5 until defined
    e_on = e.reindex(e.index.union(w.index)).ffill().reindex(w.index).fillna(0.5)
    return w.mul(e_on, axis=0)
