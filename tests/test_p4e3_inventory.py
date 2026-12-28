"""Phase 4 Experiment 3: hand-calculated accounting and execution checks for the inventory engine,
plus causality checks for the policies and the synthetic markets."""

from __future__ import annotations

import numpy as np
import pytest

from pts.portfolio.position import env3 as E
from pts.portfolio.position import inventory as I
from pts.portfolio.position import policies3 as Q


def market(opens, closes, sig=0.0, tradable=None, spread=None, delist=-1, rf=0.0, seed=1):
    o = np.asarray(opens, float)[None, :]
    c = np.asarray(closes, float)[None, :]
    T = c.shape[1]
    return E.Market(
        open=o,
        close=c,
        sig_id=np.full((1, T), sig),
        tradable=np.ones((1, T), bool) if tradable is None else np.asarray(tradable)[None, :],
        spread_mult=np.ones((1, T)) if spread is None else np.asarray(spread, float)[None, :],
        delist_t=np.array([delist]),
        rf_d=rf,
        seed=seed,
        spec_name="hand",
    )


class Script:
    """Replays a fixed list of orders: at decision t, ``plan[t]`` = (market qty, [(px, qty), ...])."""

    name = "script"

    def __init__(self, plan):
        self.plan = plan
        self.seen = []

    def reset(self, mk, ex, P):
        pass

    def decide(self, t, ctx):
        self.seen.append((t, ctx.mk_fill.copy(), None if ctx.lim_fill is None else ctx.lim_fill.copy()))
        if t not in self.plan:
            return None
        m, lim = self.plan[t]
        if lim:
            px = np.array([[p for p, _ in lim]])
            qq = np.array([[q for _, q in lim]])
        else:
            px = qq = None
        return I.Orders(market=None if m is None else np.array([m]), lim_px=px, lim_qty=qq)


EX0 = dict(capital=10_000.0, warmup=2, commission_bps=0.0, half_spread_bps=0.0)


def test_round_trip_costs_by_hand():
    # buy 10 at the open of t=2 (100), sell 10 at the open of t=3 (110); 3 bp half-spread, 2 bp fee
    mk = market([100, 100, 100, 110, 110], [100, 100, 105, 110, 110])
    ex = I.ExecConfig(capital=10_000.0, warmup=2, commission_bps=2.0, half_spread_bps=3.0)
    r = I.run(Script({1: (10.0, None), 2: (-10.0, None)}), mk, ex)
    buy_px = 100 * 1.0003
    cost = 10 * buy_px * 1.0002
    sell_px = 110 * 0.9997
    proceeds = 10 * sell_px * 0.9998
    assert r.realized[0] == pytest.approx(proceeds - cost, abs=1e-9)
    assert r.wealth[0] == pytest.approx(10_000 - cost + proceeds, abs=1e-9)
    assert r.commission[0] == pytest.approx(10 * buy_px * 2e-4 + 10 * sell_px * 2e-4, abs=1e-9)
    assert r.spread[0] == pytest.approx(10 * 100 * 3e-4 + 10 * 110 * 3e-4, abs=1e-9)
    assert r.unrealized[0] == pytest.approx(0.0, abs=1e-12)


def test_identity_and_unrealized_by_hand():
    mk = market([100, 100, 100, 90, 95], [100, 100, 90, 95, 120])
    ex = I.ExecConfig(**EX0)
    r = I.run(Script({1: (50.0, None)}), mk, ex)
    assert r.unrealized[0] == pytest.approx(50 * 120 - 5000)
    assert r.wealth[0] == pytest.approx(10_000 + 50 * 20)
    assert r.wealth[0] == pytest.approx(ex.capital + r.realized[0] + r.unrealized[0] + r.interest[0])


def test_cash_interest_by_hand():
    mk = market([100] * 5, [100] * 5, rf=0.001)
    r = I.run(Script({}), mk, I.ExecConfig(**EX0))
    # three sessions of interest on cash only (t = 2, 3, 4)
    assert r.wealth[0] == pytest.approx(10_000 * 1.001**3)
    assert r.interest[0] == pytest.approx(10_000 * (1.001**3 - 1))


def test_minimum_fee_and_whole_shares():
    mk = market([100, 100, 100, 100, 100], [100] * 5)
    ex = I.ExecConfig(
        capital=1_000.0, warmup=2, commission_bps=0.0, half_spread_bps=0.0, fee_min=1.0, integer_shares=True
    )
    r = I.run(Script({1: (9.7, None)}), mk, ex)
    # 9 whole shares (9.7 floored); fee 1.0 minimum; cash 1000 - 900 - 1
    assert r.wealth[0] == pytest.approx(1000 - 1.0)
    assert r.commission[0] == pytest.approx(1.0)
    # a buy that needs all the cash leaves room for the minimum fee
    r2 = I.run(Script({1: (10.0, None)}), mk, ex)
    assert r2.wealth[0] == pytest.approx(1000 - 1.0)  # only 9 shares affordable with the fee
    # liquidation pays the minimum fee once more
    assert r2.liquidation[0] == pytest.approx(1000 - 2.0)


def test_buy_capped_by_cash_no_leverage():
    mk = market([100] * 5, [100] * 5)
    r = I.run(Script({1: (500.0, None)}), mk, I.ExecConfig(**EX0))
    assert r.exp_max[0] == pytest.approx(1.0)
    s = Script({1: (500.0, None), 2: (-1000.0, None)})
    r = I.run(s, mk, I.ExecConfig(**EX0))
    assert s.seen[1][1][0] == pytest.approx(100.0)  # filled 100 shares, not 500
    assert s.seen[2][1][0] == pytest.approx(-100.0)  # sold only what it had: long only


def test_limit_touch_is_not_a_fill():
    # flat path (zero intraday vol): the low equals the open/close; limit at that price is touched
    mk = market([100, 100, 100, 100, 100], [100, 100, 99.95, 100, 100], sig=0.0)
    ex = I.ExecConfig(**EX0, penetration_bps=10)
    s = Script({1: (None, [(99.95, 10.0)])})
    I.run(s, mk, ex)
    assert s.seen[1][2][0, 0] == 0.0
    # a close 20 bp below the limit trades through it: fills at the limit price
    mk2 = market([100, 100, 100, 100, 100], [100, 100, 99.75, 100, 100], sig=0.0)
    s2 = Script({1: (None, [(99.95, 10.0)])})
    r = I.run(s2, mk2, ex)
    assert s2.seen[1][2][0, 0] == pytest.approx(10.0)
    assert r.wealth[0] == pytest.approx(10_000 - 10 * 99.95 + 10 * 100)


def test_limit_gap_through_fills_at_open():
    mk = market([100, 100, 90, 100, 100], [100, 100, 95, 100, 100])
    s = Script({1: (None, [(98.0, 10.0)])})
    r = I.run(s, mk, I.ExecConfig(**EX0))
    assert s.seen[1][2][0, 0] == pytest.approx(10.0)
    assert r.wealth[0] == pytest.approx(10_000 - 900 + 1000)  # filled at 90, not at 98


def test_no_round_trip_inside_a_bar():
    # a wide bar crosses both a buy at 95 and a sell at 105; conservative mode fills only the first
    T = 4
    mk = market([100] * T, [100] * T, sig=0.30)
    ex = I.ExecConfig(**EX0, intraday_mode="conservative", intraday_steps=64)
    fills = []
    for seed in range(20):
        mk.seed = seed
        s = Script({1: (50.0, [(95.0, 10.0), (105.0, -10.0)])})
        I.run(s, mk, ex)
        lf = s.seen[1][2][0]
        fills.append(int((lf != 0).sum()))
    assert max(fills) <= 1
    # path mode may fill both, but each order once and in path order
    ex2 = I.ExecConfig(**EX0, intraday_mode="path", intraday_steps=64)
    both = 0
    for seed in range(20):
        mk.seed = seed
        s = Script({1: (50.0, [(95.0, 10.0), (105.0, -10.0)])})
        I.run(s, mk, ex2)
        lf = s.seen[1][2][0]
        assert np.all(np.abs(lf) <= 10.0 + 1e-9)
        both += int((lf != 0).sum() == 2)
    assert both > 0


def test_suspension_lapses_orders():
    mk = market([100] * 5, [100] * 5, tradable=[True, True, False, True, True])
    s = Script({1: (10.0, [(100.5, 5.0)])})
    I.run(s, mk, I.ExecConfig(**EX0))
    assert s.seen[1][1][0] == 0.0 and s.seen[1][2][0, 0] == 0.0


def test_delisting_converts_to_cash_at_last_price():
    mk = market(
        [100, 100, 100, 5, 5], [100, 100, 100, 5, 5], delist=3, tradable=[True, True, True, True, False]
    )
    r = I.run(Script({1: (50.0, None)}), mk, I.ExecConfig(**EX0))
    assert r.wealth[0] == pytest.approx(5000 + 50 * 5)
    assert r.realized[0] == pytest.approx(50 * 5 - 5000)
    assert r.unrealized[0] == 0.0


def test_liquidation_value_by_hand():
    mk = market([100] * 4, [100, 100, 100, 120])
    ex = I.ExecConfig(capital=10_000.0, warmup=2, commission_bps=2.0, half_spread_bps=3.0)
    r = I.run(Script({1: (10.0, None)}), mk, ex)
    notional = 10 * 120 * (1 - 3e-4)
    assert r.liquidation[0] == pytest.approx(r.wealth[0] - 10 * 120 + notional * (1 - 2e-4))


def test_grid_round_trip_by_hand():
    # geometric grid s=10%, N=1 around 100: starts holding 1 unit; levels 110 / 100 / 90.9
    # price falls through 90.9 (fills a buy), rises through 100 (sells that unit back)
    o = [100, 100, 100, 88, 88, 101, 101]
    c = [100, 100, 100, 88, 88, 101, 101]
    mk = market(o, c, sig=0.0)
    ex = I.ExecConfig(**EX0)
    g = Q.Grid(s=0.10, N=1, grid_w=1.0, depth=1)
    r = I.run(g, mk, ex)
    unit = 10_000 / 2 / 100
    # t=2: buy N=1 unit at 100 (market). t=3 open 88 gaps through 90.909: buy at 88.
    # t=5 open 101 gaps through the sell at 100: sell the unit at 101.
    # average-cost accounting: the sold unit's basis is the mean of 100 and 88
    assert r.realized[0] == pytest.approx(unit * (101 - 94), rel=1e-9)
    assert r.wealth[0] == pytest.approx(10_000 + unit * (101 - 88) + unit * (101 - 100), rel=1e-9)


def test_dca_invests_in_tranches():
    T = 2 + 21 * 3
    mk = market([100] * T, [100] * T)
    r = I.run(Q.DCA(w=1.0, n=3), mk, I.ExecConfig(**EX0))
    assert r.exp_max[0] == pytest.approx(1.0)
    assert r.fills[0] * r.years == pytest.approx(3)


SPECS = [
    E.Env3Spec("iid", n_days=600),
    E.Env3Spec("mr", n_days=600, f_vol=0.1, states=(E.State(x_hl=40, x_vol=0.15),)),
    E.Env3Spec(
        "mix",
        n_days=600,
        states=(E.State(x_hl=40, x_vol=0.15), E.State(mu=-0.2, vol=2.0, entry_jump=-0.2)),
        trans=((0.995, 0.005), (0.01, 0.99)),
        overlays=(E.Overlay("v", depth=0.3, overnight=True),),
        suspension=(1.0, 3),
        liquidity=1.0,
        delist=(0.1, 0.1),
    ),
]

POLICIES = [
    lambda: Q.Hold(1.0),
    lambda: Q.ConstMix(0.6, band=0.05),
    lambda: Q.DipBuy(ref="fair", vol_adj=True, invalidate=0.4),
    lambda: Q.DipBuy(size="prop", trend_gate=True),
    lambda: Q.Grid(s=0.03, N=4, grid_w=0.5, base_w=0.3, recenter="exit", invalidate=0.1),
    lambda: Q.Grid(s=0.03, N=4, exec="close", vol_scale=True),
    lambda: Q.Grid(recenter="ema", sell_s=0.06, max_units=6),
    lambda: Q.DevTarget(gate=True),
    lambda: Q.EstKelly(),
]


@pytest.mark.parametrize("spec", SPECS, ids=lambda s: s.name)
@pytest.mark.parametrize("k", range(len(POLICIES)))
def test_policies_identity_and_bounds(spec, k):
    mk = E.generate(spec, 5, 40)
    ex = I.ExecConfig(warmup=252)
    r = I.run(POLICIES[k](), mk, ex)
    assert np.allclose(r.wealth, ex.capital + r.realized + r.unrealized + r.interest, rtol=1e-9, atol=1e-5)
    assert np.all(r.exp_max <= 1.0 + 1e-6)  # no leverage
    assert np.all(r.wealth > 0)
    assert np.all(r.liquidation <= r.wealth + 1e-6)


class Probe:
    """Wraps a policy and records what it would decide; used to check causality."""

    def __init__(self, inner, stop):
        self.inner, self.stop, self.name = inner, stop, "probe"
        self.out = []

    def reset(self, mk, ex, P):
        self.inner.reset(mk, ex, P)

    def decide(self, t, ctx):
        o = self.inner.decide(t, ctx)
        if t <= self.stop and o is not None:
            m = None if o.market is None else np.nan_to_num(o.market).copy()
            lp = None if o.lim_px is None else np.nan_to_num(o.lim_px).copy()
            self.out.append((t, m, lp))
        return o


def _trunc(mk, T):
    return E.Market(
        open=mk.open[:, :T],
        close=mk.close[:, :T],
        sig_id=mk.sig_id[:, :T],
        tradable=mk.tradable[:, :T],
        spread_mult=mk.spread_mult[:, :T],
        delist_t=np.where(mk.delist_t < T, mk.delist_t, -1),
        rf_d=mk.rf_d,
        seed=mk.seed,
        spec_name=mk.spec_name,
        truth=None,
    )


@pytest.mark.parametrize("k", range(len(POLICIES)))
def test_prefix_invariance(k):
    """Decisions up to session t do not change when every price after t is removed."""
    mk = E.generate(SPECS[2], 3, 12, with_truth=False)
    ex = I.ExecConfig(warmup=252)
    a, b = Probe(POLICIES[k](), 450), Probe(POLICIES[k](), 450)
    I.run(a, mk, ex)
    I.run(b, _trunc(mk, 452), ex)
    assert len(a.out) == len(b.out)
    for (ta, ma, la), (tb, mb, lb) in zip(a.out, b.out, strict=True):
        assert ta == tb
        if ma is not None:
            np.testing.assert_allclose(ma, mb, rtol=1e-12, atol=1e-12)
        if la is not None:
            np.testing.assert_allclose(la, lb, rtol=1e-12, atol=1e-12)


def test_batch_invariance():
    """A path's result does not depend on the other paths in the batch."""
    mk = E.generate(SPECS[1], 3, 10, with_truth=False)
    ex = I.ExecConfig(warmup=252)
    full = I.run(Q.Grid(s=0.03, N=4, recenter="exit"), mk, ex)
    sub = E.Market(
        open=mk.open[3:4],
        close=mk.close[3:4],
        sig_id=mk.sig_id[3:4],
        tradable=mk.tradable[3:4],
        spread_mult=mk.spread_mult[3:4],
        delist_t=mk.delist_t[3:4],
        rf_d=mk.rf_d,
        seed=mk.seed,
        spec_name=mk.spec_name,
    )
    # the intraday bridge is drawn for the whole batch, so compare a close-executed policy
    f2 = I.run(Q.DevTarget(), mk, ex)
    s2 = I.run(Q.DevTarget(), sub, ex)
    assert f2.wealth[3] == pytest.approx(s2.wealth[0], rel=1e-12)
    assert np.isfinite(full.wealth).all()


def test_implementable_policies_never_see_truth():
    mk = E.generate(SPECS[1], 3, 5)

    class Spy(Q.DevTarget):
        def decide(self, t, ctx):
            assert ctx.truth is None
            return super().decide(t, ctx)

    I.run(Spy(), mk, I.ExecConfig(warmup=252))


def test_oracle_receives_truth_and_beats_bh_in_strong_mr():
    spec = E.Env3Spec("mr", n_days=252 + 1260, f_vol=0.1, states=(E.State(mu=0.04, x_hl=20, x_vol=0.25),))
    mk = E.generate(spec, 9, 200)
    ex = I.ExecConfig(warmup=252)
    o = I.run(Q.OracleKelly(), mk, ex).summary(ex.capital)
    b = I.run(Q.Hold(1.0), mk, ex).summary(ex.capital)
    assert o["log_growth"] > b["log_growth"]


def test_env_conventions():
    # discounted martingale: mean discounted terminal price = initial price
    spec = E.Env3Spec("m", n_days=253, states=(E.State(mu=0.0),))
    mk = E.generate(spec, 1, 20_000, with_truth=False)
    disc = mk.close[:, -1] * np.exp(-mk.rf_d * 252) / 100
    assert disc.mean() == pytest.approx(1.0, abs=0.006)
    # zero log drift: median terminal price = initial price
    spec = E.Env3Spec("z", n_days=253, states=(E.State(mu=0.18**2 / 2 - 0.02),))
    mk = E.generate(spec, 1, 20_000, with_truth=False)
    assert np.median(mk.close[:, -1]) == pytest.approx(100, rel=0.01)


def test_same_shock_counterfactual():
    a = E.Env3Spec("a", n_days=400, states=(E.State(x_hl=30, x_vol=0.2),))
    b = E.with_hl(a, None, "b")
    ma, mb = E.generate(a, 4, 3), E.generate(b, 4, 3)
    # fundamentals identical; only the deviation differs
    np.testing.assert_allclose(ma.truth.F, mb.truth.F, atol=1e-9)


def test_overnight_overlay_is_in_the_gap():
    ov = E.Overlay("v", depth=0.4, fall=1, recover=None, start=(0.5, 0.5), overnight=True)
    spec = E.Env3Spec("gap", n_days=400, f_vol=0.0001, overnight=0.5, overlays=(ov,))
    mk = E.generate(spec, 1, 2, with_truth=False)
    t0 = 200
    gap = np.log(mk.open[:, t0] / mk.close[:, t0 - 1])
    intra = np.log(mk.close[:, t0] / mk.open[:, t0])
    assert np.allclose(gap, -0.4, atol=1e-3) and np.allclose(intra, 0.0, atol=1e-3)
    spec2 = E.Env3Spec(
        "intra",
        n_days=400,
        f_vol=0.0001,
        overnight=0.5,
        overlays=(E.Overlay("v", depth=0.4, fall=1, recover=None, start=(0.5, 0.5)),),
    )
    mk2 = E.generate(spec2, 1, 2, with_truth=False)
    intra2 = np.log(mk2.close[:, t0] / mk2.open[:, t0])
    assert np.allclose(intra2, -0.4, atol=1e-3)


def test_every_wrapper_sends_orders_only_every_k_sessions():
    # inner policy would buy 1 share every session; wrapped with k=3 only decisions 0, 3, 6 send
    T = 2 + 9
    mk = market([100] * T, [100] * T)
    inner = Script({t: (1.0, None) for t in range(T)})
    inner.name = "buy1"
    r = I.run(Q.Every(inner, 3), mk, I.ExecConfig(**EX0))
    assert len(inner.seen) >= 9  # the inner policy still sees every session
    assert r.fills[0] * r.years == pytest.approx(3)


def test_cash_out_years_by_hand():
    T = 2 + 252
    mk = market([100] * T, [100] * T)
    full = I.run(Q.Hold(1.0), mk, I.ExecConfig(**EX0))
    cash = I.run(Q.Hold(0.0), mk, I.ExecConfig(**EX0))
    assert full.cash_out_years[0] == pytest.approx(1 / 252, abs=2 / 252)
    assert np.isnan(cash.cash_out_years[0])


def test_oracle_dev_reads_truth_and_ignores_no_reversion():
    spec = E.Env3Spec("iid", n_days=600)
    mk = E.generate(spec, 5, 4, with_truth=True)
    r = I.run(Q.OracleDev(), mk, I.ExecConfig(capital=10_000.0, warmup=252))
    # with no reversion (phi = 1) z = 0, so the target stays at w0 = 0.6 within the band
    assert np.all(np.abs(r.exp_mean - 0.6) < 0.08)


def test_catalog_states_are_all_visited():
    # every hidden state of every catalog market is in force for part of the evaluated sessions;
    # guards against a start in an absorbing state (an E3 spec bug found during exploration)
    from pts.portfolio.position import exp3 as X

    for name, spec in X.environments().items():
        if len(spec.states) < 2:
            continue
        mk = E.generate(spec, 7, 40, with_truth=True)
        st = mk.truth.state[:, 252:]
        for k in range(len(spec.states)):
            assert (st == k).mean() > 0.005, (name, k)
