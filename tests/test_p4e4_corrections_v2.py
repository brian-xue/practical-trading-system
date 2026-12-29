"""Phase 4 Experiment 4, correction round of 2026-12-28 (review of 897ea36): permanent regressions.

Each test names the defect it guards against. See docs/phase4/exp4/CORRECTIONS_V2.md.
"""

from __future__ import annotations

from unittest.mock import patch

import numpy as np
import pytest

from pts.portfolio.position import cashflow as CF
from pts.portfolio.position import env3 as E3
from pts.portfolio.position import exp4 as X
from pts.portfolio.position import policies4 as PL

W = 5  # warm-up of hand-built markets (t0 = 4)


def market(close, open_=None, rf_ann=0.0, P=1):
    """close (T,) or (N, T); open defaults to the previous close. rf_ann compounds to exactly
    rf_ann over 252 sessions."""
    c = np.asarray(close, float)
    if c.ndim == 1:
        c = c[None, :]
    c = np.repeat(c[None, :, :], P, 0)
    o = np.concatenate([c[:, :, :1], c[:, :, :-1]], axis=2) if open_ is None else open_
    T = c.shape[-1]
    return CF.MMarket(
        open=o,
        close=c,
        tradable=np.ones_like(c, dtype=bool),
        rf_d=np.full(T, (1 + rf_ann) ** (1 / 252) - 1),
        cpi=np.ones(T),
        names=tuple(f"A{i}" for i in range(c.shape[1])),
        seed=0,
        spec_name="hand",
        spread_fac=np.ones(c.shape[1]),
    )


def ex(fee_min=0.0, whole=False, bps=0.0, hs=0.0, rec=False):
    return CF.CFExec(
        commission_bps=bps,
        half_spread_bps=hs,
        fee_min=fee_min,
        integer_shares=whole,
        warmup=W,
        record_paths=(0,) if rec else (),
    )


def flows(mk, lump=0.0, holdings=0.0, req=None, extra=None, weights=None):
    n = mk.T - W
    c = np.zeros((mk.P, n + 1))
    w = np.zeros((mk.P, n + 1))
    c[:, 0] = lump
    for j, v in (extra or {}).items():
        c[:, j] += v
    for j, v in (req or {}).items():
        w[:, j] += v
    return CF.Flows(contrib=c, withdraw=w, holdings0=holdings, weights0=weights)


def identity_ok(r):
    rhs = r.contrib - r.withdrawn + r.interest + r.realized + r.unrealized
    return np.allclose(r.wealth, rhs, rtol=1e-9, atol=1e-6)


# ----------------------------------------------------------------------------- Part 1: EMG timing


def test_glide_matches_flat_price_twelve_installment_schedule_every_session():
    """P0: v1 calibrated the glide on the exposure at the close before the month's orders, so on
    flat prices it sat at 0% in the schedule's first month (8.33 pp lower over the year). On the
    post-fill basis the glide holds the schedule's exposure in every session."""
    mk = market(np.full(W + 252, 100.0))
    fl = flows(mk, lump=12_000.0)
    x = CF.run(PL.Schedule(12, min_trade=0, buf=0), mk, fl, ex(rec=True))
    assert x.monthly_exp_post.shape == (1, 12)
    assert np.allclose(x.monthly_exp_post[0], np.arange(1, 13) / 12, atol=1e-12)
    g = CF.run(PL.Glide(x.monthly_exp_post[0], min_trade=0, buf=0), mk, fl, ex(rec=True))
    assert np.allclose(x.traj["exp"][0], g.traj["exp"][0], atol=1e-12)
    assert x.exp_mean[0] == pytest.approx(g.exp_mean[0], abs=1e-12)
    assert x.liquidation[0] == pytest.approx(g.liquidation[0], abs=1e-6)
    # the v1 basis (kept only for reproduction) is one month behind
    v1 = CF.run(PL.Glide(x.monthly_exp[0], min_trade=0, buf=0), mk, fl, ex(rec=True))
    assert v1.traj["exp"][0, 0] == 0.0
    assert 100 * (x.exp_mean - v1.exp_mean)[0] == pytest.approx(100 / 12, abs=1e-9)


def test_glide_matches_flat_price_with_costs_close_to_schedule():
    # with spread and commission the two still hold the same share after each month's fill
    mk = market(np.full(W + 252, 100.0))
    fl = flows(mk, lump=12_000.0)
    e = ex(bps=2.0, hs=3.0)
    x = CF.run(PL.Schedule(12, min_trade=0, buf=0), mk, fl, e)
    g = CF.run(PL.Glide(x.monthly_exp_post[0], min_trade=0, buf=0), mk, fl, e)
    assert abs(x.exp_mean[0] - g.exp_mean[0]) < 2e-4


def test_calibrate_post_fill_matches_mean_exposure_on_random_paths():
    """Calibrated on independent paths, the glide's realised mean exposure is within a fraction
    of a point of the schedule's (v1: about 1.7 points short for the 12-month schedule)."""
    fac = lambda: PL.Schedule(12)  # noqa: E731
    fl = X.flows_lump(100_000.0)
    w, parts = X.calibrate("A1_iid_pos", 2, fl, fac, 7, 400, k_cal=2)
    assert len(w) == 24 and len(parts) == 2
    w_v1, _ = X.calibrate("A1_iid_pos", 2, fl, fac, 7, 400, k_cal=2, basis="pre_trade")
    assert len(w_v1) == 25 and w_v1[0] == 0.0
    pols = {"x": fac, "g": lambda: PL.Glide(w), "g1": lambda: PL.Glide(w_v1)}
    res = X.run_cell("A1_iid_pos", 2, fl, pols, 99, 400)
    ex_x = res["x"].a["exp_mean"].mean()
    assert abs(res["g"].a["exp_mean"].mean() - ex_x) < 0.003
    assert ex_x - res["g1"].a["exp_mean"].mean() > 0.01
    with pytest.raises(ValueError):
        X.calibrate("A1_iid_pos", 2, fl, fac, 7, 40, basis="other")


# ----------------------------------------------------------------------------- Part 2: withdrawals


def test_withdrawal_whole_shares_rounds_the_sale_up():
    """P0 case A: ten $100 shares, $50 requested, whole shares, no fee. v1 floored 0.5 share to 0
    and never paid. Now one share is sold, $50 paid, $50 stays as cash."""
    mk = market(np.full(W + 252, 100.0))
    r = CF.run(PL.CashOnly(), mk, flows(mk, holdings=1_000.0, req={0: 50.0}), ex(whole=True))
    assert r.withdrawn[0] == pytest.approx(50.0) and r.unpaid[0] == 0.0
    assert r.forced_sold[0] == pytest.approx(100.0) and r.n_withdraw_sales[0] == 1
    assert r.wealth[0] == pytest.approx(950.0)
    assert identity_ok(r)


def test_withdrawal_minimum_commission_is_part_of_the_sale():
    """P0 case B: fractional shares, $1 minimum commission. v1 paid $49, then sold $1 for a $1 fee
    every session for a year ($301 sold, $252 fees). Now one $51 sale pays the $50 in full."""
    mk = market(np.full(W + 252, 100.0))
    r = CF.run(PL.CashOnly(), mk, flows(mk, holdings=1_000.0, req={0: 50.0}), ex(fee_min=1.0))
    assert r.withdrawn[0] == pytest.approx(50.0) and r.unpaid[0] == 0.0
    assert r.forced_sold[0] == pytest.approx(51.0) and r.commission[0] == pytest.approx(1.0)
    assert r.n_withdraw_sales[0] == 1
    assert r.wealth[0] == pytest.approx(949.0)
    assert identity_ok(r)


@pytest.mark.parametrize(
    "bps,fmin,whole", [(10.0, 0.0, False), (10.0, 5.0, False), (10.0, 5.0, True), (0.0, 0.0, True)]
)
def test_withdrawal_proportional_and_minimum_costs_pay_in_full(bps, fmin, whole):
    mk = market(np.full(W + 60, 37.3))
    fl = flows(mk, holdings=10_000.0, req={3: 1_234.56})
    r = CF.run(PL.CashOnly(), mk, fl, ex(fee_min=fmin, whole=whole, bps=bps, hs=2.0))
    assert r.withdrawn[0] == pytest.approx(1_234.56, abs=1e-9) and r.unpaid[0] == 0.0
    assert r.n_withdraw_sales[0] == 1
    # flat prices, no interest: what is left is the holding less the payment and the sale's costs
    assert r.wealth[0] == pytest.approx(10_000.0 - 1_234.56 - r.commission[0] - r.spread[0], abs=1e-6)
    if whole:  # rounded up to whole shares: the cash left over is less than one share
        assert r.forced_sold[0] - 1_234.56 < 37.3 + fmin + 1.0
    assert identity_ok(r)


def test_withdrawal_multi_asset_closed_asset_and_pending_across_sessions():
    close = np.full((2, W + 40), 50.0)
    mk = market(close)
    mk.tradable[:, 1, W] = False  # asset 1 closed at the paying open (session t0 + 1)
    fl = flows(mk, holdings=2_000.0, req={0: 500.0}, weights=np.array([0.5, 0.5]))
    r = CF.run(PL.CashOnly(), mk, fl, ex())
    assert r.withdrawn[0] == pytest.approx(500.0)  # pass 2 took it all from asset 0
    assert r.n_withdraw_sales[0] == 1
    assert identity_ok(r)
    # both closed for three sessions: the request waits, then is paid when they reopen
    mk2 = market(close)
    mk2.tradable[:, :, W : W + 3] = False  # sessions j = 1, 2, 3
    fl2 = flows(mk2, holdings=2_000.0, req={0: 500.0}, weights=np.array([0.5, 0.5]))
    r2 = CF.run(PL.CashOnly(), mk2, fl2, ex(rec=True))
    assert r2.withdrawn[0] == pytest.approx(500.0) and r2.unpaid[0] == 0.0
    assert r2.traj["W"][0, 2] == pytest.approx(2_000.0) and r2.traj["W"][0, 3] == pytest.approx(1_500.0)
    assert identity_ok(r2)


def test_withdrawal_larger_than_account_then_contributions_pay_the_rest():
    mk = market(np.full(W + 80, 100.0))
    fl = flows(mk, holdings=1_000.0, req={0: 1_500.0}, extra={21: 300.0, 42: 300.0})
    r = CF.run(PL.CashOnly(), mk, fl, ex(fee_min=1.0))
    # everything sold once ($1 fee); 999 paid; the 501 left is paid from the two deposits
    assert r.n_withdraw_sales[0] == 1 and r.commission[0] == pytest.approx(1.0)
    assert r.withdrawn[0] == pytest.approx(1_500.0) and r.unpaid[0] == 0.0
    assert r.wealth[0] == pytest.approx(99.0)
    assert identity_ok(r)


def test_no_sale_when_net_proceeds_would_be_zero():
    # $0.80 of stock left, $1 minimum fee: a sale would raise nothing, so none is ever placed
    mk = market(np.full(W + 252, 100.0))
    fl = flows(mk, holdings=0.8, req={0: 10.0})
    r = CF.run(PL.CashOnly(), mk, fl, ex(fee_min=1.0))
    assert r.n_withdraw_sales[0] == 0 and r.commission[0] == 0.0
    assert r.withdrawn[0] == 0.0 and r.unpaid[0] == pytest.approx(10.0)
    assert identity_ok(r)


def test_withdrawals_random_property():
    """Random multi-asset paths, random requests, whole or fractional shares, minimum fees and
    closures: cash never negative, accounting identity, requests = paid + unpaid, every forced
    sale raises more than its fee, and at most a few sales per request."""
    rng = np.random.default_rng(20261228)
    for case in range(30):
        N = int(rng.integers(1, 4))
        T = W + 120
        P = 8
        rets = rng.normal(0.0003, 0.015, (P, N, T))
        close = 50 * np.exp(np.cumsum(rets, axis=2))
        prev = np.concatenate([close[:, :, :1], close[:, :, :-1]], axis=2)
        o = prev * np.exp(rng.normal(0, 0.003, (P, N, T)))
        mk = CF.MMarket(
            open=o,
            close=close,
            tradable=rng.random((P, N, T)) > 0.05,
            rf_d=np.full(T, 0.0001),
            cpi=np.ones(T),
            names=tuple(f"A{i}" for i in range(N)),
            seed=case,
            spec_name="rand",
            spread_fac=np.ones(N),
        )
        n = T - W
        c = np.zeros((P, n + 1))
        c[:, 0] = rng.uniform(500, 20_000, P)
        c[:, 21::21] = rng.uniform(0, 800, (P, len(range(21, n + 1, 21))))
        w = np.where(rng.random((P, n + 1)) < 0.03, rng.uniform(10, 6_000, (P, n + 1)), 0.0)
        fl = CF.Flows(contrib=c, withdraw=w)
        e = CF.CFExec(
            commission_bps=float(rng.choice([0.0, 2.0, 25.0])),
            half_spread_bps=float(rng.choice([0.0, 3.0])),
            fee_min=float(rng.choice([0.0, 1.0, 5.0])),
            integer_shares=bool(rng.random() < 0.5),
            warmup=W,
        )
        pol = PL.Immediate(min_trade=0.0) if case % 2 else PL.Schedule(3)
        r = CF.run(pol, mk, fl, e)
        assert identity_ok(r), case
        assert np.all(r.wealth >= -1e-9)
        # what was requested before the final session is either paid or still pending
        req = w[:, :n].sum(1)
        assert np.allclose(r.withdrawn + r.unpaid, req + w[:, n], atol=1e-6), case
        # every forced sale raised more than its fee (no sale that only pays commission)
        assert np.all(r.n_withdraw_sales * e.fee_min <= r.forced_sold + 1e-9), case
        n_req = (w > 0).sum(1)
        # at most N pro-rata sales plus N remainder sales per paying session, and never a sale
        # every session for one tiny remainder
        assert np.all(r.n_withdraw_sales <= 2 * N * np.maximum(n_req, 1) + 2 * N * 3), case


# ----------------------------------------------------------------------------- Part 3: TWR / MWR


def test_twr_withdrawal_at_open_is_a_subperiod_break():
    """P1: $1,000 invested, $500 withdrawn at the open, the rest up 10% that day: TWR 10% (v1 5%)."""
    close = np.full(W + 252, 110.0)
    close[:W] = 100.0
    mk = market(close)
    r = CF.run(PL.CashOnly(), mk, flows(mk, holdings=1_000.0, req={0: 500.0}), ex())
    assert r.twr[0] == pytest.approx(0.10, abs=1e-12)
    assert r.withdrawn[0] == pytest.approx(500.0)


def test_twr_unchanged_without_withdrawals_and_drain_loses_only_costs():
    # deposits only: still (W - C) / W_prev, checked against the stated formula
    rng = np.random.default_rng(3)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.01, W + 100)))
    mk = market(close)
    fl = flows(mk, lump=1_000.0, extra={21: 500.0, 42: 500.0})
    r = CF.run(PL.Immediate(min_trade=0, buf=0), mk, fl, ex(rec=True))
    Wt = np.concatenate([[1_000.0], r.traj["W"][0]])
    cin = fl.contrib[0, 1:]
    lr = np.log((Wt[1:] - cin) / Wt[:-1]).sum()
    assert r.twr_log[0] == pytest.approx(lr / r.years, rel=1e-10)
    # full drain with costs: a few basis points, not -100%
    mk2 = market(np.full(W + 60, 100.0))
    d = CF.run(PL.CashOnly(), mk2, flows(mk2, holdings=1_000.0, req={0: 5_000.0}), ex(fee_min=1.0))
    assert d.twr[0] == pytest.approx(0.999 ** (252 / 60) - 1, rel=1e-6)


def test_mwr_uses_actual_payments_and_their_dates():
    """P1: cash only at 5%, second request only partly paid. v1 spread the paid total over both
    requests in proportion and reported 3.80%; dated as actually paid the XIRR is 5%."""
    mk = market(np.full(W + 252, 100.0), rf_ann=0.05)
    r = CF.run(PL.CashOnly(), mk, flows(mk, lump=1_000.0, req={21: 400.0, 189: 2_000.0}), ex())
    assert r.unpaid[0] > 1_000.0
    assert r.mwr[0] == pytest.approx(0.05, abs=1e-9) and r.mwr_status[0] == 0
    # a request paid late (asset closed) is dated when paid
    mk2 = market(np.full(W + 252, 100.0), rf_ann=0.05)
    mk2.tradable[:, :, W + 22 : W + 40] = False
    r2 = CF.run(PL.Immediate(min_trade=0, buf=0), mk2, flows(mk2, lump=1_000.0, req={21: 400.0}), ex())
    assert r2.withdrawn[0] == pytest.approx(400.0)
    assert r2.mwr_status[0] == 0


def test_nonunique_irr_is_excluded_from_means():
    """P1: a status-1 IRR (several sign changes) was averaged in; it is now excluded and counted."""
    mk = market(np.full(W + 252, 100.0), rf_ann=0.05)
    r = CF.run(PL.CashOnly(), mk, flows(mk, lump=1_000.0, req={21: 400.0}, extra={42: 500.0}), ex())
    assert r.mwr_status[0] == 1
    assert np.isnan(CF.mwr_mean(r.mwr, r.mwr_status))
    assert np.isnan(r.summary()["mwr"]) and r.summary()["mwr_nonunique"] == 1.0
    rec = X.Rec("flow", 1)
    rec.add(r)
    s = X.summary(rec)
    assert np.isnan(s["mwr"]) and s["mwr_nonunique"] == 1.0
    assert CF.mwr_mean(np.array([0.05, 0.9, np.nan]), np.array([0, 1, 2])) == pytest.approx(0.05)


def test_mark_to_market_and_liquidation_differ_by_exit_costs_only():
    mk = market(np.full(W + 30, 100.0))
    e = ex(bps=10.0, hs=5.0, fee_min=1.0, rec=True)
    r = CF.run(PL.Immediate(min_trade=0, buf=0), mk, flows(mk, lump=10_000.0), e)
    cash = r.traj["cash"][0, -1]
    V = r.wealth[0] - cash  # shares x close (mark to market)
    net = V * (1 - 5e-4)
    assert r.liquidation[0] == pytest.approx(cash + net - max(1e-3 * net, 1.0), rel=1e-12)
    assert r.liquidation[0] < r.wealth[0]
    assert identity_ok(r)


# ----------------------------------------------------------------------------- Part 6: H8d causality


def test_valuation_signal_noise_scale_is_ex_ante_and_causal():
    """P1: v1 scaled the H8d observation noise by the SD of X over the whole simulated horizon, so a
    change to future deviations changed past signals. The scale is now the model's stationary SD."""
    sp, _ = X.single_env("MR1_slow", 10)
    st = sp.states[0]
    assert X.value_noise_scale("MR1_slow", 10) == pytest.approx(E3.stationary_sd(st.x_hl, st.x_vol))
    sig = {"kind": "value", "noise": 1.0}
    s = X.chunk_seed(1234, 0)
    base = X.market("MR1_slow", 10, s, 50, sig)
    end = X.WARM + 100
    gen = X.E3.generate

    def perturbed(*a, **k):
        m = gen(*a, **k)
        m.truth.X[:, end:] *= 2
        return m

    with patch.object(X.E3, "generate", perturbed):
        alt = X.market("MR1_slow", 10, s, 50, sig)
    assert np.array_equal(base.signal[:, :end], alt.signal[:, :end])
    assert not np.array_equal(base.signal[:, end:], alt.signal[:, end:])
    with pytest.raises(ValueError):
        X.value_noise_scale("A1_iid_pos", 10)


def test_regime_signal_raw_accuracy_is_the_stated_accuracy():
    # H8b/H8c document both the raw daily accuracy (the protocol's number) and the higher accuracy
    # of the 21-session mean that the gate uses on persistent regimes
    sig = {"kind": "regime", "accuracy": 0.6, "rho": 0.0}
    m = X.market("A7_hidden_regimes", 10, X.chunk_seed(42, 0), 200, sig)
    d = slice(X.WARM - 1, -1)
    good = m.truth["state"][:, d] == 0
    raw = ((m.signal[:, d] > 0) == good).mean()
    sm = ((PL._rolling_mean(m.signal, 21)[:, d] > 0) == good).mean()
    assert raw == pytest.approx(0.60, abs=0.01)
    assert sm > 0.80


# ----------------------------------------------------------------------------- Part 2 (v2.1): sale size
# Coordinator review of 38756f1: v2 sized a pro rata slice in every asset from the original need,
# so a small withdrawal from several holdings oversold (whole shares) or paid one minimum fee per
# asset. v2.1 sells from the largest holdings first, as few as the costs justify, and recomputes
# the remaining shortfall before every sale.


def _books(shares, px=100.0, fee_min=0.0, whole=False, bps=0.0):
    """Hand-built books on one path: shares per asset at a constant price, no cash."""
    bc = ex(fee_min=fee_min, whole=whole, bps=bps).book_config()
    cash = np.zeros(1)
    books = []
    for s in shares:
        b = CF.Book(1, bc)
        b.cash = cash
        b.sh[:] = s
        b.basis[:] = s * px
        books.append(b)
    N = len(shares)
    o = np.full((1, N), px)
    trd = np.ones((1, N), dtype=bool)
    hs = np.zeros((1, N))
    return books, cash, o, trd, hs, bc


def _raise(need, shares, **k):
    books, cash, o, trd, hs, bc = _books(shares, **k)
    W = sum(b.sh * o[:, i] for i, b in enumerate(books)) + cash
    _notional, count = CF._raise_cash(books, cash, np.array([need]), o, trd, hs, bc, W)
    fees = sum(float(b.commission[0]) for b in books)
    return np.array([float(b.sh[0]) for b in books]), float(cash[0]), float(count[0]), fees


@pytest.mark.parametrize(
    "fee_min,whole,sold_sh,fees",
    [(0.0, True, 1.0, 0.0), (1.0, False, 0.51, 1.0), (1.0, True, 1.0, 1.0)],
)
def test_small_withdrawal_from_four_assets_is_one_sale(fee_min, whole, sold_sh, fees):
    """$50 from four $1,000 holdings at $100: v2 sold 4 shares ($400) or paid 4 minimum fees."""
    sh, cash, n, f = _raise(50.0, [10.0, 10.0, 10.0, 10.0], fee_min=fee_min, whole=whole)
    assert n == 1 and f == pytest.approx(fees)
    # largest first, ties broken by asset order
    assert sh[0] == pytest.approx(10.0 - sold_sh) and np.all(sh[1:] == 10.0)
    assert cash >= 50.0 - 1e-9


def test_small_withdrawal_sells_the_largest_holding():
    sh, _cash, n, _f = _raise(50.0, [5.0, 12.0, 9.0, 3.0], fee_min=1.0, whole=True)
    assert n == 1 and sh.tolist() == [5.0, 11.0, 9.0, 3.0]


def test_twelve_monthly_withdrawals_four_assets_pay_one_fee_each():
    """Twelve $50 requests, fractional shares, $1 minimum: twelve fees (v2: 48), and the sales
    rotate over the holdings because each sale makes that holding the smallest."""
    mk = market(np.full((4, W + 270), 100.0))
    req = {21 * k: 50.0 for k in range(12)}
    fl = flows(mk, holdings=4_000.0, req=req, weights=np.full(4, 0.25))
    r = CF.run(PL.CashOnly(), mk, fl, ex(fee_min=1.0))
    assert r.withdrawn[0] == pytest.approx(600.0) and r.unpaid[0] == 0.0
    assert r.n_withdraw_sales[0] == 12 and r.commission[0] == pytest.approx(12.0)
    assert r.wealth[0] == pytest.approx(4_000.0 - 600.0 - 12.0)
    assert identity_ok(r)


def test_fee_free_fractional_withdrawal_keeps_the_mix():
    """No minimum fee, fractional shares: splitting costs nothing, so the sale is pro rata."""
    sh, cash, n, f = _raise(50.0, [10.0, 10.0, 10.0, 10.0])
    assert n == 4 and f == 0.0 and np.allclose(sh, 9.875) and cash == pytest.approx(50.0)


@pytest.mark.parametrize("fee_min,whole", [(0.0, True), (1.0, False), (1.0, True)])
def test_large_withdrawal_is_pro_rata_and_stops_once_covered(fee_min, whole):
    """$3,000 from four $1,000 holdings needs all four: pro rata, shortfall recomputed before each
    sale, so whole-share rounding in one asset reduces the next (v2 sold $3,200 with whole shares)."""
    sh, cash, n, f = _raise(3_000.0, [10.0, 10.0, 10.0, 10.0], fee_min=fee_min, whole=whole)
    assert n == 4 and f == pytest.approx(4 * fee_min)
    assert cash == pytest.approx(3_000.0, abs=100.0 if whole else 1e-6) and cash >= 3_000.0 - 1e-9
    assert sh.max() - sh.min() <= 1.0 + 1e-9  # mix kept to within one share


def test_withdrawal_sizing_unchanged_with_one_asset():
    """One asset: v2.1 is the v2 rule (the confirmation and exploration withdrawal cells are all
    single-asset and reproduce bit for bit)."""
    for kw in ({}, {"fee_min": 1.0}, {"whole": True}, {"fee_min": 1.0, "whole": True, "bps": 10.0}):
        _sh, cash, n, _f = _raise(1_234.5, [40.0], **kw)
        assert n == 1 and cash >= 1_234.5 - 1e-9 and cash - 1_234.5 < 100.0 + 1e-9


def test_withdrawal_random_multi_asset_costs_no_more_than_needed():
    """Random holdings, prices and costs: the need is met, at most one sale per holding, and a
    need the largest holding covers alone with a minimum fee is one sale."""
    rng = np.random.default_rng(20261229)
    for case in range(300):
        N = int(rng.integers(2, 6))
        px = float(rng.uniform(5, 400))
        whole = bool(rng.integers(2))
        fmin = float(rng.choice([0.0, 1.0, 5.0]))
        bps = float(rng.choice([0.0, 2.0, 10.0]))
        shares = rng.integers(1, 60, N).astype(float)
        need = float(rng.uniform(1, 0.9 * shares.sum() * px * (1 - bps / 1e4)) - N * fmin)
        if need <= 1:
            continue
        _sh, cash, n, _f = _raise(need, list(shares), px=px, fee_min=fmin, whole=whole, bps=bps)
        assert cash >= need - 1e-6, case
        assert n <= N, case
        largest = shares.max() * px * (1 - bps / 1e4) - fmin
        if fmin > 0 and bps == 0.0 and need <= largest:
            assert n == 1, case
