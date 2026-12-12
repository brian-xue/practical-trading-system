import math

import numpy as np
import pandas as pd
import pytest

from pts.backtest.costs import CostModel
from pts.backtest.simulator import simulate

IDX = pd.bdate_range("2024-01-01", periods=6)


def frame(values):
    return pd.DataFrame(values, index=IDX)


def test_fill_next_open_hand_calc():
    close = frame({"A": [10, 11, 12, 12, 12, 12.0]})
    open_ = frame({"A": [10, 10.5, 11.5, 12, 12, 12.0]})
    targets = pd.DataFrame({"A": [1.0]}, index=IDX[:1])
    cm = CostModel(half_spread_bps=10.0, impact_coef=0.0)
    res = simulate(open_, close, targets, cost_model=cm, initial_cash=1000.0)
    # day 0: decision only, all cash
    assert res.equity.iloc[0] == 1000.0
    # day 1: buy at open 10.5; shares*(10.5)*(1+0.001) = 1000*(1-1e-12)
    shares = 1000.0 * (1 - 1e-12) / (10.5 * 1.001)
    assert math.isclose(res.positions["A"].iloc[1], shares, rel_tol=1e-9)
    assert math.isclose(res.equity.iloc[1], res.cash.iloc[1] + shares * 11, rel_tol=1e-12)
    assert res.cash.min() >= 0
    assert len(res.trades) == 1 and res.trades.session.iloc[0] == IDX[1]


def test_never_fills_on_decision_bar():
    close = frame({"A": [10, 20, 20, 20, 20, 20.0]})
    open_ = frame({"A": [10, 20, 20, 20, 20, 20.0]})
    targets = pd.DataFrame({"A": [1.0]}, index=IDX[:1])
    res = simulate(open_, close, targets, cost_model=CostModel(0, impact_coef=0))
    # buying at day-0 close (10) would double the money; next-open fill at 20 must not
    assert res.equity.iloc[-1] == pytest.approx(100_000, rel=1e-9)


def test_sells_first_at_full_investment():
    """Legacy bug: buy-before-sell at 100% invested was rejected for lack of cash."""
    close = frame({"A": [10.0] * 6, "B": [20.0] * 6})
    open_ = close.copy()
    targets = pd.DataFrame({"A": [1.0, 0.0], "B": [0.0, 1.0]}, index=IDX[[0, 2]])
    cm = CostModel(half_spread_bps=5.0, impact_coef=0.0)
    res = simulate(open_, close, targets, cost_model=cm, initial_cash=10_000.0)
    assert res.cash.min() >= -1e-9
    day3 = res.trades[res.trades.session == IDX[3]]
    assert list(day3.side) == ["sell", "buy"]  # sells executed first
    # nearly all equity moved to B (only costs lost)
    assert res.weights["B"].iloc[-1] > 0.998
    assert res.positions["A"].iloc[-1] == pytest.approx(0.0, abs=1e-9)


def test_no_trade_band_skips_small_changes():
    close = frame({"A": [10.0] * 6, "B": [10.0] * 6})
    targets = pd.DataFrame({"A": [0.5, 0.51], "B": [0.5, 0.49]}, index=IDX[[0, 2]])
    res = simulate(close, close, targets, band=0.02, cost_model=CostModel(1.0, impact_coef=0))
    assert set(res.trades.session) == {IDX[1]}  # the 1% change is inside the band


def test_cash_interest_and_no_negative_targets():
    close = frame({"A": [10.0] * 6})
    targets = pd.DataFrame({"A": [0.0]}, index=IDX[:1])
    rate = pd.Series(0.001, index=IDX)
    res = simulate(close, close, targets, cash_rate=rate, initial_cash=1000.0)
    assert res.equity.iloc[-1] == pytest.approx(1000 * 1.001**5)
    with pytest.raises(ValueError):
        simulate(close, close, pd.DataFrame({"A": [-0.1]}, index=IDX[:1]))
    with pytest.raises(ValueError):
        simulate(close, close, pd.DataFrame({"A": [1.2]}, index=IDX[:1]))


def test_accounting_identity_on_random_tape(synthetic):
    bars, _ = synthetic
    close = bars.pivot(index="session", columns="symbol", values="close")
    open_ = bars.pivot(index="session", columns="symbol", values="open")
    rng = np.random.default_rng(0)
    dates = close.index[::21]
    w = pd.DataFrame(
        rng.dirichlet(np.ones(close.shape[1]), len(dates)) * 0.95,
        index=dates,
        columns=close.columns,
    )
    res = simulate(open_, close, w, cost_model=CostModel(3.0, impact_coef=0.0))
    # equity = cash + marked positions every day; costs reconcile with fills
    marked = (res.positions * close).sum(axis=1) + res.cash
    assert np.allclose(marked, res.equity)
    assert res.costs.sum() == pytest.approx(res.trades.cost.sum())
    assert res.cash.min() >= -1e-6
