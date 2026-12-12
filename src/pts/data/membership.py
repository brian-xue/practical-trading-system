"""Point-in-time index membership (H-2: S&P 500 large caps without survivorship bias).

Source format (fja05680/sp500, hanshof/sp500_constituents): a CSV with one row per change
date, ``date,tickers`` where ``tickers`` is the comma-separated list of members in effect
from that date. A ticker is the symbol the company traded under *on that date*; a later
rename shows up as a removal plus an addition, which is what a point-in-time backtest
wants (it sells and, if the stock still qualifies, buys it back under the new symbol).

Tickers are normalised to Alpaca's form (class shares with a dot: BRK.B).
"""

from __future__ import annotations

import io
import re

import pandas as pd

FJA05680_URL = (
    "https://raw.githubusercontent.com/fja05680/sp500/master/"
    "S%26P%20500%20Historical%20Components%20%26%20Changes%20(Updated).csv"
)
HANSHOF_URL = (
    "https://raw.githubusercontent.com/hanshof/sp500_constituents/main/sp_500_historical_components.csv"
)
WIKIPEDIA_RAW = "https://en.wikipedia.org/w/index.php?title=List_of_S%26P_500_companies&action=raw"


def normalise_ticker(t: str) -> str:
    return t.strip().upper().replace("-", ".").replace("/", ".")


def parse_changes_csv(text: str) -> pd.Series:
    """Change-date Series of frozensets, sorted, one entry per date (the last row wins when a
    date repeats, as in the source repos' own loaders)."""
    frame = pd.read_csv(io.StringIO(text))
    if list(frame.columns[:2]) != ["date", "tickers"]:
        raise ValueError(f"unexpected columns {list(frame.columns)}")
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.drop_duplicates("date", keep="last").sort_values("date")
    sets = frame["tickers"].map(
        lambda s: frozenset(normalise_ticker(t) for t in str(s).split(",") if t.strip())
    )
    return pd.Series(sets.to_numpy(), index=pd.DatetimeIndex(frame["date"]), name="members")


def members_on(changes: pd.Series, when: pd.Timestamp) -> frozenset:
    """Members in effect on ``when`` (the newest change row at or before it)."""
    past = changes.loc[: pd.Timestamp(when)]
    if past.empty:
        raise ValueError(f"no membership row on or before {when}")
    return past.iloc[-1]


def intervals(changes: pd.Series, start: pd.Timestamp | None = None) -> pd.DataFrame:
    """Membership spells: one row per (symbol, start, end) with ``end`` exclusive (the date
    the symbol left; NaT while still a member). With ``start``, spells ending on or before it
    are dropped and the rest are kept whole."""
    rows = []
    open_: dict[str, pd.Timestamp] = {}
    for date, members in changes.items():
        for sym in members - open_.keys():
            open_[sym] = date
        for sym in set(open_) - members:
            rows.append((sym, open_.pop(sym), date))
    rows += [(sym, s, pd.NaT) for sym, s in open_.items()]
    out = pd.DataFrame(rows, columns=["symbol", "start", "end"])
    out["start"] = pd.to_datetime(out["start"])
    out["end"] = pd.to_datetime(out["end"])
    if start is not None:
        out = out[out["end"].isna() | (out["end"] > pd.Timestamp(start))]
    return out.sort_values(["symbol", "start"]).reset_index(drop=True)


def universe_on(spells: pd.DataFrame, when: pd.Timestamp) -> list[str]:
    """Members on ``when`` from a spells table (as stored in a snapshot)."""
    t = pd.Timestamp(when)
    live = spells[(spells["start"] <= t) & (spells["end"].isna() | (spells["end"] > t))]
    return sorted(live["symbol"].unique())


_WIKI_SYMBOL = re.compile(
    r"\{\{\s*(?:NyseSymbol|NasdaqSymbol|nyse|NYSE|nasdaq|NASDAQ|CboeSymbol)\s*\|\s*([A-Za-z.\-]+)"
)


def parse_wikipedia_current(wikitext: str) -> frozenset:
    """Current members from the raw wikitext of 'List of S&P 500 companies': the symbol
    templates in the first table (the second table is the change log)."""
    first_table = wikitext.split("{|", 2)
    body = first_table[1] if len(first_table) > 1 else wikitext
    body = body.split("|}", 1)[0]
    return frozenset(normalise_ticker(m) for m in _WIKI_SYMBOL.findall(body))


def compare_sources(a: pd.Series, b: pd.Series, start: str, end: str) -> pd.Series:
    """Size of the daily symmetric difference between two membership histories."""
    days = pd.bdate_range(start, end)

    def daily(s: pd.Series) -> pd.Series:
        return s.reindex(s.index.union(days)).ffill().reindex(days)

    da, db = daily(a), daily(b)
    return pd.Series([len(x ^ y) for x, y in zip(da, db, strict=True)], index=days)
