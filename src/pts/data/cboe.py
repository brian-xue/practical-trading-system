"""Cboe's free daily index and put/call files (Track D-0).

Index values, not tradable prices. Cboe site terms: personal, non-commercial use; the files
stay in data/raw/cboe/ and the local snapshot, never in the repository.

- VIX, VIX9D, VIX3M: DATE, OPEN, HIGH, LOW, CLOSE
- VVIX, SKEW: DATE and one value column
- put/call ratios (total, equity, index): archive files with a few lines of notes before the
  header; Cboe stopped updating these archives in 2019, so the report gives their last date.
"""

from __future__ import annotations

import io

import pandas as pd

INDEX_URL = "https://cdn.cboe.com/api/global/us_indices/daily_prices/{sym}_History.csv"
INDICES = ("VIX", "VIX9D", "VIX3M", "VVIX", "SKEW")
PUT_CALL_URL = "https://cdn.cboe.com/resources/options/volume_and_call_put_ratios/{name}.csv"
PUT_CALL = {"total": "totalpc", "equity": "equitypc", "index": "indexpc"}


def _table(text: str) -> pd.DataFrame:
    lines = text.splitlines()
    start = next(
        (i for i, ln in enumerate(lines) if ln.strip().upper().startswith(("DATE", "TRADE_DATE"))), None
    )
    if start is None:
        raise ValueError("no header row starting with DATE")
    df = pd.read_csv(io.StringIO("\n".join(lines[start:])))
    df.columns = [str(c).strip().lower() for c in df.columns]
    date_col = df.columns[0]
    df["session"] = pd.to_datetime(df[date_col].astype(str).str.strip(), errors="coerce", format="mixed")
    return df.dropna(subset=["session"]).drop(columns=[date_col])


def parse_index(text: str, symbol: str) -> pd.DataFrame:
    """Rows: session, symbol, open, high, low, close (open/high/low NaN for one-value files)."""
    df = _table(text)
    if "close" not in df.columns:
        value = next(c for c in df.columns if c != "session")
        df = df.rename(columns={value: "close"})
    for c in ("open", "high", "low"):
        if c not in df.columns:
            df[c] = float("nan")
    out = df[["session", "open", "high", "low", "close"]].copy()
    for c in ("open", "high", "low", "close"):
        out[c] = pd.to_numeric(out[c], errors="coerce")
    out = out.dropna(subset=["close"])
    out = out[out["close"] > 0]
    out.insert(1, "symbol", symbol)
    return out.drop_duplicates(["session"], keep="last").sort_values("session").reset_index(drop=True)


def parse_put_call(text: str, kind: str) -> pd.DataFrame:
    """Rows: session, kind, calls, puts, total, ratio."""
    df = _table(text)
    ratio_col = next(
        (c for c in df.columns if "ratio" in c or c.replace(" ", "") in ("p/c", "pcratio")), None
    )
    if ratio_col is None:
        raise ValueError("no put/call ratio column")
    out = pd.DataFrame(
        {
            "session": df["session"],
            "kind": kind,
            "calls": pd.to_numeric(df.get("call"), errors="coerce"),
            "puts": pd.to_numeric(df.get("put"), errors="coerce"),
            "total": pd.to_numeric(df.get("total"), errors="coerce"),
            "ratio": pd.to_numeric(df[ratio_col], errors="coerce"),
        }
    )
    return out.dropna(subset=["ratio"]).drop_duplicates("session", keep="last").sort_values("session")


def quality(frame: pd.DataFrame, sessions: pd.DatetimeIndex, key: str = "symbol") -> dict:
    """Per series: first and last date, rows, NYSE sessions missing inside its range, and
    rows on days that are not NYSE sessions."""
    out = {}
    for k, g in frame.groupby(key):
        d = pd.DatetimeIndex(g["session"])
        inside = sessions[(sessions >= d.min()) & (sessions <= d.max())]
        out[str(k)] = {
            "first": str(d.min().date()),
            "last": str(d.max().date()),
            "rows": len(g),
            "missing_sessions": len(inside.difference(d)),
            "non_session_rows": len(d.difference(sessions)),
        }
    return out
