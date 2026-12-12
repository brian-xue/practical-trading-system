"""Canonical in-memory layout for daily bars.

Bars are stored in long format, one row per (symbol, session). Every row carries its
provenance and a ``knowledge_time``: the earliest UTC time at which the row's values
could have been known. For a daily bar that is the session close. Adjusted prices are
restated whenever a later split or dividend happens, so the adjustment basis is only
known as of ``fetched_at``; returns computed from them are unaffected, but raw price
levels are not point-in-time. See docs/DATA.md.
"""

from __future__ import annotations

BAR_COLUMNS: tuple[str, ...] = (
    "symbol",
    "session",  # exchange session date (America/New_York), datetime64[ns] at midnight
    "open",
    "high",
    "low",
    "close",
    "volume",
    "vwap",
    "trade_count",
    "source",
    "feed",
    "adjustment",
    "knowledge_time",  # UTC timestamp when the bar's values were first knowable
    "fetched_at",  # UTC timestamp of the download (basis of the adjustment factors)
)

FACTOR_COLUMNS: tuple[str, ...] = ("session", "mkt_rf", "smb", "hml", "rf", "source", "fetched_at")
