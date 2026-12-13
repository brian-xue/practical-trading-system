"""When a membership record became usable (Stage 1 audit, issue P0-1).

The fund-holdings universe (H-7, H-8) builds membership spells from N-PORT-P holdings that
start on each report's period end. The holdings describe that date correctly, but the SEC
published them up to 60 days later. ``shift_spells`` moves every spell boundary to the date
its report became public, so a backtest only uses a membership change after it was public:

    period_end   the Stage 1 behaviour (boundaries at the report period end)
    filing_date  each boundary moves to the filing date of the report that set it
    lag_days     each boundary moves ``lag_days`` calendar days later (60 = the N-PORT
                 deadline for the quarter's public report)

A spell starts at the report date d_i that first listed the stock and ends at the report date
d_j that first left it out, so both boundaries are report dates and both move. A spell that
shrinks to nothing after the move is dropped.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

MODES = ("period_end", "filing_date", "lag_days")


def load_filing_dates(path: str | Path, fund: str) -> dict[pd.Timestamp, pd.Timestamp]:
    """report_date -> filing_date of the filing whose holdings the snapshot used (the latest
    original N-PORT-P for that period, as the download kept the last one) from the file that
    scripts/fetch_nport_filing_dates.py writes."""
    rows = json.loads(Path(path).read_text())["funds"][fund.upper()]
    out: dict[pd.Timestamp, pd.Timestamp] = {}
    for r in rows:
        if r.get("form") != "NPORT-P" or not r.get("report_date"):
            continue
        rep, filed = pd.Timestamp(r["report_date"]), pd.Timestamp(r["filing_date"])
        out[rep] = max(out.get(rep, filed), filed)
    return out


def shift_spells(
    spells: pd.DataFrame,
    mode: str = "period_end",
    *,
    lag_days: int | None = None,
    filing_dates: dict[pd.Timestamp, pd.Timestamp] | None = None,
) -> pd.DataFrame:
    """Spells (symbol, start, end) with each boundary moved to when it became public."""
    if mode not in MODES:
        raise ValueError(f"unknown availability mode {mode}; use one of {MODES}")
    out = spells.copy()
    if mode == "period_end":
        return out
    if mode == "lag_days":
        if lag_days is None or lag_days < 0:
            raise ValueError("lag_days mode needs a non-negative lag_days")
        lag = pd.Timedelta(days=int(lag_days))
        out["start"] = out["start"] + lag
        out["end"] = out["end"] + lag  # NaT stays NaT (open-ended)
    else:
        if not filing_dates:
            raise ValueError("filing_date mode needs the report -> filing date map")
        fd = pd.Series(filing_dates)
        fd.index = pd.DatetimeIndex(fd.index)
        missing = sorted(set(out["start"]) - set(fd.index)) + sorted(set(out["end"].dropna()) - set(fd.index))
        if missing:
            raise ValueError(f"no filing date for report dates {[str(d.date()) for d in missing[:5]]}")
        if (pd.DatetimeIndex(fd.to_numpy()) < fd.index).any():
            raise ValueError("a filing date is before its report date")
        out["start"] = out["start"].map(fd)
        out["end"] = out["end"].map(lambda d: fd[d] if pd.notna(d) else pd.NaT)
    keep = out["end"].isna() | (out["end"] > out["start"])
    return out[keep].sort_values(["start", "symbol"], ignore_index=True)
