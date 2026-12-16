"""H-6 features and labels on the point-in-time S&P 500 panel.

Every feature on decision date t uses only data known at the close of t. Features are the
H-2 price factors plus the H-4 event data, chosen from the literature before any H-6 result:

  mom_12_1        total return t-252 .. t-21 (Jegadeesh-Titman 1993)
  mom_6_1         total return t-126 .. t-21
  rev_1m          return t-21 .. t (short-term reversal; Jegadeesh 1990)
  vol_252         std of daily returns, 252 sessions (low-vol anomaly; Ang et al. 2006)
  vol_63          std of daily returns, 63 sessions
  max_ret_21      largest daily return in 21 sessions (Bali-Cakici-Whitelaw 2011)
  high_52w        close / 252-session high close (George-Hwang 2004)
  dollar_vol_63   log mean daily dollar volume, 63 sessions (liquidity / size proxy)
  ear_latest      latest earnings announcement return known within 126 sessions (H-4)
  days_since_ear  sessions since that return became known, capped at 126
  insider_n_126   officer/director open-market purchases known within 126 sessions (H-4)
  insider_val_126 log(1 + dollar value of those purchases)

Each feature is ranked across the names eligible on that date and scaled to [-0.5, 0.5];
a missing value gets 0 (the middle). The label is the next-period return (close of t to the
close of the next decision date), ranked the same way across eligible names; its raw value
in excess of the eligible equal-weight mean is kept as ``fwd_excess`` for evaluation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pts.features import residual
from pts.strategies import events as ev

FEATURES = [
    "mom_12_1",
    "mom_6_1",
    "rev_1m",
    "vol_252",
    "vol_63",
    "max_ret_21",
    "high_52w",
    "dollar_vol_63",
    "ear_latest",
    "days_since_ear",
    "insider_n_126",
    "insider_val_126",
]

EVENT_WINDOW = 126


def _earnings_frames(events, close_raw, member) -> tuple[pd.DataFrame, pd.DataFrame]:
    idx, cols = close_raw.index, close_raw.columns
    nan = pd.DataFrame(np.nan, index=idx, columns=cols)
    if events is None or len(events) == 0:
        return nan, nan.copy()
    ear = ev.announcement_returns(events, close_raw, member)
    if ear.empty:
        return nan, nan.copy()
    ear = ear.drop_duplicates(["symbol", "known_session"], keep="last")
    val = ear.pivot(index="known_session", columns="symbol", values="ear").reindex(index=idx, columns=cols)
    pos = pd.DataFrame(
        np.arange(len(idx), dtype=float)[:, None].repeat(len(cols), 1), index=idx, columns=cols
    )
    known_pos = pos.where(val.notna())
    latest = val.ffill(limit=EVENT_WINDOW - 1)
    days = (pos - known_pos.ffill()).clip(upper=EVENT_WINDOW)
    return latest, days.fillna(EVENT_WINDOW)


def _insider_frames(purchases, index, cols) -> tuple[pd.DataFrame, pd.DataFrame]:
    zero = pd.DataFrame(0.0, index=index, columns=cols)
    if purchases is None or len(purchases) == 0:
        return zero, zero.copy()
    p = ev.qualifying_purchases(purchases, min_value=0.0, owners=("officer", "director"))
    p = p[p["symbol"].isin(cols)].copy()
    p["known"] = ev.insider_known_sessions(p, index)
    p = p.dropna(subset=["known"])
    if p.empty:
        return zero, zero.copy()
    g = p.groupby(["known", "symbol"])["value"].agg(["size", "sum"])
    n = g["size"].unstack().reindex(index=index, columns=cols).fillna(0.0)
    v = g["sum"].unstack().reindex(index=index, columns=cols).fillna(0.0)
    roll = dict(window=EVENT_WINDOW, min_periods=1)
    return n.rolling(**roll).sum(), np.log1p(v.rolling(**roll).sum().clip(lower=0.0))


def daily_features(
    close: pd.DataFrame,
    close_raw: pd.DataFrame,
    volume: pd.DataFrame | None,
    member: pd.DataFrame,
    earnings_events: pd.DataFrame | None = None,
    insider_purchases: pd.DataFrame | None = None,
) -> dict[str, pd.DataFrame]:
    """Raw (unranked) daily feature frames, sessions x symbols."""
    r = close_raw.pct_change(fill_method=None)
    out = {
        "mom_12_1": close.shift(21) / close.shift(252) - 1.0,
        "mom_6_1": close.shift(21) / close.shift(126) - 1.0,
        "rev_1m": close / close.shift(21) - 1.0,
        "vol_252": r.rolling(252, min_periods=200).std(),
        "vol_63": r.rolling(63, min_periods=50).std(),
        "max_ret_21": r.rolling(21, min_periods=15).max(),
        "high_52w": close / close.rolling(252, min_periods=200).max(),
    }
    if volume is not None:
        dv = (close_raw * volume.reindex_like(close_raw)).rolling(63, min_periods=40).mean()
        out["dollar_vol_63"] = np.log(dv.where(dv > 0))
    else:
        out["dollar_vol_63"] = pd.DataFrame(np.nan, index=close.index, columns=close.columns)
    out["ear_latest"], out["days_since_ear"] = _earnings_frames(earnings_events, close_raw, member)
    out["insider_n_126"], out["insider_val_126"] = _insider_frames(
        insider_purchases, close.index, close.columns
    )
    return out


def rank_normalize(frame: pd.DataFrame, mask: pd.DataFrame) -> pd.DataFrame:
    """Cross-sectional rank of each row among ``mask`` names, scaled to [-0.5, 0.5]; ties
    share their average rank; masked-out or missing values become NaN (callers fill 0)."""
    x = frame.where(mask)
    n = x.notna().sum(axis=1)
    rk = x.rank(axis=1, method="average")
    return rk.sub(0.5).div(n.where(n > 0), axis=0) - 0.5


def build_dataset(
    close: pd.DataFrame,
    *,
    close_raw: pd.DataFrame,
    eligible: pd.DataFrame,
    member: pd.DataFrame,
    dates: pd.DatetimeIndex,
    volume: pd.DataFrame | None = None,
    earnings_events: pd.DataFrame | None = None,
    insider_purchases: pd.DataFrame | None = None,
    features: list[str] | None = None,
    include_endings: bool = False,
) -> pd.DataFrame:
    """One row per (decision date, eligible name): ranked features, ranked label, raw label.

    ``include_endings`` (Stage 2): a name whose price series ends inside the label period
    keeps its last price (with any delisting return already applied to ``close``), so its
    label is the return a holder got, as in the simulator, instead of a missing value. The
    Stage 1 default drops such names from the labels.

    The label of date t ends at the next decision date, so it is NaN on the last date. A
    model may train on a row only once its label end is on or before the fit date
    (``label_end`` column)."""
    features = features or FEATURES
    raw = daily_features(close, close_raw, volume, member, earnings_events, insider_purchases)
    dates = pd.DatetimeIndex(dates)
    elig = eligible.loc[dates].astype(bool)
    res_names = [f for f in features if f in residual.DECISION_FEATURES]
    if res_names:  # E-2: residual features, computed on the decision dates only
        raw = {**raw, **residual.decision_features(close_raw, eligible, dates)}
    cols = {}
    for f in features:
        cols[f] = rank_normalize(raw[f].loc[dates], elig).fillna(0.0)
    px = close.loc[dates]
    nxt = (close.ffill() if include_endings else close).loc[dates].shift(-1)
    fwd = nxt / px - 1.0
    fwd = fwd.where(elig)
    excess = fwd.sub(fwd.mean(axis=1), axis=0)
    label = rank_normalize(fwd, elig & fwd.notna())
    label_end = pd.Series([*list(dates[1:]), pd.NaT], index=dates)

    stacked = {f: cols[f].where(elig).stack(future_stack=True) for f in features}
    keep = elig.stack(future_stack=True)
    data = pd.DataFrame(stacked)[keep.to_numpy()]
    data.index = data.index.set_names(["date", "symbol"])
    data["label"] = label.stack(future_stack=True).reindex(data.index)
    data["fwd"] = fwd.stack(future_stack=True).reindex(data.index)
    data["fwd_excess"] = excess.stack(future_stack=True).reindex(data.index)
    data["label_end"] = label_end.reindex(data.index.get_level_values("date")).to_numpy()
    return data
