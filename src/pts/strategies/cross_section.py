"""H-2 cross-sectional tilts in large caps: momentum and low volatility, monthly, long-only,
equal weight, with a holding buffer. Literature defaults, nothing tuned:

- momentum: total return from t-252 to t-21 sessions (12-1 months; Jegadeesh-Titman 1993,
  Carhart 1997, Asness-Moskowitz-Pedersen 2013).
- low volatility: lowest standard deviation of daily returns over 252 sessions
  (Ang-Hodrick-Xing-Zhang 2006, Baker-Bradley-Wurgler 2011).
- top 20% of eligible names by score; a name already held stays while it ranks in the top
  30% (the buffer cuts turnover; Novy-Marx and Velikov 2016 on cost mitigation).

Every decision uses data up to and including the decision close; fills are the
simulator's (next open).

Status (2026-12-12): the H-2 portfolio variants built from these functions were tested and
frozen (H-2-0001..0005, not supported). The score functions are kept as factor inputs for
later work; a failed portfolio construction is not evidence against the factor itself.
"""

from __future__ import annotations

from itertools import pairwise

import numpy as np
import pandas as pd

from pts.strategies.trend import rebalance_dates


def momentum_scores(close: pd.DataFrame, lookback: int = 252, skip: int = 21) -> pd.DataFrame:
    return close.shift(skip) / close.shift(lookback) - 1.0


def low_vol_scores(close_raw: pd.DataFrame, window: int = 252, min_obs: int = 200) -> pd.DataFrame:
    """Higher score = lower volatility. Returns are taken between real bars only."""
    rets = close_raw.pct_change(fill_method=None)
    return -rets.rolling(window, min_periods=min_obs).std()


def select_with_buffer(
    scores: pd.DataFrame,
    eligible: pd.DataFrame,
    dates: pd.DatetimeIndex,
    *,
    top: float = 0.2,
    keep: float = 0.3,
) -> pd.DataFrame:
    """Equal-weight top-``top`` names by score among eligible names with a score; names held
    at the previous decision stay while they rank inside the top ``keep``."""
    out = pd.DataFrame(0.0, index=dates, columns=scores.columns)
    held: set[str] = set()
    for t in dates:
        s = scores.loc[t].where(eligible.loc[t]).dropna()
        if s.empty:
            held = set()
            continue
        order = list(s.sort_values(ascending=False, kind="mergesort").index)
        n = len(order)
        n_target = max(1, round(top * n))
        n_keep = max(n_target, round(keep * n))
        kept = [x for x in order[:n_keep] if x in held]
        chosen = list(kept)
        for x in order:
            if len(chosen) >= n_target:
                break
            if x not in kept:
                chosen.append(x)
        out.loc[t, chosen] = 1.0 / len(chosen)
        held = set(chosen)
    return out.loc[out.sum(axis=1) > 0]


def exclude_with_buffer(
    scores: pd.DataFrame,
    eligible: pd.DataFrame,
    dates: pd.DatetimeIndex,
    *,
    drop: float = 0.2,
    keep_out: float = 0.3,
) -> pd.DataFrame:
    """H-8: every eligible name at equal weight except the lowest-``drop`` fraction by score
    among scored names. A name excluded at the previous decision stays out while it ranks in
    the lowest ``keep_out`` (the H-2 buffer, mirrored). Eligible names without a score are held,
    so the portfolio differs from the equal-weight benchmark only by the names it excludes.
    With ``drop=0`` it is the equal-weight benchmark."""
    dates = pd.DatetimeIndex(dates)
    elig = eligible.reindex(index=dates, columns=scores.columns, fill_value=False).astype(bool)
    excluded = pd.DataFrame(False, index=dates, columns=scores.columns)
    if drop > 0:
        out_w = select_with_buffer(-scores, eligible, dates, top=drop, keep=keep_out)
        excluded.loc[out_w.index] = out_w.reindex(columns=scores.columns, fill_value=0.0) > 0
    held = elig & ~excluded
    held = held.loc[held.any(axis=1)].astype(float)
    return held.div(held.sum(axis=1), axis=0)


def low_vol_filter_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    close_raw: pd.DataFrame | None = None,
    window: int = 252,
    min_obs: int = 200,
    drop: float = 0.2,
    keep_out: float = 0.3,
    rebalance: str = "ME",
) -> pd.DataFrame:
    """H-8: equal weight minus the highest-volatility ``drop`` fraction."""
    scores = low_vol_scores(close if close_raw is None else close_raw, window, min_obs)
    return exclude_with_buffer(
        scores, eligible, _decision_dates(eligible, rebalance), drop=drop, keep_out=keep_out
    )


def tilt_weights(scores: pd.DataFrame, eligible: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Continuous long-only tilt (Stage 2, E-1): every eligible name with a score, weight
    proportional to its score rank (1 = lowest, N = highest), so weights run from about 0 to
    2/N and the active weight against equal weight is linear in rank. Depends on the order of
    the scores only, like the top-fifth rule."""
    out = pd.DataFrame(0.0, index=dates, columns=scores.columns)
    for t in dates:
        s = scores.loc[t].where(eligible.loc[t]).dropna()
        if s.empty:
            continue
        r = s.rank(method="average")
        out.loc[t, r.index] = (r / r.sum()).to_numpy()
    return out.loc[out.sum(axis=1) > 0]


def construct(
    scores: pd.DataFrame,
    eligible: pd.DataFrame,
    construction: str = "top",
    *,
    top: float = 0.2,
    keep: float = 0.3,
) -> pd.DataFrame:
    """Portfolio rule from scores: ``top`` (top fifth, equal weight, 30% holding buffer) or
    ``tilt`` (continuous rank tilt over all eligible names)."""
    if construction == "top":
        return select_with_buffer(scores, eligible, scores.index, top=top, keep=keep)
    if construction == "tilt":
        return tilt_weights(scores, eligible, scores.index)
    raise ValueError(f"unknown construction {construction}")


def _decision_dates(eligible: pd.DataFrame, rebalance: str) -> pd.DatetimeIndex:
    dates = rebalance_dates(eligible.index, rebalance)
    return dates[eligible.loc[dates].any(axis=1).to_numpy()]


def momentum_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    lookback: int = 252,
    skip: int = 21,
    top: float = 0.2,
    keep: float = 0.3,
    rebalance: str = "ME",
) -> pd.DataFrame:
    scores = momentum_scores(close, lookback, skip)
    return select_with_buffer(scores, eligible, _decision_dates(eligible, rebalance), top=top, keep=keep)


def low_vol_weights(
    close: pd.DataFrame,
    *,
    eligible: pd.DataFrame,
    close_raw: pd.DataFrame | None = None,
    window: int = 252,
    min_obs: int = 200,
    top: float = 0.2,
    keep: float = 0.3,
    rebalance: str = "ME",
) -> pd.DataFrame:
    scores = low_vol_scores(close if close_raw is None else close_raw, window, min_obs)
    return select_with_buffer(scores, eligible, _decision_dates(eligible, rebalance), top=top, keep=keep)


def equal_weight_eligible(eligible: pd.DataFrame, rebalance: str = "ME") -> pd.DataFrame:
    """Benchmark: every eligible name at equal weight, rebalanced each period end."""
    dates = _decision_dates(eligible, rebalance)
    e = eligible.loc[dates].astype(float)
    return e.div(e.sum(axis=1), axis=0)


def long_short_spread(
    close: pd.DataFrame, scores: pd.DataFrame, eligible: pd.DataFrame, q: float = 0.2, rebalance: str = "ME"
) -> pd.Series:
    """Gross monthly return of equal-weight top-q minus bottom-q names (no costs, no buffer):
    a replication check against published factor returns, not a tradable strategy."""
    dates = _decision_dates(eligible, rebalance)
    px = close.loc[dates]
    fwd = px.shift(-1) / px - 1.0
    out = {}
    for t, nxt in pairwise(dates):
        s = scores.loc[t].where(eligible.loc[t]).dropna()
        if len(s) < 10:
            continue
        k = max(1, round(q * len(s)))
        order = s.sort_values(ascending=False, kind="mergesort").index
        r = fwd.loc[t]
        out[nxt] = float(np.nanmean(r[order[:k]]) - np.nanmean(r[order[-k:]]))
    return pd.Series(out, name="long_short")
