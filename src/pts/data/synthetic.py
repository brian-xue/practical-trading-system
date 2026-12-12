"""Synthetic bars and factors in the canonical layout, for tests and offline dry runs.

Results computed on this data say nothing about markets; they only prove the pipeline.
"""

from __future__ import annotations

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from pts.data.alpaca import session_close_utc
from pts.data.schema import BAR_COLUMNS, FACTOR_COLUMNS

# rough annual drift / vol per synthetic ETF-like asset
DEFAULT_ASSETS = {
    "SPY": (0.08, 0.17),
    "EFA": (0.05, 0.18),
    "IEF": (0.02, 0.07),
    "TLT": (0.02, 0.14),
    "GLD": (0.04, 0.15),
    "DBC": (0.01, 0.20),
}


def make_synthetic(
    sessions: pd.DatetimeIndex,
    assets: dict[str, tuple[float, float]] | None = None,
    seed: int = 7,
    trend_strength: float = 0.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """GBM-like prices with an optional slow AR(1) drift regime (``trend_strength``)."""
    assets = assets or DEFAULT_ASSETS
    rng = np.random.default_rng(seed)
    n = len(sessions)
    fetched = pd.Timestamp(datetime(2026, 1, 1, tzinfo=UTC))
    rows = []
    market = None
    for k, (symbol, (mu, vol)) in enumerate(assets.items()):
        daily_vol = vol / np.sqrt(252)
        regime = np.zeros(n)
        for t in range(1, n):
            regime[t] = 0.995 * regime[t - 1] + rng.normal(0, 0.05)
        drift = mu / 252 + trend_strength * daily_vol * regime / 10
        rets = drift + rng.normal(0, daily_vol, n)
        close = 100 * np.exp(np.cumsum(rets))
        gap = rng.normal(0, daily_vol / 3, n)
        open_ = close * np.exp(-rets + gap)  # open sits between previous close and close
        open_[0] = close[0]
        high = np.maximum(open_, close) * (1 + np.abs(rng.normal(0, daily_vol / 2, n)))
        low = np.minimum(open_, close) * (1 - np.abs(rng.normal(0, daily_vol / 2, n)))
        volume = rng.lognormal(16 - k * 0.3, 0.3, n).round()
        if k == 0:
            market = pd.Series(np.exp(rets) - 1, index=sessions)
        for i, s in enumerate(sessions):
            rows.append(
                {
                    "symbol": symbol,
                    "session": s,
                    "open": open_[i],
                    "high": high[i],
                    "low": low[i],
                    "close": close[i],
                    "volume": volume[i],
                    "vwap": (open_[i] + close[i]) / 2,
                    "trade_count": float("nan"),
                    "source": "synthetic",
                    "feed": "none",
                    "adjustment": "all",
                    "knowledge_time": session_close_utc(s.date()),
                    "fetched_at": fetched,
                }
            )
    bars = pd.DataFrame(rows, columns=list(BAR_COLUMNS))
    rf = pd.Series(0.03 / 252, index=sessions)
    factors = pd.DataFrame(
        {
            "session": sessions,
            "mkt_rf": (market - rf).to_numpy(),
            "smb": rng.normal(0, 0.005, n),
            "hml": rng.normal(0, 0.005, n),
            "rf": rf.to_numpy(),
            "source": "synthetic",
            "fetched_at": fetched,
        },
        columns=list(FACTOR_COLUMNS),
    )
    return bars, factors


def make_synthetic_members(
    sessions: pd.DatetimeIndex, n_stocks: int = 60, seed: int = 11
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Synthetic member stocks plus SPY and RSP, and membership spells in the layout that
    scripts/download_sp500.py writes. About a quarter of the stocks leave the index (their
    bars stop when they leave, as after a buyout), some join late, and one ticker ("REUSE")
    is reused by an unrelated later company, so the panel rules can be exercised."""
    rng = np.random.default_rng(seed)
    n = len(sessions)
    fetched = pd.Timestamp(datetime(2026, 1, 1, tzinfo=UTC))
    market = rng.normal(0.08 / 252, 0.17 / np.sqrt(252), n)
    frames, spells = [], []

    def add(symbol: str, rets: np.ndarray, first: int, last: int) -> None:
        idx = np.arange(first, last)
        close = 50 * np.exp(np.cumsum(rets[idx]))
        open_ = close * np.exp(-rets[idx] + rng.normal(0, 0.003, len(idx)))
        frames.append(
            pd.DataFrame(
                {
                    "symbol": symbol,
                    "session": sessions[idx],
                    "open": open_,
                    "high": np.maximum(open_, close) * 1.005,
                    "low": np.minimum(open_, close) * 0.995,
                    "close": close,
                    "volume": rng.lognormal(14, 0.3, len(idx)).round(),
                    "vwap": (open_ + close) / 2,
                    "trade_count": np.nan,
                    "source": "synthetic",
                    "feed": "none",
                    "adjustment": "all",
                    "knowledge_time": [session_close_utc(s.date()) for s in sessions[idx]],
                    "fetched_at": fetched,
                }
            )
        )

    add("SPY", market, 0, n)
    add("RSP", market + rng.normal(0, 0.002, n), 0, n)
    first_change = sessions[0]
    for k in range(n_stocks):
        sym = f"S{k:03d}"
        vol = rng.uniform(0.15, 0.45) / np.sqrt(252)
        beta = rng.uniform(0.6, 1.4)
        rets = beta * market + rng.normal(0, vol, n) - 0.5 * vol**2
        start = 0 if k % 4 else int(rng.integers(300, n // 2))  # member from start, or joins late
        leaves = k % 4 == 1
        end = int(rng.integers(start + 300, n - 50)) if leaves else n
        add(sym, rets, 0, end)  # bars stop when a leaver leaves
        spells.append(
            {
                "symbol": sym,
                "start": sessions[start] if start else first_change,
                "end": sessions[end] if end < n else pd.NaT,
            }
        )
    reuse = rng.normal(0, 0.02, n)
    add("REUSE", reuse, 0, n // 3)
    add("REUSE", reuse * 2, n // 3 + 200, n)  # a different company under the same ticker
    spells.append({"symbol": "REUSE", "start": first_change, "end": sessions[n // 3]})
    bars = pd.concat(frames, ignore_index=True)[list(BAR_COLUMNS)]
    spells_df = pd.DataFrame(spells).assign(source="synthetic")
    spells_df["end"] = pd.to_datetime(spells_df["end"])
    return bars, spells_df
