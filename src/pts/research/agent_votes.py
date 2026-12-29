"""Majority vote of correlated binary agents, with the copula calibrated to the observed error
correlation (revision 5, 2026-12-29).

Each agent is right when a latent Gaussian Z_i = sqrt(r) F + sqrt(1 - r) e_i falls below
Phi^-1(p). ``r`` is the latent (copula) correlation. The correlation of the binary error
indicators, which is what an experiment such as X4 measures, is

    rho_obs(r) = (Phi2(z, z; r) - p^2) / (p (1 - p)),   z = Phi^-1(p),

and is smaller than ``r`` for 0 < r < 1. Revision 4 used ``r`` as if it were the observed
correlation; ``latent_for_observed`` inverts the map instead. Majority accuracy is computed by
quadrature over the common factor F, so there is no Monte Carlo error.
"""

from __future__ import annotations

import math

from scipy.integrate import quad
from scipy.optimize import brentq
from scipy.special import ndtr, ndtri
from scipy.stats import binom


def _integrate(fn, p: float, r: float) -> float:
    z = ndtri(p)
    if r <= 0.0:
        return fn(p)
    if r >= 1.0:
        return p * fn(1.0) + (1.0 - p) * fn(0.0)

    def integrand(f):
        q = ndtr((z - math.sqrt(r) * f) / math.sqrt(1.0 - r))
        return math.exp(-0.5 * f * f) / math.sqrt(2.0 * math.pi) * fn(q)

    return quad(integrand, -10.0, 10.0, epsabs=1e-12, epsrel=1e-12, limit=200)[0]


def observed_corr(r: float, p: float) -> float:
    """Correlation of two agents' binary error indicators for latent correlation ``r``."""
    joint = _integrate(lambda q: q * q, p, r)
    return (joint - p * p) / (p * (1.0 - p))


def latent_for_observed(rho_obs: float, p: float) -> float:
    """Latent copula correlation that gives observed binary error correlation ``rho_obs``."""
    if rho_obs <= 0.0:
        return 0.0
    if rho_obs >= 1.0:
        return 1.0
    return brentq(lambda r: observed_corr(r, p) - rho_obs, 0.0, 1.0 - 1e-12, xtol=1e-13)


def majority_accuracy(n: int, p: float, r: float) -> float:
    """P(strict majority right) for ``n`` (odd) exchangeable agents of accuracy ``p``."""
    if n % 2 == 0:
        raise ValueError("use an odd number of agents")
    k = n // 2 + 1
    return _integrate(lambda q: float(binom.sf(k - 1, n, q)), p, r)


def calibrated_table(ps=(0.6, 0.7, 0.8), ns=(3, 5, 9), rhos=(0.0, 0.1, 0.2, 0.3, 0.4, 0.6, 0.8)):
    """Majority accuracy by observed error correlation, and what revision 4's uncalibrated
    reading (latent = observed) would have reported."""
    rows = []
    for p in ps:
        for rho in rhos:
            lat = latent_for_observed(rho, p)
            row = {"p": p, "observed_error_corr": rho, "latent": round(lat, 6)}
            for n in ns:
                row[f"majority_{n}"] = round(majority_accuracy(n, p, lat), 6)
                row[f"rev4_reading_majority_{n}"] = round(majority_accuracy(n, p, rho), 6)
            rows.append(row)
    return {
        "note": "majority_n uses the calibrated latent; rev4_reading uses latent = observed",
        "rows": rows,
        "breakeven": breakeven_table(ps, ns),
    }


def breakeven_table(ps=(0.6, 0.7, 0.8), ns=(3, 5, 9), gains=(0.01, 0.02, 0.05)):
    """Largest observed error correlation at which a majority still beats one agent by ``gain``."""
    out = []
    for p in ps:
        for n in ns:
            row = {"p": p, "n": n}
            for g in gains:

                def f(rho, n=n, p=p, g=g):
                    return majority_accuracy(n, p, latent_for_observed(rho, p)) - p - g

                row[f"max_obs_corr_for_gain_{g}"] = round(brentq(f, 0.0, 0.999), 4) if f(0.0) > 0 else None
            out.append(row)
    return out
