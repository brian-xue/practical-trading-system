"""H-E2 forward collector logic (docs/prereg/H_E2_FORWARD_SPEC.md, frozen 2026-12-18).

Pure functions, so the timing and selection rules can be tested without the network. The script
``scripts/forward_8k.py`` downloads the inputs on Brian's Mac and writes the record.

Each evening after a session T closes (16:00, or 13:00 on an early close, plus the 60-minute bar
latency) and before the next session N opens at 09:30, the collector looks for core material
agreement events whose reaction window ends at T's close. Those trade at N's open, so they form
the record whose decision date is N. Every time below comes from ``edgar.event_timeline``, the
same function behind the historical counts.

Events whose window ended before T and that no earlier record holds were missed (a run that did
not happen, a late EDGAR entry, a membership change learned later). They never enter the primary
record; they go to a separate diagnostic list labelled late, with the time they were found
(spec section 3).
"""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from pts.data import edgar, eightk

NY = "America/New_York"
SIGNAL_ID = "he2_ma_reaction_spread_v1"
STRATEGY_ID = "HE2"
VERSION = "v1"
SPEC = "docs/prereg/H_E2_FORWARD_SPEC.md"
BAR_LATENCY_MINUTES = 60.0
PROCESSING_MINUTES = 30.0
OPEN_HOUR = 9.5
NOT_CORE = ("2.03", "2.01", "5.02")  # co-filed items that move a 1.01 filing out of the core subset
ACCEPTANCE_READING = "utc"  # validated in C-0 (submissions JSON acceptance time is UTC)
LOOKBACK_DAYS = 21


class WindowError(ValueError):
    """The collector was run outside an evening window."""


def run_window(
    now: datetime,
    sessions: pd.DatetimeIndex,
    close_hours: pd.Series,
    *,
    allow_late: bool = False,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """(T, N) for a run at ``now``: T is the latest session whose close plus the bar latency has
    passed, N the next session. Raises if N's 09:30 open has already passed, because then the
    events due for N can no longer be recorded on time. ``allow_late`` skips that check; only a
    dry run, which writes nothing, uses it."""
    local = pd.Timestamp(now).tz_convert(NY).tz_localize(None)
    sessions = pd.DatetimeIndex(sessions).normalize()
    ch = close_hours.reindex(sessions).fillna(16.0)
    ready = sessions + pd.to_timedelta(ch.to_numpy(), unit="h") + pd.Timedelta(minutes=BAR_LATENCY_MINUTES)
    done = np.flatnonzero(ready <= local)
    if len(done) == 0 or done[-1] + 1 >= len(sessions):
        raise WindowError("the trading calendar does not cover this run time")
    t, n = sessions[done[-1]], sessions[done[-1] + 1]
    if not allow_late and local >= n + pd.Timedelta(hours=OPEN_HOUR):
        raise WindowError(
            f"too late: the record for {n.date()} had to be written before its 09:30 open; "
            f"the next window opens after {n.date()}'s close"
        )
    return t, n


def candidates(
    filings: pd.DataFrame,
    member_ciks: set[int],
    sessions: pd.DatetimeIndex,
    close_hours: pd.Series,
) -> tuple[pd.DataFrame, dict]:
    """Core material agreement events with their timeline (spec section 2).

    ``filings`` is the output of ``eightk.eightk_events`` for the member companies, with
    ``acceptance_local`` already read the validated way. Steps: original 8-Ks; item 1.01; member
    on the filing date; one filing per issuer per first market response session (the earliest
    accepted, among all 1.01 filings, as in the historical counts); core subset (no co-filed
    2.03, 2.01, 5.02 or 2.02); no earnings 8-K known by the entry open. Returns the events and the
    count after each step."""
    steps: dict[str, int] = {}
    orig = filings[~filings["is_amendment"].astype(bool)].copy()
    orig = orig[orig["acceptance_local"].notna()]
    tl = edgar.event_timeline(
        orig["acceptance_local"],
        sessions,
        close_hours,
        estimand="reaction",
        processing_minutes=PROCESSING_MINUTES,
        bar_latency_minutes=BAR_LATENCY_MINUTES,
    )
    orig = orig.join(tl.drop(columns=["announcement_timestamp"]))
    orig["earnings_known"] = eightk.earnings_known_at_entry(
        orig, orig["portfolio_entry_session"], sessions, processing_minutes=PROCESSING_MINUTES
    )
    ma = orig[orig["material_agreement"].astype(bool)]
    steps["original_1_01_filings"] = len(ma)
    ma = ma[ma["cik"].astype(int).isin(member_ciks)]
    steps["members"] = len(ma)
    ma = ma.dropna(subset=["first_market_response_session"]).sort_values("acceptance_local")
    ma = ma.drop_duplicates(["cik", "first_market_response_session"], keep="first")
    steps["one_per_issuer_session"] = len(ma)
    items = ma["items"].astype(str).map(lambda s: {x for x in s.split(",") if x})
    core = ~items.map(lambda it: bool(it & set(NOT_CORE))) & ~ma["earnings"].astype(bool)
    ma = ma[core]
    steps["core"] = len(ma)
    ma = ma[~ma["earnings_known"]]
    steps["no_earnings_known_at_entry"] = len(ma)
    return ma.reset_index(drop=True), steps


def split_due_and_late(
    events: pd.DataFrame, t: pd.Timestamp, recorded_accessions: set[str], activation: pd.Timestamp
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Events due tonight (window ends at T's close) and events missed (window ended earlier,
    entry on or after activation, in no record so far)."""
    end = pd.to_datetime(events["reaction_window_end"])
    due = events[end == t]
    missed = events[
        (end < t)
        & (pd.to_datetime(events["portfolio_entry_session"]) >= activation)
        & ~events["accession"].astype(str).isin(recorded_accessions)
    ]
    return due.reset_index(drop=True), missed.reset_index(drop=True)


def pick_symbol(
    cik: int, cik_symbols: dict[int, list[str]], have: set[tuple[str, pd.Timestamp]], need: list
) -> str | None:
    """The issuer's member symbol with a bar on every session in ``need`` (share classes: the
    first in alphabetical order)."""
    for s in sorted(cik_symbols.get(int(cik), [])):
        if all((s, pd.Timestamp(d)) in have for d in need):
            return s
    return None


def reactions(
    due: pd.DataFrame, closes: pd.DataFrame, cik_symbols: dict[int, list[str]], benchmark: str = "SPY"
) -> tuple[pd.DataFrame, list[dict]]:
    """Reaction of each due event: the stock's close-to-close return over the window minus the
    benchmark's over the same closes. ``closes`` has symbol, session, close. Events without both
    closes, or with a zero reaction, are skipped with a reason. The entry-session bar is checked
    when the outcome is valued, since it is not known before the open."""
    c = closes[np.isfinite(closes["close"]) & (closes["close"] > 0)]
    px = {
        (s, pd.Timestamp(d)): float(v) for s, d, v in zip(c["symbol"], c["session"], c["close"], strict=False)
    }
    have = set(px)
    rows, skipped = [], []
    for r in due.itertuples(index=False):
        a, b = pd.Timestamp(r.reaction_window_start), pd.Timestamp(r.reaction_window_end)
        sym = pick_symbol(r.cik, cik_symbols, have, [a, b])
        base = {"accession": str(r.accession), "cik": int(r.cik)}
        if sym is None:
            skipped.append({**base, "reason": "no member symbol with both reaction closes"})
            continue
        if (benchmark, a) not in have or (benchmark, b) not in have:
            skipped.append({**base, "symbol": sym, "reason": f"no {benchmark} close"})
            continue
        stock = px[(sym, b)] / px[(sym, a)] - 1.0
        bench = px[(benchmark, b)] / px[(benchmark, a)] - 1.0
        react = stock - bench
        if react == 0.0:
            skipped.append({**base, "symbol": sym, "reason": "zero reaction"})
            continue
        rows.append(
            {
                **base,
                "symbol": sym,
                "items": str(r.items),
                "acceptance_raw": str(r.acceptance_raw),
                "stock_return": stock,
                "benchmark_return": bench,
                "reaction": react,
                "direction": 1.0 if react > 0 else -1.0,
                **{k: str(getattr(r, k)) for k in edgar.TIMELINE_COLUMNS if k != "announcement_timestamp"},
                "announcement_timestamp": str(r.acceptance_local),
            }
        )
    out = pd.DataFrame(rows)
    if not out.empty and out["symbol"].duplicated().any():
        # two issuers cannot share a symbol; keep the first and report the rest
        dup = out[out["symbol"].duplicated()]
        skipped += [
            {"accession": a, "cik": int(c), "reason": "symbol already used"}
            for a, c in zip(dup["accession"], dup["cik"], strict=False)
        ]
        out = out[~out["symbol"].duplicated()]
    return out.reset_index(drop=True), skipped
