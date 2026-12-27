"""Regression tests for the minimum-fee repeated selling (simulator v1.4).

With a minimum fee per order, unchanged prices and unchanged targets, the v1.3 simulator kept
selling in small orders every session:

1. a mandatory gross cut landed exactly on the limit at pre-fee wealth, so its own fees pushed
   gross back over the limit and the cut repeated (weekly and daily policies);
2. a rule that trades to exact weights sold the drift its own fees had caused (daily policies);
3. floating-point noise of 1e-12 above the limit counted as a breach.

Price-driven trades and mandatory cuts are not affected. Every case is checked on the vectorised
simulator and on the reference executor. See docs/phase4/exp1/CORRECTIONS_V14_2026-12-27.md.
"""

from __future__ import annotations

import numpy as np
import pytest
from test_position_bugfix import both
from test_position_sim import FixedTarget, synth

from pts.portfolio.position import managers as M
from pts.portfolio.position import sim

S0 = 5


def _cfg(**kw):
    base = dict(
        k_real_bps=5, warmup=S0, hard_cap=0.6, reset_to=0.5, max_gross=0.9, capital=10_000.0, fee_min=1.0
    )
    base.update(kw)
    return sim.SimConfig(**base)


def _flat(T=60, m=2):
    C = np.full((T, m), 100.0)
    return synth(C.copy(), C)


@pytest.mark.parametrize("every", [1, 5])
def test_review_no_repeated_sales_at_unchanged_prices_and_targets(every):
    r = both(_flat(), M.Policy("p", M.Immediate(), decide_every=every), FixedTarget([0.45, 0.45]), _cfg())
    assert r.counts["sell_orders"][0] == 0  # v1.3: 104 sales (daily), 96 (weekly)
    assert r.counts["buy_orders"][0] == 2
    w = r.wealth[0]
    assert np.all(np.abs(np.diff(w[2:])) < 1e-9)  # after the first buys nothing is paid any more


def test_mandatory_gross_cut_leaves_room_for_its_own_fees():
    # a 10% rise breaches the 90% gross limit; one cut, then nothing at the new flat prices
    T = 40
    C = np.full((T, 2), 100.0)
    C[12:, :] = 110.0
    a = synth(C.copy(), C)
    for every in (1, 5):
        r = both(a, M.Policy("p", M.Immediate(), decide_every=every), FixedTarget([0.45, 0.45]), _cfg())
        g = r.extra["weights"][0].sum(1)
        assert r.counts["sell_orders"][0] == 2  # one cut per name
        assert np.all(g[12 - S0 :] <= 0.9 * (1 + sim.GROSS_RTOL))  # within the limit after the cut
        assert r.counts["passive_gross_breach"][0] == 1


def test_gross_cut_is_not_a_minimum_trade_size_victim():
    # the cut still goes when it is below the fee (mandatory risk rule), but only once
    T = 40
    C = np.full((T, 2), 100.0)
    C[12:, :] = 100.05  # breach of 0.05%: each cut is about $2, close to the $1 fee
    a = synth(C.copy(), C)
    r = both(a, M.Policy("p", M.Immediate(), decide_every=5), FixedTarget([0.45, 0.45]), _cfg())
    assert r.counts["mandatory"][0] >= 1
    g = r.extra["weights"][0].sum(1)
    assert np.all(g[13 - S0 :] <= 0.9 * (1 + sim.GROSS_RTOL))
    assert r.counts["sell_orders"][0] <= 2


def test_floating_point_noise_is_not_a_gross_breach():
    assert not sim.gross_over(np.array([0.9 + 1.0002e-12]), _cfg())[0]
    assert sim.gross_over(np.array([0.9 * (1 + 1e-6)]), _cfg())[0]


def test_price_driven_rebalancing_is_unchanged():
    # a 5% move of one name is a real drift: the daily rule still trims it ($22 > $1 fee)
    T = 30
    C = np.full((T, 2), 100.0)
    C[12:, 0] = 105.0
    a = synth(C.copy(), C)
    r = both(a, M.Policy("p", M.Immediate()), FixedTarget([0.45, 0.45]), _cfg())
    assert r.counts["sell_orders"][0] >= 1
    w = r.extra["weights"][0]
    assert w[13 - S0] == pytest.approx([0.45, 0.45], abs=2e-4)


def test_uneconomic_discretionary_order_is_dropped_but_an_exit_is_not():
    # the forecast for name 1 turns negative at close 15: the full exit goes, though small
    T = 30
    C = np.full((T, 2), 100.0)
    F = np.ones((T, 2))
    F[15:, 1] = -1.0
    a = synth(C.copy(), C, F)

    class BySign:
        g, cap = 0.9, None

        def __call__(self, f, var=None):
            return np.where(f > 0, 0.45, 0.0), np.zeros(f.shape[0])

    r = both(a, M.Policy("p", M.Immediate()), BySign(), _cfg())
    w = r.extra["weights"][0]
    assert w[-1][1] == pytest.approx(0.0)
    assert w[-1][0] == pytest.approx(0.45, abs=1e-3)
    assert r.counts["sell_orders"][0] <= 2  # the exit, and at most one trim; no repeated sales


def test_without_a_minimum_fee_nothing_changes():
    # proportional costs only: the same orders as before (no fee floor, no fee-aware room needed
    # beyond the proportional part, which is far below the tolerance of the existing tests)
    r = both(
        _flat(), M.Policy("p", M.Immediate()), FixedTarget([0.45, 0.45]), _cfg(fee_min=0.0)
    )
    assert r.counts["fee_floor_dropped"][0] == 0
    assert r.counts["sell_orders"][0] <= 2
