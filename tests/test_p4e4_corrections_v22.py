"""Regression tests for the Phase 4 Experiment 4 v2.2 correction round (review of 1e401db).

Withdrawal sales across several assets are sized on net liquidation value (spread and
max(proportional, minimum) commission included), every feasible withdrawal is paid in full the same
session, no asset is sold twice in a session and no holding is left worth less than its own minimum
commission. Forced sales are reported apart from voluntary turnover, and a whole-share account
starts with whole shares (the fraction is held as cash).
"""

from __future__ import annotations

import numpy as np
import pytest

from pts.portfolio.position import cashflow as CF
from pts.portfolio.position import policies4 as PL

WARMUP = 5
TOL = 1e-7


def _run(values, prices, need, *, fee=1.0, whole=False, comm=0.0, spread=0.0, days=5):
    """One withdrawal requested at time zero on a flat market, cash-only policy."""
    v = np.asarray(values, float)
    px = np.asarray(prices, float)
    needs = np.atleast_1d(np.asarray(need, float))
    shape = (len(needs), len(px), WARMUP + days)
    q = np.broadcast_to(px[None, :, None], shape).copy()
    mk = CF.MMarket(
        open=q.copy(),
        close=q,
        tradable=np.ones(shape, dtype=bool),
        rf_d=np.zeros(shape[-1]),
        cpi=np.ones(shape[-1]),
        names=tuple(f"A{i}" for i in range(len(px))),
        seed=0,
        spec_name="flat",
    )
    wd = np.zeros((len(needs), days + 1))
    wd[:, 0] = needs
    fl = CF.Flows(contrib=np.zeros_like(wd), withdraw=wd, holdings0=float(v.sum()), weights0=v / v.sum())
    ex = CF.CFExec(
        warmup=WARMUP, integer_shares=whole, fee_min=fee, commission_bps=comm, half_spread_bps=spread
    )
    r = CF.run(PL.CashOnly(), mk, fl, ex)
    bid = v * (1 - spread / 1e4)
    cap = np.maximum(bid - np.maximum(bid * comm / 1e4, fee), 0.0)
    # conservation: wealth + paid + costs = starting holdings; requests are paid or pending
    np.testing.assert_allclose(r.withdrawn + r.unpaid, needs, atol=TOL, rtol=0)
    np.testing.assert_allclose(r.wealth + r.withdrawn + r.spread + r.commission, v.sum(), atol=TOL, rtol=0)
    return r, cap


@pytest.mark.parametrize(
    "values,prices,need,kw,max_sales",
    [
        ([500, 50], [10, 5], 548.0, {}, 2),  # exactly the full net value: sell both in full
        ([500, 50], [10, 5], 547.0, {}, 2),  # one dollar below: no third fee
        ([1000, 100], [5, 5], 1089.0, {"fee": 5.0}, 2),
        ([1000, 100], [5, 5], 1089.0, {"fee": 5.0, "whole": True}, 2),
        ([1000, 1000], [100, 100], 994.5, {"fee": 5.0, "comm": 10.0, "spread": 3.0}, 1),
        ([1000, 1000], [100, 100], 994.5, {"fee": 5.0, "comm": 10.0, "spread": 3.0, "whole": True}, 1),
    ],
)
def test_feasible_withdrawal_near_liquidation_is_paid_in_full(values, prices, need, kw, max_sales):
    """v2.1 left 0.82 to 4.00 unpaid, sold one asset twice, or sold two assets where one sufficed."""
    r, cap = _run(values, prices, need, **kw)
    assert cap.sum() >= need - TOL
    assert r.unpaid[0] <= TOL
    assert r.n_withdraw_sales[0] <= max_sales


def test_boundary_grid_is_paid_with_two_sales():
    """$538.00 to $548.00 by $0.01 against holdings that net $499 + $49: v2.1 left 100 requests
    partly unpaid and used three sales in 879."""
    needs = np.arange(53800, 54801) / 100
    r, _ = _run([500, 50], [10, 5], needs)
    assert np.all(r.unpaid <= TOL)
    assert np.all(r.n_withdraw_sales <= 2)


def test_coverage_counts_spread_and_the_larger_commission():
    """One holding nets 999.70 - max(0.9997, 5) = 994.70 >= 994.50: one sale, one fee."""
    r, cap = _run([1000, 1000], [100, 100], 994.5, fee=5.0, comm=10.0, spread=3.0)
    assert cap.max() == pytest.approx(994.70)
    assert r.n_withdraw_sales[0] == 1 and r.commission[0] == pytest.approx(5.0)


def test_infeasible_withdrawal_sells_everything_and_leaves_the_rest_pending():
    r, cap = _run([500, 50], [10, 5], 600.0)
    assert r.withdrawn[0] == pytest.approx(cap.sum())
    assert r.unpaid[0] == pytest.approx(600.0 - cap.sum())
    assert r.wealth[0] == pytest.approx(0.0, abs=TOL)
    assert r.n_withdraw_sales[0] == 2  # nothing is retried at later opens


# ----------------------------------------------------------------------------- direct, randomized


def _books(shares, px, hs, fee_min, comm_bps, whole):
    ex = CF.CFExec(fee_min=fee_min, integer_shares=whole, commission_bps=comm_bps, half_spread_bps=0.0)
    bc = ex.book_config()
    cash = np.zeros(1)
    books = []
    for s, p in zip(shares, px, strict=True):
        b = CF.Book(1, bc)
        b.cash = cash
        b.sh[:] = s
        b.basis[:] = s * p
        books.append(b)
    n = len(shares)
    o = np.asarray(px, float).reshape(1, n)
    return books, cash, o, np.ones((1, n), dtype=bool), np.asarray(hs, float).reshape(1, n), bc


def _capacity(shares, px, hs, fee_min, comm_bps):
    bid = np.asarray(shares) * np.asarray(px) * (1 - np.asarray(hs))
    net = bid - np.maximum(bid * comm_bps / 1e4, fee_min)
    return np.where(np.asarray(shares) > 0, np.maximum(net, 0.0), 0.0)


def _case(rng):
    n = int(rng.integers(1, 6))
    whole = bool(rng.integers(0, 2))
    px = np.round(rng.uniform(1.0, 500.0, n), 2)
    if whole:
        shares = rng.integers(0, 60, n).astype(float)
    else:
        shares = np.round(rng.uniform(0.0, 60.0, n), 4) * (rng.random(n) > 0.15)
    hs = rng.uniform(0.0, 30.0, n) / 1e4  # heterogeneous half-spreads
    comm = float(rng.choice([0.0, 2.0, 10.0, 25.0]))
    fee = float(rng.choice([0.0, 0.5, 1.0, 5.0, 10.0]))
    cap = _capacity(shares, px, hs, fee, comm)
    tot = cap.sum()
    kind = rng.integers(0, 4)
    if kind == 0:  # near liquidation, just inside the boundary
        need = tot * (1 - rng.uniform(0.0, 0.03))
    elif kind == 1:  # exactly the boundary
        need = tot
    elif kind == 2:  # above the boundary
        need = tot * (1 + rng.uniform(0.001, 0.5)) + 1.0
    else:  # anywhere below
        need = tot * rng.uniform(0.0, 1.0)
    return shares, px, hs, fee, comm, whole, cap, float(need)


@pytest.mark.parametrize("seed", range(4))
def test_random_withdrawals_pay_what_is_feasible_without_strands_or_repeats(seed):
    rng = np.random.default_rng(20261229 + seed)
    checked = 0
    for _ in range(400):
        shares, px, hs, fee, comm, whole, cap, need = _case(rng)
        if need <= 0:
            continue
        books, cash, o, trd, hsa, bc = _books(shares, px, hs, fee, comm, whole)
        before = np.array([b.sh[0] for b in books])
        W = cash + sum(b.sh * o[:, i] for i, b in enumerate(books))
        _notional, count = CF._raise_cash(books, cash, np.array([need]), o, trd, hsa, bc, W)
        after = np.array([b.sh[0] for b in books])
        raised = float(cash[0])
        fees = sum(float(b.commission[0]) for b in books)
        sold = before - after
        n_sold = int((sold > 0).sum())
        # cash non-negative, shares never negative, whole shares stay whole
        assert raised >= -1e-12 and np.all(after >= -1e-12)
        if whole:
            assert np.allclose(after, np.round(after))
        # conservation: cash raised = bid notional sold - commission
        bid_sold = float((sold * px * (1 - hs)).sum())
        assert raised == pytest.approx(bid_sold - fees, abs=1e-8)
        # each asset at most once: the sale count equals the number of assets sold
        assert int(count[0]) == n_sold
        if need <= cap.sum() + 1e-9:
            assert raised >= need - 1e-7, (shares, px, hs, fee, comm, whole, need, raised)
        else:  # everything sellable is sold and pays exactly the capacity
            assert raised == pytest.approx(cap.sum(), abs=1e-7)
        # no sold asset is left worth no more than its own minimum commission
        rest = after * px * (1 - hs)
        assert not np.any((sold > 0) & (after > 0) & (rest <= fee + 1e-9))
        checked += 1
    assert checked > 300


def test_single_asset_size_is_the_v2_size():
    """With one asset and no minimum fee the sale is exactly the v2 size, need / (1 - c)."""
    books, cash, o, trd, hs, bc = _books([100.0], [50.0], [3e-4], 0.0, 2.0, False)
    W = cash + books[0].sh * o[:, 0]
    CF._raise_cash(books, cash, np.array([1000.0]), o, trd, hs, bc, W)
    px = 50.0 * (1 - 3e-4)
    expected_q = 1000.0 / (1 - 2e-4) / px
    assert 100.0 - books[0].sh[0] == pytest.approx(expected_q, rel=1e-12)
    assert cash[0] == pytest.approx(1000.0, rel=1e-12)


# ----------------------------------------------------------------------------- turnover, holdings


def test_forced_sales_are_reported_apart_from_voluntary_turnover():
    r, _ = _run([1000], [100], 500.0, fee=0.0, days=252)
    assert r.forced_sold[0] == pytest.approx(500.0)
    assert r.turnover[0] == 0.0  # voluntary trades only
    mean_w = r.forced_sold[0] / (r.turnover_forced[0] * r.years)
    assert 500.0 - 1e-6 <= mean_w <= 1000.0  # forced notional over mean wealth, per year
    assert r.summary()["turnover_forced"] == pytest.approx(r.turnover_forced[0])


def test_whole_share_start_rounds_down_and_holds_the_fraction_as_cash():
    """$1,050 at $100 a share: 10 shares and $50 cash, so a $1,050 withdrawal is paid in full."""
    r, _ = _run([1050], [100], 1050.0, fee=0.0, whole=True)
    assert r.holdings0_cash[0] == pytest.approx(50.0)
    assert r.unpaid[0] <= TOL and r.withdrawn[0] == pytest.approx(1050.0)


def test_whole_share_start_is_integral_and_keeps_wealth():
    P, N, T = 3, 3, WARMUP + 3
    px = np.array([37.0, 101.5, 9.99])
    q = np.broadcast_to(px[None, :, None], (P, N, T)).copy()
    mk = CF.MMarket(
        q.copy(), q, np.ones((P, N, T), bool), np.zeros(T), np.ones(T), ("a", "b", "c"), 0, "flat"
    )
    fl = CF.Flows(contrib=np.zeros((P, 4)), holdings0=10_000.0, weights0=np.array([0.5, 0.3, 0.2]))
    r = CF.run(PL.CashOnly(), mk, fl, CF.CFExec(warmup=WARMUP, integer_shares=True, half_spread_bps=0.0))
    assert np.allclose(r.wealth, 10_000.0)
    expected_cash = 10_000.0 - sum(
        np.floor(10_000.0 * w / p) * p for w, p in zip((0.5, 0.3, 0.2), px, strict=True)
    )
    assert np.allclose(r.holdings0_cash, expected_cash) and np.all(r.holdings0_cash < px.sum())
    fr = CF.run(PL.CashOnly(), mk, fl, CF.CFExec(warmup=WARMUP, half_spread_bps=0.0))
    assert np.all(fr.holdings0_cash == 0.0)  # fractional accounts are unchanged


@pytest.mark.parametrize("w", [np.array([0.5, 0.6, 0.0]), np.array([1.2, -0.1, -0.1]), np.array([0.5, 0.5])])
def test_invalid_starting_weights_are_rejected(w):
    P, N, T = 1, 3, WARMUP + 2
    q = np.ones((P, N, T)) * 10.0
    mk = CF.MMarket(
        q.copy(), q, np.ones((P, N, T), bool), np.zeros(T), np.ones(T), ("a", "b", "c"), 0, "flat"
    )
    fl = CF.Flows(contrib=np.zeros((P, 3)), holdings0=1000.0, weights0=w)
    with pytest.raises(ValueError):
        CF.run(PL.CashOnly(), mk, fl, CF.CFExec(warmup=WARMUP))
