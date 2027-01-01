"""Checks of the forecast, small-account and follow-up code."""

import numpy as np
import pytest

from pts.research.position_sizing import ai_sizing as ai
from pts.research.position_sizing import envs, policies, small_account


@pytest.mark.parametrize("cap", [0.15, 0.25, 1.0])
def test_tilt_weights_are_feasible(cap):
    edge = np.random.default_rng(1).normal(0, 0.3, (500, 10))
    w = ai.weights(edge, 1.0, cap)
    assert np.allclose(w.sum(1), 1, atol=1e-6)
    assert w.min() >= 0 and w.max() <= cap + 1e-9


def test_tilt_is_optimal_for_the_stated_edge():
    rng = np.random.default_rng(2)
    a = rng.normal(0, 0.04, (50, 10))
    best = ai.growth_gain(ai.weights(a), a)
    for _ in range(40):
        w = np.minimum(rng.dirichlet(np.ones(10), 50), 0.25)
        w = w / w.sum(1, keepdims=True)
        ok = w.max(1) <= 0.25
        assert (ai.growth_gain(w, a)[ok] <= best[ok] + 1e-9).all()


def test_zero_edge_is_equal_weight_and_gains_nothing():
    a = np.random.default_rng(3).normal(0, 0.06, (20, 10))
    w = ai.weights(0 * a)
    assert np.allclose(w, 0.1, atol=1e-9)
    assert np.allclose(ai.growth_gain(w, a), 0, atol=1e-9)


@pytest.mark.parametrize("world", ai.WORLDS[:3] + ai.WORLDS[4:6], ids=lambda w: w.name)
def test_true_slope_matches_regression(world):
    a, x, _, _ = ai.draw(world, np.random.default_rng(4), 40_000)
    f = x.mean(1).ravel()
    assert (f @ a.ravel()) / (f @ f) == pytest.approx(ai.true_slope(world), abs=0.01)


def test_no_skill_gate_passes_one_in_twenty():
    w = ai.World("x", slope=0.0, rho=0.8)
    _, t = ai.slope_from_history(w, np.random.default_rng(5), 6000, 200)
    assert (t > 1.645).mean() == pytest.approx(0.05, abs=0.01)


def test_correct_model_is_never_beaten_on_average():
    for w in ai.WORLDS:
        r = {k: v[:, 0].mean() for k, v in ai.simulate(w, 6, paths=6000).items()}
        assert r["correct model"] >= max(r.values()) - 5e-4


def test_whole_shares_never_overspend():
    rng = np.random.default_rng(7)
    for cap in small_account.SIZES:
        p = small_account.share_prices(rng, 400, 10)
        t = np.full((400, 10), 0.075)
        q = small_account.whole_shares(cap, t, p)
        assert (q == np.floor(q)).all() and (q >= 0).all()
        assert ((q * p).sum(1) <= cap * 0.75 + 1e-6).all()


def test_whole_shares_by_hand():
    q = small_account.whole_shares(1000.0, np.array([[0.5, 0.5]]), np.array([[300.0, 120.0]]))
    # 1 share of $300 and 4 of $120 leave $220; a second $300 share is not affordable.
    assert q.tolist() == [[1.0, 4.0]]


def test_regime_settings_keep_the_average_premium_and_old_paths():
    base = envs.Env("r", regime=True)
    a = envs.generate(base, 5, 20)
    b = envs.generate(envs.variant(base, "r", regime_drop=0.18, regime_bear_m=12), 5, 20)
    assert np.array_equal(a.ret, b.ret)
    flat = envs.generate(envs.variant(base, "r", regime_drop=0.0), 5, 20)
    assert np.allclose(flat.true_mu, flat.true_mu[:, :1])
    assert not np.allclose(flat.true_cov, flat.true_cov[:, :1])


def test_borrowing_cap_reaches_the_optimiser():
    p = envs.generate(envs.DEVELOPMENT[0], 1, 4)
    w = policies.targets(p, ["oracle100"], gross=2.0, cap=0.5)["oracle100"]
    v = policies.targets(p, ["oracle100"])["oracle100"]
    assert v.max() <= 0.25 + 1e-9 and v.sum(-1).max() <= 1 + 1e-6
    assert w.max() > 0.25 and w.sum(-1).max() > 1
