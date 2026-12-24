"""Phase 3 M1-M2 synthetic engineering experiments (fixed seeds).

These check behaviour, not profitability. Ground-truth drift/vol/correlation only generate
prices; the allocators see prices and eligibility masks only."""

import numpy as np
import pandas as pd
import pytest

from pts.portfolio import ConstraintSet, DriverLimit, PortfolioTargets, apply_constraints
from pts.portfolio.synthetic import Summary, gbm_prices, risk_shares, run, schedule_from_allocator

N = 504


def always(close):
    return pd.DataFrame(True, index=close.index, columns=close.columns)


def test_no_eligible_sources_stays_in_cash():  # V-a
    close = gbm_prices(N, [0.01, 0.02], seed=1)
    never = pd.DataFrame(False, index=close.index, columns=close.columns)
    for method in ("equal", "inverse_vol"):
        r = run(close, schedule_from_allocator(close, never, method), cost_bps=10.0)
        s = Summary.of(r)
        assert s.n_trades == 0 and s.total_cost == 0.0 and s.final_equity == pytest.approx(100_000.0)
        assert s.mean_cash_weight == pytest.approx(1.0)


def test_equal_risk_assets_get_near_equal_weights():
    close = gbm_prices(N, [0.01] * 4, seed=2)
    r = run(close, schedule_from_allocator(close, always(close), "inverse_vol"))
    w = r.weights.iloc[70:].mean()
    assert (w - 0.25).abs().max() < 0.03


def test_heterogeneous_volatility_equalises_risk_contributions():
    vols = [0.005, 0.01, 0.02, 0.04]
    close = gbm_prices(N, vols, seed=3)
    rets = close.pct_change().dropna()
    ew = run(close, schedule_from_allocator(close, always(close), "equal"))
    iv = run(close, schedule_from_allocator(close, always(close), "inverse_vol"))
    rs_ew = risk_shares(ew.weights.iloc[70:].mean(), rets)
    rs_iv = risk_shares(iv.weights.iloc[70:].mean(), rets)
    assert rs_ew.max() > 0.7  # the 4% asset dominates an equal-weight book
    assert rs_iv.max() < 0.35 and rs_iv.min() > 0.17
    assert iv.equity.pct_change().std() < ew.equity.pct_change().std()


def test_correlated_and_duplicate_assets_need_a_driver_cap():
    # inverse vol does not see correlation: a duplicated asset doubles that exposure
    base = gbm_prices(N, [0.01, 0.01, 0.01], corr=np.array([[1, 0.95, 0], [0.95, 1, 0], [0, 0, 1]]), seed=4)
    base["S3"] = base["S0"]  # perfectly correlated copy
    rets = base.pct_change().dropna()
    iv = run(base, schedule_from_allocator(base, always(base), "inverse_vol"))
    w = iv.weights.iloc[70:].mean()
    assert w[["S0", "S1", "S3"]].sum() > 0.7  # three of four slots load on one driver
    assert risk_shares(w, rets)[["S0", "S1", "S3"]].sum() > 0.85
    cs = ConstraintSet(
        driver_limits=(DriverLimit("d", 0.4),),
        drivers={"S0": frozenset({"d"}), "S1": frozenset({"d"}), "S3": frozenset({"d"})},
    )
    capped = run(base, schedule_from_allocator(base, always(base), "inverse_vol", constraints=cs))
    wc = capped.weights.iloc[70:]
    assert wc[["S0", "S1", "S3"]].sum(axis=1).max() < 0.4 + 0.03  # target 0.4, plus drift between rebalances
    assert wc["S2"].mean() == pytest.approx(0.25, abs=0.02)  # no redistribution into S2
    assert (capped.cash / capped.equity).iloc[70:].mean() > 0.3  # the rest stays in cash


def test_pure_noise_signals_only_lose_costs():  # V-c
    # zero true drift; the "signal" is a coin flip per asset per rebalance
    rng = np.random.default_rng(5)
    diffs = []
    for seed in range(6):
        close = gbm_prices(N, [0.01] * 5, seed=10 + seed)
        noise = pd.DataFrame(rng.random(close.shape) < 0.5, index=close.index, columns=close.columns)
        hold = run(close, schedule_from_allocator(close, always(close), "equal"), cost_bps=10.0)
        flip = run(close, schedule_from_allocator(close, noise, "equal"), cost_bps=10.0)
        sh, sf = Summary.of(hold), Summary.of(flip)
        assert sf.turnover > 10 * sh.turnover
        assert sf.total_cost == pytest.approx(sf.turnover * 10e-4 * flip.equity.mean(), rel=1e-6)
        diffs.append(sf.total_cost / 1e5)
    assert np.mean(diffs) > 0.02  # ~2-3% of capital per two years just in costs


def test_overlapping_driver_limits_hold_at_every_rebalance():
    close = gbm_prices(N, [0.01, 0.015, 0.02, 0.01], seed=6, names=["NVDA", "AVGO", "MU", "XOM"])
    drivers = {
        "NVDA": frozenset({"ai_capex", "semis"}),
        "AVGO": frozenset({"ai_capex", "semis", "network"}),
        "MU": frozenset({"semis", "memory"}),
        "XOM": frozenset(),
    }
    cs = ConstraintSet(
        max_single_name=0.3,
        drivers=drivers,
        driver_limits=(DriverLimit("ai_capex", 0.35), DriverLimit("semis", 0.45)),
    )
    sched = schedule_from_allocator(close, always(close), "inverse_vol", constraints=cs)
    for t in sched.values():
        tot = t.asset_totals()
        assert tot.get("NVDA", 0) + tot.get("AVGO", 0) <= 0.35 + 1e-12
        assert tot.get("NVDA", 0) + tot.get("AVGO", 0) + tot.get("MU", 0) <= 0.45 + 1e-12
        assert max(tot.values()) <= 0.3 + 1e-12
    r = run(close, sched, cost_bps=5.0)
    assert len(r.trades) > 0  # engine strict mode checked every invariant daily


@pytest.mark.parametrize("gap", [-0.30, -1.0])
def test_sudden_gap_loss_is_weight_times_gap_not_the_stress_number(gap):
    close = gbm_prices(200, [0.01, 0.01], seed=7)
    d0 = close.index[100]
    sched = {
        d0: apply_constraints(
            PortfolioTargets(d0, {"main": {"S0": 0.5, "S1": 0.5}}, {"main": 1.0}),
            ConstraintSet(max_single_name=0.2),
        )[0]
    }
    g = close.index[150]
    close.loc[g:, "S0"] *= max(1.0 + gap, 1e-9)  # overnight gap: open and close both reflect it
    r = run(close, sched)
    prev = close.index[149]
    w0, w1 = r.weights.loc[prev, "S0"], r.weights.loc[prev, "S1"]
    m0 = close.loc[g, "S0"] / close.loc[prev, "S0"] - 1.0  # the gap plus that day's ordinary move
    m1 = close.loc[g, "S1"] / close.loc[prev, "S1"] - 1.0
    loss = 1.0 - r.equity.loc[g] / r.equity.loc[prev]
    assert loss == pytest.approx(-(w0 * m0 + w1 * m1), abs=1e-12)
    assert w0 <= 0.2 + 0.03  # capped at 20%, plus drift since the rebalance
    # a 25% stress scenario would report 0.2 x 25% = 5%; the actual gap loss is w0 x |m0|,
    # and when the asset goes to zero the loss on it is the whole weight
    if gap == -1.0:
        assert -w0 * m0 == pytest.approx(w0, rel=1e-6)


def test_end_to_end_ignores_future_prices_and_reruns_identically():
    close = gbm_prices(N, [0.01, 0.02, 0.015], seed=8)
    cut = close.index[300]
    fut = close.copy()
    fut.loc[close.index[301] :] *= np.random.default_rng(1).uniform(
        0.5, 2.0, fut.loc[close.index[301] :].shape
    )
    cs = ConstraintSet(max_single_name=0.5)
    a = run(close, schedule_from_allocator(close, always(close), "inverse_vol", constraints=cs), cost_bps=5.0)
    b = run(fut, schedule_from_allocator(fut, always(fut), "inverse_vol", constraints=cs), cost_bps=5.0)
    c = run(close, schedule_from_allocator(close, always(close), "inverse_vol", constraints=cs), cost_bps=5.0)
    pd.testing.assert_series_equal(a.equity.loc[:cut], b.equity.loc[:cut])
    pd.testing.assert_frame_equal(
        a.trades[a.trades.session <= cut].reset_index(drop=True),
        b.trades[b.trades.session <= cut].reset_index(drop=True),
    )
    pd.testing.assert_series_equal(a.equity, c.equity)
