"""Market data for daily operation: sources and per-session validation.

Bars are plain dicts with **raw (unadjusted)** prices, because the shadow books trade and value
real share counts: ``{"symbol", "session" (ISO date), "open", "high", "low", "close", "volume",
"div_cash", "split_factor", "source"}``. ``div_cash`` is the cash dividend per share with its
ex-date on ``session``; ``split_factor`` is new shares per old share (1.0 = none).

Sources:

- ``TiingoRawSource``: Tiingo end-of-day (free account, personal use; the token comes from
  ``TIINGO_API_KEY`` and is sent in a header). Reuses ``pts.data.tiingo.fetch_tiingo_json`` and
  its retry policy, but maps the raw fields instead of the adjusted ones.
- ``ReplaySource``: recorded or synthetic bars with optional fault injection (rehearsal, tests).

``validate_session`` decides, per symbol, whether the bar for one session is usable. A missing
bar, a bar dated earlier than the session (stale), a non-finite or non-positive price, broken
OHLC ordering, or a close-to-close move beyond ``extreme_move`` after the split factor are all
reasons to treat that symbol as missing for the session. The runner never trades or values on
a rejected bar.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from datetime import date, timedelta
from typing import Protocol

FIELDS = ("open", "high", "low", "close", "volume", "div_cash", "split_factor")


class DataSourceError(RuntimeError):
    """A data request failed (network, HTTP, authentication)."""


class DataSource(Protocol):
    name: str

    def fetch(self, symbols: list[str], start: date, end: date) -> list[dict]: ...


class TiingoRawSource:
    name = "tiingo"
    live = True  # only a live source may feed a forward ledger

    def __init__(self, token: str | None = None) -> None:
        self._token = token if token is not None else os.environ.get("TIINGO_API_KEY", "")

    def fetch(self, symbols: list[str], start: date, end: date) -> list[dict]:
        from pts.data.tiingo import fetch_tiingo_json

        rows = []
        for sym in symbols:
            try:
                recs = fetch_tiingo_json(sym, start, end, self._token)
            except Exception as exc:  # network, HTTP or auth; the message never holds the token
                raise DataSourceError(f"tiingo {sym}: {type(exc).__name__}: {exc}") from exc
            rows.extend(tiingo_raw_rows(sym, recs))
        return rows


def tiingo_raw_rows(symbol: str, records: list[dict]) -> list[dict]:
    out = []
    for rec in records:
        out.append(
            {
                "symbol": symbol,
                "session": str(rec["date"])[:10],
                "open": _num(rec.get("open")),
                "high": _num(rec.get("high")),
                "low": _num(rec.get("low")),
                "close": _num(rec.get("close")),
                "volume": _num(rec.get("volume")),
                "div_cash": _num(rec.get("divCash", 0.0)) or 0.0,
                "split_factor": _num(rec.get("splitFactor", 1.0)) or 1.0,
                "source": "tiingo",
            }
        )
    return out


def _num(x: object) -> float | None:
    try:
        v = float(x)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


Fault = Callable[[str, list[dict], int], list[dict]]


class ReplaySource:
    """Serves bars from a list, as a provider would on a given day.

    ``available_through`` hides bars after the simulated "today" (the runner sets it from its
    clock). ``fault(session_iso, rows, attempt)`` may drop or alter rows, or raise
    ``DataSourceError``; ``attempt`` counts calls for the same latest session.
    """

    name = "replay"

    def __init__(self, rows: list[dict], fault: Fault | None = None) -> None:
        self._rows = [dict(r) for r in rows]
        self.fault = fault
        self.available_through: date | None = None
        self._attempts: dict[str, int] = {}

    def fetch(self, symbols: list[str], start: date, end: date) -> list[dict]:
        hi = min(end, self.available_through) if self.available_through else end
        rows = [
            dict(r)
            for r in self._rows
            if r["symbol"] in symbols and start.isoformat() <= r["session"] <= hi.isoformat()
        ]
        key = hi.isoformat()
        n = self._attempts.get(key, 0)
        self._attempts[key] = n + 1
        if self.fault is not None:
            rows = self.fault(key, rows, n)
        return rows


def validate_session(
    rows: list[dict],
    session: date,
    symbols: list[str],
    prev_close: dict[str, float | None],
    *,
    extreme_move: float = 0.25,
) -> tuple[dict[str, dict], dict[str, str]]:
    """Return (usable bars for ``session`` by symbol, problems by symbol)."""
    iso = session.isoformat()
    by_sym: dict[str, list[dict]] = {}
    for r in rows:
        by_sym.setdefault(r["symbol"], []).append(r)
    good: dict[str, dict] = {}
    problems: dict[str, str] = {}
    for sym in symbols:
        mine = sorted(by_sym.get(sym, []), key=lambda r: r["session"])
        today = [r for r in mine if r["session"] == iso]
        if len(today) > 1:
            problems[sym] = "duplicate bars for the session"
            continue
        if not today:
            latest = mine[-1]["session"] if mine else None
            problems[sym] = f"stale: latest bar {latest}" if latest else "no bar"
            continue
        bar = today[0]
        reason = _bar_problem(bar, prev_close.get(sym), extreme_move)
        if reason:
            problems[sym] = reason
            continue
        good[sym] = {k: bar.get(k) for k in ("symbol", "session", *FIELDS, "source")}
    return good, problems


def _bar_problem(bar: dict, prev: float | None, extreme_move: float) -> str | None:
    o, h, lo, c = (bar.get(k) for k in ("open", "high", "low", "close"))
    for name, v in (("open", o), ("high", h), ("low", lo), ("close", c)):
        if v is None or not math.isfinite(v) or v <= 0:
            return f"bad {name} price {v!r}"
    if not (lo <= min(o, c) + 1e-9 and h >= max(o, c) - 1e-9 and lo <= h):
        return "OHLC out of order"
    vol = bar.get("volume")
    if vol is None or vol < 0:
        return f"bad volume {vol!r}"
    split = bar.get("split_factor") or 1.0
    if split <= 0:
        return f"bad split factor {split!r}"
    div = bar.get("div_cash") or 0.0
    if div < 0 or div >= c:
        return f"implausible dividend {div!r}"
    if prev is not None and prev > 0:
        move = (c * split) / prev - 1.0
        if abs(move) > extreme_move:
            return f"extreme move {move:+.1%} vs previous close (check for an unrecorded split)"
    return None


def fetch_window(
    source: DataSource, symbols: list[str], session: date, lookback_days: int = 14
) -> list[dict]:
    return source.fetch(symbols, session - timedelta(days=lookback_days), session)
