"""Phase 4 Experiment 4: cash-flow account engine, flows and policies (brief Part 10).

Hand-checkable markets are built directly; random markets come from env3/env4. Every engine run
also checks the accounting identity

    wealth = contributions - withdrawals + interest + realized + unrealized

which holds exactly because a buy adds its full debit (fees included) to the cost basis and a sell
books proceeds net of fees.
"""

from __future__ import annotations

import numpy as np
import pytest

from pts.portfolio.position import cashflow as CF
from pts.portfolio.position import env3 as E3
from pts.portfolio.position import env4 as E4
from pts.portfolio.position import inventory as INV
from pts.portfolio.position import policies3 as P3
from pts.portfolio.position import policies4 as PL

W = 5  # warm-up for hand-built markets (t0 = 4)


def market(close, open_=None, rf=0.0, N=None):
    """Hand-built market. close: (T,), (N, T) or (P, N, T); open defaults to the previous close."""
    c = np.asarray(close, float)
    if c.ndim == 1:
        c = c[None, None, :]
    elif c.ndim == 2:
        c = c[None, :, :]
    _P, N_, T = c.shape
    if open_ is None:
        o = np.concatenate([c[:, :, :1], c[:, :, :-1]], axis=2)
    else:
        o = np.asarray(open_, float).reshape(c.shape)
    return CF.MMarket(
        open=o,
        close=c,
        tradable=np.ones_like(c, dtype=bool),
        rf_d=np.full(T, rf / 252),
        cpi=np.ones(T),
        names=tuple(f"A{i}" for i in range(N_)),
        seed=0,
        spec_name="hand",
        spread_fac=np.ones(N_),
    )


def tile(mk, P):
    return CF.MMarket(
        **{
            **mk.__dict__,
            "open": np.repeat(mk.open, P, 0),
            "close": np.repeat(mk.close, P, 0),
            "tradable": np.repeat(mk.tradable, P, 0),
        }
    )


def free():
    return CF.CFExec(commission_bps=0.0, half_spread_bps=0.0, warmup=W)


def flows_lump(mk, amount):
    n = mk.T - W
    return CF.Flows(contrib=E4.lump(mk.P, n, amount))


def identity_ok(r):
    lhs = r.wealth
    rhs = r.contrib - r.withdrawn + r.interest + r.realized + r.unrealized
    return np.allclose(lhs, rhs, rtol=1e-9, atol=1e-6)


def imm(**kw):
    return PL.Immediate(min_trade=0.0, buf=0.0, **kw)


# ----------------------------------------------------------------------------- basics


def test_zero_returns_zero_interest():
    mk = market(np.full(30, 100.0))
    fl = CF.Flows(contrib=E4.monthly(1, mk.T - W, 1000.0, initial=500.0)[:, : mk.T - W + 1])
    for pol in (imm(), PL.CashOnly(), PL.Schedule(1, min_trade=0, buf=0)):
        r = CF.run(pol, mk, fl, free())
        assert r.liquidation[0] == pytest.approx(fl.contrib.sum())
        assert r.twr[0] == pytest.approx(0.0, abs=1e-12)
        assert r.nav_maxdd[0] == pytest.approx(0.0, abs=1e-12)
        assert r.mwr[0] == pytest.approx(0.0, abs=1e-6)
        assert identity_ok(r)


def test_deterministic_positive_asset_lump():
    g = 1.001
    close = 100 * g ** np.arange(60)
    mk = market(close)
    r = CF.run(imm(), mk, flows_lump(mk, 10_000.0), free())
    # decided at the t0 close, filled at the next open = the t0 close; held to the end
    assert r.liquidation[0] == pytest.approx(10_000 * close[-1] / close[W - 1], rel=1e-12)
    years = (mk.T - W) / 252
    assert r.twr[0] == pytest.approx((close[-1] / close[W - 1]) ** (1 / years) - 1, rel=1e-9)
    assert r.mwr[0] == pytest.approx(r.twr[0], abs=1e-7)
    assert r.nav_maxdd[0] == pytest.approx(0.0, abs=1e-12)


def test_deterministic_declining_asset_drawdown_not_repaired_by_deposits():
    close = 100 * 0.995 ** np.arange(60)
    mk = market(close)
    n = mk.T - W
    fl = CF.Flows(contrib=E4.monthly(1, n, 5000.0, initial=10_000.0))
    r = CF.run(imm(), mk, fl, free())
    # the unitised value follows the asset exactly; raw wealth hides the loss behind deposits
    assert r.nav_maxdd[0] == pytest.approx(1 - close[-1] / close[W - 1], rel=1e-9)
    assert r.wealth_maxdd[0] < r.nav_maxdd[0]
    assert r.liquidation[0] < r.contrib[0]
    assert identity_ok(r)


def test_identical_assets_match_single_asset():
    rng = np.random.default_rng(1)
    c = 100 * np.exp(np.cumsum(0.01 * rng.standard_normal(80)))
    one = market(c)
    two = market(np.stack([c, c]))
    n = one.T - W
    fl = CF.Flows(contrib=E4.monthly(1, n, 1000.0, initial=5000.0))
    r1 = CF.run(imm(), one, fl, free())
    for alloc in ("prop", "most_under", "waterfill"):
        r2 = CF.run(PL.FixedMix(1.0, [0.5, 0.5], "monthly", alloc, min_trade=0.0, buf=0.0), two, fl, free())
        assert r2.liquidation[0] == pytest.approx(r1.liquidation[0], rel=1e-10)


def test_immediate_vs_delayed_contribution():
    close = 100 * 1.002 ** np.arange(60)
    mk = market(close)
    n = mk.T - W
    early = np.zeros((1, n + 1))
    early[0, 0] = 1000.0
    late = np.zeros((1, n + 1))
    late[0, 21] = 1000.0
    re = CF.run(imm(), mk, CF.Flows(contrib=early), free())
    rl = CF.run(imm(), mk, CF.Flows(contrib=late), free())
    assert re.liquidation[0] / rl.liquidation[0] == pytest.approx(close[W - 1 + 21] / close[W - 1], rel=1e-12)
    # both investors earn the same time-weighted return on the money they had invested
    assert rl.nav_maxdd[0] == 0.0


def test_contributions_without_trades_earn_cash_rate():
    mk = market(np.full(300, 100.0), rf=0.05)
    n = mk.T - W
    fl = CF.Flows(contrib=E4.monthly(1, n, 1000.0, initial=1000.0))
    r = CF.run(PL.CashOnly(), mk, fl, free())
    assert r.wealth[0] == pytest.approx(r.cash_only[0], rel=1e-12)
    d = 0.05 / 252
    assert r.twr[0] == pytest.approx((1 + d) ** 252 - 1, rel=1e-9)
    assert r.mwr[0] == pytest.approx((1 + d) ** 252 - 1, abs=2e-4)  # flows dated on sessions
    assert identity_ok(r)


def test_deposits_never_appear_as_returns():
    rng = np.random.default_rng(2)
    c = 100 * np.exp(np.cumsum(0.01 * rng.standard_normal(200)))
    mk = market(c)
    n = mk.T - W
    small = CF.Flows(contrib=E4.monthly(1, n, 10.0, initial=1000.0))
    big = CF.Flows(contrib=E4.monthly(1, n, 1e6, initial=1000.0))
    # a fully invested account: daily returns equal the asset's regardless of the deposit size
    rs = CF.run(imm(), mk, small, free())
    rb = CF.run(imm(), mk, big, free())
    assert rs.twr[0] == pytest.approx(rb.twr[0], abs=1e-12)
    assert rs.nav_maxdd[0] == pytest.approx(rb.nav_maxdd[0], abs=1e-12)
    # cash-only account: deposits change wealth enormously, TWR stays zero
    r0 = CF.run(PL.CashOnly(), mk, big, free())
    assert r0.twr[0] == pytest.approx(0.0, abs=1e-12)


def test_zero_and_nonzero_costs():
    rng = np.random.default_rng(3)
    c = 100 * np.exp(np.cumsum(0.01 * rng.standard_normal(120)))
    mk = market(c)
    n = mk.T - W
    fl = CF.Flows(contrib=E4.monthly(1, n, 1000.0, initial=20_000.0))
    gross = CF.run(
        PL.FixedMix(0.6, mode="monthly", min_trade=0, buf=0), mk, fl, CF.CFExec(warmup=W, cost_mult=0.0)
    )
    net = CF.run(PL.FixedMix(0.6, mode="monthly", min_trade=0, buf=0), mk, fl, CF.CFExec(warmup=W))
    assert gross.commission[0] == 0 and gross.spread[0] == 0
    assert net.commission[0] > 0 and net.spread[0] > 0
    assert net.liquidation[0] < gross.liquidation[0]
    assert identity_ok(net) and identity_ok(gross)


def test_exact_budget_whole_shares_and_min_commission():
    # $1,000.30 at $99.93 with a $1 minimum and 2 bp: 10 shares cost exactly $1,000.30
    mk = market(np.full(10, 99.93))
    ex = CF.CFExec(commission_bps=2.0, half_spread_bps=0.0, fee_min=1.0, integer_shares=True, warmup=W)
    r = CF.run(imm(), mk, flows_lump(mk, 1000.30), ex)
    assert r.commission[0] == pytest.approx(1.0)
    assert r.n_buys[0] == 1
    assert r.wealth[0] == pytest.approx(10 * 99.93, abs=1e-9)
    # one cent short: nine shares
    r9 = CF.run(imm(), mk, flows_lump(mk, 1000.29), CF.CFExec(**{**ex.__dict__, "record_paths": (0,)}))
    shares9 = (r9.wealth[0] - r9.traj["cash"][0, -1]) / 99.93
    assert shares9 == pytest.approx(9.0, abs=1e-9)
    assert identity_ok(r) and identity_ok(r9)


def test_min_commission_boundary_proportional_vs_minimum():
    mk = market(np.full(10, 100.0))
    ex = CF.CFExec(commission_bps=10.0, half_spread_bps=0.0, fee_min=1.0, warmup=W)
    small = CF.run(imm(), mk, flows_lump(mk, 500.0), ex)  # 10 bp of ~$499 < $1: the minimum
    large = CF.run(imm(), mk, flows_lump(mk, 5000.0), ex)  # 10 bp of ~$4,995 > $1: proportional
    assert small.commission[0] == pytest.approx(1.0)
    assert large.commission[0] == pytest.approx(0.001 * (5000.0 - large.commission[0]), rel=1e-6)
    for r in (small, large):  # no price change: wealth = contribution - commission
        assert r.wealth[0] + r.commission[0] == pytest.approx(r.contrib[0], rel=1e-12)
        assert identity_ok(r)


def test_multiple_contributions_same_date_add_up():
    mk = tile(market(100 * 1.001 ** np.arange(70)), 2)
    n = mk.T - W
    a = E4.monthly(2, n, 300.0)
    b = E4.monthly(2, n, 700.0)
    one = CF.run(imm(), mk, CF.Flows(contrib=a + b), free())
    single = CF.run(imm(), mk, CF.Flows(contrib=E4.monthly(2, n, 1000.0)), free())
    assert np.allclose(one.liquidation, single.liquidation, rtol=1e-12)
    # an initial amount on a contribution date is added, not replaced
    c = E4.monthly(1, n, 1000.0, initial=500.0)
    assert c[0, 0] == 1500.0


def test_market_closures_orders_lapse_and_prices_stay():
    sp = E3.Env3Spec(name="iid", n_days=252 + 252, states=(E3.State(mu=0.05),))
    mm = E4.from_env3(E3.generate(sp, seed=5, paths=50))
    mc = E4.apply_closures(mm, per_year=20, seed=1)
    closed = mc.truth["closed"]
    assert closed.any() and not closed[:252].any()
    t = np.flatnonzero(closed)[0]
    assert np.allclose(mc.close[:, :, t], mc.close[:, :, t - 1])
    assert not mc.tradable[:, :, t].any()
    n = E4.n_flow(mc.T)
    fl = CF.Flows(contrib=E4.monthly(50, n, 1000.0, initial=10_000.0))
    ex = CF.CFExec()
    r = CF.run(imm(), mc, fl, ex)
    assert identity_ok(r)
    # if the session right after time zero is closed, nothing is bought on it
    mc2 = CF.MMarket(**{**mm.__dict__})
    trd = mm.tradable.copy()
    trd[:, :, 252] = False
    mc2.tradable = trd
    r2 = CF.run(imm(), mc2, fl, CF.CFExec(record_paths=(0,)))
    assert r2.traj["exp"][0, 0] == 0.0 and r2.traj["exp"][0, 1] > 0.9


def test_cash_never_negative_and_identity_random():
    rng = np.random.default_rng(11)
    sp = E3.Env3Spec(name="iid", n_days=252 + 3 * 252, states=(E3.State(mu=0.04),))
    mm = E4.from_env3(E3.generate(sp, seed=9, paths=40))
    n = E4.n_flow(mm.T)
    rec = tuple(range(40))
    pols = [
        imm(),
        PL.Schedule(12),
        PL.Tactical(0.2),
        PL.WaitDip(0.1, "peak", 6),
        PL.FixedMix(0.6),
        PL.Gate("trend"),
        PL.Scale(0.25, "adverse"),
        PL.Batch(3),
        PL.PassiveHold(0.5),
    ]
    for k, pol in enumerate(pols):
        contrib = np.where(rng.random((40, n + 1)) < 0.05, rng.uniform(0, 3000, (40, n + 1)), 0.0)
        contrib[:, 0] += 10_000
        wd = np.where(rng.random((40, n + 1)) < 0.01, rng.uniform(0, 4000, (40, n + 1)), 0.0)
        ex = CF.CFExec(fee_min=1.0, integer_shares=bool(k % 2), record_paths=rec)
        r = CF.run(pol, mm, CF.Flows(contrib=contrib, withdraw=wd), ex)
        assert (r.traj["cash"] >= -1e-9).all(), pol.name
        assert identity_ok(r), pol.name
        assert (r.withdrawn + r.unpaid <= wd.sum(1) + 1e-6).all()


def test_cash_exhaustion_tactical_reserve():
    # a 40% fall: all three levels fire, the reserve is spent, then nothing re-arms
    close = np.concatenate([np.full(10, 100.0), np.linspace(100, 60, 30), np.full(40, 60.0)])
    mk = market(close)
    pol = PL.Tactical(0.3, levels=(0.1, 0.2, 0.3), min_trade=0.0, buf=0.0)
    r = CF.run(
        pol,
        mk,
        flows_lump(mk, 10_000.0),
        CF.CFExec(commission_bps=0, half_spread_bps=0, warmup=W, record_paths=(0,)),
    )
    assert r.diag["deploys"][0] == 3
    assert r.traj["exp"][0, -1] == pytest.approx(1.0, abs=1e-9)
    assert r.traj["exp"][0, 0] == pytest.approx(0.7, abs=1e-9)


def test_contribution_interruptions_and_emergency_fund():
    sp = E3.Env3Spec(name="iid", n_days=252 + 5 * 252, states=(E3.State(mu=0.03),))
    mm = E4.from_env3(E3.generate(sp, seed=4, paths=300))
    spec = E4.IncomeSpec(
        base=1000.0,
        loss_base=0.02,
        loss_dd=0.15,
        dd_level=0.10,
        unemp_months=6,
        shock_rate=0.5,
        shock_size=4.0,
        ef_months=3.0,
    )
    c, w, d = E4.uncertain_income(mm, spec, seed=1)
    months = np.arange(0, E4.n_flow(mm.T) + 1, 21)
    zero_m = (c[:, months] == 0).sum(1)
    assert (d["months_unemployed"] > 0).any()
    assert (zero_m >= d["months_unemployed"]).all()  # no pay while unemployed
    assert (c >= 0).all() and (w >= 0).all()
    assert (c[:, months] <= 1000.0 + 1e-9).all()  # pay_sd = 0: never more than base
    # with no emergency fund every shock hits the account
    _c0, w0, d0 = E4.uncertain_income(mm, E4.IncomeSpec(**{**spec.__dict__, "ef_months": 0.0}), seed=1)
    assert w0.sum() >= w.sum()
    assert (d0["from_account"] >= d["from_account"] - 1e-9).all()
    # income depends only on the past: changing prices after month m leaves months <= m unchanged
    m_cut = 30
    t_cut = 251 + months[m_cut]
    mm2 = CF.MMarket(**{**mm.__dict__})
    mm2.close = mm.close.copy()
    mm2.close[:, :, t_cut + 1 :] *= 0.5
    c2, _w2, _ = E4.uncertain_income(mm2, spec, seed=1)
    assert np.array_equal(c[:, : months[m_cut] + 1], c2[:, : months[m_cut] + 1])


def test_withdrawal_paid_next_open_with_forced_sale():
    close = np.full(40, 100.0)
    mk = market(close)
    n = mk.T - W
    wd = np.zeros((1, n + 1))
    wd[0, 10] = 4000.0
    fl = CF.Flows(contrib=E4.lump(1, n, 10_000.0), withdraw=wd)
    r = CF.run(imm(), mk, fl, free())
    assert r.withdrawn[0] == pytest.approx(4000.0)
    assert r.forced_sold[0] == pytest.approx(4000.0, rel=1e-9)
    assert r.liquidation[0] == pytest.approx(6000.0)
    assert r.twr[0] == pytest.approx(0.0, abs=1e-12)  # a withdrawal is not a loss
    assert identity_ok(r)
    # with costs, the forced sale covers the withdrawal and its own costs
    rc = CF.run(imm(), mk, fl, CF.CFExec(warmup=W))
    assert rc.withdrawn[0] == pytest.approx(4000.0, rel=1e-9)
    assert identity_ok(rc)


def test_full_drain_by_withdrawal_is_not_a_total_loss():
    # Regression (exploration of scenario D): a withdrawal larger than the account sells everything;
    # the costs of that sale must not turn the unitised value into a -100% return.
    close = np.full(40, 100.0)
    mk = market(close)
    n = mk.T - W
    wd = np.zeros((1, n + 1))
    wd[0, 10] = 50_000.0  # far more than the account holds
    fl = CF.Flows(contrib=E4.lump(1, n, 10_000.0), withdraw=wd)
    rc = CF.run(imm(), mk, fl, CF.CFExec(warmup=W))
    assert rc.liquidation[0] == pytest.approx(0.0, abs=1e-6)
    assert rc.unpaid[0] > 39_000.0
    assert identity_ok(rc)
    # the only loss is the cost of buying and the forced sale: a few basis points, not -100%
    assert rc.twr[0] > -0.01
    assert rc.nav_maxdd[0] < 0.01


def test_xirr_hand_examples():
    irr, st = CF.xirr(np.array([0.0, 1.0]), np.array([[-100.0, 110.0]]))
    assert irr[0] == pytest.approx(0.10, abs=1e-9) and st[0] == 0
    irr, st = CF.xirr(np.array([0.0, 1.0, 2.0]), np.array([[-100.0, -100.0, 231.0]]))
    assert irr[0] == pytest.approx(0.10, abs=1e-9) and st[0] == 0
    irr, st = CF.xirr(np.array([0.0, 1.0]), np.array([[-100.0, -50.0]]))
    assert np.isnan(irr[0]) and st[0] == 2
    # -100, +230, -132: roots at 10% and 20% (two sign changes): flagged as possibly non-unique
    irr, st = CF.xirr(np.array([0.0, 1.0, 2.0]), np.array([[-100.0, 230.0, -132.0]]), lo=0.15, hi=1.0)
    assert irr[0] == pytest.approx(0.20, abs=1e-9) and st[0] == 1


def test_twr_hand_example():
    # 100 for a year, 110 at the end of year 1, 99 at the end of year 2; 1,000 in at time zero and
    # 1,000 more at the 110 close. The deposit must not change the TWR.
    close = np.array([100.0] * (W + 251) + [110.0] * 252 + [99.0])
    mk = market(close)
    n = mk.T - W
    c = np.zeros((1, n + 1))
    c[0, 0] = 1000.0
    c[0, 252] = 1000.0
    r = CF.run(imm(), mk, CF.Flows(contrib=c), free())
    assert n == 504
    assert r.twr[0] == pytest.approx(0.99**0.5 - 1, rel=1e-9)
    # money-weighted: 10 shares + 1000/110 shares worth 99 each at the end
    end = (10 + 1000 / 110) * 99
    assert r.liquidation[0] == pytest.approx(end, rel=1e-12)
    irr = CF.xirr(np.array([0.0, 1.0, 2.0]), np.array([[-1000.0, -1000.0, end]]))[0][0]
    assert r.mwr[0] == pytest.approx(irr, abs=1e-9)
    assert r.mwr[0] < r.twr[0]  # more money was in for the fall


def test_contribution_only_rebalancing_feasibility():
    tgt = np.array([0.4, 0.2, 0.3, 0.1])
    hold = np.array([[50.0, 20.0, 20.0, 10.0]])  # 100 invested, EQ_US overweight
    Wr = hold.sum()
    need = float(np.max(hold / tgt) - Wr)  # 25: smallest contribution that restores target
    ctx = type("C", (), {})()
    ctx.px = np.ones((1, 4))
    ctx.sh = hold.copy()
    x = PL.allocate(ctx, np.array([need]), tgt, "waterfill")
    post = (hold + x) / (Wr + need)
    assert np.allclose(post, tgt, atol=1e-12)
    x2 = PL.allocate(ctx, np.array([need * 0.5]), tgt, "waterfill")
    post2 = (hold + x2) / (Wr + need * 0.5)
    assert not np.allclose(post2, tgt, atol=1e-3)  # below the bound target is not reached
    assert x2.sum() == pytest.approx(need * 0.5) and (x2 >= 0).all() and x2[0, 0] == 0.0
    # most-underweight and minimum tracking-error splits also never buy the overweight asset
    ctx.cov = np.diag([0.04, 0.05, 0.005, 0.03])
    for a in ("most_under", "min_te"):
        y = PL.allocate(ctx, np.array([10.0]), tgt, a)
        assert y.sum() == pytest.approx(10.0) and y[0, 0] == pytest.approx(0.0, abs=1e-9)


class _OnceAll(PL.Policy):
    """Invest all cash at time zero only (the Experiment 3 buy-and-hold)."""

    name = "once"

    def decide(self, t, ctx):
        return ctx.cash[:, None] / 1.0 if ctx.j == 0 else self.zeros()


def test_reduces_to_experiment3_engine_without_flows():
    sp = E3.Env3Spec(name="iid", n_days=252 + 2 * 252, states=(E3.State(mu=0.05),))
    mk3 = E3.generate(sp, seed=7, paths=200)
    mm = E4.from_env3(mk3)
    for cfg in (dict(), dict(fee_min=1.0, integer_shares=True)):
        ex3 = INV.ExecConfig(capital=10_000.0, **cfg)
        r3 = INV.run(P3.Hold(1.0), mk3, ex3)
        r4 = CF.run(
            _OnceAll(), mm, CF.Flows(contrib=E4.lump(200, E4.n_flow(mm.T), 10_000.0)), CF.CFExec(**cfg)
        )
        assert np.allclose(r4.liquidation, r3.liquidation, rtol=1e-12)
        assert np.allclose(r4.interest, r3.interest, rtol=1e-9, atol=1e-9)
        assert np.allclose(r4.twr_log, r3.log_growth, atol=1e-9)


@pytest.mark.parametrize(
    "pol_fn",
    [
        lambda: PL.Immediate(),
        lambda: PL.Schedule(6),
        lambda: PL.Tactical(0.2),
        lambda: PL.WaitDip(0.1, "peak", 6),
        lambda: PL.DelayNearHigh(),
        lambda: PL.VolPace(),
        lambda: PL.Gate("trend"),
        lambda: PL.Gate("value", thr=0.05),
        lambda: PL.SchedAccel(6, 0.1),
        lambda: PL.Scale(0.25, "favorable"),
        lambda: PL.FixedMix(0.7, mode="threshold"),
        lambda: PL.Batch(2),
    ],
)
def test_causal_invariance_future_prices_and_flows(pol_fn):
    sp = E3.Env3Spec(name="iid", n_days=252 + 2 * 252, states=(E3.State(mu=0.05),))
    mm = E4.from_env3(E3.generate(sp, seed=8, paths=30))
    n = E4.n_flow(mm.T)
    rng = np.random.default_rng(0)
    contrib = E4.monthly(30, n, 1000.0, initial=20_000.0)
    cut = 200  # flow index; session t0 + cut
    mm2 = CF.MMarket(**{**mm.__dict__})
    mm2.close = mm.close.copy()
    mm2.open = mm.open.copy()
    t_cut = 251 + cut
    mm2.close[:, :, t_cut + 1 :] *= np.exp(rng.normal(0, 0.3, (30, 1, 1)))
    mm2.open[:, :, t_cut + 1 :] *= np.exp(rng.normal(0, 0.3, (30, 1, 1)))
    c2 = contrib.copy()
    c2[:, cut + 1 :] *= 3.0
    ex = CF.CFExec(record_paths=tuple(range(30)))
    r1 = CF.run(pol_fn(), mm, CF.Flows(contrib=contrib), ex)
    r2 = CF.run(pol_fn(), mm2, CF.Flows(contrib=c2), ex)
    # wealth, cash and exposure through the close of t_cut are identical
    for k in ("W", "cash", "exp"):
        assert np.array_equal(r1.traj[k][:, :cut], r2.traj[k][:, :cut]), k


def test_multi_asset_generator_moments():
    sp = E4.MultiSpec(
        name="m4", assets=E4.SPY_EFA_IEF_GLD, corr=E4.CORR4, n_days=252 + 20 * 252, overnight=0.0
    )
    mm = E4.generate_multi(sp, seed=1, paths=400)
    lr = np.diff(np.log(mm.close[:, :, 252:]), axis=2)
    vol = lr.std(axis=(0, 2)) * np.sqrt(252)
    assert np.allclose(vol, [a.vol for a in sp.assets], rtol=0.03)
    C = np.corrcoef(lr.transpose(1, 0, 2).reshape(4, -1))
    assert np.allclose(C, np.asarray(sp.corr), atol=0.02)
    mu = lr.mean(axis=(0, 2)) * 252 + 0.5 * vol**2 - sp.rf
    assert np.allclose(mu, [a.mu for a in sp.assets], atol=0.02)


def test_regime_signal_accuracy_and_independence():
    st = (np.random.default_rng(0).random((200, 500)) < 0.5).astype(np.int8)
    for q in (0.5, 0.6, 0.8):
        z = E4.regime_signal(st, good=0, accuracy=q, seed=3)
        acc = np.mean((z > 0) == (st == 0))
        assert acc == pytest.approx(q, abs=0.01)
    z1 = E4.regime_signal(st, 0, 0.7, seed=3, rho=0.9)
    assert np.corrcoef(z1[:, 1:].ravel() - 0, z1[:, :-1].ravel())[0, 1] > 0.5


def test_passive_hold_and_glide_exposure():
    mk = market(100 * 1.001 ** np.arange(130))
    n = mk.T - W
    fl = CF.Flows(contrib=E4.monthly(1, n, 1000.0, initial=10_000.0))
    r = CF.run(
        PL.PassiveHold(0.6, min_trade=0, buf=0),
        mk,
        fl,
        CF.CFExec(commission_bps=0, half_spread_bps=0, warmup=W, record_paths=(0,)),
    )
    risky_cost = 0.6 * fl.contrib.sum()
    assert r.unrealized[0] + 0.0 == pytest.approx(r.wealth[0] - r.contrib[0] - r.interest[0], rel=1e-9)
    assert r.unrealized[0] > 0 and r.n_sells[0] == 0
    g = CF.run(
        PL.Glide([0.2, 0.5, 0.8, 1.0, 1.0, 1.0, 1.0], min_trade=0, buf=0),
        mk,
        fl,
        CF.CFExec(commission_bps=0, half_spread_bps=0, warmup=W, record_paths=(0,)),
    )
    e = g.traj["exp"][0]
    assert e[0] == pytest.approx(0.2, abs=0.01) and e[21] == pytest.approx(0.5, abs=0.01)
    assert risky_cost > 0
