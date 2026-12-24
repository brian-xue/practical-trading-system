"""Phase 4 Experiment 1: rules added after the framework commit, metrics, and negative controls."""

from __future__ import annotations

import dataclasses
import math
import types

import numpy as np
import pytest

from pts.portfolio.harness.dgp import MarketSpec, SignalSpec
from pts.portfolio.position import arrays, metrics, sim, targets
from pts.portfolio.position import managers as M

SIG = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
MK = MarketSpec(n_assets=10, n_days=420, premium=0.05, signal=SIG)


@pytest.fixture(scope="module")
def arr():
    return arrays.build(MK, 48719, range(3), cache=False)


def _ident(f, var=None):
    return f.copy(), np.zeros(f.shape[0])


# ------------------------------------------------------------------ Kalman forecast filter
def _riccati_iter(phi, c, n=5000):
    q, r = c * (1 - phi**2), 1 - c
    p = q
    for _ in range(n):
        k = p / (p + r)
        p = phi**2 * (p - k * p) + q
    return p / (p + r)


@pytest.mark.parametrize("phi,nr", [(0.9, 1.5), (0.9, 3.0), (0.5, 1.5), (0.966, 1.5)])
def test_kalman_gain_matches_iterated_riccati(phi, nr):
    c = 1.0 / (1.0 + nr**2)  # var(s) / var(f)
    rho1, rho2 = c * phi, c * phi**2
    K, ph = M.ForecastKalman.gain(np.array([rho1]), np.array([rho2]))
    assert ph[0] == pytest.approx(phi, rel=1e-12)
    assert K[0] == pytest.approx(_riccati_iter(phi, c), rel=1e-9)


def test_kalman_reference_values():
    c = 1 / (1 + 1.5**2)
    K, _ = M.ForecastKalman.gain(np.array([0.9 * c]), np.array([0.81 * c]))
    assert K[0] == pytest.approx(0.195, abs=0.002)
    half_life = math.log(0.5) / math.log((1 - K[0]) * 0.9)
    assert half_life == pytest.approx(2.15, abs=0.02)


def test_kalman_passes_raw_forecast_without_persistence_or_noise():
    K, _ = M.ForecastKalman.gain(np.array([0.0, -0.1, 0.5]), np.array([0.0, 0.05, 0.2]))
    assert np.all(K == 1.0)  # no persistence, negative rho1, and c >= 1 (no noise)
    rule = M.ForecastKalman()
    rule.reset(1, 2)
    aux = {"rho1": np.array([0.0]), "rho2": np.array([0.0]), "dt": 1}
    rule(np.array([[1.0, 2.0]]), None, _ident, None, aux)
    out = rule(np.array([[3.0, -1.0]]), None, _ident, None, aux)
    np.testing.assert_allclose(out, [[3.0, -1.0]])


# ------------------------------------------------------------------ EWMA half-life in sessions
@pytest.mark.parametrize("cls", [M.ForecastEWMA, M.TargetEWMA])
def test_ewma_half_life_is_in_sessions_whatever_the_decision_interval(cls):
    rule = cls(hl=5)
    rule.reset(1, 1)
    rule(np.array([[1.0]]), None, _ident, None, {"dt": 5})
    out = rule(np.array([[0.0]]), None, _ident, None, {"dt": 5})
    assert out[0, 0] == pytest.approx(0.5)  # one half-life elapsed
    rule.reset(1, 1)
    rule(np.array([[1.0]]), None, _ident, None, {"dt": 1})
    out = rule(np.array([[0.0]]), None, _ident, None, {"dt": 1})
    assert out[0, 0] == pytest.approx(0.5 ** (1 / 5))


# ------------------------------------------------------------------ zero-target exits
def test_zero_exit_sells_residuals_that_a_boundary_band_keeps():
    w_pre = np.array([[0.015, 0.30, 0.10]])
    w_tgt = np.array([[0.0, 0.30, 0.20]])
    keep = M._band_move(w_pre, w_tgt, 0.02, "boundary")
    out = M._band_move(w_pre, w_tgt, 0.02, "boundary", zero_exit=True)
    np.testing.assert_allclose(keep, [[0.015, 0.30, 0.18]])  # residual kept inside the band
    np.testing.assert_allclose(out, [[0.0, 0.30, 0.18]])  # residual sold, others unchanged


def test_zero_exit_keeps_gross_close_to_target(arr):
    tf = targets.CappedLinear()
    cfg = sim.SimConfig(k_real_bps=5)
    leak = sim.run(arr, M.Policy("d", M.Band(0.02, "abs", "boundary")), tf, cfg)
    fixed = sim.run(arr, M.Policy("dz", M.Band(0.02, "abs", "boundary", zero_exit=True)), tf, cfg)
    assert leak.gross.mean() > fixed.gross.mean() + 0.05
    assert fixed.gross.mean() < 0.72


# ------------------------------------------------------------------ reference equivalence
NEW = [
    M.Policy("kal", M.Immediate(), M.ForecastKalman()),
    M.Policy("kal_p", M.Partial(0.5), M.ForecastKalman(), decide_every=5, offset=2),
    M.Policy("dz", M.Band(0.02, "abs", "boundary", zero_exit=True)),
    M.Policy("ez", M.CostAwareBand(0.2, zero_exit=True)),
    M.Policy("iz", M.BenefitRule(25.0, zero_exit=True)),
    M.Policy("csp", M.CostScaledPartial()),
    M.Policy("fe_w", M.Immediate(), M.ForecastEWMA(5), decide_every=5),
]


@pytest.mark.parametrize("pol", NEW, ids=lambda p: p.name)
def test_reference_executor_matches_new_rules(arr, pol):
    tf = targets.CappedLinear()
    cfg = sim.SimConfig(k_real_bps=10)
    r = sim.run(arr, pol, tf, cfg)
    for p in range(2):
        ref = sim.reference_run(arr, p, pol, tf, cfg)
        assert np.max(np.abs(ref - r.wealth[p]) / r.wealth[p]) < 1e-10


# ------------------------------------------------------------------ metrics
def test_metrics_are_consistent_with_wealth(arr):
    r = sim.run(arr, M.Policy("imm", decide_every=5), targets.CappedLinear(), sim.SimConfig())
    pp = metrics.per_path(r)
    years = r.ret.shape[1] / 252
    np.testing.assert_allclose(pp["log_growth"], np.log(r.wealth[:, -1] / r.wealth[:, 0]) / years, rtol=1e-9)
    np.testing.assert_allclose(pp["turnover"], r.traded.sum(1) / r.wealth.mean(1) / years, rtol=1e-12)
    assert np.all(pp["gross_return"] >= r.attr["total"] - 1e-12)  # costs only subtract
    s = metrics.summarise(pp)
    assert s["log_growth"] == pytest.approx(pp["log_growth"].mean())
    d = metrics.paired(pp, pp, ["log_growth"])
    assert d["log_growth"]["mean"] == 0.0 and d["log_growth"]["se"] == 0.0


def test_summary_nulls_near_zero_denominators():
    pp = {k: np.array([0.0, 0.0]) for k in ("log_growth", "gross_return", "cost_drag", "terminal", "max_dd")}
    s = metrics.summarise(pp)
    assert s["cost_over_gross"] is None


# ------------------------------------------------------------------ negative controls
ZERO = MarketSpec(
    n_assets=10, n_days=756, premium=0.0, signal=dataclasses.replace(SIG, coef_before=0.0, coef_after=0.0)
)


@pytest.fixture(scope="module")
def zero_arr():
    return arrays.build(ZERO, 4242, range(60), cache=False)


@pytest.mark.parametrize(
    "pol",
    [
        M.Policy("imm"),
        M.Policy("p02", M.Partial(0.2)),
        M.Policy("kal", M.Partial(0.5), M.ForecastKalman()),
        M.Policy("dz", M.Band(0.02, "abs", "boundary", zero_exit=True)),
    ],
    ids=lambda p: p.name,
)
def test_zero_information_zero_cost_creates_no_forecast_profit(zero_arr, pol):
    r = sim.run(zero_arr, pol, targets.CappedLinear(), sim.SimConfig(k_real_bps=0))
    pred = r.attr["pred"]
    se = pred.std(ddof=1) / math.sqrt(len(pred))
    assert abs(pred.mean()) < 4 * se + 1e-4
    # with no premium and no information, expected excess wealth is zero as well
    exc = r.attr["total"] - r.attr["cash"]
    assert abs(exc.mean()) < 4 * exc.std(ddof=1) / math.sqrt(len(exc)) + 1e-4


def test_zero_information_positive_cost_only_loses(zero_arr):
    tf = targets.CappedLinear()
    a = sim.run(zero_arr, M.Policy("imm"), tf, sim.SimConfig(k_real_bps=0))
    b = sim.run(zero_arr, M.Policy("imm"), tf, sim.SimConfig(k_real_bps=10))
    assert np.all(metrics.per_path(b)["log_growth"] < metrics.per_path(a)["log_growth"])


def test_oracle_signal_captures_more_than_the_noisy_forecast(arr):
    tf = targets.CappedLinear()
    cfg = sim.SimConfig(k_real_bps=0)
    noisy = sim.run(arr, M.Policy("imm"), tf, cfg)
    oracle = sim.run(dataclasses.replace(arr, forecast=arr.latent), M.Policy("imm"), tf, cfg)
    assert oracle.attr["pred"].mean() > 1.5 * noisy.attr["pred"].mean() > 0


def test_costs_above_forecast_value_favour_not_following(arr):
    tf = targets.CappedLinear()
    cfg = sim.SimConfig(k_real_bps=50)
    daily = metrics.per_path(sim.run(arr, M.Policy("imm"), tf, cfg))
    slow = metrics.per_path(sim.run(arr, M.Policy("p", M.Partial(0.05)), tf, cfg))
    assert np.all(slow["log_growth"] > daily["log_growth"])


def test_cost_scaled_partial_speed():
    r = M.CostScaledPartial()
    assert abs(r.alpha(5e-4) - 0.2) < 1e-12
    assert abs(r.alpha(20e-4) - 0.1) < 1e-12
    assert r.alpha(0.0) == 1.0
    assert r.alpha(1.0) == 0.02
    st = types.SimpleNamespace(w_pre=np.array([[0.1, 0.0]]), w_tgt=np.array([[0.2, 0.1]]), k_est=20e-4)
    assert np.allclose(r(st), [[0.11, 0.01]])
