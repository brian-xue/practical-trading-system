"""H-4 event signals in large caps: post-earnings drift and insider purchases.

Both are long-only, equal-weight among the S&P 500 members that have a live signal,
decided at each week's last session and filled at the next open. Abnormal returns are
measured against the equal-weight daily return of index members, so the signal and the
equal-weight member benchmark use the same universe.

Timing (no lookahead): an earnings event on its first tradable session d0 has an
announcement return measured from the close of d0-1 to the close of d0+1, so it is known
from the close of d0+1. A Form 4 is known from the first session after its filing date.
A decision on day t uses only signals known by t.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pts.strategies.trend import rebalance_dates


def equal_weight_member_return(close_raw: pd.DataFrame, member: pd.DataFrame) -> pd.Series:
    """Daily return of an equal-weight basket of the names that were index members the day
    before and have a real bar both days (ETF benchmarks are not members, so excluded)."""
    r = close_raw.pct_change(fill_method=None)
    member = member.reindex(index=close_raw.index, columns=close_raw.columns, fill_value=False)
    mask = member.shift(1, fill_value=False).astype(bool) & r.notna()
    return r.where(mask).mean(axis=1).fillna(0.0)


def abnormal_returns(close_raw: pd.DataFrame, member: pd.DataFrame) -> pd.DataFrame:
    r = close_raw.pct_change(fill_method=None)
    return r.sub(equal_weight_member_return(close_raw, member), axis=0)


def announcement_returns(events: pd.DataFrame, close_raw: pd.DataFrame, member: pd.DataFrame) -> pd.DataFrame:
    """Each event's two-day market-adjusted return, close(d0-1) to close(d0+1), and the
    session from which it is known (d0+1). Events without both prices are dropped."""
    idx = close_raw.index
    ew = equal_weight_member_return(close_raw, member)
    ew_growth = (1.0 + ew).cumprod()
    ev = events[events["symbol"].isin(close_raw.columns)].dropna(subset=["event_session"])
    pos = idx.searchsorted(pd.DatetimeIndex(ev["event_session"]))
    ok = (pos >= 1) & (pos + 1 < len(idx))
    pos_ok = pos[ok]
    ev = ev[ok].copy()
    ev = ev[idx[pos_ok] == pd.DatetimeIndex(ev["event_session"])]  # d0 must be a panel session
    pos = idx.searchsorted(pd.DatetimeIndex(ev["event_session"]))
    col = close_raw.columns.get_indexer(ev["symbol"])
    px = close_raw.to_numpy()
    before, after = px[pos - 1, col], px[pos + 1, col]
    g = ew_growth.to_numpy()
    ev["ear"] = after / before - 1.0 - (g[pos + 1] / g[pos - 1] - 1.0)
    ev["known_session"] = idx[pos + 1]
    ev["known_pos"] = pos + 1
    return ev.dropna(subset=["ear"]).sort_values("known_session").reset_index(drop=True)


def _decisions(index: pd.DatetimeIndex, rebalance: str) -> pd.DatetimeIndex:
    return rebalance_dates(index, rebalance)


def earnings_drift_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    close_raw: pd.DataFrame,
    earnings_events: pd.DataFrame,
    member: pd.DataFrame | None = None,
    hold: int = 63,
    quantile: float = 0.8,
    breakpoint_window: int = 252,
    min_events: int = 200,
    rebalance: str = "W",
) -> pd.DataFrame:
    """Hold names whose latest earnings announcement, known within the last ``hold``
    sessions, had an announcement return at or above the ``quantile`` of all announcement
    returns known in the trailing ``breakpoint_window`` sessions. Equal weight; cash when
    no name qualifies."""
    ear = announcement_returns(earnings_events, close_raw, eligible if member is None else member)
    dates = _decisions(close.index, rebalance)
    out = pd.DataFrame(0.0, index=dates, columns=close.columns)
    kpos = ear["known_pos"].to_numpy()
    vals = ear["ear"].to_numpy()
    syms = ear["symbol"].to_numpy()
    started = None
    for t in dates:
        p = close.index.get_loc(t)
        known = kpos <= p
        window = known & (kpos > p - breakpoint_window)
        if window.sum() < min_events:
            continue
        started = t if started is None else started
        cut = np.quantile(vals[window], quantile)
        recent = known & (kpos > p - hold)
        if not recent.any():
            continue
        latest = (
            pd.DataFrame({"s": syms[recent], "v": vals[recent], "k": kpos[recent]})
            .sort_values("k", kind="mergesort")
            .groupby("s")
            .last()
        )
        chosen = [s for s in latest.index[latest["v"] >= cut] if eligible.at[t, s]]
        if chosen:
            out.loc[t, chosen] = 1.0 / len(chosen)
    return out.iloc[0:0] if started is None else out.loc[started:]


def insider_known_sessions(purchases: pd.DataFrame, index: pd.DatetimeIndex) -> pd.Series:
    """First panel session strictly after each filing date (NaT past the panel end)."""
    pos = index.searchsorted(pd.DatetimeIndex(purchases["filing_date"]), side="right")
    out = pd.Series(pd.NaT, index=purchases.index, dtype="datetime64[ns]")
    ok = pos < len(index)
    out[ok] = index[pos[ok]]
    return out


def qualifying_purchases(
    purchases: pd.DataFrame,
    *,
    min_value: float = 25_000.0,
    owners: tuple[str, ...] = ("officer", "director"),
    exclude_10b5_1: bool = False,
) -> pd.DataFrame:
    p = purchases[purchases["value"] >= min_value]
    who = np.zeros(len(p), dtype=bool)
    for o in owners:
        who |= p[o].to_numpy(dtype=bool)
    p = p[who]
    if exclude_10b5_1:
        p = p[~p["rule_10b5_1"].astype(bool)]
    return p


def insider_purchase_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    insider_purchases: pd.DataFrame,
    hold: int = 126,
    min_value: float = 25_000.0,
    owners: tuple[str, ...] | list[str] = ("officer", "director"),
    exclude_10b5_1: bool = False,
    rebalance: str = "W",
    warmup: int = 126,
) -> pd.DataFrame:
    """Hold names with at least one qualifying open-market purchase by an officer or
    director known within the last ``hold`` sessions. Equal weight; cash when none. The
    first ``warmup`` sessions are skipped so the holding window is full from the start."""
    p = qualifying_purchases(
        insider_purchases, min_value=min_value, owners=tuple(owners), exclude_10b5_1=exclude_10b5_1
    )
    p = p[p["symbol"].isin(close.columns)].copy()
    p["known"] = insider_known_sessions(p, close.index)
    p = p.dropna(subset=["known"])
    kpos = close.index.get_indexer(pd.DatetimeIndex(p["known"]))
    syms = p["symbol"].to_numpy()
    dates = _decisions(close.index, rebalance)
    dates = dates[close.index.get_indexer(dates) >= warmup]
    out = pd.DataFrame(0.0, index=dates, columns=close.columns)
    for t in dates:
        pt = close.index.get_loc(t)
        live = (kpos <= pt) & (kpos > pt - hold)
        chosen = [s for s in np.unique(syms[live]) if eligible.at[t, s]]
        if chosen:
            out.loc[t, chosen] = 1.0 / len(chosen)
    return out


def event_car(
    ar: pd.DataFrame, symbols: np.ndarray, start_pos: np.ndarray, horizons: list[int]
) -> pd.DataFrame:
    """Cumulative abnormal return from the close of ``start_pos`` over each horizon
    (sum of daily abnormal returns over start+1 .. start+h; NaN past the panel end)."""
    a = ar.fillna(0.0).to_numpy()
    csum = np.vstack([np.zeros(a.shape[1]), np.cumsum(a, axis=0)])
    col = ar.columns.get_indexer(symbols)
    out = {}
    n = len(ar)
    for h in horizons:
        end = start_pos + h
        valid = (end < n) & (col >= 0)
        v = np.full(len(start_pos), np.nan)
        v[valid] = csum[end[valid] + 1, col[valid]] - csum[start_pos[valid] + 1, col[valid]]
        out[f"car_{h}"] = v
    return pd.DataFrame(out)


def month_clustered_t(values: pd.Series, dates: pd.Series) -> dict:
    """Mean of monthly means and its t-stat (events in one month count once together)."""
    m = pd.Series(values.to_numpy(), index=pd.DatetimeIndex(dates)).dropna()
    if m.empty:
        return {"mean": None, "t": None, "months": 0, "events": 0}
    monthly = m.groupby(m.index.to_period("M")).mean()
    se = monthly.std(ddof=1) / np.sqrt(len(monthly)) if len(monthly) > 1 else np.nan
    return {
        "mean": float(monthly.mean()),
        "t": float(monthly.mean() / se) if se and np.isfinite(se) and se > 0 else None,
        "months": len(monthly),
        "events": len(m),
    }
