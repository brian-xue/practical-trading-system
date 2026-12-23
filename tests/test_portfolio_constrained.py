"""Phase 3 M1 final round (2026-12-23b): whole-share execution and risk headroom.

Two reviewer findings are reproduced first and then covered from several sides:

- whole-share orders lost one share to the (1 - 1e-12) safety factor;
- residual cash financed purchases when a sale could not fill, raising gross exposure
  from 50% to 99% although that extra exposure was avoidable.

The rule under test: purchases never take a sleeve above ``max(capital, holdings after
its realized sales)``, nor a portfolio limit above ``max(limit, exposure after realized
sales)``. Sales are never blocked. Every single-step test also runs the accounting and
cash-feasibility checks from ``test_portfolio_execution``.
"""

import itertools
import math

import numpy as np
import pandas as pd
import pytest
from test_portfolio_execution import FREE, RICH, check_feasible  # tests/ is on sys.path (rootdir prepend)

from pts.backtest.costs import CostModel
from pts.portfolio import (
    ConstraintSet,
    DriverLimit,
    ExternalBook,
    PortfolioState,
    PortfolioTargets,
    SleeveState,
    rebalance,
    run_portfolio,
)

D = pd.Timestamp("2024-01-02")


def go(
    state, book, weights, budgets, px, *, cm=FREE, adv=None, part=None, rnd=False, limits=None, headroom=True
):
    rep = rebalance(
        state,
        book,
        PortfolioTargets(D, weights, budgets),
        px,
        session=D,
        cost_model=cm,
        adv=adv,
        participation=part,
        round_shares=rnd,
        limits=limits,
        budget_headroom=headroom,
    )
    check_feasible(state, book, px, rep, adv, part)
    return rep


def book_of(state):
    sh: dict[str, float] = {}
    for st in state.sleeves.values():
        for a, q in st.shares.items():
            sh[a] = sh.get(a, 0.0) + q
    return ExternalBook(state.cash, sh)


def val(state, px, sleeve=None):
    sl = [sleeve] if sleeve else list(state.sleeves)
    return sum(q * px[a] for s in sl for a, q in state.sleeves[s].shares.items())


def why(rep):
    return {(r.get("sleeve"), r["symbol"], part) for r in rep.shortfalls for part in r["reason"].split("+")}


# ---------- 1.1 whole shares ----------


@pytest.mark.parametrize("n", [1, 3, 10, 500, 1000])
def test_reviewer_case_affordable_whole_orders_fill_exactly(n):
    st = PortfolioState.all_cash(100_000.0, ["s"])
    bk = ExternalBook(100_000.0)
    rep = go(st, bk, {"s": {"A": n * 100 / 100_000}}, {"s": 1.0}, {"A": 100.0}, rnd=True)
    assert st.sleeves["s"].shares["A"] == n
    assert rep.shortfalls == []


def test_every_count_from_1_to_400_fills_exactly_despite_float_weights():
    for n in range(1, 401):
        for price in (7.0, 33.33, 100.0, 271.13):
            eq = 100_000.0
            st, bk = PortfolioState.all_cash(eq, ["s"]), ExternalBook(eq)
            w = n * price / eq
            if w > 1:
                continue
            go(st, bk, {"s": {"A": w}}, {"s": 1.0}, {"A": price}, rnd=True)
            assert st.sleeves["s"].shares["A"] == n, (n, price)


@pytest.mark.parametrize(("w", "expect"), [(0.0299999, 29), (0.03, 30), (0.0300001, 30), (0.0309999, 30)])
def test_fractional_targets_near_integer_boundaries_floor(w, expect):
    st, bk = PortfolioState.all_cash(100_000.0, ["s"]), ExternalBook(100_000.0)
    go(st, bk, {"s": {"A": w}}, {"s": 1.0}, {"A": 100.0}, rnd=True)
    assert st.sleeves["s"].shares["A"] == expect


def test_fully_invested_whole_shares_leave_zero_cash():
    st, bk = PortfolioState.all_cash(100_000.0, ["s"]), ExternalBook(100_000.0)
    go(st, bk, {"s": {"A": 0.6, "B": 0.4}}, {"s": 1.0}, {"A": 100.0, "B": 40.0}, rnd=True)
    assert st.sleeves["s"].shares == {"A": 600.0, "B": 1000.0}
    assert bk.cash == pytest.approx(0.0, abs=1e-9)


def test_high_priced_asset_in_small_account():
    st, bk = PortfolioState.all_cash(25_000.0, ["s"]), ExternalBook(25_000.0)
    rep = go(st, bk, {"s": {"A": 1.0}}, {"s": 1.0}, {"A": 3_000.0}, rnd=True)
    assert st.sleeves["s"].shares["A"] == 8  # floor(8.33); the ninth share is not affordable
    assert rep.shortfalls == []
    assert bk.cash == pytest.approx(1_000.0)


def _max_affordable(cash, price, cm):
    q = int(cash // price)
    while (
        q > 0
        and q * price + cm.cost("A", q * price, price, is_sell=False, daily_vol=0.0, adv_dollars=float("nan"))
        > cash
    ):
        q -= 1
    return q


@pytest.mark.parametrize("cm", [RICH, CostModel(half_spread_bps=0.0, impact_coef=0.0, min_commission=5.0)])
@pytest.mark.parametrize(
    ("cash", "price"), [(100_000.0, 100.0), (10_000.0, 999.0), (2_500.0, 37.5), (1_000.0, 1_000.0)]
)
def test_whole_shares_with_costs_buy_the_largest_affordable_count(cm, cash, price):
    st, bk = PortfolioState.all_cash(cash, ["s"]), ExternalBook(cash)
    go(st, bk, {"s": {"A": 1.0}}, {"s": 1.0}, {"A": price}, cm=cm, rnd=True)
    got = st.sleeves["s"].shares.get("A", 0.0)
    assert got == _max_affordable(cash, price, cm)
    assert got == int(got)


def test_sleeves_competing_for_whole_shares_get_integers_and_no_lost_share():
    st = PortfolioState.all_cash(100_000.0, ["a", "b", "c"])
    bk = ExternalBook(100_000.0)
    w = {"a": {"X": 0.2}, "b": {"X": 0.3}, "c": {"X": 0.25, "Y": 0.15}}
    go(st, bk, w, {"a": 0.2, "b": 0.3, "c": 0.4}, {"X": 100.0, "Y": 30.0}, rnd=True)
    assert st.sleeves["a"].shares["X"] == 200
    assert st.sleeves["b"].shares["X"] == 300
    assert st.sleeves["c"].shares == {"X": 250.0, "Y": 500.0}


def test_crossing_with_partial_external_fill_in_whole_shares():
    st = PortfolioState({"a": SleeveState(0.0, {"X": 300.0}), "b": SleeveState(40_000.0, {})}, 30_000.0)
    bk = book_of(st)
    px = {"X": 100.0}
    # a sells 300 -> 100 (200 shares); b buys 0 -> 400 (400 shares); net 200 to the market,
    # capacity 57 shares (5,700 / 100)
    rep = go(
        st,
        bk,
        {"a": {"X": 0.1}, "b": {"X": 0.4}},
        {"a": 0.1, "b": 0.4},
        px,
        adv={"X": 5_700.0},
        part=1.0,
        rnd=True,
    )
    assert st.sleeves["a"].shares["X"] == 100
    assert st.sleeves["b"].shares["X"] == 257
    assert [f["shares"] for f in rep.fills] == [57.0]
    assert all(float(q).is_integer() for s in st.sleeves.values() for q in s.shares.values())


@pytest.mark.parametrize("cm", [FREE, RICH])
def test_repeated_whole_share_rebalance_makes_no_trades(cm):
    st, bk = PortfolioState.all_cash(100_000.0, ["s"]), ExternalBook(100_000.0)
    px = {"A": 123.45, "B": 67.89}
    w = {"s": {"A": 0.55, "B": 0.4}}
    go(st, bk, w, {"s": 1.0}, px, cm=cm, rnd=True)
    before = dict(st.sleeves["s"].shares)
    for _ in range(3):
        rep = go(st, bk, w, {"s": 1.0}, px, cm=cm, rnd=True)
        assert rep.fills == []
        assert st.sleeves["s"].shares == before


def test_no_systematic_rounding_loss_over_random_targets():
    rng = np.random.default_rng(7)
    for _ in range(300):
        k = int(rng.integers(1, 5))
        prices = {f"A{i}": float(rng.choice([1.0, 9.99, 50.0, 100.0, 777.0])) for i in range(k)}
        raw = rng.dirichlet(np.ones(k)) * rng.uniform(0.3, 1.0)
        w = {a: float(x) for a, x in zip(prices, raw, strict=True)}
        eq = float(rng.choice([25_000.0, 100_000.0, 1_000_000.0]))
        st, bk = PortfolioState.all_cash(eq, ["s"]), ExternalBook(eq)
        go(st, bk, {"s": w}, {"s": 1.0}, prices, rnd=True)
        for a, x in w.items():
            assert st.sleeves["s"].shares.get(a, 0.0) == math.floor(
                x * eq / prices[a] + 1e-12 * x * eq / prices[a]
            )


# ---------- 1.2 risk headroom ----------


def half_in_a():
    """$100,000 equity: sleeve s holds $50,000 of A (500 @ 100), $50,000 residual cash."""
    st = PortfolioState({"s": SleeveState(0.0, {"A": 500.0})}, 50_000.0)
    return st, book_of(st)


PX = {"A": 100.0, "B": 100.0, "C": 100.0}
THIN_A = {"A": 1_000.0, "B": 1e12, "C": 1e12}  # $1,000 of A can be sold at participation 1.0


def test_reviewer_case_blocked_sale_does_not_buy_with_protected_cash():
    st, bk = half_in_a()
    rep = go(
        st, bk, {"s": {"B": 0.5}}, {"s": 0.5}, PX, adv=THIN_A, part=1.0, limits=ConstraintSet(max_gross=0.5)
    )
    assert val(st, PX) == pytest.approx(50_000.0)  # gross stays at 50%
    assert st.sleeves["s"].shares["A"] * 100 == pytest.approx(49_000.0)
    assert st.sleeves["s"].shares["B"] * 100 == pytest.approx(1_000.0)
    assert st.cash == pytest.approx(50_000.0)
    assert ("s", "A", "participation") in why(rep)
    assert ("s", "B", "risk:sleeve_budget:s") in why(rep)
    assert rep.exposure["pre"]["total"] == pytest.approx(0.5)
    assert rep.exposure["target"]["total"] == pytest.approx(0.5)
    assert rep.exposure["executed"]["total"] == pytest.approx(0.5)


def test_portfolio_gross_limit_alone_also_blocks_the_avoidable_exposure():
    st, bk = half_in_a()
    rep = go(
        st,
        bk,
        {"s": {"B": 0.5}},
        {"s": 0.5},
        PX,
        adv=THIN_A,
        part=1.0,
        limits=ConstraintSet(max_gross=0.5),
        headroom=False,
    )
    assert val(st, PX) == pytest.approx(50_000.0)
    assert ("s", "B", "risk:gross") in why(rep)


def test_without_any_headroom_rule_the_old_behaviour_is_still_reachable():
    st, bk = half_in_a()
    go(st, bk, {"s": {"B": 0.5}}, {"s": 0.5}, PX, adv=THIN_A, part=1.0, headroom=False)
    assert val(st, PX) == pytest.approx(99_000.0)  # only on explicit opt-out


def test_zero_liquidity_in_the_asset_being_sold_means_no_purchase():
    st, bk = half_in_a()
    rep = go(st, bk, {"s": {"B": 0.5}}, {"s": 0.5}, PX, adv={"A": 0.0, "B": 1e12}, part=1.0)
    assert st.sleeves["s"].shares == {"A": 500.0}
    assert rep.fills == []
    assert ("s", "A", "adv_unavailable") in why(rep)


def test_partial_liquidity_in_two_assets_funds_only_what_was_sold():
    st = PortfolioState({"s": SleeveState(0.0, {"A": 300.0, "B": 300.0})}, 40_000.0)
    bk = book_of(st)
    go(st, bk, {"s": {"C": 0.6}}, {"s": 0.6}, PX, adv={"A": 2_000.0, "B": 500.0, "C": 1e12}, part=1.0)
    assert st.sleeves["s"].shares["C"] * 100 == pytest.approx(2_500.0)
    assert val(st, PX) == pytest.approx(60_000.0)


def test_budget_increase_legitimately_uses_residual_cash():
    st, bk = half_in_a()
    go(st, bk, {"s": {"B": 0.8}}, {"s": 0.8}, PX, adv=THIN_A, part=1.0)
    assert st.sleeves["s"].shares["B"] * 100 == pytest.approx(31_000.0)  # 80,000 - 49,000 still held
    assert val(st, PX) == pytest.approx(80_000.0)


def test_fresh_budget_from_residual_cash_is_invested_in_full():
    st = PortfolioState.all_cash(100_000.0, ["s"])
    bk = ExternalBook(100_000.0)
    go(st, bk, {"s": {"A": 0.3, "B": 0.4}}, {"s": 0.7}, PX, limits=ConstraintSet(max_gross=0.7))
    assert val(st, PX) == pytest.approx(70_000.0, rel=1e-9)


def test_budget_reduction_with_trapped_position_buys_nothing():
    st, bk = half_in_a()
    rep = go(st, bk, {"s": {"A": 0.2}}, {"s": 0.2}, PX, adv=THIN_A, part=1.0)
    assert st.sleeves["s"].shares == {"A": 490.0}
    assert st.cash == pytest.approx(51_000.0)
    assert any(r["symbol"] == "A" for r in rep.residual)


def test_sleeve_closure_with_trapped_position():
    st, bk = half_in_a()
    rep = go(st, bk, {"s": {}}, {"s": 0.0}, PX, adv=THIN_A, part=1.0)
    assert st.sleeves["s"].shares["A"] == 490.0
    assert st.sleeves["s"].cash == pytest.approx(0.0)
    assert rep.exposure["target"]["total"] == 0.0
    assert rep.exposure["executed"]["total"] == pytest.approx(0.49)


def test_two_sleeves_sharing_a_driver():
    st = PortfolioState({"x": SleeveState(0.0, {"A": 500.0}), "y": SleeveState(0.0, {})}, 50_000.0)
    bk = book_of(st)
    lim = ConstraintSet(
        max_gross=1.0,
        driver_limits=(DriverLimit("ai", 0.5),),
        drivers={"A": frozenset({"ai"}), "B": frozenset({"ai"})},
    )
    rep = go(
        st, bk, {"x": {"A": 0.2}, "y": {"B": 0.3}}, {"x": 0.2, "y": 0.3}, PX, adv=THIN_A, part=1.0, limits=lim
    )
    ai = (st.sleeves["x"].shares["A"] + st.sleeves["y"].shares.get("B", 0.0)) * 100
    assert ai == pytest.approx(50_000.0)  # 49,000 trapped + 1,000 new; not 79,000
    assert ("y", "B", "risk:driver:ai") in why(rep)


def test_gross_and_single_name_bind_together():
    st = PortfolioState.all_cash(100_000.0, ["s"])
    bk = ExternalBook(100_000.0)
    lim = ConstraintSet(max_gross=0.6, max_single_name=0.25)
    go(st, bk, {"s": {"A": 0.4, "B": 0.4}}, {"s": 0.8}, PX, limits=lim)
    assert st.sleeves["s"].shares["A"] * 100 <= 25_000.0 * (1 + 1e-9)
    assert st.sleeves["s"].shares["B"] * 100 <= 25_000.0 * (1 + 1e-9)


def test_overlapping_drivers_are_each_respected():
    st = PortfolioState.all_cash(100_000.0, ["s"])
    bk = ExternalBook(100_000.0)
    tags = {"A": frozenset({"x", "y"}), "B": frozenset({"y"}), "C": frozenset()}
    lim = ConstraintSet(
        max_gross=1.0, driver_limits=(DriverLimit("x", 0.3), DriverLimit("y", 0.4)), drivers=tags
    )
    go(st, bk, {"s": {"A": 0.35, "B": 0.25, "C": 0.2}}, {"s": 0.8}, PX, limits=lim)
    sh = st.sleeves["s"].shares
    assert sh["A"] * 100 <= 30_000.0 * (1 + 1e-9)
    assert (sh["A"] + sh["B"]) * 100 <= 40_000.0 * (1 + 1e-9)
    assert sh["C"] * 100 == pytest.approx(20_000.0, rel=1e-9)  # untagged asset is not cut


def test_unchanged_sleeve_with_drift_counts_against_gross():
    # sleeve "old" is not in the targets; its A has drifted up to $60,000
    st = PortfolioState({"old": SleeveState(0.0, {"A": 600.0}), "new": SleeveState(0.0, {})}, 40_000.0)
    bk = book_of(st)
    rep = go(st, bk, {"new": {"B": 0.3}}, {"new": 0.3}, PX, limits=ConstraintSet(max_gross=0.7))
    assert val(st, PX) == pytest.approx(70_000.0, rel=1e-9)
    assert ("new", "B", "risk:gross") in why(rep)


def test_existing_passive_breach_allows_risk_reducing_sales():
    # A rallied to 70% against a 50% single-name limit; selling back is never blocked
    st = PortfolioState({"s": SleeveState(0.0, {"A": 700.0})}, 30_000.0)
    bk = book_of(st)
    go(st, bk, {"s": {"A": 0.5}}, {"s": 1.0}, PX, limits=ConstraintSet(max_single_name=0.5))
    assert st.sleeves["s"].shares["A"] * 100 == pytest.approx(50_000.0, rel=1e-9)


def test_buys_during_a_breach_cannot_add_to_it():
    st = PortfolioState({"s": SleeveState(0.0, {"A": 700.0})}, 30_000.0)
    bk = book_of(st)
    lim = ConstraintSet(max_gross=0.6)
    rep = go(
        st,
        bk,
        {"s": {"A": 0.5, "B": 0.3}},
        {"s": 0.8},
        PX,
        adv={"A": 5_000.0, "B": 1e12},
        part=1.0,
        limits=lim,
    )
    # A can only fall to 65%; gross may stay at max(60%, 65%) but no B is added on top
    assert val(st, PX) == pytest.approx(65_000.0, rel=1e-9)
    assert st.sleeves["s"].shares.get("B", 0.0) == pytest.approx(0.0, abs=1e-9)
    assert ("s", "B", "risk:gross") in why(rep) or ("s", "B", "risk:sleeve_budget:s") in why(rep)


def test_risk_headroom_with_costs_and_whole_shares():
    st, bk = half_in_a()
    go(
        st,
        bk,
        {"s": {"B": 0.5}},
        {"s": 0.5},
        PX,
        cm=RICH,
        adv=THIN_A,
        part=1.0,
        rnd=True,
        limits=ConstraintSet(max_gross=0.5),
    )
    eq = st.equity(PX)
    assert val(st, PX) <= max(0.5 * eq, 50_000.0) + 1e-6
    assert all(float(q).is_integer() for q in st.sleeves["s"].shares.values())


def test_missing_execution_price_counts_the_untradeable_position_at_its_last_mark():
    st, bk = half_in_a()
    px = {"A": float("nan"), "B": 100.0}
    rep = rebalance(
        st,
        bk,
        PortfolioTargets(D, {"s": {"B": 0.5}}, {"s": 0.5}),
        px,
        session=D,
        cost_model=FREE,
        ref_marks={"A": 100.0},
    )
    assert st.sleeves["s"].shares.get("B", 0.0) == pytest.approx(0.0, abs=1e-9)
    assert ("s", "A", "no_execution_price") in why(rep)


def test_engine_reports_realized_exposure_and_flags_unavoidable_breach():
    idx = pd.bdate_range("2024-01-01", periods=6)
    close = pd.DataFrame({"A": 100.0, "B": 100.0}, index=idx)
    vol = pd.DataFrame({"A": 1e9, "B": 1e9}, index=idx)
    vol.loc[idx[2] :, "A"] = 10.0  # A becomes illiquid after the first trade
    sched = {
        idx[0]: PortfolioTargets(idx[0], {"s": {"A": 0.5}}, {"s": 0.5}),
        idx[2]: PortfolioTargets(idx[2], {"s": {"B": 0.5}}, {"s": 0.5}),
    }
    lim = ConstraintSet(max_gross=0.5)
    res = run_portfolio(
        close.copy(),
        close,
        sched,
        volume=vol,
        initial_cash=100_000.0,
        cost_model=FREE,
        participation=1.0,
        adv_window=1,
        execution_limits=lim,
        post_trade_constraints=lim,
    )
    assert res.weights.iloc[-1].sum() <= 0.5 + 1e-6
    rep = res.reports[-1]
    assert set(rep.exposure) == {"pre", "target", "executed", "realized"}
    assert rep.exposure["realized"]["total"] <= 0.5 + 1e-6


# ---------- 1.3 adversarial ----------


def _rand_state(rng, assets):
    sleeves = {}
    for s in ("a", "b", "c")[: int(rng.integers(1, 4))]:
        sh = {a: float(rng.integers(0, 400)) for a in assets if rng.random() < 0.5}
        sleeves[s] = SleeveState(float(rng.integers(0, 3)) * 1_000.0, sh)
    return PortfolioState(sleeves, float(rng.integers(0, 60)) * 1_000.0)


@pytest.mark.parametrize("seed", range(80))
def test_random_constrained_execution_never_adds_avoidable_exposure(seed):
    rng = np.random.default_rng(5000 + seed)
    assets = ["A", "B", "C", "D"]
    st = _rand_state(rng, assets)
    bk = book_of(st)
    px = {a: float(rng.choice([5.0, 50.0, 120.0, 999.0])) for a in assets}
    if rng.random() < 0.15:
        px["D"] = float("nan")
    eq = st.equity({a: (v if v == v else 0.0) for a, v in px.items()})
    present = [s for s in st.sleeves if rng.random() < 0.8] or [next(iter(st.sleeves))]
    raw = rng.dirichlet(np.ones(len(present) + 1))
    budgets = {s: float(raw[i]) for i, s in enumerate(present)}
    weights = {}
    for s in present:
        pick = [a for a in assets if rng.random() < 0.6]
        if pick:
            ww = rng.dirichlet(np.ones(len(pick))) * budgets[s]
            weights[s] = {a: float(x) for a, x in zip(pick, ww, strict=True)}
        else:
            weights[s] = {}
    adv = {a: float(rng.choice([0.0, 2_000.0, 20_000.0, 1e12])) for a in assets}
    tags = {a: frozenset(t for t in ("x", "y") if rng.random() < 0.5) for a in assets}
    lim = ConstraintSet(
        max_gross=float(rng.uniform(0.3, 1.0)),
        max_single_name=float(rng.uniform(0.15, 0.6)),
        driver_limits=(
            DriverLimit("x", float(rng.uniform(0.2, 0.7))),
            DriverLimit("y", float(rng.uniform(0.2, 0.7))),
        ),
        drivers=tags,
    )
    cm = RICH if rng.random() < 0.5 else FREE
    rnd = bool(rng.random() < 0.5)
    pre = {a: sum(s.shares.get(a, 0.0) for s in st.sleeves.values()) for a in assets}
    pre_sleeve = {s: dict(st.sleeves[s].shares) for s in st.sleeves}
    mark = {a: (px[a] if px[a] == px[a] else 0.0) for a in assets}
    rep = go(st, bk, weights, budgets, px, cm=cm, adv=adv, part=1.0, rnd=rnd, limits=lim)
    post = {a: sum(s.shares.get(a, 0.0) for s in st.sleeves.values()) for a in assets}
    eq_post = st.equity(mark)
    tol = 1e-6 * max(1.0, eq)

    def exposure(q, members):
        return sum(q[a] * mark[a] for a in members)

    groups = [(assets, lim.max_gross)] + [([a], lim.max_single_name) for a in assets]
    groups += [([a for a in assets if dl.driver in tags[a]], dl.max_weight) for dl in lim.driver_limits]
    for members, cap in groups:
        assert exposure(post, members) <= max(cap * eq_post, exposure(pre, members)) + tol
    for s in present:
        before = sum(q * mark[a] for a, q in pre_sleeve[s].items())
        after = sum(q * mark[a] for a, q in st.sleeves[s].shares.items())
        assert after <= max(budgets[s] * eq, before) + tol
    # no cost on a trade that did not happen; internal transfers carry no cost
    assert all(f["shares"] > 0 for f in rep.fills)
    assert sum(rep.sleeve_costs.values()) == pytest.approx(rep.external_cost, abs=1e-9)
    if rnd:
        assert all(float(q).is_integer() for s in st.sleeves.values() for q in s.shares.values())
    # nothing hidden: every asset whose holding missed its target by more than a share
    # either has a shortfall or was blocked by its price
    flagged = {(r.get("sleeve"), r["symbol"]) for r in rep.shortfalls}
    assert not any(part == "unattributed" for *_x, part in why(rep))
    for s in present:
        for a in assets:
            if not (px[a] == px[a]):
                continue
            want = weights[s].get(a, 0.0) * eq / px[a]
            have = st.sleeves[s].shares.get(a, 0.0)
            if have + 1.0 < want * (1 - 1e-6) and (s, a) not in flagged:
                # below target without a recorded reason is only allowed when the sleeve's
                # capital was scaled down for unchanged sleeves
                assert any("budgets scaled" in n for n in rep.notes), (s, a, want, have)


def test_small_exhaustive_whole_share_cases_are_maximal():
    """Every (cash, price, weight) in a small grid: no affordable share is left unbought."""
    cm = CostModel(half_spread_bps=0.0, impact_coef=0.0, commission_per_share=0.01, min_commission=1.0)
    for cash, price, w in itertools.product(
        (500.0, 1_234.0, 10_000.0), (3.0, 47.0, 250.0, 999.0), (0.25, 0.5, 1.0)
    ):
        st, bk = PortfolioState.all_cash(cash, ["s"]), ExternalBook(cash)
        go(st, bk, {"s": {"A": w}}, {"s": 1.0}, {"A": price}, cm=cm, rnd=True)
        q = st.sleeves["s"].shares.get("A", 0.0)
        target = math.floor(w * cash / price + 1e-9)
        if q < target:
            nxt = q + 1
            assert (
                nxt * price
                + cm.cost("A", nxt * price, price, is_sell=False, daily_vol=0.0, adv_dollars=float("nan"))
                > cash
            )
