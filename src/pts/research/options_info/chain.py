"""Option chain normalization, quote quality and point-in-time availability.

A normalized chain has one row per contract. Times are timezone-aware UTC. Nothing is dropped
here: every problem becomes a flag, so that later counts of excluded rows are possible.

``time_basis`` says what ``quote_time`` means, because providers differ and the difference decides
whether a record may be used on an announcement day:

- ``quote``     the time of this bid/ask
- ``snapshot``  one stamp for the whole chain (the quote is no later than this)
- ``report``    the time a daily report was generated; the quote is no later than this
- ``unknown``   no usable time
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

NY = ZoneInfo("America/New_York")
TIME_BASES = ("quote", "snapshot", "report", "unknown")
COLUMNS = (
    "symbol", "session", "expiry", "strike", "right", "bid", "ask", "bid_size", "ask_size",
    "volume", "open_interest", "underlying", "quote_time", "time_basis", "available_at",
    "source", "multiplier",
)  # fmt: skip
REQUIRED = ("symbol", "session", "expiry", "strike", "right", "bid", "ask")
_RIGHTS = {"c": "C", "call": "C", "p": "P", "put": "P"}
DEFAULT_CLOSE = time(16, 0)


@dataclass(frozen=True)
class QualityRules:
    """Filter settings. Values are working assumptions, not tuned and not frozen."""

    max_rel_spread: float = 0.25  # (ask - bid) / mid
    min_tick_ratio: float = 2.0  # mid must be at least this many ticks, or the spread is meaningless
    tick: float = 0.01
    max_age_minutes: float = 15.0  # quote older than the reference time


def normalize(raw: pd.DataFrame, mapping: dict[str, str], *, source: str, time_basis: str) -> pd.DataFrame:
    """Rename and type a provider table. Raises on missing required columns or naive times."""
    if time_basis not in TIME_BASES:
        raise ValueError(f"time_basis must be one of {TIME_BASES}")
    df = raw.rename(columns={v: k for k, v in mapping.items()}).copy()
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise ValueError(f"missing required columns: {missing}")
    for c in COLUMNS:
        if c not in df.columns:
            df[c] = pd.NaT if c in ("quote_time", "available_at") else np.nan
    df["source"] = source
    df["multiplier"] = pd.to_numeric(df["multiplier"], errors="coerce").fillna(100.0)
    df["right"] = df["right"].astype(str).str.strip().str.lower().map(_RIGHTS)
    if df["right"].isna().any():
        raise ValueError("option right must be call/put or C/P")
    for c in ("strike", "bid", "ask", "bid_size", "ask_size", "volume", "open_interest", "underlying"):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype(float)
    for c in ("session", "expiry"):
        df[c] = pd.to_datetime(df[c]).dt.date
    for c in ("quote_time", "available_at"):
        s = pd.to_datetime(df[c], errors="raise")
        if s.notna().any():
            if s.dt.tz is None:
                raise ValueError(f"{c} has no timezone; convert with the provider's documented zone first")
            s = s.dt.tz_convert("UTC")
        else:
            s = pd.to_datetime(s, utc=True)
        df[c] = s
    df["time_basis"] = np.where(df["quote_time"].isna(), "unknown", time_basis)
    return df[list(COLUMNS)].reset_index(drop=True)


def flag_quotes(
    chain: pd.DataFrame, rules: QualityRules = QualityRules(), *, reference_time: datetime | None = None
) -> pd.DataFrame:
    """Add boolean ``q_*`` columns, ``mid``, ``rel_spread`` and ``usable``.

    ``q_age_unknown`` is separate from ``q_stale``: a record without a per-quote time can't pass or
    fail a staleness filter, and must not be counted as having passed it.
    """
    df = chain.copy()
    bid, ask = df["bid"], df["ask"]
    df["mid"] = (bid + ask) / 2.0
    with np.errstate(divide="ignore", invalid="ignore"):
        df["rel_spread"] = np.where(df["mid"] > 0, (ask - bid) / df["mid"], np.nan)
    df["q_missing"] = bid.isna() | ask.isna()
    df["q_zero_bid"] = ~df["q_missing"] & (bid <= 0)
    df["q_zero_ask"] = ~df["q_missing"] & (ask <= 0)
    df["q_crossed"] = ~df["q_missing"] & (bid > ask)
    df["q_locked"] = ~df["q_missing"] & (bid == ask) & (ask > 0)
    df["q_wide"] = df["rel_spread"] > rules.max_rel_spread
    df["q_sub_tick"] = df["mid"] < rules.min_tick_ratio * rules.tick
    df["q_expired"] = pd.to_datetime(df["expiry"]) < pd.to_datetime(df["session"])
    df["q_nonstandard"] = df["multiplier"] != 100.0
    key = ["symbol", "session", "expiry", "strike", "right", "multiplier"]
    df["q_duplicate"] = df.duplicated(key, keep=False)
    df["q_age_unknown"] = df["time_basis"] != "quote"
    df["q_stale"] = False
    if reference_time is not None:
        ref = pd.Timestamp(reference_time)
        if ref.tzinfo is None:
            raise ValueError("reference_time needs a timezone")
        age = (ref.tz_convert("UTC") - df["quote_time"]).dt.total_seconds() / 60.0
        known = df["time_basis"] == "quote"
        df["q_stale"] = known & (age > rules.max_age_minutes)
        df["q_after_reference"] = known & (age < 0)
    else:
        df["q_after_reference"] = False
    hard = [
        "q_missing", "q_zero_bid", "q_zero_ask", "q_crossed", "q_wide", "q_sub_tick", "q_expired",
        "q_nonstandard", "q_duplicate", "q_stale", "q_after_reference",
    ]  # fmt: skip
    df["usable"] = ~df[hard].any(axis=1)
    return df


def monotonicity_violations(flagged: pd.DataFrame) -> int:
    """Strike pairs whose bid/ask can't be reconciled with no-arbitrage ordering.

    Uses executable prices (bid of the one that should be cheaper above the ask of the dearer one),
    because mids of wide quotes cross harmlessly.
    """
    n = 0
    ok = flagged[~flagged["q_missing"]]
    for (_, right), g in ok.groupby(["expiry", "right"]):
        g = g.sort_values("strike")
        b, a = g["bid"].to_numpy(), g["ask"].to_numpy()
        if right == "C":
            n += int((b[1:] > a[:-1]).sum())
        else:
            n += int((b[:-1] > a[1:]).sum())
    return n


def trading_days(start: date, end: date, holidays=()) -> int:
    """Weekdays after ``start`` up to and including ``end``, minus ``holidays``."""
    if end < start:
        return -trading_days(end, start, holidays)
    one = np.timedelta64(1, "D")
    return int(
        np.busday_count(
            np.datetime64(start) + one,
            np.datetime64(end) + one,
            holidays=[np.datetime64(h) for h in holidays],
        )
    )


@dataclass(frozen=True)
class Availability:
    ok: bool
    reason: str


def usable_before_event(row_or_time, time_basis: str, announcement: datetime) -> Availability:
    """May this record stand for the market's view *before* the announcement?

    The stamp is an upper bound on the quote's time for every basis except ``unknown``. So a stamp
    at or before the announcement proves the quote is clean; a later ``snapshot`` or ``report``
    stamp is ambiguous, not proof of contamination, and is refused as ambiguous.
    """
    t = pd.Timestamp(row_or_time) if row_or_time is not None else pd.NaT
    a = pd.Timestamp(announcement)
    if a.tzinfo is None:
        raise ValueError("announcement time needs a timezone")
    if time_basis == "unknown" or pd.isna(t):
        return Availability(False, "no_quote_time")
    if t.tzinfo is None:
        raise ValueError("quote time needs a timezone")
    if t < a:
        return Availability(True, "stamped_before_event")
    return Availability(False, "after_event" if time_basis == "quote" else "ambiguous_time")


def available_at_decision(available_at, decision_time: datetime) -> Availability:
    """Could we have *had* this record when the decision was made? Separate from quote time."""
    if available_at is None or pd.isna(available_at):
        return Availability(False, "availability_unknown")
    a, d = pd.Timestamp(available_at), pd.Timestamp(decision_time)
    if a.tzinfo is None or d.tzinfo is None:
        raise ValueError("times need a timezone")
    return Availability(bool(a <= d), "available" if a <= d else "not_yet_available")


def session_close(session: date, close: time = DEFAULT_CLOSE) -> pd.Timestamp:
    """Regular close in UTC. Early closes must be passed explicitly."""
    return pd.Timestamp(datetime.combine(session, close, tzinfo=NY)).tz_convert("UTC")
