"""Data-quality checks for daily bars.

The rules for ordering, duplicates, OHLC sanity, missing and stale sessions are ported
from the legacy validator (brian-xue/personal-trading-system@a5dea84,
app/services/market_data_validator.py) to work on DataFrames. Added here: extreme-move
and zero-volume warnings, and a check that knowledge_time is never before the session.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np
import pandas as pd


@dataclass
class BarQualityReport:
    valid: bool
    n_rows: int
    symbols: list[str]
    first_session: str | None
    last_session: str | None
    missing_sessions: dict[str, list[str]] = field(default_factory=dict)
    duplicate_sessions: dict[str, list[str]] = field(default_factory=dict)
    invalid_bars: list[str] = field(default_factory=list)
    stale_symbols: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


def expected_sessions(start: pd.Timestamp, end: pd.Timestamp, calendar: str = "XNYS") -> pd.Index:
    import exchange_calendars as xcals

    # The library builds only ~20 years of sessions by default; ask for the range we need so
    # older windows are checked instead of silently clipped.
    cal = xcals.get_calendar(calendar, start=pd.Timestamp(start).strftime("%Y-%m-%d"))
    start = max(pd.Timestamp(start), cal.first_session)
    end = min(pd.Timestamp(end), cal.last_session)
    return pd.DatetimeIndex(cal.sessions_in_range(start, end)).tz_localize(None)


def validate_bars(
    bars: pd.DataFrame,
    sessions: pd.Index,
    *,
    expected_latest: pd.Timestamp | None = None,
    extreme_move: float = 0.25,
) -> BarQualityReport:
    sessions = pd.DatetimeIndex(sessions)
    latest = pd.Timestamp(expected_latest) if expected_latest is not None else sessions.max()
    report = BarQualityReport(
        valid=True,
        n_rows=len(bars),
        symbols=sorted(bars["symbol"].unique().tolist()) if len(bars) else [],
        first_session=str(bars["session"].min().date()) if len(bars) else None,
        last_session=str(bars["session"].max().date()) if len(bars) else None,
    )
    for symbol, g in bars.groupby("symbol", sort=True):
        dates = pd.DatetimeIndex(g["session"])
        if not dates.is_monotonic_increasing:
            report.invalid_bars.append(f"{symbol}: bars are not ordered by session")
        dup = dates[dates.duplicated()]
        if len(dup):
            report.duplicate_sessions[symbol] = [str(d.date()) for d in dup.unique()]
            numeric = g[["session", "open", "high", "low", "close", "volume"]]
            conflicting = numeric[numeric["session"].isin(dup)].drop_duplicates()
            if len(conflicting) > len(dup.unique()):
                report.invalid_bars.append(f"{symbol}: conflicting duplicate sessions")
            else:
                report.warnings.append(f"{symbol}: identical duplicates")
        o, h, low, c, v = (g[k].to_numpy(dtype=float) for k in ("open", "high", "low", "close", "volume"))
        bad = (np.vstack([o, h, low, c]) <= 0).any(axis=0)
        bad = bad | (h < np.maximum.reduce([o, c, low]) - 1e-9)
        bad = bad | (low > np.minimum.reduce([o, c, h]) + 1e-9)
        bad = bad | (v < 0)
        for d in dates[bad]:
            report.invalid_bars.append(f"{symbol}:{d.date()}: OHLC/volume inconsistent")
        if "knowledge_time" in g:
            kt = pd.to_datetime(g["knowledge_time"], utc=True).dt.tz_localize(None)
            early = dates[(kt < dates).to_numpy()]
            for d in early:
                report.invalid_bars.append(f"{symbol}:{d.date()}: knowledge_time before session")
        first = dates.min()
        required = sessions[(sessions >= first) & (sessions <= latest)]
        absent = required.difference(dates)
        if len(absent):
            report.missing_sessions[symbol] = [str(d.date()) for d in absent]
        if dates.max() < latest:
            report.stale_symbols.append(symbol)
        rets = pd.Series(c, index=dates).pct_change().abs()
        for d, r in rets[rets > extreme_move].items():
            report.warnings.append(f"{symbol}:{d.date()}: close-to-close move {r:.1%}")
        zero_vol = int((v == 0).sum())
        if zero_vol:
            report.warnings.append(f"{symbol}: {zero_vol} zero-volume sessions")
    report.valid = not (
        report.missing_sessions
        or report.invalid_bars
        or report.stale_symbols
        or any("conflicting" in s for s in report.invalid_bars)
    )
    return report
