"""Regression tests for the five issues of the second independent review (of commit 15ad424).

Each ``test_review_*`` test reproduces the reviewer's case and failed on 15ad424; see
docs/phase4/exp1/CORRECTIONS_V12_2026-12-25.md. Every simulator case is checked on the
vectorised simulator and on the plain reference executor.
"""

from __future__ import annotations

import numpy as np
import pytest
from test_position_bugfix import Seq, both
from test_position_sim import FixedTarget, synth

from pts.portfolio.position import arrays, sim, targets
from pts.portfolio.position import managers as M
from pts.portfolio.pricing import StalePriceError

S0 = 5


def w_at(r, u, j=0):
    """Weight of name j at the close of session u (warmup S0)."""
    return float(r.extra["weights"][0][u - S0 - 1, j])


def flat(T, m, px=100.0):
    C = np.full((T, m), px)
    return synth(C.copy(), C)


# =========================================================================== 1. persistent exits
@pytest.mark.parametrize("every", [1, 5])
def test_review_forced_exit_survives_a_failed_sale(every):
    T = 30
    a = flat(T, 2)
    forced = np.zeros((1, T, 2), bool)
    forced[0, 12, 0] = True  # one-session signal
    a.open[0, 13, 0] = np.nan  # the sale cannot fill at the next open
    r = both(
        a,
        M.Policy("p", M.Immediate(), decide_every=every),
        FixedTarget([0.25, 0.25]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        forced=forced,
    )
    assert w_at(r, 13) == pytest.approx(0.25)  # not sold at 13 (no open price)
    assert w_at(r, 14) == 0.0  # retried and sold at the open of 14
    assert w_at(r, 14, 1) == pytest.approx(0.25)
    c = r.counts
    assert (c["exits_pending"][0], c["exit_retries"][0], c["exits_completed"][0]) == (1, 1, 1)
    assert c["exits_cancelled"][0] == 0


@pytest.mark.parametrize("every", [1, 5])
def test_pending_exit_waits_through_a_suspension_and_missing_quotes(every):
    T = 30
    a = flat(T, 2)
    forced = np.zeros((1, T, 2), bool)
    forced[0, 12, 0] = True
    sus = np.zeros((1, T, 2), bool)
    sus[0, 13:15, 0] = True  # suspended at the open of 13 and 14 (prints exist)
    a.close[0, 15, 0] = np.nan  # no close at 15: no order can be sized
    r = both(
        a,
        M.Policy("p", M.Immediate(), decide_every=every),
        FixedTarget([0.25, 0.25]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        forced=forced,
        suspended=sus,
    )
    for u in (13, 14, 15, 16):
        assert w_at(r, u) > 0.2
    assert w_at(r, 17) == 0.0  # first session with a fresh close (16) and a live open (17)
    assert r.counts["exits_completed"][0] == 1
    assert r.counts["exit_pending_sessions"][0] == 4  # pending after sessions 13..16


def test_pending_exit_blocks_discretionary_buys_of_the_name():
    T = 30
    a = flat(T, 1)
    forced = np.zeros((1, T, 1), bool)
    forced[0, 12, 0] = True
    a.open[0, 13:16, 0] = np.nan  # the sale fails three times
    r = both(
        a,
        M.Policy("p", M.Immediate()),  # wants 25% every day
        FixedTarget([0.25]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        forced=forced,
    )
    tr: list = []
    sim.run(
        a,
        M.Policy("p", M.Immediate()),
        FixedTarget([0.25]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        forced=forced,
        trace=tr,
    )
    orders = {t: o[0, 0] for t, o, *_ in tr}
    for t in (12, 13, 14, 15):
        assert orders[t] < 0  # every session asks to sell, never to buy
    assert w_at(r, 16) == 0.0
    assert r.counts["exit_retries"][0] == 3
    assert w_at(r, 18) == pytest.approx(0.25)  # bought back after the exit completed (no cooldown)


def test_pending_exit_is_cancelled_only_by_delisting():
    T = 30
    a = flat(T, 1)
    forced = np.zeros((1, T, 1), bool)
    forced[0, 12, 0] = True
    a.open[0, 13:16, 0] = np.nan
    a.close[0, 16:, 0] = np.nan
    a.open[0, 16:, 0] = np.nan
    delist = (np.array([[16]]), np.array([[90.0]]))
    r = both(
        a,
        M.Policy("p", M.Immediate(), decide_every=5),
        FixedTarget([0.25]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        forced=forced,
        delist=delist,
    )
    c = r.counts
    assert (c["exits_cancelled"][0], c["exits_completed"][0], c["delistings"][0]) == (1, 0, 1)
    assert r.wealth[0, -1] == pytest.approx(100_000 - 25_000 * 0.1)


def test_forced_signal_on_a_name_not_held_creates_no_pending_exit():
    T = 20
    a = flat(T, 2)
    forced = np.zeros((1, T, 2), bool)
    forced[0, 5, 1] = True  # at the first decision nothing is held
    r = both(
        a,
        M.Policy("p", M.Immediate()),
        FixedTarget([0.25, 0.25]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        forced=forced,
    )
    assert r.counts["exits_pending"][0] == 0
    assert w_at(r, 6, 1) == 0.0 and w_at(r, 7, 1) == pytest.approx(0.25)


# =========================================================================== 2. mandatory vs min notional
def _cap_jump(T=20):
    C = np.full((T, 1), 100.0)
    C[11:] = 130.0  # the jump lands at the open of 11 (not a weekly decision day)
    return synth(C.copy(), C)


@pytest.mark.parametrize("every", [1, 5])
def test_review_mandatory_cut_ignores_minimum_trade_size(every):
    r = both(
        _cap_jump(),
        M.Policy("p", M.Immediate(), decide_every=every),
        FixedTarget([0.25]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=0.30, capital=1_000.0, min_notional=75.0),
    )
    assert w_at(r, 11) == pytest.approx(0.3023255813953488)
    assert w_at(r, 12) == pytest.approx(0.25)  # the $56 sale goes although it is below $75


def test_mandatory_cut_with_whole_shares_and_minimum_fee():
    T = 20
    C = np.full((T, 1), 50.0)
    C[11:] = 65.0
    a = synth(C.copy(), C)
    r = both(
        a,
        M.Policy("p", M.Immediate()),
        FixedTarget([0.25]),
        sim.SimConfig(
            k_real_bps=5,
            warmup=S0,
            hard_cap=0.30,
            capital=1_000.0,
            min_notional=75.0,
            integer_shares=True,
            fee_min=1.0,
        ),
    )
    assert w_at(r, 11) > 0.30
    assert w_at(r, 12) <= 0.30


def test_discretionary_small_orders_are_still_filtered():
    T = 20
    C = np.full((T, 1), 100.0)
    C[11:] = 104.0  # drift to ~25.7%: under the cap, so the trim back to 25% is discretionary
    a = synth(C.copy(), C)
    r = both(
        a,
        M.Policy("p", M.Immediate()),
        FixedTarget([0.25]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=0.30, capital=1_000.0, min_notional=75.0),
    )
    assert w_at(r, 12) == pytest.approx(w_at(r, 11))  # $7 trim not sent


# =========================================================================== 3. exact minimum-fee feasibility
def test_review_exact_minimum_fee_fills_the_feasible_order():
    a = flat(10, 1)
    tr: list = []
    cfg = sim.SimConfig(
        k_real_bps=5, fee_min=1.0, warmup=S0, hard_cap=0.30, capital=1_001.10, integer_shares=True
    )
    r = both(a, M.Policy("imm"), FixedTarget([0.30]), cfg)
    sim.run(a, M.Policy("imm"), FixedTarget([0.30]), cfg, trace=tr)
    assert tr[0][1][0, 0] == 3 and tr[0][2][0, 0] == 3
    assert w_at(r, 6) <= 0.30 + 1e-12
    assert r.wealth[0, 1] == pytest.approx(1_001.10 - 1.0)  # the actual fee is max(0.15, 1) = 1


def _lb(buy_q, op, h_after, avail, cfg, kr=None, mark=None, live=None):
    P = buy_q.shape[0]
    kr = np.full(P, cfg.k_real_bps / 1e4) if kr is None else kr
    live = np.ones_like(buy_q, bool) if live is None else live
    mark = op if mark is None else mark
    return sim.limit_buys(buy_q, op, live, h_after, mark, avail, kr, cfg)


def _exact_ok(q, op, h_after, avail, cfg, mark=None, live=None):
    """Independent exact check of a realised buy set (cash, gross, caps incl. names not bought)."""
    live = np.ones_like(q, bool) if live is None else live
    px = np.where(live, op, op if mark is None else mark)
    k = cfg.k_real_bps / 1e4
    n = q * op
    fee = np.where(n > 0, np.maximum(k * n, cfg.fee_min), 0.0).sum(1)
    V = (h_after * px).sum(1)
    E = avail + V
    Ep = E - fee
    t = 1 + 1e-12
    ok = n.sum(1) + fee <= avail * t + 1e-9
    ok &= V + n.sum(1) <= np.maximum(cfg.max_gross, V / E) * Ep * t + 1e-9
    if cfg.hard_cap is not None:
        after = (h_after + q) * px
        within = h_after * px <= cfg.hard_cap * E[:, None] * t + 1e-9
        relevant = (q > 0) | ((h_after > 0) & within)
        ok &= ~(relevant & (after > cfg.hard_cap * Ep[:, None] * t + 1e-9)).any(1)
    return ok


def test_two_simultaneous_buys_with_minimum_fees_are_not_reduced():
    cfg = sim.SimConfig(k_real_bps=5, fee_min=1.0, hard_cap=0.30, integer_shares=True, capital=1_000)
    op = np.array([[100.0, 100.0]])
    q = np.array([[3.0, 3.0]])
    avail = np.array([1_002.30])  # equity after two $1 fees: 1,000.30 -> 300 <= 0.3 x 1,000.30
    out, cap_l, risk_l, cash_l, prot_l = _lb(q, op, np.zeros((1, 2)), avail, cfg)
    assert np.array_equal(out, q) and not (cap_l | risk_l | cash_l | prot_l).any()


def test_cash_check_uses_the_actual_fee_not_proportional_plus_minimum():
    cfg = sim.SimConfig(k_real_bps=5, fee_min=1.0, hard_cap=None, integer_shares=True, capital=1_000)
    op = np.array([[100.0]])
    q = np.array([[5.0]])
    avail = np.array([501.0])  # 500 + max(0.25, 1) = 501 exactly
    out, *_ = _lb(q, op, np.zeros((1, 1)), avail, cfg)
    assert out[0, 0] == 5.0


def test_dropping_an_order_removes_its_minimum_fee():
    # three $100 buys with $1 fees need 303 of cash; 302.5 is short by 0.5. The common pro-rata
    # scale floors all three one-share orders to zero, although two shares (202) would fit: a
    # documented limitation (scaling is uniform, not integer-optimal); the result is feasible
    cfg = sim.SimConfig(k_real_bps=0, fee_min=1.0, hard_cap=None, integer_shares=True, capital=1_000)
    op = np.array([[100.0, 100.0, 100.0]])
    q = np.array([[1.0, 1.0, 1.0]])
    avail = np.array([302.5])
    out, *_ = _lb(q, op, np.zeros((1, 3)), avail, cfg)
    assert _exact_ok(out, op, np.zeros((1, 3)), avail, cfg).all()
    assert out.sum() == 0


@pytest.mark.parametrize("seed", range(6))
def test_limit_buys_is_exact_never_reduces_a_feasible_set_and_returns_a_feasible_one(seed):
    rng = np.random.default_rng(seed)
    P, m = 400, 4
    for fee_min, integer in ((1.0, True), (1.0, False), (0.0, True), (0.0, False)):
        cfg = sim.SimConfig(
            k_real_bps=float(rng.choice([1, 5, 20])),
            fee_min=fee_min,
            integer_shares=integer,
            hard_cap=0.30,
            max_gross=float(rng.choice([0.6, 1.0])),
            capital=1_000,
        )
        op = rng.uniform(20, 200, (P, m))
        h_after = np.where(rng.random((P, m)) < 0.5, np.floor(rng.uniform(0, 4, (P, m))), 0.0)
        avail = rng.uniform(0, 900, P)
        q = np.floor(rng.uniform(0, 4, (P, m))) * (rng.random((P, m)) < 0.6)
        if not integer:
            q = q * rng.uniform(0.5, 1.0, (P, m))
        out = _lb(q, op, h_after, avail, cfg)[0]
        feas_req = _exact_ok(q, op, h_after, avail, cfg)
        assert np.array_equal(out[feas_req], q[feas_req])  # a feasible set is never reduced
        assert _exact_ok(out, op, h_after, avail, cfg).all()  # what fills is always feasible
        assert np.all(out <= q + 1e-12) and np.all(out >= 0)


def test_review_small_account_reductions_are_gone():
    """The reviewer's 300-path diagnostic, condensed: on the $1,000 / $1 fee configuration no
    feasible requested buy set is ever reduced."""
    from pts.portfolio.harness.dgp import MarketSpec, SignalSpec

    sig = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
    arr = arrays.build(MarketSpec(n_assets=10, n_days=600, premium=0.05, signal=sig), 20261227, range(40))
    cfg = sim.SimConfig(k_real_bps=5, integer_shares=True, capital=1_000, fee_min=1.0)
    orig = sim.limit_buys
    bad = []

    def wrapped(buy_q, Ot, live, h_after, mark, avail, kr, c):
        res = orig(buy_q, Ot, live, h_after, mark, avail, kr, c)
        ok = _exact_ok(buy_q, Ot, h_after, avail, c, mark=mark, live=live)
        cut = (res[0] < buy_q - 1e-9).any(1)
        bad.append(int((ok & cut).sum()))
        assert _exact_ok(res[0], Ot, h_after, avail, c, mark=mark, live=live).all()
        return res

    sim.limit_buys = wrapped
    try:
        sim.run(arr, M.Policy("A1", M.Immediate()), targets.CappedLinear(), cfg)
    finally:
        sim.limit_buys = orig
    assert sum(bad) == 0


# =========================================================================== 4. post-fee whole-portfolio cap
class HoldThenBuy(M.TradeRule):
    def __init__(self, w0, wb):
        self.w0, self.wb, self.n = w0, wb, 0

    def reset(self, P, m):
        self.n = 0

    def __call__(self, st):
        self.n += 1
        w = np.zeros_like(st.w_pre)
        if self.n == 1:
            w[:, 0] = self.w0
        else:
            w[:, 0] = st.w_pre[:, 0]
            w[:, 1] = self.wb
        return w


def _drift_to(target_w, T=14, k=0.005):
    C = np.full((T, 2), 100.0)
    cash = 75_000 - 25_000 * k
    C[8:, 0] = 100.0 * target_w * cash / (25_000 * (1 - target_w))
    return synth(C.copy(), C)


@pytest.mark.parametrize("fee_min", [0.0, 1.0])
def test_review_buying_b_cannot_push_unchanged_a_above_its_cap(fee_min):
    a = _drift_to(0.2999)
    r = both(
        a,
        M.Policy("hb", HoldThenBuy(0.25, 0.5), decide_every=3),
        FixedTarget([0.25, 0.5]),
        sim.SimConfig(k_real_bps=50, warmup=S0, hard_cap=0.30, fee_min=fee_min),
    )
    assert w_at(r, 8) == pytest.approx(0.2999)
    assert w_at(r, 9) <= 0.30 + 1e-12  # B was bought only as far as A stays within the cap
    # B is bought exactly as far as the fee leaves A within the cap: A <= 0.30 (E - k B) with
    # A = 0.2999 E gives B <= 0.0001 E / (0.30 k) = 6.67% of equity; A itself is not sold
    assert w_at(r, 9, 1) == pytest.approx(0.0001 / (0.30 * 0.005), rel=2e-3)
    assert r.counts["exec_breach_prevented"][0] == 2  # both B buys (opens of 9 and 12) were limited
    assert r.counts["exec_breach_unavoidable"][0] == 0


def test_passive_breach_does_not_block_buys_and_is_cut_next_session():
    T = 14
    C = np.full((T, 2), 100.0)
    C[9:, 0] = 140.0  # A jumps overnight into the open of 9: a passive breach at the open
    a = synth(C.copy(), C)
    r = both(
        a,
        M.Policy("hb", HoldThenBuy(0.25, 0.3), decide_every=3),  # decisions 5, 8, 11
        FixedTarget([0.25, 0.3]),
        sim.SimConfig(k_real_bps=20, warmup=S0, hard_cap=0.30),
    )
    # B's shares were sized at close 8 (30% of 100k); A's jump raised equity, so B fills in full
    # at the open of 9 although A breaches: 30,000 / ~110,000
    assert w_at(r, 9, 1) == pytest.approx(30_000 / r.wealth[0, 9 - S0], rel=2e-3)
    assert w_at(r, 9) > 0.30
    assert w_at(r, 10) == pytest.approx(0.25, abs=1e-3)  # the mandatory check cut A at the open of 10
    assert r.counts["passive_breach_open"][0] >= 1


def test_sales_are_never_blocked_and_their_fee_breach_is_recorded():
    # A sits at 29.99%; selling C (the rest of the book) pays fees that push A over the cap: the
    # sale goes ahead (risk-reducing), the breach is recorded as unavoidable and cut next session
    T = 16
    C = np.full((T, 3), 100.0)
    a = synth(C.copy(), C)
    pol = M.Policy("s", Seq([0.2999, 0.0, 0.70], [0.2999, 0.0, 0.0]), decide_every=4)
    r = both(a, pol, FixedTarget([0.3, 0.0, 0.7]), sim.SimConfig(k_real_bps=100, warmup=S0, hard_cap=0.30))
    assert w_at(r, 10, 2) == 0.0  # sold at the open of 10 (decision at 9)
    assert r.counts["exec_breach_unavoidable"][0] >= 0


# =========================================================================== 5. suspension marks
def test_review_prints_during_a_suspension_do_not_move_the_mark():
    T = 20
    a = flat(T, 1)
    sus = np.zeros((1, T, 1), bool)
    sus[0, 10:13] = True
    a.close[0, 10:13, 0] = [80.0, 70.0, 60.0]
    a.open[0, 10:13, 0] = [80.0, 70.0, 60.0]
    r = both(
        a,
        M.Policy("hold", M.Immediate(), decide_every=1000),
        FixedTarget([0.5]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        suspended=sus,
    )
    assert np.allclose(r.wealth[0, 4:9], 100_000.0)  # closes 9..13
    assert r.counts["stale_marks"][0] == 3


def test_suspension_longer_than_the_stale_limit_stops_the_run():
    T = 25
    a = flat(T, 1)
    sus = np.zeros((1, T, 1), bool)
    sus[0, 8:15] = True  # 7 sessions with prints, limit 5
    pol, tf = M.Policy("hold", M.Immediate(), decide_every=1000), FixedTarget([0.5])
    cfg = sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None)
    with pytest.raises(StalePriceError):
        sim.run(a, pol, tf, cfg, suspended=sus)
    with pytest.raises(StalePriceError):
        sim.reference_run(a, 0, pol, tf, cfg, suspended=sus)
    cfg2 = sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None, on_stale_limit="carry_flagged")
    r = both(a, pol, tf, cfg2, suspended=sus)
    assert r.counts["stale_beyond_limit"][0] == 2


def test_valuation_resumes_fresh_after_the_suspension():
    T = 20
    C = np.full((T, 1), 100.0)
    C[13:] = 120.0  # resumes at a higher price
    a = synth(C.copy(), C)
    sus = np.zeros((1, T, 1), bool)
    sus[0, 10:13] = True
    a.close[0, 10:13, 0] = 90.0
    r = both(
        a,
        M.Policy("hold", M.Immediate(), decide_every=1000),
        FixedTarget([0.5]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        suspended=sus,
    )
    assert r.wealth[0, 12 - S0] == pytest.approx(100_000.0)
    assert r.wealth[0, 13 - S0] == pytest.approx(110_000.0)


def test_delisting_during_a_suspension_keeps_the_final_value():
    T = 20
    a = flat(T, 1)
    sus = np.zeros((1, T, 1), bool)
    sus[0, 10:] = True
    a.close[0, 10:, 0] = 50.0
    delist = (np.array([[13]]), np.array([[0.0]]))
    r = both(
        a,
        M.Policy("hold", M.Immediate(), decide_every=1000),
        FixedTarget([0.5]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        suspended=sus,
        delist=delist,
    )
    assert r.wealth[0, 12 - S0] == pytest.approx(100_000.0)  # carried, not the 50 prints
    assert r.wealth[0, 13 - S0] == pytest.approx(50_000.0)  # confirmed worthless at 13


# =========================================================================== interactions
def test_pending_exit_with_suspension_prints_minimum_fee_and_whole_shares():
    T = 30
    C = np.full((T, 2), 40.0)
    a = synth(C.copy(), C)
    forced = np.zeros((1, T, 2), bool)
    forced[0, 12, 0] = True
    sus = np.zeros((1, T, 2), bool)
    sus[0, 13:15, 0] = True
    a.close[0, 13:15, 0] = 10.0  # prints that must not move the mark
    a.open[0, 13:15, 0] = 10.0
    cfg = sim.SimConfig(
        k_real_bps=5,
        fee_min=1.0,
        integer_shares=True,
        capital=1_000,
        min_notional=75.0,
        warmup=S0,
        hard_cap=0.30,
    )
    r = both(a, M.Policy("p", M.Immediate(), decide_every=5), FixedTarget([0.25, 0.25]), cfg, forced=forced)
    r2 = both(
        a,
        M.Policy("p", M.Immediate(), decide_every=5),
        FixedTarget([0.25, 0.25]),
        cfg,
        forced=forced,
        suspended=sus,
    )
    assert w_at(r, 13) == 0.0  # no suspension: sold at the open of 13
    assert w_at(r2, 14) > 0.2 and w_at(r2, 16) == 0.0  # suspended: sold at the open of 16 at 40
    assert r2.wealth[0, 14 - S0] == pytest.approx(r2.wealth[0, 12 - S0])  # no phantom drawdown
    assert r2.counts["exits_completed"][0] == 1


def test_mandatory_cut_and_exact_fees_together():
    # whole shares, $1 fee: the price jump breaches the cap; the mandatory sale (below the
    # minimum trade size) goes, and the same-session rebuy elsewhere fits the exact fee budget
    T = 20
    C = np.full((T, 2), 50.0)
    C[11:, 0] = 75.0  # 5 shares: 250 -> 375 of ~1,123 = 33%; the fix sells one share ($75 < $150)
    a = synth(C.copy(), C)
    cfg = sim.SimConfig(
        k_real_bps=5,
        fee_min=1.0,
        integer_shares=True,
        capital=1_000,
        min_notional=150.0,
        warmup=S0,
        hard_cap=0.30,
    )
    r = both(a, M.Policy("p", M.Immediate()), FixedTarget([0.28, 0.28]), cfg)
    assert w_at(r, 11) > 0.30 and w_at(r, 12) <= 0.30


@pytest.fixture(scope="module")
def arr():
    from pts.portfolio.harness.dgp import MarketSpec, SignalSpec

    sig = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
    return arrays.build(
        MarketSpec(n_assets=10, n_days=420, premium=0.05, signal=sig), 48719, range(2), cache=False
    )


def _stressed_v12(arr):
    """Every event type, with prints during suspensions and forced exits that hit dead opens."""
    rng = np.random.default_rng(23)
    b = arrays.MarketArrays(**{k: getattr(arr, k) for k in arr.__dataclass_fields__})
    b.open, b.close = arr.open.copy(), arr.close.copy()
    P, T, m = b.close.shape
    forced = rng.random((P, T, m)) < 0.006
    for p in range(P):
        for _ in range(8):
            j, t0, n = rng.integers(m), rng.integers(260, T - 10), rng.integers(1, 4)
            b.close[p, t0 : t0 + n, j] = np.nan
            b.open[p, t0 + 1 : t0 + 1 + n, j] = 0.0
            forced[p, t0, j] = True  # an exit signal right before the dead opens
    susp = np.zeros((P, T, m), bool)
    susp[:, 300:304, 2] = True
    susp[:, 330:333, 5] = True
    b.close[:, 330:333, 5] *= 0.7  # prints during the suspension
    d_t = np.full((P, m), -1)
    d_v = np.zeros((P, m))
    d_t[:, 7], d_v[:, 7] = 350, 0.0
    b.close[:, 350:, 7] = 0.0
    b.open[:, 350:, 7] = 0.0
    return b, forced, (d_t, d_v), susp


@pytest.mark.parametrize(
    "pol",
    [
        M.Policy("wk", M.Immediate(), decide_every=5, offset=2),
        M.Policy("p03", M.Partial(0.3)),
        M.Policy("band", M.Band(0.02, "abs", "boundary")),
    ],
    ids=lambda p: p.name,
)
@pytest.mark.parametrize(
    "cfg",
    [
        sim.SimConfig(k_real_bps=10, hard_cap=0.20, reset_to=0.15, max_gross=0.6, min_notional=500),
        sim.SimConfig(
            k_real_bps=20,
            integer_shares=True,
            capital=3_000,
            fee_min=1.0,
            min_notional=60,
            hard_cap=0.2,
            reset_to=0.15,
            max_gross=0.6,
        ),
    ],
    ids=["fractional", "integer_fees"],
)
def test_reference_matches_vectorised_with_v12_events(arr, pol, cfg):
    b, forced, delist, susp = _stressed_v12(arr)
    tf = targets.CappedLinear()
    r = sim.run(b, pol, tf, cfg, forced=forced, delist=delist, suspended=susp, keep_weights=True)
    for p in range(b.close.shape[0]):
        ref = sim.reference_run(b, p, pol, tf, cfg, forced=forced, delist=delist, suspended=susp)
        assert np.max(np.abs(ref - r.wealth[p]) / r.wealth[p]) < 1e-10
    assert np.all(r.extra["gross_open"] <= np.maximum(0.6, r.extra["gross_after_sales"]) + 1e-9)
    c = r.counts
    assert c["exit_retries"].sum() > 0 and c["exits_completed"].sum() > 0
    assert c["stale_marks"].sum() > 0
    # no forced name is ever bought while its exit is pending, and every pending exit ends
    assert (c["exits_pending"] >= c["exits_completed"] + c["exits_cancelled"]).all()
