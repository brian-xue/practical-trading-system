"""E6-1 / E6-2 tests that do not assume symmetric differentials (Phase 6/7 revision 5.4).

The review of revision 5.3 gave two counterexamples, both reproduced here exactly
(``scripts/p6p7_rev54_stats.py``):

* **E6-1, asymmetric loss.** The driver-level sign-flip test of ``e61_eval`` assumes that, under
  "the forecast is no better than benchmark b", each driver's mean differential is symmetric about
  zero. Equal expected loss does not make it symmetric: a forecast that is slightly better on most
  outcomes and much worse on a rare one has mean differential zero, yet nine draws in ten give a
  small positive value and the sign-flip test passes whenever no rare outcome occurs (28% of
  12-driver journals).
* **E6-2, linked calls.** The paired sign test counted calls as independent. Three calls that share
  a driver are one piece of evidence; with 7 drivers of 3 perfectly linked calls a coin-flip
  forecaster passed 22.7% of the time at a nominal 5%.

What this module does instead, and on what each guarantee rests:

* **Bounded differentials (guaranteed, given the bound).** On a card the forecast ``x_f`` and a
  benchmark ``x_b`` are both sealed before the outcome, and by the triangle inequality
  ``| |e_b| - |e_f| | <= |x_f - x_b|``. So ``d_i = (|e_b| - |e_f|) / s_i`` lies in ``[-c_i, c_i]``
  with ``c_i = |x_f - x_b| / s_i``, known at sealing. A driver's mean differential lies within
  the mean of its cards' bounds. No distributional shape is assumed.
* **Hoeffding test (guaranteed under independence across drivers).** For independent drivers with
  ``sum_g E[m_g] <= 0``, ``P(sum m_g >= t) <= exp(-2 t^2 / sum_g (2 C_g)^2)``. The p-value is that
  bound at the observed sum. Valid for any skew, tails or within-driver dependence; conservative.
* **Betting test (guaranteed under independence across drivers).** ``K = mean over lambda of
  prod_g (1 + lambda m_g / C_max)`` with a fixed grid of ``lambda`` in (0, 1) and ``C_max`` the
  largest driver bound. Under independence and ``sum_g E[m_g] <= 0``, ``E[K] <= 1`` (each factor's
  log is concave, so the product's mean is at most ``(1 + lambda mean_g E[m_g] / C_max)^G <= 1``),
  and Markov's inequality gives ``P(K >= 1/alpha) <= alpha``. Pass at ``K >= 20`` (alpha 0.05).
* **What is assumed, not guaranteed.** Independence across drivers (one economic driver per group of
  cards, drivers chosen to be distinct). A shock common to several drivers breaks it; how much that
  matters is measured by simulation (empirical calibration), not proved.
* **Interim.** Futility only, at two thirds of the planned cards (24 of 36, 48 of 72): stop when any
  eligible benchmark's statistic is at or below zero. Stopping only for futility can only remove
  passes, so it never raises the false-pass rate of either test.

The thresholds are unchanged: alpha 0.05, every eligible benchmark must be beaten (an
intersection-union test, valid without a multiplicity correction), the same eligibility and the same
benchmark set as revision 5.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from .e61_eval import MIN_COVERAGE, MIN_DRIVERS, SINGLES, benchmark_set, driver_means, interim_cards

LAMBDAS = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
E_PASS = 20.0  # 1 / alpha


def hoeffding_p(m: np.ndarray, c: np.ndarray, present: np.ndarray) -> np.ndarray:
    """One-sided p-value bound for H0 ``sum_g E[m_g] <= 0``; ``m``, ``c``: (..., G) driver means and
    their bounds; absent drivers count as zero."""
    x = np.where(present, m, 0.0).sum(-1)
    v = (np.where(present, 2 * c, 0.0) ** 2).sum(-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        p = np.where((x > 0) & (v > 0), np.exp(-2 * x**2 / np.where(v > 0, v, 1.0)), 1.0)
    return np.minimum(p, 1.0)


def betting_e(m: np.ndarray, c: np.ndarray, present: np.ndarray, lambdas=LAMBDAS) -> np.ndarray:
    """E-value for H0 ``sum_g E[m_g] <= 0`` with independent drivers; 1 when no driver has a bound."""
    cmax = np.where(present, c, 0.0).max(-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = np.where(present & (cmax[..., None] > 0), m / np.where(cmax > 0, cmax, 1.0)[..., None], 0.0)
    x = np.clip(x, -1.0, 1.0)  # |m_g| <= C_g <= C_max by construction; clip guards rounding
    logs = [np.log1p(lam * x).sum(-1) for lam in lambdas]
    return np.mean(np.exp(np.stack(logs)), axis=0)


def _stats(d, c, avail, driver, g):
    m, present = driver_means(d, avail, driver, g)
    cm, _ = driver_means(c, avail, driver, g)
    return m, cm, present


def evaluate_bounded(
    f_err: np.ndarray,
    bench: np.ndarray,
    scale: np.ndarray,
    driver: np.ndarray,
    *,
    names: Sequence[str] = SINGLES,
    method: str = "betting",
    alpha: float = 0.05,
    n_drivers: int | None = None,
) -> dict:
    """E6-1 with a bounded test against every benchmark in the revision 5 set. ``method``:
    "betting" (pass at e >= 1/alpha) or "hoeffding" (pass at p <= alpha)."""
    errs, labels = benchmark_set(bench, names)
    n = f_err.shape[-1]
    g = n_drivers or int(driver.max()) + 1
    avail = ~np.isnan(errs)
    b0 = np.where(avail, errs, 0.0)
    d = np.where(avail, (np.abs(b0) - np.abs(f_err)) / scale, 0.0)
    c = np.where(avail, np.abs(f_err - b0) / scale, 0.0)
    m, cm, present = _stats(d, c, avail, driver, g)
    stat = np.where(present, m, 0.0).sum(-1) / np.maximum(present.sum(-1), 1)
    coverage = avail.sum(-1) / n
    eligible = (coverage >= MIN_COVERAGE) & (present.sum(-1) >= MIN_DRIVERS)
    if method == "betting":
        ev = betting_e(m, cm, present)
        ok = ev >= 1 / alpha
        out = {"e": ev}
    elif method == "hoeffding":
        p = hoeffding_p(m, cm, present)
        ok = p <= alpha
        out = {"p": p}
    else:
        raise ValueError(method)
    passed = np.all(np.where(eligible, ok, True), axis=0) & np.any(eligible, axis=0)
    return {"labels": labels, "stat": stat, "eligible": eligible, "pass": passed, **out}


def interim_futile_bounded(f_err, bench, scale, driver, *, n_planned: int | None = None, names=SINGLES):
    k = interim_cards(n_planned or f_err.shape[-1])
    sl = slice(0, k)
    sc = scale[..., sl] if np.ndim(scale) > 1 else scale[sl]
    r = evaluate_bounded(f_err[..., sl], bench[..., sl], sc, driver[sl], names=names, method="hoeffding")
    return np.any(r["eligible"] & (r["stat"] <= 0), axis=0)


def protocol_pass_bounded(f_err, bench, scale, driver, *, method="betting", names=SINGLES, interim=True):
    final = evaluate_bounded(f_err, bench, scale, driver, names=names, method=method)["pass"]
    if not interim:
        return final
    return final & ~interim_futile_bounded(f_err, bench, scale, driver, names=names)


def e62_bounded_pass(
    f_err, bench, driver, *, names=SINGLES, margin=None, scale=None, method="betting", alpha=0.05
):
    """E6-2 at driver level. On the differing cards (forecast more than ``margin * scale`` from BA,
    decided at sealing) each driver's score against benchmark k is the mean over its differing cards
    of (forecast on the right side) - (benchmark on the right side), in [-1, 1]. The bounded test runs
    over drivers, so linked calls count once. Same coverage rule and minimum of 20 differing calls
    from 7 drivers as revision 5."""
    idx = {k: i for i, k in enumerate(names)}
    ba = bench[idx["BA"]]
    fc_minus_ba = f_err - ba
    y_minus_ba = -ba
    thr = 0.0 if margin is None else margin * scale
    differ = (~np.isnan(ba)) & (np.abs(fc_minus_ba) > thr)
    f_right = (np.sign(fc_minus_ba) == np.sign(y_minus_ba)).astype(float)
    g = int(driver.max()) + 1
    ok = np.ones(f_err.shape[:-1], bool)
    any_tested = np.zeros(f_err.shape[:-1], bool)
    for k, name in enumerate(names):
        if name == "BA":
            continue
        bk = bench[k] - ba
        avail = differ & ~np.isnan(bk)
        b_right = ((np.sign(np.nan_to_num(bk)) == np.sign(y_minus_ba)) & (np.nan_to_num(bk) != 0)).astype(
            float
        )
        m, present = driver_means(f_right - b_right, avail, driver, g)
        c = np.ones_like(m)
        if method == "betting":
            hit = betting_e(m, c, present) >= 1 / alpha
        else:
            hit = hoeffding_p(m, c, present) <= alpha
        tested = avail.sum(-1) >= 0.5 * np.maximum(differ.sum(-1), 1)
        ok &= np.where(tested, hit, True)
        any_tested |= tested
    n_diff = differ.sum(-1)
    g_diff = np.zeros_like(n_diff)
    for gg in range(g):
        g_diff = g_diff + (differ & (driver == gg)).any(-1)
    enough = (n_diff >= 20) & (g_diff >= 7)
    return ok & any_tested & enough, n_diff


# --------------------------------------------------------------------------- human-AI design


def block_assign(strata: np.ndarray, rng: np.random.Generator, block: int = 4) -> np.ndarray:
    """The design in ai/03_HUMAN_AI_FRAMEWORK.md: within each familiarity stratum, cards in order of
    sealing are assigned 1:1 in permuted blocks of ``block`` (half AI, half control). ``strata`` (n,)
    integers. Returns a boolean (n,) array, True = AI arm."""
    arm = np.zeros(strata.size, bool)
    for s in np.unique(strata):
        idx = np.nonzero(strata == s)[0]
        for lo in range(0, idx.size, block):
            chunk = idx[lo : lo + block]
            lab = np.array([True, False] * ((chunk.size + 1) // 2))[: chunk.size]
            if chunk.size == block:
                lab = np.array([True] * (block // 2) + [False] * (block // 2))
            arm[chunk] = rng.permutation(lab)
    return arm


def rerandomization_p(imp: np.ndarray, arm: np.ndarray, strata: np.ndarray, rng, n_draws: int = 999, block=4):
    """Design-based one-sided p-value for "the AI review improves more than the time-matched review".

    ``imp`` (..., n) per-card improvement over H1 (H1 loss minus second-review loss); ``arm`` (..., n)
    the assignment actually used, True = AI. Statistic: mean improvement in the AI arm minus mean in
    the control arm. Reference: the same statistic under ``n_draws`` fresh assignments drawn by
    ``block_assign`` (the actual design). Valid at any level under the sharp null that a card's
    improvement does not depend on its arm, whatever the dependence between cards, because the only
    randomness used is the assignment's own."""

    def weights(a):
        a = a.astype(float)
        return a / a.sum(-1, keepdims=True) - (1 - a) / (1 - a).sum(-1, keepdims=True)

    obs = (imp * weights(arm)).sum(-1)
    ref = np.stack([block_assign(strata, rng, block) for _ in range(n_draws)])  # (R, n)
    stats = imp @ weights(ref).T  # (..., R)
    return (1 + (stats >= obs[..., None] - 1e-12).sum(-1)) / (n_draws + 1)
