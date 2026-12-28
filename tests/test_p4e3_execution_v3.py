"""Phase 4 Experiment 3, final correction round v3 (2026-12-28): floating-point affordability and
integer capital in the inventory engine.

Review case: cash $1,000.30, price $99.93, $1 minimum, 2 bp, 10 whole shares. The exact cost is
10 x 99.93 + 1 = 1000.30, but in binary floating point it comes out 1000.3000000000001, and v2
filled 9 shares. An exact-budget sweep of 19,001 ten-share orders built in integer cents found
2,651 underfills on v2. v3 accepts a cost within 8 ulps of the cash (about 2e-12 on $1,000) and
debits at most the cash, so cash never goes negative and the fee is always recorded in full.

The reference answers below use exact decimal arithmetic (fractions.Fraction on cent amounts).
"""

from __future__ import annotations

from fractions import Fraction

import numpy as np
import pytest

from pts.portfolio.position import env3 as E
from pts.portfolio.position import exp3 as X
from pts.portfolio.position import inventory as I
from pts.portfolio.position import policies3 as Q


def _book(cash, *, comm_bps=2.0, fmin=0.0, integer=True, n=1):
    ex = I.ExecConfig(capital=cash, commission_bps=comm_bps, fee_min=fmin, integer_shares=integer)
    return I.Book(n, ex), ex


def _buy_one(cash, px, q, **kw):
    b, ex = _book(cash, **kw)
    filled = b.buy(np.array([True]), np.array([float(q)]), np.array([px]), 0.0, b.cash.copy())
    return b, float(filled[0]), ex


def _exact_max_shares(cash_c, px_c, comm_bps, fmin_c, want):
    """Largest whole q <= want with q px + max(c q px, fmin) <= cash, all in exact decimal cents."""
    c = Fraction(comm_bps, 10_000)
    q = 0
    for k in range(1, want + 1):
        n = k * px_c
        if n + max(c * n, Fraction(fmin_c)) <= cash_c:
            q = k
        else:
            break
    return q


# ---------------------------------------------------------------- review cases
def test_review_case_exactly_funded_order_fills():
    b, q, _ = _buy_one(1000.30, 99.93, 10, fmin=1.0)
    assert 10 * 99.93 + 1.0 > 1000.30  # the float sum really is one ulp above the cash
    assert q == 10.0
    assert b.commission[0] == 1.0
    assert b.cash[0] >= 0.0
    assert b.cash[0] == pytest.approx(0.0, abs=1e-9)


def test_exact_budget_sweep_19001_orders_all_fill():
    px_cents = np.arange(1000, 20001)
    b, _ = _book(1.0, fmin=1.0, n=len(px_cents))
    b.cash = (10 * px_cents + 100) / 100
    cash0 = b.cash.copy()
    px = px_cents / 100
    q = b.buy(np.ones(len(px), dtype=bool), np.full(len(px), 10.0), px, 0.0, cash0.copy())
    assert np.count_nonzero(q < 10) == 0
    assert np.all(b.cash >= 0.0)
    assert np.all(b.commission == 1.0)  # fee never removed or reduced
    assert np.allclose(b.cash + 10 * px + b.commission, cash0, rtol=0, atol=1e-9)
    assert np.allclose(b.basis, cash0 - b.cash, rtol=0, atol=0)


def test_exact_budget_sweep_one_cent_short_fills_nine():
    px_cents = np.arange(1000, 20001)
    b, _ = _book(1.0, fmin=1.0, n=len(px_cents))
    b.cash = (10 * px_cents + 100 - 1) / 100  # one cent short of ten shares
    q = b.buy(np.ones(len(px_cents), dtype=bool), np.full(len(px_cents), 10.0), px_cents / 100, 0.0, b.cash)
    assert np.all(q == 9.0)
    assert np.all(b.cash >= 0.0)
    assert np.all(b.commission == 1.0)


# ---------------------------------------------------------------- integer capital
def test_integer_capital_is_accepted_and_stored_as_float():
    b, q, _ = _buy_one(1000, 99.90, 10, fmin=1.0)
    assert b.cash.dtype == np.float64
    assert q == 10.0
    assert b.cash[0] == pytest.approx(0.0, abs=1e-9)


def test_engine_run_with_integer_capital_matches_float_capital():
    mk = E.generate(X.environments()["B4_strong_mr"], 7, 20)
    pol = Q.DipBuy()
    a = I.run(pol, mk, I.ExecConfig(capital=10_000, fee_min=1.0, integer_shares=True))
    b = I.run(pol, mk, I.ExecConfig(capital=10_000.0, fee_min=1.0, integer_shares=True))
    assert np.array_equal(a.wealth, b.wealth)
    assert np.array_equal(a.commission, b.commission)


# ---------------------------------------------------------------- property tests, exact reference
@pytest.mark.parametrize(
    ("comm_bps", "fmin_c"),
    [(2, 100), (2, 0), (10, 5), (50, 100), (0, 100), (25, 0)],
    ids=["min-fee", "proportional-2bp", "prop-10bp", "mixed-50bp", "min-only", "prop-25bp"],
)
def test_property_whole_shares_match_exact_decimal_answer(comm_bps, fmin_c):
    """Random cent prices; cash set to the exact cost of k shares, or that minus one cent, or that
    minus a sub-cent amount. Whole-share fills must equal the exact-arithmetic answer."""
    rng = np.random.default_rng(20261228 + comm_bps * 1000 + fmin_c)
    c = Fraction(comm_bps, 10_000)
    for _ in range(1500):
        px_c = int(rng.integers(50, 50_000))  # $0.50 to $500.00
        k = int(rng.integers(1, 60))
        n = k * px_c
        exact = n + max(c * n, Fraction(fmin_c))  # in cents, exact
        shift = rng.choice([0, 0, -1, Fraction(-1, 1000), 1])  # exact, a cent short, 0.001 c short, over
        cash_c = exact + shift
        if cash_c <= 0:
            continue
        cash = float(cash_c / 100)
        px = px_c / 100
        want = k + int(rng.integers(0, 3))
        b, q, ex = _buy_one(cash, px, want, comm_bps=comm_bps, fmin=fmin_c / 100)
        ref = _exact_max_shares(Fraction(cash) * 100, Fraction(px) * 100, comm_bps, fmin_c, want)
        # Fraction(cash) is the binary value of the float: a decimal cash rounded to binary can sit a
        # few ulps below the decimal; within 8 ulps the engine treats it as funded
        dec = _exact_max_shares(cash_c, px_c, comm_bps, fmin_c, want)
        assert q in (ref, dec), (cash, px, want, q, ref, dec)
        if shift == 0 and want >= k:
            assert q == k  # an exactly funded order always fills
        if shift < 0 and want >= k:
            assert q == k - 1  # a genuinely short order never fills k
        due = max(ex.comm * q * px, ex.fmin) if q > 0 else 0.0
        assert b.commission[0] == pytest.approx(due, rel=0, abs=1e-12)
        assert b.cash[0] >= 0.0
        assert b.cash[0] + q * px + b.commission[0] == pytest.approx(cash, rel=0, abs=1e-9)


def test_property_accepted_cost_never_exceeds_cash_beyond_ulps():
    rng = np.random.default_rng(31337)
    n = 20_000
    cash = rng.uniform(10, 2e6, n)
    px = rng.uniform(0.2, 900, n)
    fmin = rng.choice([0.0, 1.0, 5.0], n)
    for integer in (True, False):
        for f in np.unique(fmin):
            m = fmin == f
            b, ex = _book(1.0, fmin=float(f), integer=integer, n=int(m.sum()))
            b.cash = cash[m].copy()
            q = b.buy(np.ones(m.sum(), dtype=bool), np.full(m.sum(), 1e12), px[m], 0.0, cash[m].copy())
            notional = q * px[m]
            fee = np.where(q > 0, np.maximum(ex.comm * notional, ex.fmin), 0.0)
            assert np.all(notional + fee <= cash[m] * (1 + 1e-14))  # never a meaningful overspend
            assert np.all(b.cash >= 0.0)
            assert np.array_equal(b.commission, fee)  # the fee is recorded exactly as due


def test_genuinely_unaffordable_by_5e_8_dollars_is_rejected():
    px = 1000.00000005 / (1 + 2e-4) / 10  # ten shares cost $1,000.00000005 with the 2 bp fee
    b, q, _ = _buy_one(1000.0, px, 10, fmin=0.0)
    assert q == 9.0
    assert b.commission[0] == pytest.approx(9 * px * 2e-4, rel=1e-12)
    assert b.cash[0] > 0.0


def test_fractional_shares_use_the_cash_without_overspending():
    for cash, px in ((1000.30, 99.93), (1000.0, 3.0), (12345.67, 0.37)):
        b, q, ex = _buy_one(cash, px, 1e9, fmin=1.0, integer=False)
        assert b.cash[0] >= 0.0
        assert b.cash[0] < 1e-6 * cash
        assert b.commission[0] == pytest.approx(max(ex.comm * q * px, 1.0), rel=0, abs=1e-12)


def test_engine_identities_hold_with_v3_affordability():
    mk = E.generate(X.environments()["B4_strong_mr"], 13, 30)
    for cap in (1_000, 1_000.30, 10_000.0):
        ex = I.ExecConfig(capital=cap, fee_min=1.0, integer_shares=True)
        for pol in (Q.Grid(s=0.03, N=4), Q.DevTarget(), Q.DipBuy()):
            r = I.run(pol, mk, ex)
            assert np.allclose(r.wealth, cap + r.realized + r.unrealized + r.interest, rtol=1e-9, atol=1e-6)
            assert np.all(r.exp_max <= 1.0 + 1e-9)
