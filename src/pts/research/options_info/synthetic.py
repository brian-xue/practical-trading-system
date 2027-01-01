"""Synthetic option chains with known truth. Nothing here is market data.

Two generators:

- ``make_chain``: European chains from a volatility curve, with spreads, rounding and optional
  defects, in the normalized layout. Tickers are invented.
- ``event_straddles``: exact at-the-forward straddle prices when the event move is a Student-t
  jump (log return) on top of ordinary normal variance, by quadrature over the jump.
"""

from __future__ import annotations

import math
from datetime import date

import numpy as np
import pandas as pd
from scipy.special import ndtr
from scipy.stats import t as tdist

from .chain import COLUMNS, session_close
from .pricing import black


def quote(mid: float, rel_half: float, min_half: float = 0.01, tick: float = 0.01) -> tuple[float, float]:
    """Bid and ask around a theoretical value, widened to the tick grid."""
    half = max(mid * rel_half, min_half)
    bid = math.floor((mid - half) / tick + 1e-9) * tick
    ask = math.ceil((mid + half) / tick - 1e-9) * tick
    return max(round(bid, 6), 0.0), round(ask, 6)


def make_chain(
    *,
    symbol: str = "ZZTEST",
    session: date = date(2027, 3, 10),
    spot: float = 100.0,
    expiries: dict[date, tuple[float, float, float]],
    strikes=None,
    rate: float = 0.04,
    dividends: dict[date, float] | None = None,
    skew: float = -0.10,
    curvature: float = 0.10,
    rel_half: float = 0.02,
    min_half: float = 0.01,
    time_basis: str = "quote",
) -> pd.DataFrame:
    """Normalized chain. ``expiries`` maps expiry -> (T years, discount years, ATM volatility).

    The smile is ``atm + skew * z + curvature * z^2`` with ``z = ln(K/F) / (atm sqrt T)`` scaled by
    ``atm``, a simple shape adequate for recovery tests.
    """
    rows = []
    strikes = np.arange(70, 131, 2.5) if strikes is None else np.asarray(strikes, float)
    t = session_close(session)
    for ex, (T, cal, atm) in expiries.items():
        D = math.exp(-rate * cal)
        pv = sum(d for x, d in (dividends or {}).items() if session < x <= ex)
        F = (spot - pv) / D
        for k in strikes:
            z = math.log(k / F) / (atm * math.sqrt(T))
            v = max(atm * (1 + skew * z + curvature * z * z / 2), 0.03)
            for right, cp in (("C", 1), ("P", -1)):
                m = black(F, k, T, v, D, cp)
                b, a = quote(m, rel_half, min_half)
                rows.append((symbol, session, ex, float(k), right, b, a, 10.0, 10.0, 100.0, 500.0, spot,
                             t, time_basis, t, "synthetic", 100.0))  # fmt: skip
    return pd.DataFrame(rows, columns=list(COLUMNS))


def jump_nodes(nu: float, n: int = 801, limit: float = 12.0) -> tuple[np.ndarray, np.ndarray]:
    """(nodes, probabilities) of a zero-mean, unit-variance Student-t or normal jump.

    Cut at ``limit`` standard deviations and rescaled: a t(4) log return has no finite E[exp(x)],
    so some cut is needed, and share prices can't jump without bound. With the cut, E|x| / SD is
    0.714 for t(4) instead of 0.707.
    """
    x = np.sinh(np.linspace(-math.asinh(limit), math.asinh(limit), n))
    dx = np.gradient(x)
    if math.isfinite(nu):
        c = math.sqrt(nu / (nu - 2.0))
        w = tdist.pdf(x * c, nu) * c * dx
    else:
        w = np.exp(-0.5 * x * x) * dx
    w = w / w.sum()
    return x / math.sqrt(float((w * x * x).sum())), w


def event_straddles(ordinary_var, jump_sd, nodes: tuple[np.ndarray, np.ndarray]) -> np.ndarray:
    """E|S_T / F - 1| for log return = drift + jump + N(0, ordinary_var), drift making E[S_T] = F.

    With F = D = 1 this is the exact at-the-forward straddle. Inputs broadcast.
    """
    x, p = nodes
    w = np.asarray(ordinary_var, float)[..., None]
    fj = np.exp(np.asarray(jump_sd, float)[..., None] * x)
    fj = fj / (fj * p).sum(-1, keepdims=True)  # forward given the jump, mean one
    sd = np.sqrt(np.maximum(w, 1e-14))
    d1 = np.log(fj) / sd + 0.5 * sd
    c = fj * ndtr(d1) - ndtr(d1 - sd)
    return ((2 * c - (fj - 1.0)) * p).sum(-1)
