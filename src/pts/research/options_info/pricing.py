"""Option pricing helpers.

Conventions: ``T`` is in years on whatever clock the caller uses for variance (trading days / 252
in this package); ``D`` is the discount factor to expiry, ``F`` the forward for the same expiry.
``cp`` is +1 for a call and -1 for a put.
"""

from __future__ import annotations

import math

import numpy as np
from scipy.optimize import brentq
from scipy.special import ndtr, ndtri

IV_MIN = 1e-4
IV_MAX = 20.0


def black(F, K, T, sigma, D=1.0, cp=1):
    """Black-76 price. Zero time or zero volatility gives discounted intrinsic value."""
    F, K, T, sigma, D, cp = np.broadcast_arrays(*(np.asarray(a, float) for a in (F, K, T, sigma, D, cp)))
    sd = sigma * np.sqrt(np.maximum(T, 0.0))
    intrinsic = D * np.maximum(cp * (F - K), 0.0)
    with np.errstate(divide="ignore", invalid="ignore"):
        d1 = np.log(F / K) / sd + 0.5 * sd
        d2 = d1 - sd
        px = D * cp * (F * ndtr(cp * d1) - K * ndtr(cp * d2))
    out = np.where(sd > 1e-12, px, intrinsic)
    return out if out.ndim else float(out)


def implied_vol(price, F, K, T, D=1.0, cp=1) -> tuple[float, str]:
    """(sigma, status). ``sigma`` is NaN unless status is ``ok``.

    Status: ok | missing | expired | below_intrinsic | no_time_value | above_bound. Prices at or
    below intrinsic are never silently given a volatility of zero, and a time value too small to
    invert (under 1e-9 of the forward) is reported as such rather than as a number.
    """
    vals = (price, F, K, T, D)
    if any(v is None or not math.isfinite(v) for v in vals) or F <= 0 or K <= 0 or D <= 0:
        return math.nan, "missing"
    if T <= 0:
        return math.nan, "expired"
    intrinsic = D * max(cp * (F - K), 0.0)
    upper = D * (F if cp == 1 else K)
    tv = price - intrinsic
    if tv < -1e-9 * F:
        return math.nan, "below_intrinsic"
    if tv < 1e-9 * F:
        return math.nan, "no_time_value"
    if price >= upper:
        return math.nan, "above_bound"

    def g(s):
        return black(F, K, T, s, D, cp) - price

    hi = IV_MAX
    if g(hi) < 0:
        return math.nan, "above_bound"
    if g(IV_MIN) > 0:
        return math.nan, "no_time_value"
    return float(brentq(g, IV_MIN, hi, xtol=1e-10, rtol=1e-12, maxiter=200)), "ok"


def atm_straddle_vol(straddle, F, T, D=1.0):
    """Exact inverse of the at-the-forward straddle (K = F). Vectorized; used by simulations."""
    y = np.asarray(straddle, float) / (2.0 * np.asarray(D, float) * np.asarray(F, float))
    with np.errstate(invalid="ignore"):
        return 2.0 * ndtri((y + 1.0) / 2.0) / np.sqrt(T)


def delta(F, K, T, sigma, cp=1):
    """Undiscounted forward delta."""
    sd = np.asarray(sigma, float) * np.sqrt(T)
    d1 = np.log(np.asarray(F, float) / K) / sd + 0.5 * sd
    return cp * ndtr(cp * d1)


def american_tree(S, K, T, r, sigma, cp=1, divs=(), steps=400, american=True, borrow=0.0) -> float:
    """Cox-Ross-Rubinstein price with discrete cash dividends (escrowed-dividend model).

    ``divs`` holds (time in years, cash amount). ``T`` is one clock for both interest and variance:
    adequate for fixtures, where the aim is the size of the early-exercise effect. The dividend is
    paid at its date, so a holder who exercises a call just before it receives the full spot price.
    """
    divs = [(t, d) for t, d in divs if 0 < t <= T]
    pv0 = sum(d * math.exp(-r * t) for t, d in divs)
    s0 = S - pv0
    if s0 <= 0:
        raise ValueError("dividends exceed the spot price")
    dt = T / steps
    u = math.exp(sigma * math.sqrt(dt))
    disc = math.exp(-r * dt)
    p = (math.exp((r - borrow) * dt) - 1 / u) / (u - 1 / u)
    if not 0 < p < 1:
        raise ValueError("tree probability outside (0, 1); raise steps")
    j = np.arange(steps + 1)
    v = np.maximum(cp * (s0 * u ** (2.0 * j - steps) - K), 0.0)
    for i in range(steps - 1, -1, -1):
        v = disc * (p * v[1:] + (1 - p) * v[:-1])
        if american:
            t = i * dt
            pv = sum(d * math.exp(-r * (td - t)) for td, d in divs if td > t)
            s = s0 * u ** (2.0 * np.arange(i + 1) - i) + pv
            v = np.maximum(v, cp * (s - K))
    return float(v[0])
