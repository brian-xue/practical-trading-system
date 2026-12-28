"""Phase 4 Experiment 3, correction round v2 (2026-12-28): regression and property tests for the
three execution defects found in review of the inventory engine.

1. Maximum affordable quantity with a minimum commission (v1 filled one share too few).
2. Commission dropped to zero near the affordability boundary while the quantity was kept.
3. Liquidity spread at the open computed from that session's closing drawdown (look-ahead).
"""

from __future__ import annotations

import numpy as np
import pytest

from pts.portfolio.position import env3 as E
from pts.portfolio.position import exp3 as X
from pts.portfolio.position import inventory as I
from pts.portfolio.position import policies3 as Q


def _buy(cash, px, q, comm_bps=2.0, fmin=0.0, integer=True):
    ex = I.ExecConfig(capital=cash, commission_bps=comm_bps, fee_min=fmin, integer_shares=integer)
    b = I.Book(1, ex)
    filled = b.buy(np.array([True]), np.array([q]), np.array([px]), 0.0, np.array([cash]))
    return b, float(filled[0]), ex


# ---------------------------------------------------------------- defect 1
def test_review_case_ten_shares_affordable_with_minimum_fee():
    b, q, _ = _buy(1000.0, 99.90, 50.0, comm_bps=2.0, fmin=1.0)
    # 10 x 99.90 = 999.00; fee max(0.1998, 1) = 1.00; total 1000.00 = cash
    assert q == 10.0
    assert b.commission[0] == pytest.approx(1.0)
    assert b.cash[0] == pytest.approx(0.0, abs=1e-9)


def test_proportional_fee_regime_uses_proportional_inverse():
    # fee 10 bp is above the 1.00 minimum for this size: 1000 / (10 x 1.001) = 99.9 -> 99 shares
    b, q, _ = _buy(1000.0, 10.0, 1e6, comm_bps=10.0, fmin=0.05)
    assert q == 99.0
    assert b.commission[0] == pytest.approx(99 * 10 * 1e-3)


# ---------------------------------------------------------------- defect 2
def test_review_case_commission_never_disappears_at_the_boundary():
    # v1: q floored up to 10 by the 1e-9 tolerance, total 1000.2 > cash, fee reset to 0, q kept
    cash = 1000.2 - 1e-8
    b, q, _ = _buy(cash, 100.0, 50.0, comm_bps=2.0, fmin=0.0)
    assert q == 9.0
    assert b.commission[0] == pytest.approx(9 * 100 * 2e-4)
    assert b.cash[0] >= 0.0


@pytest.mark.parametrize("integer", [True, False])
def test_property_fee_due_cash_nonnegative_and_quantity_maximal(integer):
    rng = np.random.default_rng(20261228 + integer)
    n = 4000
    cash = rng.uniform(20, 5000, n)
    px = rng.uniform(0.5, 400, n)
    comm = rng.choice([0.0, 1.0, 2.0, 10.0, 50.0], n)
    fmin = rng.choice([0.0, 0.5, 1.0, 5.0], n)
    want = np.where(rng.random(n) < 0.5, 1e9, rng.uniform(0, 40, n))
    for i in range(n):
        ex = I.ExecConfig(capital=cash[i], commission_bps=comm[i], fee_min=fmin[i], integer_shares=integer)
        b = I.Book(1, ex)
        q = float(
            b.buy(np.array([True]), np.array([want[i]]), np.array([px[i]]), 0.0, np.array([cash[i]]))[0]
        )
        due = max(ex.comm * q * px[i], ex.fmin) if q > 0 else 0.0
        assert b.commission[0] == pytest.approx(due, abs=1e-12)
        assert b.cash[0] >= -1e-12
        assert b.cash[0] + q * px[i] + b.commission[0] == pytest.approx(cash[i], abs=1e-9)
        assert b.basis[0] == pytest.approx(q * px[i] + b.commission[0], abs=1e-9)
        if integer and q < np.floor(want[i]):
            # one more share is not affordable
            q1 = q + 1
            assert q1 * px[i] + max(ex.comm * q1 * px[i], ex.fmin) > cash[i]
        if not integer and q < want[i] - 1e-9 and q > 0:
            # fractional: the cash is used up to rounding
            assert b.cash[0] < 1e-6 * cash[i] + 1e-9


def test_property_engine_identities_with_minimum_fee_and_whole_shares():
    spec = X.environments()["B4_strong_mr"]
    mk = E.generate(spec, 11, 30)
    for cap, fmin in ((1_000.0, 1.0), (10_000.0, 1.0), (100_000.0, 0.0)):
        ex = I.ExecConfig(capital=cap, fee_min=fmin, integer_shares=True)
        for pol in (Q.Grid(s=0.03, N=4), Q.DevTarget(), Q.DipBuy()):
            r = I.run(pol, mk, ex)
            assert np.allclose(r.wealth, cap + r.realized + r.unrealized + r.interest, rtol=1e-9, atol=1e-6)
            assert np.all(r.exp_max <= 1.0 + 1e-9)
            assert np.all(r.liquidation <= r.wealth + 1e-6)
            if fmin > 0:
                # every fill pays at least the minimum fee
                assert np.all(r.commission + 1e-9 >= fmin * r.fills * r.years)


# ---------------------------------------------------------------- defect 3
def test_open_spread_is_causal_review_case():
    T = 40
    c = np.full((2, T), 100.0)
    o = c.copy()
    c[0, 20] = 60.0  # same history and same open at 20; path 0 closes 40% lower that session
    o[:, 21:] = c[:, 20:21]
    sm_open, sm_close = E.liquidity_spread(o, c, 4.0)
    assert sm_open[0, 20] == sm_open[1, 20] == 1.0
    assert sm_close[0, 20] > sm_close[1, 20]
    # the deep drawdown first widens the spread at the next open
    assert sm_open[0, 21] > 1.0 and sm_open[1, 21] == 1.0


def test_open_spread_reacts_to_an_overnight_gap_at_that_open():
    c = np.full((1, 10), 100.0)
    o = c.copy()
    o[0, 5] = 50.0
    sm_open, _ = E.liquidity_spread(o, c, 4.0)
    assert sm_open[0, 5] == pytest.approx(1.0 + 4.0 * (0.5 - 0.1) / 0.4)


@pytest.mark.parametrize("t", [260, 300, 500])
def test_property_open_spread_prefix_invariance(t):
    spec = X.environments()["D6_suspension_illiquidity"]
    mk = E.generate(spec, 3, 50, with_truth=False)
    rng = np.random.default_rng(t)
    c2 = mk.close.copy()
    o2 = mk.open.copy()
    shock = np.exp(np.cumsum(rng.normal(-0.02, 0.05, (50, c2.shape[1] - t)), axis=1))
    c2[:, t:] *= shock
    o2[:, t + 1 :] *= shock[:, :-1]
    a, _ = E.liquidity_spread(mk.open, mk.close, spec.liquidity)
    b, _ = E.liquidity_spread(o2, c2, spec.liquidity)
    np.testing.assert_array_equal(a[:, : t + 1], b[:, : t + 1])
    np.testing.assert_array_equal(a, mk.spread_mult)


class _BuyOnce:
    name = "buy_once"

    def __init__(self, t, q):
        self.t, self.q = t, q

    def reset(self, mk, ex, P):
        self.P = P

    def decide(self, t, ctx):
        if t == self.t - 1:
            return I.Orders(market=np.full(self.P, self.q))
        return None


def test_engine_opening_cost_identical_for_paths_that_differ_only_after_the_open():
    spec = X.environments()["D6_suspension_illiquidity"]
    T = 300
    c = np.full((2, T), 100.0)
    o = c.copy()
    c[:, 200:260] = np.linspace(100, 70, 60)  # 30% drawdown, same for both paths
    o[:, 201:260] = c[:, 200:259]
    o[:, 260] = 70.0
    c[0, 260] = 40.0  # path 0 collapses after the open of 260; path 1 does not
    c[1, 260] = 70.0
    o[:, 261:] = c[:, 260:261]
    c[:, 261:] = c[:, 260:261]
    sm_open, sm_close = E.liquidity_spread(o, c, spec.liquidity)
    mk = E.Market(
        open=o,
        close=c,
        sig_id=np.zeros((2, T)),
        tradable=np.ones((2, T), bool),
        spread_mult=sm_open,
        spread_close=sm_close,
        delist_t=np.array([-1, -1]),
        rf_d=0.0,
        seed=0,
        spec_name="hand",
    )
    r = I.run(_BuyOnce(260, 100.0), mk, I.ExecConfig(capital=100_000.0, warmup=252))
    assert r.spread[0] == r.spread[1]
    assert r.commission[0] == r.commission[1]
    assert r.realized[0] == r.realized[1]


# ---------------------------------------------------------------- Part 2: x_vol vs sigma_X
def test_stationary_sd_matches_formula_and_simulation():
    import math

    from pts.portfolio.position import env3 as E

    hl, xv = 160, 0.10
    phi = 0.5 ** (1 / hl)
    assert abs(E.stationary_sd(hl, xv) - xv / math.sqrt(252 * (1 - phi**2))) < 1e-15
    assert abs(E.stationary_sd(hl, xv) - 0.0678) < 5e-4  # 10% innovation vol is a 6.8% deviation
    assert abs(E.innovation_vol(hl, E.stationary_sd(hl, xv)) - xv) < 1e-15
    spec = E.Env3Spec("sd", n_days=6000, f_vol=0.0, states=(E.State(mu=0.0, x_hl=20, x_vol=0.2),))
    mk = E.generate(spec, 7, 400)
    x = mk.truth.X[:, 1000:]
    assert abs(x.std() / E.stationary_sd(20, 0.2) - 1) < 0.03


def test_implied_autocorr_hand_values():
    from pts.portfolio.position import env3 as E

    # v1 SENSITIVITY_BOUNDARIES quoted -0.03 / -0.16 for (x_vol 10%, h 160): that treated x_vol as sigma_X
    sx = E.stationary_sd(160, 0.10)
    assert abs(E.implied_autocorr(160, sx, 0.12, 21) - (-0.017)) < 1e-3
    assert abs(E.implied_autocorr(160, 0.10, 0.12, 21) - (-0.026)) < 1e-3
    assert E.implied_autocorr(10_000, 0.1, 0.12, 21) > -0.001
