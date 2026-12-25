"""Phase 4.0 closed-loop simulator: accounting, timing, mandatory rules, equivalences."""

from __future__ import annotations

import numpy as np
import pytest

from pts.portfolio.harness.dgp import MarketSpec, SignalSpec, generate
from pts.portfolio.harness.gq import GConst, GQPolicy, QLinear
from pts.portfolio.harness.runner import ExecutionSpec, decide_path, evaluate_path, execute_fast
from pts.portfolio.position import arrays, sim, targets
from pts.portfolio.position import managers as M

SIG = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
MK = MarketSpec(n_assets=10, n_days=420, premium=0.05, signal=SIG)


@pytest.fixture(scope="module")
def arr():
    return arrays.build(MK, 48719, range(3), cache=False)


def synth(OP, C, F=None, rf=0.0):
    """MarketArrays from hand-made (T, m) open/close arrays (one path)."""
    OP, C = np.asarray(OP, float)[None], np.asarray(C, float)[None]
    T = OP.shape[1]
    F = np.zeros_like(C) if F is None else np.asarray(F, float)[None]
    z = np.zeros_like(C)
    return arrays.MarketArrays(
        open=OP,
        close=C,
        forecast=F,
        rf=np.full(T, rf),
        latent=z,
        pred=z,
        base=z,
        gap_exp=z,
        stress=np.zeros((1, T)),
        seed=0,
        paths=(0,),
    )


class FixedTarget:
    """Target builder returning a fixed weight vector (for accounting tests)."""

    def __init__(self, w):
        self.w = np.asarray(w, float)
        self.g, self.cap = float(self.w.sum()), None

    def __call__(self, f, var=None):
        return np.broadcast_to(self.w, f.shape).copy(), np.zeros(f.shape[0])


class Recorder(M.TradeRule):
    name = "recorder"

    def __init__(self, inner):
        self.inner, self.seen = inner, []

    def __call__(self, st):
        self.seen.append((st.t, st.w_pre.copy(), st.wealth.copy()))
        return self.inner(st)


POLICIES = [
    M.Policy("imm"),
    M.Policy("p02", M.Partial(0.2)),
    M.Policy("band", M.Band(0.03, to="boundary")),
    M.Policy("cb", M.CostAwareBand(0.3)),
    M.Policy("ben", M.BenefitRule(0.05)),
    M.Policy("hys", M.Immediate(), M.Hysteresis()),
    M.Policy("fe", M.Partial(0.5), M.ForecastEWMA(5)),
    M.Policy("ma", M.Immediate(), M.TargetMA(5)),
    M.Policy("asym", M.Asymmetric(0.2, 1.0)),
]


def test_phase3_compatible_mode_reproduces_execute_fast(arr):
    ex = ExecutionSpec(cost_bps=5.0, rebalance_every=5, warmup=252)
    r = sim.run(
        arr,
        M.Policy("imm", decide_every=5),
        targets.CappedLinear(),
        sim.SimConfig(sizing="open", hard_cap=None),
    )
    yrs = r.ret.shape[1] / 252
    for p in range(3):
        w = generate(MK, 48719, p)
        tg = decide_path(w, GQPolicy("g70:lin", QLinear(), GConst(0.7), rebalance_every=5), ex)
        run = execute_fast(w, tg, ex)
        eq = run.equity[252:] / run.equity[252] * r.wealth[p, 0]
        assert np.max(np.abs(eq - r.wealth[p]) / eq) < 1e-12
        turn = r.traded[p].sum() / r.wealth[p].mean() / yrs
        assert turn == pytest.approx(evaluate_path(w, run, tg, ex)["turnover_ann"], rel=1e-12)


@pytest.mark.parametrize("pol", POLICIES, ids=lambda p: p.name)
@pytest.mark.parametrize(
    "cfg",
    [
        sim.SimConfig(k_real_bps=5),
        sim.SimConfig(k_real_bps=20, integer_shares=True, capital=10_000, fee_min=1.0, min_notional=50),
    ],
    ids=["fractional", "integer_fees"],
)
def test_reference_executor_matches_vectorised(arr, pol, cfg):
    tf = targets.CappedLinear()
    r = sim.run(arr, pol, tf, cfg)
    for p in range(2):
        ref = sim.reference_run(arr, p, pol, tf, cfg)
        assert np.max(np.abs(ref - r.wealth[p]) / r.wealth[p]) < 1e-10


def test_deterministic_replay(arr):
    a = sim.run(arr, M.Policy("p", M.Partial(0.3)), targets.CappedLinear(), sim.SimConfig())
    b = sim.run(arr, M.Policy("p", M.Partial(0.3)), targets.CappedLinear(), sim.SimConfig())
    assert np.array_equal(a.wealth, b.wealth)


def test_constant_prices_create_no_wealth():
    T, m = 300, 3
    C = np.full((T, m), 50.0)
    rng = np.random.default_rng(1)
    a = synth(C, C, F=rng.standard_normal((T, m)))
    for pol in POLICIES:
        r = sim.run(a, pol, targets.CappedLinear(), sim.SimConfig(k_real_bps=0, warmup=50))
        assert np.allclose(r.wealth, 100_000.0, rtol=0, atol=1e-6)
        r = sim.run(a, pol, targets.CappedLinear(), sim.SimConfig(k_real_bps=10, warmup=50))
        assert np.all(np.diff(r.wealth[0]) <= 1e-9)  # costs can only lose money here


def test_orders_are_sized_with_close_prices_not_the_next_open():
    T = 10
    C = np.full((T, 1), 100.0)
    OP = C.copy()
    OP[6] = 80.0  # the open after the first decision gaps down
    a = synth(OP, C)
    r = sim.run(
        a,
        M.Policy("imm"),
        FixedTarget([0.5]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None),
        keep_weights=True,
    )
    # 50,000 / 100 = 500 shares bought at 80 = 40,000; cash 60,000; close 100 -> weight 50,000/110,000
    assert r.wealth[0, 1] == pytest.approx(110_000.0)
    assert r.gross_id[0, 0] == pytest.approx(40_000 / 100_000)


class EnterThenHold(M.TradeRule):
    """Trades to the target at the first decision, then never trades; records w_pre."""

    name = "enter_then_hold"

    def __init__(self):
        self.n, self.seen = 0, []

    def __call__(self, st):
        self.n += 1
        self.seen.append(st.w_pre.copy())
        return st.w_tgt if self.n == 1 else st.w_pre


def test_manager_sees_drifted_weights():
    T = 20
    C = np.full((T, 2), 100.0)
    C[8:, 0] = 200.0  # asset 0 doubles after the entry fill (open of session 6)
    a = synth(C.copy(), C)
    rule = EnterThenHold()
    sim.run(
        a,
        M.Policy("hold", rule),
        FixedTarget([0.25, 0.25]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None),
    )
    assert rule.seen[0][0] == pytest.approx([0.0, 0.0])
    # after the jump: 250 shares x 200 = 50,000 of 125,000 = 0.4, asset 1 25,000 / 125,000 = 0.2
    assert rule.seen[-1][0] == pytest.approx([0.4, 0.2])


def test_passive_breach_is_cut_back_even_when_the_rule_holds():
    T = 30
    C = np.full((T, 2), 100.0)
    C[12:, 0] = 300.0  # asset 0 triples: weight 0.25 -> 0.5 with no trade
    a = synth(C.copy(), C)
    r = sim.run(
        a,
        M.Policy("hold", EnterThenHold()),
        FixedTarget([0.25, 0.25]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=0.30, reset_to=0.25),
        keep_weights=True,
    )
    w = r.extra["weights"][0]
    assert w[:, 0].max() > 0.30  # the breach happens at a close (prices moved)
    assert w[-1, 0] == pytest.approx(0.25)  # and is cut back at the next fill
    assert r.counts["mandatory"][0] >= 1


def test_failed_sale_limits_rotation_buys_and_keeps_cash_non_negative():
    T = 12
    C = np.full((T, 2), 100.0)
    OP = C.copy()
    a = synth(OP, C)

    class Rotate(M.TradeRule):
        def __init__(self):
            self.n = 0

        def __call__(self, st):
            self.n += 1
            return np.array([[1.0, 0.0]]) if self.n == 1 else np.array([[0.0, 1.0]])

    a.open[0, 7, 0] = 0.0  # asset 0 cannot be sold at the open of the rotation day
    r = sim.run(
        a,
        M.Policy("rot", Rotate()),
        FixedTarget([0.5, 0.5]),
        sim.SimConfig(k_real_bps=10, warmup=5, hard_cap=None),
        keep_weights=True,
    )
    assert r.counts["unfilled_events"][0] >= 1
    assert r.counts["cash_limited_events"][0] >= 1
    assert np.all(r.wealth >= 0)


def test_single_overnight_gap_loss_is_exact():
    T = 12
    C = np.full((T, 1), 100.0)
    OP = C.copy()
    OP[8] = 60.0
    C[8:] = 60.0
    OP[9:] = 60.0
    a = synth(OP, C)
    r = sim.run(
        a,
        M.Policy("hold", M.Immediate(), decide_every=1000),
        FixedTarget([0.5]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None),
    )
    assert r.wealth[0, -1] == pytest.approx(100_000 - 500 * 40)


def test_integer_shares_hold_whole_shares(arr):
    tr = []
    sim.run(
        arr,
        M.Policy("p", M.Partial(0.3)),
        targets.CappedLinear(),
        sim.SimConfig(integer_shares=True, capital=10_000),
        trace=tr,
    )
    for _, _, filled, _ in tr:
        assert np.allclose(filled, np.round(filled))


def test_untradeable_asset_is_left_alone():
    # Corrected 2026-12-25: the earlier version expected a missing close to value the position
    # at 0 (wealth 70,000), the phantom drawdown the independent review found. A temporarily
    # unpriced name is now marked at its last valid close and left alone; see
    # tests/test_position_bugfix.py for stale limits, suspensions and delistings.
    T = 15
    C = np.full((T, 2), 100.0)
    a = synth(C.copy(), C)
    a.close[0, 9:12, 1] = 0.0
    a.open[0, 10:13, 1] = 0.0
    tr = []
    r = sim.run(
        a,
        M.Policy("imm"),
        FixedTarget([0.3, 0.3]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None),
        trace=tr,
    )
    assert r.wealth[0].min() == pytest.approx(100_000.0, rel=1e-12)
    assert all(o[0, 1] == 0.0 for t, o, _, _ in tr if 9 <= t <= 11)
    assert r.counts["stale_marks"][0] == 3


def test_martingale_no_policy_creates_expected_wealth():
    spec = MarketSpec(
        n_assets=6,
        n_days=320,
        premium=0.0,
        cash_rate=0.0,
        signal=SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5, coef_before=0.0, coef_after=0.0),
    )
    a = arrays.build(spec, 777, range(300), cache=False)
    for pol in POLICIES[:5]:
        r = sim.run(a, pol, targets.CappedLinear(), sim.SimConfig(k_real_bps=0, warmup=60))
        tw = r.wealth[:, -1] / r.wealth[:, 0]
        se = tw.std(ddof=1) / np.sqrt(len(tw))
        assert abs(tw.mean() - 1.0) < 4 * se + 1e-4


def test_capped_linear_equals_phase3_policy_targets():
    w = generate(MK, 48719, 0)
    ex = ExecutionSpec(cost_bps=5.0, rebalance_every=5, warmup=252)
    tg = decide_path(w, GQPolicy("g70:lin", QLinear(), GConst(0.7), rebalance_every=5), ex)
    F = w.observable.forecast.to_numpy()
    tf = targets.CappedLinear()
    for t, d in tg.items():
        mine, _ = tf(F[t][None])
        ref = np.array([d.get(a, 0.0) for a in MK.names])
        assert np.allclose(mine[0], ref, atol=1e-12)


def test_forced_exit_overrides_a_band():
    T = 20
    C = np.full((T, 2), 100.0)
    a = synth(C.copy(), C)
    forced = np.zeros((1, T, 2), bool)
    forced[0, 10:, 0] = True
    r = sim.run(
        a,
        M.Policy("hold", EnterThenHold()),
        FixedTarget([0.25, 0.25]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None),
        forced=forced,
        keep_weights=True,
    )
    w = r.extra["weights"][0]
    assert w[3, 0] == pytest.approx(0.25) and w[-1, 0] == 0.0 and w[-1, 1] == pytest.approx(0.25)


def test_decisions_use_estimated_cost_and_execution_uses_realised_cost(arr):
    tf = targets.CappedLinear()
    pol = M.Policy("cb", M.CostAwareBand(0.3))
    t1, t2 = [], []
    sim.run(arr, pol, tf, sim.SimConfig(k_real_bps=5, k_est_bps=5), trace=t1)
    r2 = sim.run(arr, pol, tf, sim.SimConfig(k_real_bps=0, k_est_bps=5), trace=t2)
    # same believed cost -> the first orders are identical; realised cost differs
    assert np.allclose(t1[0][1], t2[0][1])
    assert r2.cost.sum() == 0.0
