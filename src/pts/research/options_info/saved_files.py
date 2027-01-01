"""Read option-chain files saved by hand. No network code.

MarketData.app returns parallel arrays. Its documentation (read 2027-01-01) says ``updated`` is the
time of the chain snapshot and is 16:00 New York time for a historical date, and that open interest
on date D was settled after the session before D. Neither statement has been tested on real data.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from .chain import NY, normalize, trading_days
from .pricing import implied_vol

MARKETDATA_MAP = {
    "symbol": "underlying", "expiry": "expiration", "strike": "strike", "right": "side", "bid": "bid",
    "ask": "ask", "bid_size": "bidSize", "ask_size": "askSize", "volume": "volume",
    "open_interest": "openInterest", "underlying": "underlyingPrice", "quote_time": "updated",
}  # fmt: skip


def read_marketdata(path: str | Path) -> pd.DataFrame:
    """Normalized chain plus the provider's own volatility in ``provider_iv``."""
    obj = json.loads(Path(path).read_text())
    if obj.get("s") != "ok":
        raise ValueError(f"{Path(path).name}: status {obj.get('s')!r}, no chain in file")
    arrays = {k: v for k, v in obj.items() if isinstance(v, list)}
    if len({len(v) for v in arrays.values()}) != 1:
        raise ValueError(f"{Path(path).name}: arrays have different lengths")
    raw = pd.DataFrame(arrays)
    if "updated" not in raw or "expiration" not in raw:
        raise ValueError(f"{Path(path).name}: no 'updated' or 'expiration' field")
    for c in ("updated", "expiration"):
        raw[c] = pd.to_datetime(raw[c], unit="s", utc=True)
    raw["session"] = raw["updated"].dt.tz_convert(NY).dt.date
    raw["expiration"] = raw["expiration"].dt.tz_convert(NY).dt.date
    # "underlying" is the ticker in the file and the price in the normalized table
    raw = raw.rename(columns={"underlying": "ticker"})
    out = normalize(
        raw, {**MARKETDATA_MAP, "symbol": "ticker"}, source="marketdata.app", time_basis="snapshot"
    )
    out["provider_iv"] = pd.to_numeric(raw["iv"], errors="coerce") if "iv" in raw else np.nan
    return out


def provider_clock(chain: pd.DataFrame, rate: float, holidays=()) -> dict:
    """Which day count does the provider's volatility use?

    Re-computes near-the-money volatility from the mids with calendar days / 365 and with trading
    days / 252 and reports the median ratio of the provider's number to each. The ratio nearest one
    names the clock. Both near one, or neither, means it can't be told.
    """
    if "provider_iv" not in chain or chain["provider_iv"].isna().all():
        return {"clock": "no_provider_iv"}
    near = chain[(chain["strike"] / chain["underlying"]).between(0.97, 1.03) & (chain["provider_iv"] > 0)]
    near = near[(near["bid"] > 0) & (near["ask"] > near["bid"])]
    ratios: dict[str, list[float]] = {"calendar_365": [], "trading_252": []}
    for _, r in near.iterrows():
        cal = (r["expiry"] - r["session"]).days
        trd = trading_days(r["session"], r["expiry"], holidays)
        if cal < 2 or trd < 1:
            continue
        disc = math.exp(-rate * cal / 365)
        for name, T in (("calendar_365", cal / 365), ("trading_252", trd / 252)):
            v, st = implied_vol(
                (r["bid"] + r["ask"]) / 2,
                r["underlying"] / disc,
                r["strike"],
                T,
                disc,
                1 if r["right"] == "C" else -1,
            )
            if st == "ok":
                ratios[name].append(r["provider_iv"] / v)
    med = {k: float(np.median(v)) if v else math.nan for k, v in ratios.items()}
    good = [k for k, v in med.items() if abs(v - 1) < 0.05]
    return {"clock": good[0] if len(good) == 1 else "unclear", "rows": len(ratios["calendar_365"]), **med}


def expected_stamp(session: date, hour: int = 16, minute: int = 0) -> pd.Timestamp:
    return pd.Timestamp(
        datetime(session.year, session.month, session.day, hour, minute, tzinfo=NY)
    ).tz_convert("UTC")
