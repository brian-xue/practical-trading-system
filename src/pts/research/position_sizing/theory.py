"""Closed-form results for sizing one or several positions under estimation error.

Notation: annual excess mean ``mu``, annual volatility ``sigma``, Sharpe ratio
``S = mu / sigma``, fraction invested ``f``, years of data ``T``. Growth is the
continuous-rebalancing (second-order) approximation ``f mu - f^2 sigma^2 / 2`` in
excess of cash. The derivations are in docs/position_sizing/03_MATHEMATICS.md.
"""

from __future__ import annotations

import math

import numpy as np
from scipy import integrate, stats


def growth(f: float, mu: float, sigma: float) -> float:
    """Expected log growth above cash per year at a constant fraction ``f``."""
    return f * mu - 0.5 * f * f * sigma * sigma


def kelly(mu: float, sigma: float) -> float:
    return mu / (sigma * sigma)


def relative_growth(c: float) -> float:
    """Growth at ``c`` times full Kelly as a share of full-Kelly growth."""
    return 2 * c - c * c


def plug_in_growth(S: float, T: float, k: float = 1.0, n: int = 1) -> float:
    """Expected growth of ``k`` times the Kelly weights estimated from ``T`` years.

    ``S`` is the maximum Sharpe ratio of the ``n`` assets; the covariance is known and
    weights are unconstrained (long or short, any leverage).
    """
    return k * S * S - 0.5 * k * k * (S * S + n / T)


def optimal_fraction(S: float, T: float, n: int = 1) -> float:
    """Multiplier on estimated Kelly weights that maximises expected growth."""
    return S * S / (S * S + n / T)


def years_to_beat_cash(S: float, n: int = 1, k: float = 1.0) -> float:
    """Years of data before ``k`` times estimated Kelly has positive expected growth."""
    return n * k / ((2 - k) * S * S)


def wrong_sign_probability(S: float, T: float) -> float:
    return float(stats.norm.cdf(-S * math.sqrt(T)))


def years_for_relative_error(S: float, error: float) -> float:
    """Years until one standard error of the mean is ``error`` times the mean."""
    return 1.0 / (S * S * error * error)


def growth_lost_to_mean_error(error: float) -> float:
    """Share of full-Kelly growth lost when the mean is wrong by ``error`` (relative)."""
    return error * error


def growth_lost_to_variance_error(error: float) -> float:
    """Share of full-Kelly growth lost when the variance is wrong by ``error`` (relative)."""
    return (error / (1 + error)) ** 2


def shrink_to_baseline(gap_sharpe: float, T: float) -> float:
    """Best weight on the estimated optimum when the alternative is a fixed baseline.

    ``gap_sharpe = sigma * |f_true - f_baseline|``.
    """
    return gap_sharpe**2 / (gap_sharpe**2 + 1.0 / T)


def prob_ever_fall_to(level: float, c: float) -> float:
    """Chance that wealth ever falls to ``level`` of its start at ``c`` times true Kelly."""
    if c <= 0:
        return 0.0
    if c >= 2:
        return 1.0
    return float(level ** (2.0 / c - 1.0))


def prob_ever_fall_to_estimated(level: float, S: float, T: float, k: float) -> float:
    """The same chance when the fraction is ``k`` times Kelly estimated from ``T`` years.

    Negative estimates are held at cash, so they never fall.
    """
    se = 1.0 / (S * math.sqrt(T))

    def integrand(z: float) -> float:
        c = k * (1 + se * z)
        return prob_ever_fall_to(level, c) * stats.norm.pdf(z)

    lo = -1.0 / se
    hi = (2.0 / k - 1.0) / se
    a = integrate.quad(integrand, max(lo, -9), min(hi, 9), limit=200)[0] if max(lo, -9) < min(hi, 9) else 0.0
    return float(a + stats.norm.sf(hi))


def crra_fraction(m: float, v: float, sigma: float, gamma: float, horizon: float) -> float:
    """Best constant fraction with posterior mean ``m`` and variance ``v`` of the mean.

    Constant relative risk aversion ``gamma``, wealth judged after ``horizon`` years.
    With ``gamma = 1`` the posterior variance drops out.
    """
    return m / (gamma * sigma**2 + (gamma - 1) * v * horizon)


def posterior(m0: float, tau: float, mbar: float, sigma: float, T: float) -> tuple[float, float]:
    """Normal posterior mean and variance of ``mu`` after ``T`` years averaging ``mbar``."""
    prec = 1 / tau**2 + T / sigma**2
    return (m0 / tau**2 + mbar * T / sigma**2) / prec, 1 / prec


def maximin_fraction(mbar: float, delta: float, sigma: float) -> float:
    """Long-only fraction that is best when the mean is the worst in ``mbar +- delta``."""
    return max(0.0, mbar - delta) / sigma**2


def minimax_regret_fraction(low: float, high: float, sigma: float) -> float:
    """Fraction minimising the largest growth regret over ``mu`` in ``[low, high]``."""
    return 0.5 * (low + high) / sigma**2


def correlation_oversize(n: int, rho_assumed: float, rho_true: float) -> float:
    """How many times true Kelly is held when ``n`` equal bets use the wrong correlation."""
    return (1 + (n - 1) * rho_true) / (1 + (n - 1) * rho_assumed)


def effective_bets(n: int, rho: float) -> float:
    return n / (1 + (n - 1) * rho)


def best_window(sigma: float, q: float) -> tuple[float, float]:
    """Averaging window and error variance when the mean is a random walk.

    ``q`` is the variance added to the mean per year.
    """
    T = sigma * math.sqrt(3.0 / q)
    return T, 2 * sigma * math.sqrt(q / 3.0)


def expected_max_noise(n: int, sigma: float, T: float) -> float:
    """Expected best estimated mean among ``n`` assets whose true means are all zero."""
    x = np.linspace(-8, 8, 20001)
    dens = n * stats.norm.pdf(x) * stats.norm.cdf(x) ** (n - 1)
    return float(np.trapezoid(x * dens, x) * sigma / math.sqrt(T))


def event_growth_cost(weight: float, jump_sd: float, events: int = 4) -> float:
    """Growth lost per year from holding ``weight`` through ``events`` zero-mean jumps."""
    return events * 0.5 * (weight * jump_sd) ** 2


def conviction_growth(slope: float, k: float, spread: float, sigma: float) -> float:
    """Growth from sizing at ``k x / sigma^2`` on forecasts ``x`` with the given slope.

    ``slope`` is the regression slope of the realised mean on the stated forecast and
    ``spread`` the root mean square of the forecasts. Positive only if ``slope > k / 2``.
    """
    return (k * slope - 0.5 * k * k) * (spread / sigma) ** 2


def forecasts_needed(slope: float, k: float, spread: float, resid: float, z: float = 2.486) -> float:
    """Independent resolved forecasts to show ``slope > k / 2`` (5% one-sided, 80% power)."""
    gap = slope - k / 2
    return float("inf") if gap <= 0 else (z * resid / (spread * gap)) ** 2


def naive_agreement_oversize(m: int, rho: float, v: float, tau: float) -> float:
    """Ratio of the naive to the correct posterior mean when ``m`` sources agree.

    Each source has error variance ``v`` with pairwise correlation ``rho``; the naive
    reader treats them as independent; the prior variance of the true value is ``tau^2``.
    """
    return (tau**2 + v * (rho + (1 - rho) / m)) / (tau**2 + v / m)
