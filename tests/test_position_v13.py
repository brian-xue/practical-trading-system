"""Regression tests for the remaining Experiment 1 risk-control issue (review of 4d50338).

A passive breach of the portfolio gross limit (prices rise, no single name above its cap) was
left in place by the daily policy: the discretionary target already asked for the cut, so the
cut was not flagged as mandatory and the minimum trade size dropped it. The weekly policy fixed
it on its next off-cycle session. See docs/phase4/exp1/CORRECTIONS_V13_2026-12-25.md. Every case
is checked on the vectorised simulator and on the reference executor.
"""

from __future__ import annotations

import numpy as np
import pytest
from test_position_bugfix import both
from test_position_sim import FixedTarget, synth

from pts.portfolio.position import managers as M
from pts.portfolio.position import sim

S0 = 5


def w_row(r, u):
    """Weights at the close of session u (warmup S0)."""
    return r.extra["weights"][0][u - S0 - 1]


def _gross_drift(m=2, jump_cols=(0, 1), to=110.0):
    T = 20
    C = np.full((T, m), 100.0)
    for j in jump_cols:
        C[11:, j] = to  # lands at the open of 11
    return synth(C.copy(), C)


def _cfg(**kw):
    base = dict(k_real_bps=0, warmup=S0, hard_cap=0.30, max_gross=0.50, capital=1_000.0, min_notional=75.0)
    base.update(kw)
    return sim.SimConfig(**base)


@pytest.mark.parametrize("every", [1, 5])
def test_review_gross_breach_survives_minimum_trade_size(every):
    r = both(
        _gross_drift(), M.Policy("p", M.Immediate(), decide_every=every), FixedTarget([0.25, 0.25]), _cfg()
    )
    assert w_row(r, 11).sum() == pytest.approx(0.5238095238095238)  # 2 x 27.5 / 105
    assert np.all(w_row(r, 11) <= 0.30)  # no single name is above its cap
    # both policies cut at the next open (12): each sale is ~$13, below the $75 minimum
    assert w_row(r, 12).sum() == pytest.approx(0.5)
    assert w_row(r, 12) == pytest.approx([0.25, 0.25])
    assert r.counts["passive_gross_breach"][0] == 1


def test_daily_and_weekly_enforce_the_same_rule():
    a = _gross_drift()
    rd = both(a, M.Policy("d", M.Immediate()), FixedTarget([0.25, 0.25]), _cfg())
    rw = both(a, M.Policy("w", M.Immediate(), decide_every=5), FixedTarget([0.25, 0.25]), _cfg())
    for u in range(12, 20):
        assert w_row(rd, u) == pytest.approx(w_row(rw, u))


def test_unrelated_small_discretionary_buy_is_still_filtered():
    # gross limit 45%; the target 22/22/3 is scaled to 45% by the gross rule (A, B 21.06%, C
    # 2.87%). C's first buy ($29) is below $75 and is never sent. After a 30% jump A and B
    # breach the gross limit: their cuts (~$37) go; C's buy, although the gross rule scaled it, is a
    # discretionary purchase and stays filtered.
    a = _gross_drift(m=3, to=130.0)
    r = both(a, M.Policy("p", M.Immediate()), FixedTarget([0.22, 0.22, 0.03]), _cfg(max_gross=0.45))
    s = 0.45 * 22 / 47
    assert w_row(r, 10) == pytest.approx([s, s, 0.0])
    assert w_row(r, 11).sum() > 0.45
    assert w_row(r, 12) == pytest.approx([s, s, 0.0])


def test_discretionary_trim_without_a_breach_is_still_filtered():
    # only A drifts, gross stays under the limit: the trim back to 25% is discretionary ($10)
    T = 20
    C = np.full((T, 2), 100.0)
    C[11:, 0] = 104.0
    a = synth(C.copy(), C)
    r = both(a, M.Policy("p", M.Immediate()), FixedTarget([0.25, 0.25]), _cfg(max_gross=0.60))
    assert w_row(r, 12) == pytest.approx(w_row(r, 11))
    assert r.counts["passive_gross_breach"][0] == 0


def test_blocked_asset_cut_is_retried_and_other_names_carry_the_cut():
    # A cannot trade at the open of 12: B's sale goes; on the next session A's sale is retried
    a = _gross_drift()
    a.open[0, 12, 0] = np.nan
    r = both(a, M.Policy("p", M.Immediate()), FixedTarget([0.25, 0.25]), _cfg())
    assert w_row(r, 12)[0] > 0.26  # A unchanged
    assert w_row(r, 12)[1] == pytest.approx(0.25, abs=2e-3)  # B cut
    assert w_row(r, 13).sum() <= 0.5 + 1e-9  # resolved at the next executable open
    assert w_row(r, 13)[0] == pytest.approx(0.25, abs=2e-3)


def test_breach_with_untradeable_name_is_met_by_the_tradeable_names():
    # A has no close on 11-13 (carried at the pre-jump mark) and no open on 12-14: the gross
    # limit is met by cutting B; when A prices again (close 14) the new breach is cut at 15
    T = 20
    C = np.full((T, 2), 100.0)
    C[11:, :] = 110.0
    a = synth(C.copy(), C)
    a.close[0, 11:14, 0] = np.nan
    a.open[0, 12:15, 0] = np.nan
    r = both(a, M.Policy("p", M.Immediate()), FixedTarget([0.25, 0.25]), _cfg())
    assert w_row(r, 11).sum() > 0.5
    assert w_row(r, 12)[0] == pytest.approx(w_row(r, 11)[0])  # A could not trade
    assert w_row(r, 12).sum() <= 0.5 + 1e-9
    assert w_row(r, 14).sum() > 0.5  # A's fresh price creates a new breach
    assert w_row(r, 15).sum() <= 0.5 + 1e-9  # cut at the next open although the sale is < $75


@pytest.mark.parametrize("every", [1, 5])
def test_gross_breach_with_whole_shares_and_minimum_fee(every):
    T = 20
    C = np.full((T, 2), 50.0)
    C[11:] = 60.0
    a = synth(C.copy(), C)
    # gross limit 51% so that 4 + 4 shares at $50 plus fees fit; after the jump 8 x 60 of ~1,078
    cfg = _cfg(integer_shares=True, fee_min=1.0, k_real_bps=5, max_gross=0.51)
    r = both(a, M.Policy("p", M.Immediate(), decide_every=every), FixedTarget([0.25, 0.25]), cfg)
    assert w_row(r, 11).sum() > 0.51
    assert w_row(r, 12).sum() <= 0.51 + 1e-9  # one-share sales ($60 < $75) go


def test_repeated_decisions_do_not_churn_after_the_fix():
    a = _gross_drift()
    r = both(a, M.Policy("p", M.Immediate()), FixedTarget([0.25, 0.25]), _cfg())
    assert r.counts["sell_orders"][0] == 2  # one cut per name, nothing after
    assert r.counts["passive_gross_breach"][0] == 1
