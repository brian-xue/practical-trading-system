"""Event (earnings) variance from option expiries.

With total implied variances V1 = sigma1^2 T1 and V2 = sigma2^2 T2, one event before T1, and an
ordinary variance rate that is the same before T1 and between T1 and T2 (the assumption), the
doc 12 formula is linear::

    s^2 = V1 - (V2 - V1) (T1 - d) / (T2 - T1) = (1 + k) V1 - k V2,   k = (T1 - d) / (T2 - T1)

where ``d`` is one trading day, kept inside the event window. ``k`` is the error multiplier: every
error in V2 - V1 reaches the event variance k times over.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

DAY = 1.0 / 252.0
NORMAL_ABS = math.sqrt(2.0 / math.pi)  # E|x| / SD for a normal


@dataclass(frozen=True)
class EventMove:
    variance: float  # implied event-window variance; NaN when not identified
    sd: float
    sd_low: float
    sd_high: float
    mean_abs: float  # sqrt(2/pi) * sd: the quantity an at-the-money straddle pins down
    ordinary_daily_sd: float
    k: float
    method: str  # two_expiry | one_expiry | none
    status: str  # ok | noisy | below_ordinary | negative_forward_variance | invalid
    flags: tuple = ()


def _root(x: float) -> float:
    return math.sqrt(x) if x > 0 else 0.0


def _bad(status: str, method: str, k=math.nan, rate=math.nan, flags=()) -> EventMove:
    n = math.nan
    o = _root(rate * DAY) if math.isfinite(rate) else n
    return EventMove(n, n, n, n, n, o, k, method, status, tuple(flags))


def two_expiry(
    vol1: float,
    T1: float,
    vol2: float,
    T2: float,
    *,
    err1: float = 0.0,
    err2: float = 0.0,
    day: float = DAY,
    noisy_ratio: float = 0.25,
    other_events: tuple = (),
) -> EventMove:
    """The doc 12 estimator plus an error range and named failures.

    ``err1`` / ``err2`` are volatility errors (for example half the bid-to-ask volatility width).
    The range treats them as independent. ``other_events`` lists (name, place) with place
    ``before_T1`` or ``between``; they're flagged, not modelled. A failed estimate is NaN with a
    reason, never zero and never silently dropped.
    """
    flags = [f"other_event_{p}:{n}" for n, p in other_events]
    if not all(map(math.isfinite, (vol1, vol2, T1, T2))) or min(vol1, vol2) <= 0:
        return _bad("invalid", "two_expiry", flags=flags)
    if T1 < day - 1e-12 or T2 <= T1:
        return _bad("invalid", "two_expiry", flags=(*flags, "expiry_order"))
    V1, V2 = vol1**2 * T1, vol2**2 * T2
    k = (T1 - day) / (T2 - T1)
    rate = (V2 - V1) / (T2 - T1)
    if rate <= 0:
        return _bad("negative_forward_variance", "two_expiry", k, rate, flags)
    s2 = (1 + k) * V1 - k * V2
    se = math.hypot((1 + k) * 2 * vol1 * T1 * err1, k * 2 * vol2 * T2 * err2)
    lo, hi = _root(s2 - se), _root(s2 + se)
    ordinary = _root(rate * day)
    if s2 <= rate * day:
        return EventMove(math.nan, math.nan, 0.0, max(hi, ordinary), math.nan, ordinary, k,
                         "two_expiry", "below_ordinary", tuple(flags))  # fmt: skip
    sd = _root(s2)
    status = "noisy" if (hi - lo) / (2 * sd) > noisy_ratio else "ok"
    return EventMove(s2, sd, lo, hi, NORMAL_ABS * sd, ordinary, k, "two_expiry", status, tuple(flags))


def one_expiry(
    vol1: float,
    T1: float,
    ordinary_daily_sd: float,
    *,
    err1: float = 0.0,
    ordinary_rel_err: float = 0.25,
    day: float = DAY,
    noisy_ratio: float = 0.25,
) -> EventMove:
    """Event variance using an outside ordinary-day SD (for example a realised-volatility model).

    For an expiry a few days after the event this needs no second expiry and no flat-term-structure
    assumption; its error comes from the outside volatility instead.
    """
    if not all(map(math.isfinite, (vol1, T1, ordinary_daily_sd))) or vol1 <= 0 or T1 < day - 1e-12:
        return _bad("invalid", "one_expiry")
    n = T1 / day - 1.0
    o2 = ordinary_daily_sd**2
    V1 = vol1**2 * T1
    s2 = V1 - n * o2
    se = math.hypot(2 * vol1 * T1 * err1, n * 2 * ordinary_rel_err * o2)
    lo, hi = _root(s2 - se), _root(s2 + se)
    if s2 <= o2:
        return EventMove(math.nan, math.nan, 0.0, max(hi, ordinary_daily_sd), math.nan, ordinary_daily_sd,
                         0.0, "one_expiry", "below_ordinary")  # fmt: skip
    sd = _root(s2)
    status = "noisy" if (hi - lo) / (2 * sd) > noisy_ratio else "ok"
    return EventMove(s2, sd, lo, hi, NORMAL_ABS * sd, ordinary_daily_sd, 0.0, "one_expiry", status)
