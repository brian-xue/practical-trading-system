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


# ----------------------------------------------------------------------------- Stage 2 (S2-0)
# "Public from" for every dataset (plan rev 4, sections 5.3 and 6.2): the time each record
# became publicly available, in UTC. Snapshots are not rewritten; the timestamp is derived
# at load time by a fixed rule per dataset, and each rule says how exact it is:
#
#   exact        the source gives the time (bar close, SEC acceptance time)
#   date_only    the source gives the date only; public from the end of that day (23:59 New
#                York), so a decision can use it at the next session's close at the earliest
#   assumed      no record-level date exists; a conservative rule [P], documented below
#   effective    an index change dated by its effective date; the announcement comes before it
#
# Rules were written before any Stage 2 result was seen. A dataset without a rule raises,
# so a new dataset cannot enter a backtest without one.

NY = "America/New_York"

AVAILABILITY_RULES: dict[str, dict] = {
    "bars": {
        "status": "exact",
        "rule": "knowledge_time: 16:00 New York on the session date (early closes not modelled)",
    },
    "factors": {
        "status": "assumed",
        "rule": "Ken French daily factors: public from the last day of the following month, 16:00 New York "
        "(the library updates monthly with a lag of several weeks; Stage 1 saw 6 weeks)",
    },
    "momentum_factor": {"status": "assumed", "rule": "as factors"},
    "membership": {
        "status": "effective",
        "rule": "S&P 500 list (fja05680): spell start = effective date; S&P announces changes before they "
        "take effect, so the effective date is a conservative public time",
    },
    "membership_fund": {
        "status": "date_only",
        "rule": "N-PORT-P holdings: each spell boundary public from the SEC filing date of the report that "
        "set it (reports/audit/nport_filing_dates.json), end of day",
    },
    "holdings": {
        "status": "date_only",
        "rule": "N-PORT-P holdings: public from the report's SEC filing date, end of day",
    },
    "earnings_events": {
        "status": "exact",
        "rule": "SEC acceptance time of the 8-K (acceptance_local, New York)",
    },
    "insider_purchases": {
        "status": "date_only",
        "rule": "Form 4 filing date, end of day (the data sets carry no time)",
    },
    "issuers": {
        "status": "assumed",
        "rule": "ticker -> CIK match from Forms 3/4/5 filed within the spell +-90 days: metadata used to "
        "join SEC data, not a signal; the 90-day margin can use filings up to 90 days after a spell starts",
    },
    "xbrl_facts": {
        "status": "date_only",
        "rule": "SEC XBRL companyfacts: each value public from the end of its filing's SEC filed date (the "
        "data carry no acceptance time); a restated value is a new record public from its own filing",
    },
    "xbrl_cik_map": {"status": "assumed", "rule": "as issuers"},
    "cboe_indices": {
        "status": "assumed",
        "rule": "Cboe daily index closes (VIX family, SKEW): public at 16:15 New York on the session date, "
        "after the 16:00 stock close; a signal from them trades on the next session",
    },
    "spy_history": {
        "status": "exact",
        "rule": "as bars: the full SPY daily history used only for the D-0 realised-variance burn-in",
    },
    "cboe_put_call": {
        "status": "assumed",
        "rule": "Cboe daily put/call ratios: public at 18:00 New York on the session date",
    },
}


def availability_rule(name: str) -> dict:
    key = "membership_fund" if name.startswith("membership_") else name
    if key not in AVAILABILITY_RULES:
        raise KeyError(f"no availability rule for dataset {name!r}: add one to AVAILABILITY_RULES first")
    return AVAILABILITY_RULES[key]


def _eod(dates: pd.Series) -> pd.Series:
    d = pd.to_datetime(dates).dt.normalize() + pd.Timedelta(hours=23, minutes=59)
    return d.dt.tz_localize(NY).dt.tz_convert("UTC")


def _at_16(dates: pd.Series) -> pd.Series:
    d = pd.to_datetime(dates).dt.normalize() + pd.Timedelta(hours=16)
    return d.dt.tz_localize(NY).dt.tz_convert("UTC")


def public_from(
    name: str, frame: pd.DataFrame, filing_dates: dict[str, dict[pd.Timestamp, pd.Timestamp]] | None = None
) -> pd.Series:
    """Per-record UTC time when the record became public, by the dataset's rule. For a spell
    table this is the start boundary's time (see ``spell_public_from`` for both ends).
    ``filing_dates`` maps fund -> {report_date: filing_date} for N-PORT datasets."""
    availability_rule(name)
    if name in ("bars", "spy_history"):
        return pd.to_datetime(frame["knowledge_time"], utc=True)
    if name in ("factors", "momentum_factor"):
        s = pd.to_datetime(frame["session"])
        return _at_16((s + pd.offsets.MonthEnd(0)) + pd.offsets.MonthEnd(1))
    if name == "membership":
        return _at_16(frame["start"])
    if name.startswith("membership_"):
        return spell_public_from(frame, (filing_dates or {}).get(name.split("_", 1)[1].upper()))[
            "start_public"
        ]
    if name == "holdings":
        if not filing_dates:
            raise ValueError("holdings need the N-PORT filing dates")
        out = pd.Series(pd.NaT, index=frame.index, dtype="datetime64[ns]")
        for fund, fd in filing_dates.items():
            m = frame["fund"].str.upper() == fund
            out[m] = pd.to_datetime(frame.loc[m, "report_date"]).map(fd)
        return _eod(out)
    if name == "earnings_events":
        return pd.to_datetime(frame["acceptance_local"]).dt.tz_localize(NY).dt.tz_convert("UTC")
    if name == "insider_purchases":
        return _eod(frame["filing_date"])
    if name in ("issuers", "xbrl_cik_map"):
        return _eod(pd.to_datetime(frame["start"]) + pd.Timedelta(days=90))
    if name == "xbrl_facts":
        return _eod(frame["filed"])
    if name == "cboe_indices":
        d = pd.to_datetime(frame["session"]).dt.normalize() + pd.Timedelta(hours=16, minutes=15)
        return d.dt.tz_localize(NY).dt.tz_convert("UTC")
    if name == "cboe_put_call":
        d = pd.to_datetime(frame["session"]).dt.normalize() + pd.Timedelta(hours=18)
        return d.dt.tz_localize(NY).dt.tz_convert("UTC")
    raise KeyError(name)  # pragma: no cover


def spell_public_from(
    spells: pd.DataFrame, filing_dates: dict[pd.Timestamp, pd.Timestamp] | None
) -> pd.DataFrame:
    """For N-PORT spells: start_public and end_public, each the end of the filing day of the
    report that set the boundary. Missing filing dates stay NaT (and are reported)."""
    if not filing_dates:
        raise ValueError(
            "fund membership needs the N-PORT filing dates (scripts/fetch_nport_filing_dates.py)"
        )
    fd = {pd.Timestamp(k): pd.Timestamp(v) for k, v in filing_dates.items()}
    start = pd.to_datetime(spells["start"]).map(fd)
    end = pd.to_datetime(spells["end"]).map(lambda d: fd.get(d, pd.NaT) if pd.notna(d) else pd.NaT)
    return pd.DataFrame(
        {"start_public": _eod(start), "end_public": _eod(pd.to_datetime(end))}, index=spells.index
    )


def lookahead_violations(public: pd.Series, used_at: pd.Series) -> pd.Series:
    """Boolean per record: True where a record was used (``used_at``, UTC) before it was public.
    Records with no public time count as violations, so missing timestamps cannot pass."""
    p = pd.to_datetime(public, utc=True)
    u = pd.to_datetime(used_at, utc=True)
    return p.isna() | (u < p)
