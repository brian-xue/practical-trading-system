"""Price availability policy for the portfolio engine (added 2026-12-23).

The legacy simulator values a position with a missing close at 0 and fills an order with
a missing open at the same day's close. Both are kept there unchanged (published results
depend on it). The portfolio engine instead separates these situations:

=====================================  =================================================
Situation                              Engine behaviour (default ``PricePolicy()``)
=====================================  =================================================
Temporarily missing close              Mark at the last valid close, for at most
                                       ``max_stale_sessions`` sessions. Diagnostics
                                       record the age of every carried mark.
Suspended / halted (no prints)         Same as missing: carried mark within the limit;
                                       no execution while the fill price is missing.
Stale beyond the limit                 ``on_stale_limit="raise"`` (default) stops the
                                       run with ``StalePriceError``: the result would
                                       rest on a price nobody could trade at.
                                       ``"carry_flagged"`` keeps the last mark and
                                       flags every affected session.
Delisting with a known final value     Only through an explicit ``Delisting`` event: on
                                       its date the position becomes cash at the final
                                       value per share, with no transaction cost.
Confirmed worthless                    A ``Delisting`` with final value 0. This is the
                                       only way a holding is valued at 0.
Missing execution price                No trade in that asset that session; the order
                                       is recorded as a ``no_execution_price`` shortfall.
                                       No fallback to another timestamp.
Missing valuation price                See the first three rows; never silently 0.
Non-positive or non-finite price       Treated as missing (bad print), not as a loss.
=====================================  =================================================

Only past observations are used: a carried mark is the most recent valid close at or
before the session, never a later one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd


class StalePriceError(ValueError):
    """A held position has no valid price within the stale limit."""


@dataclass(frozen=True)
class Delisting:
    """Explicit end of trading for an asset.

    ``date`` is the session on which the position is converted to cash at
    ``final_value`` per share (before any rebalance of that session). ``final_value=0``
    means the security is confirmed worthless.
    """

    date: pd.Timestamp
    final_value: float

    def __post_init__(self) -> None:
        if not np.isfinite(self.final_value) or self.final_value < 0:
            raise ValueError("final_value must be finite and >= 0")


@dataclass(frozen=True)
class PricePolicy:
    """How missing and stale prices are handled.

    ``max_stale_sessions``: a missing close may be replaced by the last valid close for at
    most this many sessions. The default (5, about one trading week) covers short halts and
    feed gaps; a longer gap needs a human decision (a delisting event or a data fix). It is a
    research setting, not a calibrated threshold.

    ``execution_fallback``: ``"none"`` (default) means no trade without a valid fill price.
    ``"close"`` reproduces the legacy simulator (fill at the same day's close).

    ``unpriced_marks``: ``"carry"`` (default) as described above; ``"zero"`` reproduces the
    legacy simulator (a missing close values the position at 0).
    """

    max_stale_sessions: int = 5
    on_stale_limit: Literal["raise", "carry_flagged"] = "raise"
    execution_fallback: Literal["none", "close"] = "none"
    unpriced_marks: Literal["carry", "zero"] = "carry"

    def __post_init__(self) -> None:
        if self.max_stale_sessions < 0:
            raise ValueError("max_stale_sessions must be >= 0")
        if self.on_stale_limit not in ("raise", "carry_flagged"):
            raise ValueError("on_stale_limit must be 'raise' or 'carry_flagged'")
        if self.execution_fallback not in ("none", "close"):
            raise ValueError("execution_fallback must be 'none' or 'close'")
        if self.unpriced_marks not in ("carry", "zero"):
            raise ValueError("unpriced_marks must be 'carry' or 'zero'")

    @classmethod
    def legacy(cls) -> PricePolicy:
        """The legacy simulator's conventions (for equivalence tests only)."""
        return cls(max_stale_sessions=0, execution_fallback="close", unpriced_marks="zero")

    @property
    def is_legacy(self) -> bool:
        return self.unpriced_marks == "zero"


def valid_prices(frame: pd.DataFrame) -> pd.DataFrame:
    """Prices that can be used: finite and > 0; everything else becomes NaN."""
    return frame.where(np.isfinite(frame) & (frame > 0))


def carried_marks(close: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Last valid close at or before each session, and its age in sessions.

    Age 0 means the close of that session is valid; NaN means no valid close so far.
    Uses only past rows (forward fill), so it is causal.
    """
    v = valid_prices(close)
    pos = np.arange(len(close), dtype=float)[:, None]
    seen = pd.DataFrame(np.where(v.notna(), pos, np.nan), index=close.index, columns=close.columns)
    last = seen.ffill()
    age = pd.DataFrame(pos - last.to_numpy(), index=close.index, columns=close.columns)
    return v.ffill(), age


def missing_price_report(close: pd.DataFrame, open_: pd.DataFrame | None = None) -> pd.DataFrame:
    """Per asset: missing closes and opens after the first valid close, and the longest gap.

    Meant for auditing existing price panels (e.g. before deciding whether the legacy
    simulator's zero-mark convention touched a published result).
    """
    v = valid_prices(close)
    started = v.notna().cummax()
    miss_c = (v.isna() & started).sum()
    _, age = carried_marks(close)
    out = pd.DataFrame({"missing_close": miss_c, "longest_gap": age.max().fillna(0)})
    if open_ is not None:
        o = valid_prices(open_.reindex(index=close.index, columns=close.columns))
        out["missing_open"] = (o.isna() & started).sum()
        out["missing_open_close_ok"] = (o.isna() & v.notna()).sum()
    return out


__all__ = [
    "Delisting",
    "PricePolicy",
    "StalePriceError",
    "carried_marks",
    "missing_price_report",
    "valid_prices",
]
