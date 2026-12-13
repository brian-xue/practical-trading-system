"""Alpaca daily bars as a DataFrame.

Adapted from the legacy adapter (brian-xue/personal-trading-system@a5dea84,
app/providers/market_data/alpaca_market_data.py, ``get_daily_bars``/``_map_bar``):
same request shape, adjustment and session-date mapping, but returns the canonical
long DataFrame (pts.data.schema) instead of Decimal dataclasses, and allows the SIP feed
for history (the legacy adapter was IEX-only). Read-only: no trading client here.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

import pandas as pd

from pts.data.retry import call_with_retry
from pts.data.schema import BAR_COLUMNS

NY = ZoneInfo("America/New_York")


def make_client(api_key: str, secret_key: str) -> Any:
    from alpaca.data.historical import StockHistoricalDataClient

    client = StockHistoricalDataClient(api_key, secret_key)
    if hasattr(client, "_retry"):
        client._retry = 0  # our own retry wrapper handles it
    return client


def fetch_daily_bars(
    client: Any,
    symbols: list[str],
    start: date,
    end: date,
    *,
    feed: str = "sip",
    adjustment: str = "all",
    fetched_at: datetime | None = None,
    asof: date | None = None,
) -> pd.DataFrame:
    """``asof`` names the date on which ``symbols`` were the tickers in use: Alpaca maps them
    to the company as of that date, so a stock that later changed ticker or delisted is still
    found under its old ticker (default: today)."""
    from alpaca.data.enums import Adjustment, DataFeed
    from alpaca.data.requests import StockBarsRequest
    from alpaca.data.timeframe import TimeFrame

    request = StockBarsRequest(
        symbol_or_symbols=symbols,
        start=datetime.combine(start, time.min, tzinfo=UTC),
        end=datetime.combine(end, time.max, tzinfo=UTC),
        timeframe=TimeFrame.Day,
        feed=DataFeed(feed),
        adjustment=Adjustment(adjustment),
        asof=asof.isoformat() if asof else None,
    )
    result = call_with_retry(lambda: client.get_stock_bars(request))
    data = result if isinstance(result, dict) else result.data
    fetched = fetched_at or datetime.now(UTC)
    rows = []
    for symbol in symbols:
        for bar in data.get(symbol, ()):
            rows.append(_map_bar(symbol, bar, feed, adjustment, fetched))
    return bars_frame(rows)


def _map_bar(symbol: str, bar: Any, feed: str, adjustment: str, fetched: datetime) -> dict:
    ts = bar.timestamp
    session = ts.astimezone(NY).date()
    return {
        "symbol": symbol,
        "session": pd.Timestamp(session),
        "open": float(bar.open),
        "high": float(bar.high),
        "low": float(bar.low),
        "close": float(bar.close),
        "volume": float(bar.volume),
        "vwap": float(bar.vwap) if bar.vwap is not None else float("nan"),
        "trade_count": float(bar.trade_count) if bar.trade_count is not None else float("nan"),
        "source": "alpaca",
        "feed": feed,
        "adjustment": adjustment,
        "knowledge_time": session_close_utc(session),
        "fetched_at": pd.Timestamp(fetched).tz_convert("UTC"),
    }


def session_close_utc(session: date) -> pd.Timestamp:
    """16:00 New York time on the session date, in UTC (early closes are not modelled)."""
    return pd.Timestamp(datetime.combine(session, time(16, 0), tzinfo=NY)).tz_convert("UTC")


def bars_frame(rows: list[dict]) -> pd.DataFrame:
    frame = pd.DataFrame(rows, columns=list(BAR_COLUMNS))
    if frame.empty:
        return frame
    return frame.sort_values(["symbol", "session"]).reset_index(drop=True)
