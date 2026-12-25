"""Regression tests for the five issues of the 2026-12-25 independent review (Phase 4.0 simulator).

Each test reproduces the reviewer's case. Before the fix (branch at 3b27742) every one of the
``test_review_*`` tests failed; see docs/phase4/exp1/CORRECTIONS_BUGFIX_2026-12-25.md.
Every case is checked on the vectorised simulator and on the plain reference executor.
"""

from __future__ import annotations

import numpy as np
import pytest
from test_position_sim import FixedTarget, synth

from pts.portfolio.position import arrays, sim, targets
from pts.portfolio.position import managers as M
from pts.portfolio.pricing import StalePriceError


class Seq(M.TradeRule):
    """Requests the given weight vectors in turn at successive decisions (last one repeats)."""

    def __init__(self, *ws):
        self.ws = [np.asarray(w, float)[None] for w in ws]
        self.n = 0

    def reset(self, P, m):
        self.n = 0

    def __call__(self, st):
        w = self.ws[min(self.n, len(self.ws) - 1)]
        self.n += 1
        return np.broadcast_to(w, st.w_pre.shape).copy()


def both(a, pol, tf, cfg, **kw):
    """Run the vectorised and the reference executor; check they agree; return the vector run."""
    r = sim.run(a, pol, tf, cfg, keep_weights=True, **kw)
    ref = sim.reference_run(
        a, 0, pol, tf, cfg, forced=kw.get("forced"), delist=kw.get("delist"), suspended=kw.get("suspended")
    )
    assert np.allclose(r.wealth[0], ref, rtol=1e-12, atol=1e-6)
    return r


# --------------------------------------------------------------------------- P0-1
def test_review_forced_exit_on_a_non_rebalancing_day_is_executed():
    T = 30
    C = np.full((T, 2), 100.0)
    a = synth(C.copy(), C)
    forced = np.zeros((1, T, 2), bool)
    forced[0, 12, 0] = True  # one-day signal at close 12; weekly decisions at 5, 10, 15, ...
    pol = M.Policy("wk", M.Immediate(), decide_every=5)
    r = both(
        a, pol, FixedTarget([0.25, 0.25]), sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None), forced=forced
    )
    w = r.extra["weights"][0]  # w[i] = weights at close warmup + 1 + i
    assert w[12 - 5, 0] == pytest.approx(0.0)  # sold at the open of 13, the session after the signal
    assert w[12 - 5, 1] == pytest.approx(0.25)
    assert r.counts["mandatory_off_cycle"][0] == 1
    assert w[-1, 0] == pytest.approx(0.25)  # the next weekly decision may buy it back (flag gone)


def test_passive_cap_breach_between_weekly_decisions_is_cut_next_open():
    T = 30
    C = np.full((T, 2), 100.0)
    C[12:, 0] = 300.0  # asset 0 triples at close 12 (not a decision day)
    a = synth(C.copy(), C)
    pol = M.Policy("wk", M.Immediate(), decide_every=5)
    r = both(
        a, pol, FixedTarget([0.25, 0.25]), sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=0.30, reset_to=0.25)
    )
    w = r.extra["weights"][0]
    assert w[12 - 6, 0] > 0.30  # breach at close 12
    assert w[12 - 5, 0] == pytest.approx(0.25)  # cut at the open of 13, before the weekly decision at 15


def test_off_cycle_days_send_no_orders_without_a_mandatory_reason():
    T = 30
    rng = np.random.default_rng(3)
    C = 100 * np.cumprod(1 + 0.01 * rng.standard_normal((T, 3)), axis=0)
    a = synth(C.copy(), C)
    tr = []
    sim.run(
        a,
        M.Policy("wk", M.Immediate(), decide_every=5),
        FixedTarget([0.2, 0.2, 0.2]),
        sim.SimConfig(k_real_bps=5, warmup=5, hard_cap=0.30),
        trace=tr,
    )
    for t, orders, _, _ in tr:
        if (t - 5) % 5:
            assert np.all(orders == 0.0)


# --------------------------------------------------------------------------- P0-2
def _rotation(open_dead=(7, 0), k=0.0, cap=None):
    T = 12
    C = np.full((T, 2), 100.0)
    a = synth(C.copy(), C)
    if open_dead is not None:
        a.open[0, open_dead[0], open_dead[1]] = 0.0
    pol = M.Policy("rot", Seq([0.5, 0.0], [0.0, 0.5]))
    cfg = sim.SimConfig(k_real_bps=k, warmup=5, hard_cap=cap, max_gross=0.5)
    return a, pol, cfg


def test_review_failed_sale_cannot_take_gross_above_the_limit():
    a, pol, cfg = _rotation()
    r = both(a, pol, FixedTarget([0.5, 0.5]), cfg)
    w = r.extra["weights"][0]
    assert w[0].sum() == pytest.approx(0.5)  # A held at 50%
    assert w[1].sum() <= 0.5 + 1e-12  # rotation day: A unsold, B not bought with the spare cash
    assert w[1, 0] == pytest.approx(0.5) and w[1, 1] == pytest.approx(0.0)
    assert r.counts["risk_limited_events"][0] >= 1
    assert r.gross_id.max() <= 0.5 + 1e-12
    assert w[2, 1] == pytest.approx(0.5) and w[2, 0] == pytest.approx(0.0)  # done the next session


def test_partial_rotation_buys_only_what_realised_sales_freed():
    T = 12
    C = np.full((T, 3), 100.0)
    a = synth(C.copy(), C)
    a.open[0, 7, 0] = 0.0  # A1 cannot be sold; A2 can
    pol = M.Policy("rot", Seq([0.3, 0.3, 0.0], [0.0, 0.0, 0.6]))
    cfg = sim.SimConfig(k_real_bps=10, warmup=5, hard_cap=None, max_gross=0.6)
    r = both(a, pol, FixedTarget([0.2, 0.2, 0.2]), cfg)
    assert r.gross_id[0].max() <= 0.6 + 1e-9
    w = r.extra["weights"][0]
    assert w[1, 0] == pytest.approx(0.3, rel=1e-3) and w[1, 1] == pytest.approx(0.0)
    assert w[1, 2] == pytest.approx(0.3, rel=1e-2)  # only the A2 proceeds' worth of B


def test_buys_cannot_exceed_the_per_name_cap_at_the_open():
    T = 12
    C = np.full((T, 2), 100.0)
    OP = C.copy()
    OP[6, 0] = 150.0  # overnight gap up of 50% before the buy fills
    C[6:, 0] = 150.0
    OP[7:, 0] = 150.0
    a = synth(OP, C)
    pol = M.Policy("one", Seq([0.25, 0.0]), decide_every=1000)
    r = both(a, pol, FixedTarget([0.25, 0.0]), sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=0.30))
    assert r.gross_id[0, 0] <= 0.30 + 1e-12


# --------------------------------------------------------------------------- P0-3
def _hold_quarter(T=15):
    C = np.full((T, 1), 100.0)
    return synth(C.copy(), C), M.Policy("hold", M.Immediate(), decide_every=1000), FixedTarget([0.25])


@pytest.mark.parametrize("bad", [0.0, np.nan, -1.0])
def test_review_temporary_missing_quote_is_not_a_drawdown(bad):
    a, pol, tf = _hold_quarter()
    a.close[0, 9, 0] = bad
    a.open[0, 9, 0] = bad
    r = both(a, pol, tf, sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None))
    assert r.wealth[0].min() == pytest.approx(100_000.0)  # not 100k -> 75k -> 100k
    assert r.counts["stale_marks"][0] == 1


def test_stale_beyond_the_limit_stops_the_run_by_default():
    a, pol, tf = _hold_quarter()
    a.close[0, 8:, 0] = 0.0
    a.open[0, 9:, 0] = 0.0
    with pytest.raises(StalePriceError):
        sim.run(a, pol, tf, sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None))
    with pytest.raises(StalePriceError):
        sim.reference_run(a, 0, pol, tf, sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None))


def test_stale_beyond_the_limit_carry_flagged_mode():
    a, pol, tf = _hold_quarter()
    a.close[0, 8:, 0] = 0.0
    a.open[0, 9:, 0] = 0.0
    cfg = sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None, on_stale_limit="carry_flagged")
    r = both(a, pol, tf, cfg)
    assert r.wealth[0, -1] == pytest.approx(100_000.0)
    assert r.counts["stale_beyond_limit"][0] >= 1


def test_suspension_blocks_trading_but_keeps_the_mark():
    T = 15
    C = np.full((T, 1), 100.0)
    a = synth(C.copy(), C)
    susp = np.zeros((1, T, 1), bool)
    susp[0, 5:9, 0] = True  # suspended over the first decision and fill: prints exist but no trading
    susp[0, 11:13, 0] = True  # suspended again while held: counted, marked at the last close
    r = both(
        a,
        M.Policy("imm"),
        FixedTarget([0.25]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None),
        suspended=susp,
    )
    w = r.extra["weights"][0]
    assert w[0, 0] == 0.0 and w[-1, 0] == pytest.approx(0.25)
    assert r.counts["suspended_days"][0] >= 1


@pytest.mark.parametrize("final, expect", [(0.0, 75_000.0), (40.0, 85_000.0)])
def test_delisting_is_the_only_way_to_lose_the_position(final, expect):
    a, pol, tf = _hold_quarter()
    a.close[0, 10:, 0] = 0.0
    a.open[0, 10:, 0] = 0.0
    delist = (np.full((1, 1), 10), np.full((1, 1), final))
    r = both(a, pol, tf, sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None), delist=delist)
    assert r.wealth[0, 10 - 5] == pytest.approx(expect)
    assert r.wealth[0, -1] == pytest.approx(expect)
    assert r.counts["delistings"][0] == 1


# --------------------------------------------------------------------------- P0-4
def test_review_integer_rounding_respects_the_hard_cap():
    T = 12
    C = np.full((T, 1), 400.0)
    a = synth(C.copy(), C)
    cfg = sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=0.30, integer_shares=True, capital=1_000.0)
    r = both(a, M.Policy("imm"), FixedTarget([0.25]), cfg)
    w = r.extra["weights"][0]
    assert w.max() <= 0.30 + 1e-12  # one share would be 40%
    assert w[-1, 0] == 0.0


def test_integer_rounding_still_rounds_up_when_the_cap_allows():
    T = 12
    C = np.full((T, 1), 100.0)
    a = synth(C.copy(), C)
    cfg = sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=0.30, integer_shares=True, capital=1_000.0)
    r = both(a, M.Policy("imm"), FixedTarget([0.25]), cfg)  # 2.5 shares -> 3 = 30% (allowed)
    assert r.extra["weights"][0][-1, 0] == pytest.approx(0.30)


def test_integer_rounding_respects_max_gross():
    T = 12
    C = np.full((T, 4), 100.0)
    a = synth(C.copy(), C)
    cfg = sim.SimConfig(
        k_real_bps=0, warmup=5, hard_cap=None, integer_shares=True, capital=1_000.0, max_gross=0.6
    )
    r = both(a, M.Policy("imm"), FixedTarget([0.15, 0.15, 0.15, 0.15]), cfg)  # 1.5 shares each
    assert r.extra["weights"][0].sum(1).max() <= 0.6 + 1e-12


def test_integer_reduction_of_a_breach_never_stays_above_the_cap():
    T = 20
    C = np.full((T, 1), 100.0)
    C[10:, 0] = 160.0
    a = synth(C.copy(), C)
    cfg = sim.SimConfig(
        k_real_bps=0, warmup=5, hard_cap=0.30, reset_to=0.30, integer_shares=True, capital=1_000.0
    )
    r = both(a, M.Policy("wk", M.Immediate(), decide_every=1000), FixedTarget([0.3]), cfg)
    w = r.extra["weights"][0]
    assert w[10 - 4 :, 0].max() <= 0.30 + 1e-12


# --------------------------------------------------------------------------- P1-5
@pytest.fixture(scope="module")
def arr():
    from pts.portfolio.harness.dgp import MarketSpec, SignalSpec

    sig = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
    return arrays.build(
        MarketSpec(n_assets=10, n_days=420, premium=0.05, signal=sig), 48719, range(2), cache=False
    )


@pytest.mark.parametrize(
    "pol",
    [
        M.Policy("fk", M.Partial(0.5), M.ForecastKalman()),
        M.Policy("hys", M.Immediate(), M.Hysteresis()),
        M.Policy("ben", M.BenefitRule(0.05)),
        M.Policy("fe", M.Partial(0.5), M.ForecastEWMA(5)),
    ],
    ids=["kalman", "hysteresis", "benefit", "ewma"],
)
def test_review_unavailable_forecast_cannot_change_current_orders(arr, pol):
    cfg = sim.SimConfig(k_real_bps=5, signal_lag=1)
    t_star = 300
    b = arrays.MarketArrays(**{k: getattr(arr, k) for k in arr.__dataclass_fields__})
    b.forecast = arr.forecast.copy()
    b.forecast[:, t_star] *= 50.0  # published at close t_star: not available until t_star + 1
    t1, t2 = [], []
    sim.run(arr, pol, targets.CappedLinear(), cfg, trace=t1)
    sim.run(b, pol, targets.CappedLinear(), cfg, trace=t2)
    o1 = {t: o for t, o, _, _ in t1}
    o2 = {t: o for t, o, _, _ in t2}
    assert np.array_equal(o1[t_star], o2[t_star])
    if pol.name == "ben":  # a band may simply hold; only the first property applies
        return
    later = [t for t in o1 if t_star < t <= t_star + 5]
    assert any(not np.array_equal(o1[t], o2[t]) for t in later)  # it is used once available


def test_lagged_estimates_equal_estimates_on_the_shifted_forecast(arr):
    cfg = sim.SimConfig(signal_lag=2)
    e = sim.estimates(arr, cfg)
    b = arrays.MarketArrays(**{k: getattr(arr, k) for k in arr.__dataclass_fields__})
    F = np.zeros_like(arr.forecast)
    F[:, 2:] = arr.forecast[:, :-2]
    b.forecast = F
    e0 = sim.estimates(b, sim.SimConfig(signal_lag=0))
    assert np.allclose(e.phi, e0.phi) and np.allclose(e.f_sd, e0.f_sd) and np.allclose(e.phi2, e0.phi2)


# --------------------------------------------------------------------------- equivalence under stress
def _stressed(arr):
    """The fixture paths with every event type the corrections handle."""
    rng = np.random.default_rng(11)
    b = arrays.MarketArrays(**{k: getattr(arr, k) for k in arr.__dataclass_fields__})
    b.open, b.close = arr.open.copy(), arr.close.copy()
    P, T, m = b.close.shape
    for p in range(P):  # temporary missing quotes (1-3 sessions) and dead opens
        for _ in range(6):
            j, t0, n = rng.integers(m), rng.integers(260, T - 10), rng.integers(1, 4)
            b.close[p, t0 : t0 + n, j] = np.nan
            b.open[p, t0 + 1 : t0 + 1 + n, j] = 0.0
    forced = rng.random((P, T, m)) < 0.004
    susp = np.zeros((P, T, m), bool)
    susp[:, 300:304, 2] = True
    d_t = np.full((P, m), -1)
    d_v = np.zeros((P, m))
    d_t[:, 7], d_v[:, 7] = 350, 0.0  # confirmed worthless
    d_t[0, 4], d_v[0, 4] = 380, 55.0  # cash-out at a final value
    b.close[:, 350:, 7] = 0.0
    b.open[:, 350:, 7] = 0.0
    b.close[0, 380:, 4] = 0.0
    b.open[0, 380:, 4] = 0.0
    return b, forced, (d_t, d_v), susp


STRESS_POLICIES = [
    M.Policy("wk", M.Immediate(), decide_every=5, offset=2),
    M.Policy("p03", M.Partial(0.3)),
    M.Policy("cb", M.CostAwareBand(0.3)),
    M.Policy("fk", M.Partial(0.5), M.ForecastKalman(), decide_every=3),
]
STRESS_CFGS = [
    sim.SimConfig(k_real_bps=10, hard_cap=0.20, reset_to=0.15, max_gross=0.6, signal_lag=1),
    sim.SimConfig(
        k_real_bps=20,
        integer_shares=True,
        capital=5_000,
        fee_min=1.0,
        min_notional=50,
        hard_cap=0.2,
        reset_to=0.15,
        max_gross=0.6,
    ),
]


@pytest.mark.parametrize("pol", STRESS_POLICIES, ids=lambda p: p.name)
@pytest.mark.parametrize("cfg", STRESS_CFGS, ids=["fractional_lag", "integer_fees"])
def test_reference_matches_vectorised_under_all_event_types(arr, pol, cfg):
    b, forced, delist, susp = _stressed(arr)
    tf = targets.CappedLinear()
    r = sim.run(b, pol, tf, cfg, forced=forced, delist=delist, suspended=susp, keep_weights=True)
    for p in range(b.close.shape[0]):
        ref = sim.reference_run(b, p, pol, tf, cfg, forced=forced, delist=delist, suspended=susp)
        assert np.max(np.abs(ref - r.wealth[p]) / r.wealth[p]) < 1e-10
    assert np.all(np.isfinite(r.wealth)) and np.all(r.wealth > 0)
    # the gross limit holds at every fill, measured on the open equity (v1.2: ``gross_id`` divides by
    # the previous close's wealth, which differs once a suspended name reprices at its first open)
    # buys never take gross above max(max_gross, gross after the realised sales) (Phase 3 rule)
    head = np.maximum(0.6, r.extra["gross_after_sales"])
    assert np.all(r.extra["gross_open"] <= head + 1e-9)
    assert r.counts["stale_marks"].sum() > 0 and r.counts["delistings"].sum() >= 1
