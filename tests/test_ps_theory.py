"""Checks of the closed-form sizing results against direct simulation or integration."""

import numpy as np
import pytest

from pts.research.position_sizing import theory as th


def test_growth_curve_points():
    f = th.kelly(0.06, 0.2)
    top = th.growth(f, 0.06, 0.2)
    assert top == pytest.approx(0.06**2 / (2 * 0.04))
    for c, share in ((0.25, 0.4375), (0.5, 0.75), (1, 1), (2, 0)):
        assert th.growth(c * f, 0.06, 0.2) == pytest.approx(share * top)
        assert th.relative_growth(c) == pytest.approx(share)


def test_plug_in_growth_matches_simulation():
    rng = np.random.default_rng(1)
    mu, s, T, n = 0.05, 0.2, 10, 4
    S2 = n * (mu / s) ** 2
    est = mu + s / np.sqrt(T) * rng.standard_normal((400_000, n))
    for k in (0.5, 1.0):
        f = k * est / s**2
        sim = (f * mu - 0.5 * f**2 * s**2).sum(1).mean()
        assert th.plug_in_growth(np.sqrt(S2), T, k, n) == pytest.approx(sim, abs=1e-3)


def test_break_even_and_best_fraction():
    assert th.years_to_beat_cash(0.4) == pytest.approx(6.25)
    assert th.years_to_beat_cash(0.2) == pytest.approx(25)
    assert th.plug_in_growth(0.4, 6.25) == pytest.approx(0, abs=1e-12)
    k = th.optimal_fraction(0.4, 10)
    grid = np.linspace(0, 1.5, 1501)
    assert grid[np.argmax([th.plug_in_growth(0.4, 10, x) for x in grid])] == pytest.approx(k, abs=1e-3)


def test_wrong_sign_probability_matches_simulation():
    z = np.random.default_rng(2).standard_normal(400_000)
    sim = (0.4 * np.sqrt(10) + z < 0).mean()
    assert th.wrong_sign_probability(0.4, 10) == pytest.approx(sim, abs=2e-3)


def test_loss_from_input_errors():
    mu, s = 0.06, 0.2
    top = th.growth(th.kelly(mu, s), mu, s)
    wrong_mean = th.growth(th.kelly(1.5 * mu, s), mu, s)
    assert 1 - wrong_mean / top == pytest.approx(th.growth_lost_to_mean_error(0.5))
    wrong_var = th.growth(mu / (1.5 * s * s), mu, s)
    assert 1 - wrong_var / top == pytest.approx(th.growth_lost_to_variance_error(0.5))


def test_chance_of_halving_matches_simulation():
    rng = np.random.default_rng(3)
    mu, s = 0.20, 0.30
    f = 0.5 * th.kelly(mu, s)
    dt, years = 1 / 252, 60
    w, low = np.zeros(8000), np.zeros(8000)
    for _ in range(int(years / dt)):
        w += (f * mu - 0.5 * (f * s) ** 2) * dt + f * s * np.sqrt(dt) * rng.standard_normal(w.size)
        np.minimum(low, w, out=low)
    sim = (low <= np.log(0.5)).mean()
    assert th.prob_ever_fall_to(0.5, 0.5) == pytest.approx(0.125)
    assert sim == pytest.approx(0.125, abs=0.02)  # daily steps miss a few crossings


def test_estimation_raises_the_chance_of_halving():
    known = th.prob_ever_fall_to(0.5, 0.5)
    short = th.prob_ever_fall_to_estimated(0.5, 0.4, 10, 0.5)
    long = th.prob_ever_fall_to_estimated(0.5, 0.4, 10_000, 0.5)
    assert short > known
    assert long == pytest.approx(known, abs=0.01)


def test_shrink_to_baseline_beats_both_ends():
    mu, s, T, f0 = 0.05, 0.2, 10, 0.5
    gap = s * abs(th.kelly(mu, s) - f0)
    k = th.shrink_to_baseline(gap, T)
    z = np.random.default_rng(4).standard_normal(400_000)
    fh = (mu + s / np.sqrt(T) * z) / s**2

    def g(x):
        f = f0 + x * (fh - f0)
        return (f * mu - 0.5 * f**2 * s**2).mean()

    assert g(k) > max(g(0), g(1))
    assert g(k) >= max(g(k - 0.1), g(k + 0.1))


def test_posterior_variance_matters_only_above_log_utility():
    assert th.crra_fraction(0.04, 0.0009, 0.16, 1, 20) == pytest.approx(0.04 / 0.16**2)
    assert th.crra_fraction(0.04, 0.0009, 0.16, 3, 20) < 0.04 / (3 * 0.16**2)
    assert th.crra_fraction(0.04, 0.0009, 0.16, 3, 30) < th.crra_fraction(0.04, 0.0009, 0.16, 3, 5)


def test_worst_case_and_regret_rules():
    assert th.maximin_fraction(0.04, 0.05, 0.16) == 0
    s, lo, hi = 0.16, 0.0, 0.06
    f = th.minimax_regret_fraction(lo, hi, s)
    regret = [th.growth(m / s**2, m, s) - th.growth(f, m, s) for m in (lo, hi)]
    assert regret[0] == pytest.approx(regret[1])


def test_equal_weight_is_maximin_under_symmetric_uncertainty():
    """Any fixed weights do worse than 1/N on the worst relabelling of the names."""
    rng = np.random.default_rng(5)
    mu = rng.normal(0.05, 0.05, 6)
    for _ in range(200):
        w = rng.dirichlet(np.ones(6))
        worst = np.sort(w)[::-1] @ np.sort(mu) - 0.5 * 0.3**2 * (w @ w)
        assert worst <= mu.mean() - 0.5 * 0.3**2 / 6 + 1e-12


def test_window_formula_matches_grid():
    sigma, q = 0.16, 0.02**2
    T, mse = th.best_window(sigma, q)
    grid = np.linspace(2, 60, 5801)
    total = sigma**2 / grid + q * grid / 3
    assert grid[total.argmin()] == pytest.approx(T, abs=0.02)
    assert total.min() == pytest.approx(mse, rel=1e-4)


def test_best_of_many_worthless_names():
    z = np.random.default_rng(6).standard_normal((200_000, 20)).max(1).mean()
    assert th.expected_max_noise(20, 0.3, 5) == pytest.approx(z * 0.3 / np.sqrt(5), rel=0.01)


def test_event_and_correlation_formulas():
    assert th.event_growth_cost(0.1, 0.08) == pytest.approx(1.28e-4)
    assert th.correlation_oversize(10, 0.2, 0.6) == pytest.approx(6.4 / 2.8)
    assert th.effective_bets(10, 0.5) == pytest.approx(10 / 5.5)


def test_conviction_needs_slope_above_half():
    assert th.conviction_growth(0.5, 1, 0.08, 0.3) == pytest.approx(0)
    assert th.conviction_growth(0.4, 1, 0.08, 0.3) < 0 < th.conviction_growth(0.6, 1, 0.08, 0.3)
    assert th.forecasts_needed(0.5, 1, 0.08, 0.35) == float("inf")


def test_forecasts_needed_gives_the_stated_power():
    rng = np.random.default_rng(7)
    b, k, spread, resid = 0.8, 0.5, 0.08, 0.35
    n = round(th.forecasts_needed(b, k, spread, resid))
    x = spread * rng.standard_normal((4000, n))
    y = b * x + resid * rng.standard_normal((4000, n))
    bh = (x * y).sum(1) / (x * x).sum(1)
    se = resid / np.sqrt((x * x).sum(1))
    assert ((bh - k / 2) / se > 1.645).mean() == pytest.approx(0.80, abs=0.03)
