"""Tiingo end-of-day prices (free account; personal use, no redistribution).

Used for history before 2016, which Alpaca's free plan doesn't serve. The API token is
read from the environment (TIINGO_API_KEY in .env) and sent in the Authorization header,
never in the URL, so it can't leak into logs or error messages.

Endpoint: https://api.tiingo.com/tiingo/daily/<ticker>/prices?startDate=&endDate=&format=json
Prices are mapped to the canonical bar layout using Tiingo's split- and dividend-adjusted
fields (adjOpen, adjHigh, adjLow, adjClose, adjVolume; CRSP-style adjustments), so they
are comparable with Alpaca bars fetched with adjustment="all".
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pandas as pd
import requests

from pts.data.alpaca import bars_frame, session_close_utc
from pts.data.retry import call_with_retry

TIINGO_DAILY = "https://api.tiingo.com/tiingo/daily/{ticker}/prices"
DEFAULT_TIMEOUT = 30


def fetch_tiingo_json(ticker: str, start: date, end: date, token: str) -> list[dict]:
    if not token:
        raise RuntimeError("TIINGO_API_KEY is not set in .env")

    def op() -> list[dict]:
        response = requests.get(
            TIINGO_DAILY.format(ticker=ticker),
            params={"startDate": start.isoformat(), "endDate": end.isoformat(), "format": "json"},
            headers={"Authorization": f"Token {token}", "Content-Type": "application/json"},
            timeout=DEFAULT_TIMEOUT,
        )
        response.raise_for_status()
        return response.json()

    return call_with_retry(op)


def tiingo_bars(symbol: str, records: list[dict], fetched_at: datetime) -> pd.DataFrame:
    fetched = pd.Timestamp(fetched_at).tz_convert("UTC")
    rows = []
    for rec in records:
        session = pd.Timestamp(rec["date"]).tz_localize(None).normalize()
        rows.append(
            {
                "symbol": symbol,
                "session": session,
                "open": float(rec["adjOpen"]),
                "high": float(rec["adjHigh"]),
                "low": float(rec["adjLow"]),
                "close": float(rec["adjClose"]),
                "volume": float(rec["adjVolume"]),
                "vwap": float("nan"),
                "trade_count": float("nan"),
                "source": "tiingo",
                "feed": "tiingo_eod",
                "adjustment": "all",
                "knowledge_time": session_close_utc(session.date()),
                "fetched_at": fetched,
            }
        )
    return bars_frame(rows)


def fetch_daily_bars_tiingo(
    symbols: list[str], start: date, end: date, token: str, fetched_at: datetime | None = None
) -> pd.DataFrame:
    fetched = fetched_at or datetime.now(UTC)
    frames = [tiingo_bars(s, fetch_tiingo_json(s, start, end, token), fetched) for s in symbols]
    return bars_frame([r for f in frames for r in f.to_dict("records")])
