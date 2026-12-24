"""Deterministic tests for the M3.2 sizing policies (pts.portfolio.harness.sizing)."""

from __future__ import annotations

import numpy as np
import pytest

from pts.portfolio.harness.dgp import EventSpec, MarketSpec, SignalSpec
from pts.portfolio.harness.policies import Cash
from pts.portfolio.harness.runner import ExecutionSpec, ExperimentConfig, run_experiment
from pts.portfolio.harness.sizing import (
    AllAssets,
    EdgeAbove,
    EqualWeightSizer,
    Estimates,
    EventEstimator,
    FixedFractionSizer,
    ForecastEstimator,
    InverseVolSizer,
    KellySizer,
    OracleMeanEstimator,
    ScenarioLossSizer,
    SizedPolicy,
)


def rows(r, pol):
    d = r.per_path[r.per_path["policy"] == pol].sort_values("path")
    return d.to_dict("records")


def est(mu, var=None, cov=None, beta=None, **kw):
    mu = np.asarray(mu, float)
    var = np.full(len(mu), 0.01) if var is None else np.asarray(var, float)
    return Estimates([f"A{i}" for i in range(len(mu))], mu, var, cov, beta, **kw)


def test_eligibility_threshold_and_topk():
    e = est([0.05, -0.01, 0.02, 0.03, np.nan])
    assert EdgeAbove(0.0)(e, 5).tolist() == [True, False, True, True, False]
    assert EdgeAbove(0.0, top_k=2)(e, 5).tolist() == [True, False, False, True, False]
    assert EdgeAbove(0.005)(e, 5).tolist() == [True, False, False, True, False]  # per session


def test_equal_and_fixed_fraction():
    ok = np.array([True, False, True, True])
    e = est([0.0] * 4)
    assert np.allclose(EqualWeightSizer()(e, ok), [1 / 3, 0, 1 / 3, 1 / 3])
    assert np.allclose(FixedFractionSizer(0.1)(e, ok), [0.1, 0, 0.1, 0.1])
    assert np.allclose(FixedFractionSizer(0.5)(e, ok), [1 / 3, 0, 1 / 3, 1 / 3])  # gross cap
    assert EqualWeightSizer()(e, np.zeros(4, bool)).sum() == 0


def test_inverse_vol():
    w = InverseVolSizer()(est([0, 0], var=[0.01, 0.04]), np.array([True, True]))
    assert np.allclose(w, [2 / 3, 1 / 3])


def test_scenario_loss_single_name_and_driver():
    ok = np.ones(4, bool)
    e = est([0] * 4, beta=np.ones(4))
    # name cap 0.05 / 0.5 = 0.10 each; driver loss 0.4 * 0.3 = 0.12 <= 0.2
    assert np.allclose(ScenarioLossSizer(0.05, 0.5, 0.3, 0.2)(e, ok), 0.10)
    # floor 20%: 0.25 each, driver loss 1.0 * 0.3 = 0.3 > 0.2 -> scaled to sum 2/3
    w = ScenarioLossSizer(0.05, 0.2, 0.3, 0.2)(e, ok)
    assert np.isclose((w * 0.3).sum(), 0.2) and np.allclose(w, w[0])
    # floor 100%: 0.05 each
    assert np.allclose(ScenarioLossSizer(0.05, 1.0)(e, ok), 0.05)
    with pytest.raises(ValueError):
        ScenarioLossSizer(floor=0.0)(e, ok)
    # the single-name scenario loss never exceeds the budget
    for floor in (0.2, 0.35, 0.5, 0.75, 1.0):
        w = ScenarioLossSizer(0.05, floor)(e, ok)
        assert (w * floor).max() <= 0.05 + 1e-12


def test_kelly_gaussian_diagonal_and_cov():
    e = est([0.02, 0.01], var=[0.04, 0.01])
    w = KellySizer(fraction=1.0, cap=None, gross=10.0, use_cov=False)(e, np.array([True, True]))
    assert np.allclose(w, [0.5, 1.0])  # mu / var
    w = KellySizer(fraction=0.5, cap=None)(e, np.array([True, True]))
    assert np.allclose(w, [0.25 / 0.75 * 0.75, 0.5 / 0.75 * 0.75])  # 0.25+0.5 = 0.75 <= 1
    cov = np.array([[0.04, 0.018], [0.018, 0.01]])
    e2 = est([0.02, 0.01], cov=cov)
    w = KellySizer(fraction=1.0, cap=None, gross=100.0)(e2, np.array([True, True]))
    x = np.linalg.solve(cov, [0.02, 0.01])
    expect = np.zeros(2)
    if (x > 0).all():
        expect = x
    else:  # active set drops negatives and re-solves
        keep = x > 0
        expect[keep] = np.array([0.02, 0.01])[keep] / np.diag(cov)[keep]
    assert np.allclose(w, expect)


def test_kelly_caps_and_long_only():
    e = est([0.05, -0.02, 0.05], var=[0.01, 0.01, 0.01])
    w = KellySizer(fraction=1.0, cap=0.3)(e, np.ones(3, bool))
    assert w[1] == 0 and np.allclose(w[[0, 2]], 0.3)
    w = KellySizer(fraction=1.0, cap=None)(e, np.ones(3, bool))
    assert np.isclose(w.sum(), 1.0)


def test_kelly_binary_exact_formula():
    p, up, dn = np.array([0.6, 0.5, 0.7]), np.array([0.10, 0.10, 0.10]), np.array([0.20, 0.10, 0.20])
    e = est(p * up - (1 - p) * dn, p=p, up=up, down=dn)
    w = KellySizer(fraction=1.0, cap=None, gross=100.0, model="binary")(e, np.ones(3, bool))
    expect = np.maximum(p / dn - (1 - p) / up, 0)  # 3 - 4 < 0; 5 - 5 = 0; 3.5 - 3 = 0.5
    assert np.allclose(w, expect) and np.allclose(w, [0, 0, 0.5])
    # the binary optimum maximizes the exact expected log growth of one bet
    f = np.linspace(0, 0.99, 991)
    g = 0.7 * np.log1p(f * 0.10) + 0.3 * np.log1p(-f * 0.20)
    assert abs(f[g.argmax()] - 0.5) < 2e-3
    with pytest.raises(ValueError):
        KellySizer(model="binary")(est([0.1]), np.ones(1, bool))


def test_sized_policy_separates_eligibility_and_size():
    mk = MarketSpec(n_assets=6, n_days=400, premium=0.05, signal=SignalSpec(pred_vol=0.003, persistence=0.9))
    cfg = ExperimentConfig("t", mk, ExecutionSpec(rebalance_every=5, warmup=252), n_paths=2, seed=3)
    E = ForecastEstimator()
    a = SizedPolicy("a", E, EdgeAbove(), EqualWeightSizer())
    b = SizedPolicy("b", E, EdgeAbove(), KellySizer(0.5), size_est=OracleMeanEstimator())
    assert a.access == "observable" and b.access == "parameter_oracle"
    r = run_experiment(cfg, [Cash(), a, b])
    pa, pb = rows(r, "a"), rows(r, "b")
    assert len(pa) == len(pb) == 2
    # same eligibility rule: b never holds an asset a does not, so b's positions are a subset
    assert (
        np.array([x["mean_eff_positions"] for x in pb])
        <= np.array([x["mean_eff_positions"] for x in pa]) + 1e-9
    ).all()


def test_policy_changes_do_not_change_paths():
    mk = MarketSpec(n_assets=4, n_days=320, premium=0.05, signal=SignalSpec(pred_vol=0.003))
    cfg = ExperimentConfig("t", mk, ExecutionSpec(rebalance_every=5, warmup=252), n_paths=2, seed=5)
    e1 = run_experiment(cfg, [Cash(), SizedPolicy("k", ForecastEstimator(), AllAssets(), KellySizer())])
    e2 = run_experiment(cfg, [SizedPolicy("k", ForecastEstimator(), AllAssets(), KellySizer()), Cash()])
    for x, y in zip(rows(e1, "k"), rows(e2, "k"), strict=True):
        assert x["ann_log_growth"] == y["ann_log_growth"]


def test_event_estimator_and_binary_policy_run():
    mk = MarketSpec(n_assets=4, n_days=320, premium=0.0, events=EventSpec(per_year=12, up=0.1, down=0.2))
    cfg = ExperimentConfig("t", mk, ExecutionSpec(rebalance_every=1, warmup=63), n_paths=2, seed=7)
    pol = SizedPolicy("bk", EventEstimator(), EdgeAbove(0.0), KellySizer(0.5, model="binary"))
    r = run_experiment(cfg, [Cash(), pol])
    assert all(np.isfinite(x["ann_log_growth"]) for x in rows(r, "bk"))


def test_new_path_metrics():
    mk = MarketSpec(n_assets=4, n_days=320, premium=0.05, signal=SignalSpec(pred_vol=0.001))
    cfg = ExperimentConfig("t", mk, ExecutionSpec(rebalance_every=5, warmup=63), n_paths=1, seed=1)
    r = run_experiment(cfg, [Cash(), SizedPolicy("ew", ForecastEstimator(), AllAssets(), EqualWeightSizer())])
    x = rows(r, "ew")[0]
    assert x["es05_session"] < 0 and abs(x["mean_eff_positions"] - 4) < 0.5 and x["max_weight"] > 0.2
    c = rows(r, "cash")[0]
    assert c["mean_eff_positions"] == 0 and c["es05_session"] == 0
