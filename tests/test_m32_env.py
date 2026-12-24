"""Track A1 (2026-12-24): new synthetic environments. Statistical calibration is in
scripts/m3_env_validation.py; these tests pin stream independence, causality and validation."""

from dataclasses import replace

import numpy as np
import pytest

from pts.portfolio.harness.dgp import (
    LiquiditySpec,
    MarketSpec,
    Regime,
    RegimeChain,
    SignalSpec,
    StressCorrSpec,
    StressWindow,
    VolSpec,
    generate,
    gjr_variance,
    horizon_multiplier,
)
from pts.portfolio.harness.runner import expected_hold

SIG = SignalSpec(pred_vol=0.002, persistence=0.9, noise_ratio=1.0)


def test_half_life_round_trip():
    s = SignalSpec.from_half_life(20)
    assert s.half_life == pytest.approx(20)
    assert s.persistence**20 == pytest.approx(0.5)
    with pytest.raises(ValueError):
        SignalSpec.from_half_life(0)


def test_horizon_multiplier():
    assert horizon_multiplier(0.0, 5) == 1.0
    assert horizon_multiplier(0.5, 3) == pytest.approx(1 + 0.5 + 0.25)
    assert horizon_multiplier(1.0, 4) == 4.0


def test_gjr_variance_is_causal_and_unit_mean():
    v = VolSpec(alpha=0.05, beta=0.9, gamma=0.08)
    z = np.random.default_rng(1).standard_normal(20000)
    h = gjr_variance(z, v)
    z2 = z.copy()
    z2[100] += 5.0
    h2 = gjr_variance(z2, v)
    assert np.array_equal(h[:101], h2[:101])  # h_t depends on z_0..z_{t-1} only
    assert h2[101] > h[101]
    assert h.mean() == pytest.approx(1.0, abs=0.08)


def test_leverage_raises_variance_after_down_moves_more():
    v = VolSpec(alpha=0.02, beta=0.9, gamma=0.1)
    h = gjr_variance(np.array([0.0, -1.0, 0.0]), v)
    hu = gjr_variance(np.array([0.0, 1.0, 0.0]), v)
    assert h[2] - hu[2] == pytest.approx(0.1 * (0.03 + 0.9))  # gamma * h_1 * z^2, h_1 = w + beta


def test_new_features_leave_other_streams_unchanged():
    base = MarketSpec(n_assets=3, n_days=300, signal=SIG)
    w0 = generate(base, 5, 0)
    w1 = generate(replace(base, vol=VolSpec(gamma=0.05), stress_corr=StressCorrSpec()), 5, 0)
    assert np.array_equal(w0.truth.latent.to_numpy(), w1.truth.latent.to_numpy())
    assert np.array_equal(w0.observable.forecast.to_numpy(), w1.observable.forecast.to_numpy())
    w2 = generate(replace(base, signal=replace(SIG, edge_vol=0.3, edge_persistence=0.9)), 5, 0)
    assert np.array_equal(w0.truth.latent.to_numpy(), w2.truth.latent.to_numpy())
    assert not np.array_equal(w0.truth.coef.to_numpy(), w2.truth.coef.to_numpy())
    assert np.array_equal(w0.truth.coef.to_numpy(), w2.truth.coef_base.to_numpy())


def test_zero_settings_reproduce_the_default_world():
    base = MarketSpec(n_assets=3, n_days=200, signal=SIG)
    w0 = generate(base, 9, 1)
    off = replace(
        base,
        signal=replace(SIG, noise_persistence=0.0, edge_vol=0.0),
        liquidity=LiquiditySpec(stress_volume_drop=0.0),
    )
    w1 = generate(off, 9, 1)
    assert np.array_equal(w0.observable.close.to_numpy(), w1.observable.close.to_numpy())
    assert np.array_equal(w0.observable.forecast.to_numpy(), w1.observable.forecast.to_numpy())


def test_noise_persistence_keeps_latent_and_changes_error_only():
    base = MarketSpec(n_assets=2, n_days=300, signal=SIG)
    w0, w1 = generate(base, 3, 0), generate(replace(base, signal=replace(SIG, noise_persistence=0.9)), 3, 0)
    assert np.array_equal(w0.truth.latent.to_numpy(), w1.truth.latent.to_numpy())
    assert np.array_equal(w0.observable.close.to_numpy(), w1.observable.close.to_numpy())
    assert not np.array_equal(w0.observable.forecast.to_numpy(), w1.observable.forecast.to_numpy())


def test_regime_chain_and_noise_scale():
    chain = RegimeChain(states=(Regime(0, 0.0), Regime(0, 0.0, noise_scale=0.0)), mean_duration=(30.0, 30.0))
    w = generate(MarketSpec(n_assets=2, n_days=600, signal=SIG, regime_chain=chain), 4, 0)
    rid = w.truth.regime.to_numpy()
    assert set(np.unique(rid)) == {0, 1}
    err = (w.observable.forecast - w.truth.latent).to_numpy()
    assert np.all(err[rid == 1] == 0.0) and np.all(err[rid == 0] != 0.0)
    with pytest.raises(ValueError):
        MarketSpec(regimes=(Regime(0, 0.0),), regime_chain=chain)
    with pytest.raises(ValueError):
        RegimeChain(states=(Regime(0, 0.0),), mean_duration=(10.0,))


def test_stress_window_sets_level_and_cuts_volume():
    liq = LiquiditySpec(
        stress=(StressWindow(50, 10, volume_mult=1.0),), stress_volume_drop=0.5, volume_vol=0.0
    )
    w = generate(MarketSpec(n_assets=2, n_days=100, liquidity=liq), 1, 0)
    L = w.truth.stress_level.to_numpy()
    assert np.all(L[50:60] == 1.0) and L[49] == 0.0 and L[60] == 0.0
    v = w.observable.volume.to_numpy()
    assert v[55, 0] == pytest.approx(0.5 * v[45, 0])


def test_stress_level_uses_conditional_vol_known_at_session_start():
    spec = MarketSpec(n_assets=3, n_days=400, vol=VolSpec(alpha=0.1, beta=0.85), stress_corr=StressCorrSpec())
    w = generate(spec, 2, 0)
    fsd = w.truth.cond_vol.to_numpy()
    f = w.truth.shocks["factor"].to_numpy()[:, 0]
    # cond_vol_t is a function of factor shocks before t: recompute from z = f / sd
    z = f / fsd
    h = gjr_variance(z, spec.vol)
    assert np.allclose(fsd, 0.16 / np.sqrt(252) * np.sqrt(h))


def test_validation_errors():
    with pytest.raises(ValueError):
        VolSpec(alpha=0.5, beta=0.5)
    with pytest.raises(ValueError):
        StressCorrSpec(extra_corr=1.0)
    with pytest.raises(ValueError):
        MarketSpec(signal=replace(SIG, edge_persistence=1.0))
    with pytest.raises(ValueError):
        MarketSpec(liquidity=LiquiditySpec(stress_volume_drop=1.0))


def test_oracle_lets_loading_drift_decay_but_does_not_see_it():
    sig = replace(SIG, edge_vol=0.5, edge_persistence=0.5, noise_ratio=0.0)
    w = generate(MarketSpec(n_assets=2, n_days=200, signal=sig), 7, 0)
    t, h = 100, 5
    _, _, sess1, _ = expected_hold(w, t, h, regimes="current")
    k_t, base = w.truth.coef.iloc[t], w.truth.coef_base.iloc[t]
    s_t = w.truth.latent.iloc[t].to_numpy()
    expect_first = (base + (k_t - base) * 0.5) * s_t  # session t+1: decay one step, state s_t
    assert np.allclose(
        sess1 - sess1.mean() * 0,
        expect_first
        + w.truth.components["alpha"].iloc[t].to_numpy()
        + w.truth.components["premium"].iloc[t].to_numpy()
        + w.observable.cash_rate.iloc[t + 1],
    )
