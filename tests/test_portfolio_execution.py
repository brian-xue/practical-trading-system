"""Phase 3 M1 correction round (2026-12-23): execution feasibility, missing prices, timing.

Every multi-step test checks the accounting invariants; every single-step test also checks
that no account holds negative cash or shares and that market fills respect capacity.
"""

import math

import numpy as np
import pandas as pd
import pytest

from pts.backtest.costs import CostModel
from pts.backtest.simulator import simulate
from pts.portfolio import (
    Delisting,
    ExternalBook,
    PortfolioState,
    PortfolioTargets,
    PricePolicy,
    SleeveState,
    StalePriceError,
    check_invariants,
    missing_price_report,
    rebalance,
    run_portfolio,
)

D = pd.Timestamp("2024-01-02")
FREE = CostModel(half_spread_bps=0.0, impact_coef=0.0)
RICH = CostModel(
    half_spread_bps=5.0, impact_coef=0.1, commission_per_share=0.005, min_commission=1.0, sell_fee_bps=0.3
)
TOL = 1e-7


def step(state, book, weights, budgets, px, *, cm=FREE, adv=None, part=None, rnd=False, dvol=None, band=0.0):
    t = PortfolioTargets(D, weights, budgets)
    rep = rebalance(
        state,
        book,
        t,
        px,
        session=D,
        cost_model=cm,
        adv=adv,
        participation=part,
        round_shares=rnd,
        daily_vol=dvol,
        band=band,
    )
    check_feasible(state, book, px, rep, adv, part)
    return rep


def check_feasible(state, book, px, rep, adv, part):
    marks = {a: px.get(a, float("nan")) for a in set(px) | set(book.shares)}
    probs = check_invariants(
        state, book, marks, cost_charged=rep.external_cost, cost_allocated=sum(rep.sleeve_costs.values())
    )
    assert probs == []
    scale = max(1.0, abs(state.equity({a: (v if math.isfinite(v) else 0.0) for a, v in marks.items()})))
    assert book.cash >= -TOL * scale
    assert state.residual_cash >= -TOL * scale
    for st in state.sleeves.values():
        assert st.cash >= -TOL * scale
        assert all(q >= -1e-9 for q in st.shares.values())
    assert all(q >= -1e-9 for q in book.shares.values())
    if part is not None:
        for f in rep.fills:
            a = f["symbol"]
            v = (adv or {}).get(a, float("nan"))
            capacity = part * v if (v == v and v > 0) else 0.0
            assert f["notional"] <= capacity * (1 + 1e-9) + 1e-9


def one(cash=0.0, residual=0.0, **shares):
    return PortfolioState({"s": SleeveState(cash, dict(shares))}, residual), ExternalBook(
        cash + residual, dict(shares)
    )


def reasons(rep):
    """(sleeve, symbol, reason) per shortfall; a combined reason such as
    ``cash+risk:sleeve_budget:s`` contributes one entry per component."""
    return {(r.get("sleeve"), r["symbol"], part) for r in rep.shortfalls for part in r["reason"].split("+")}


# ---------- 1.1 realized-proceeds execution ----------


def test_reviewer_case_rotation_from_illiquid_to_liquid_stays_cash_feasible():
    st, bk = one(A=1000.0)  # $100,000 in A
    px = {"A": 100.0, "B": 50.0}
    rep = step(st, bk, {"s": {"B": 1.0}}, {"s": 1.0}, px, adv={"A": 1000.0, "B": 1e12}, part=1.0)
    sold = next(f for f in rep.fills if f["symbol"] == "A")
    bought = next(f for f in rep.fills if f["symbol"] == "B")
    assert sold["notional"] == pytest.approx(1000.0)
    assert bought["notional"] == pytest.approx(1000.0, rel=1e-9)  # only what the sale paid for
    assert bk.cash == pytest.approx(0.0, abs=1e-6)
    assert ("s", "A", "participation") in reasons(rep)
    assert ("s", "B", "cash") in reasons(rep)
    # the sleeve is also at its capital (99,000 of A still held): both limits bind
    assert ("s", "B", "risk:sleeve_budget:s") in reasons(rep)
    left = {r["symbol"]: r for r in rep.residual}
    assert left["A"]["actual"] == pytest.approx(0.99) and left["A"]["target"] == 0.0


def test_reviewer_case_through_the_engine_never_goes_negative():
    idx = pd.bdate_range("2024-01-01", periods=8)
    close = pd.DataFrame({"A": 100.0, "B": 50.0}, index=idx)
    volume = pd.DataFrame({"A": 1e9, "B": 1e9}, index=idx)
    volume.iloc[2:, 0] = 10.0  # A: $1,000 a day once the rotation starts
    sched = {
        idx[0]: PortfolioTargets(idx[0], {"s": {"A": 1.0}}, {"s": 1.0}),
        idx[3]: PortfolioTargets(idx[3], {"s": {"B": 1.0}}, {"s": 1.0}),
    }
    r = run_portfolio(close, close, sched, cost_model=FREE, volume=volume, participation=1.0, adv_window=1)
    assert (r.cash >= -1e-6).all()
    assert r.positions["A"].iloc[-1] == pytest.approx(990.0)
    assert r.equity.iloc[-1] == pytest.approx(100_000.0)


def test_unrestricted_sells_restricted_buys_keep_unspent_cash_in_the_sleeve():
    st, bk = one(A=1000.0)
    px = {"A": 100.0, "B": 50.0}
    rep = step(st, bk, {"s": {"B": 1.0}}, {"s": 1.0}, px, adv={"A": 1e12, "B": 5000.0}, part=0.5)
    assert bk.shares["A"] == pytest.approx(0.0)
    assert bk.shares["B"] == pytest.approx(50.0)  # 0.5 x $5,000 / $50
    assert st.sleeves["s"].cash == pytest.approx(100_000 - 2500.0)
    assert ("s", "B", "participation") in reasons(rep)


def test_both_sides_restricted():
    st, bk = one(A=1000.0)
    px = {"A": 100.0, "B": 50.0}
    step(st, bk, {"s": {"B": 1.0}}, {"s": 1.0}, px, adv={"A": 3000.0, "B": 1000.0}, part=1.0)
    assert bk.shares["A"] == pytest.approx(970.0)
    assert bk.shares["B"] == pytest.approx(20.0)
    assert bk.cash == pytest.approx(2000.0)


def test_buy_capacity_never_spends_unfilled_sale_proceeds_across_sleeves():
    # sleeve s1 sells illiquid A to fund B; sleeve s2 holds cash and is unchanged in size
    st = PortfolioState({"s1": SleeveState(0.0, {"A": 500.0}), "s2": SleeveState(50_000.0, {})}, 0.0)
    bk = ExternalBook(50_000.0, {"A": 500.0})
    px = {"A": 100.0, "B": 50.0}
    w = {"s1": {"B": 0.5}, "s2": {}}
    step(st, bk, w, {"s1": 0.5, "s2": 0.5}, px, adv={"A": 2000.0, "B": 1e12}, part=1.0)
    assert bk.shares["A"] == pytest.approx(480.0)
    assert st.sleeves["s2"].cash == pytest.approx(50_000.0)  # nobody borrowed s2's cash
    assert bk.shares.get("B", 0.0) * 50 == pytest.approx(2000.0, rel=1e-9)


def test_multiple_sleeves_trading_overlapping_assets_with_crossing():
    st = PortfolioState({"s1": SleeveState(0.0, {"A": 300.0}), "s2": SleeveState(0.0, {"B": 600.0})}, 0.0)
    bk = ExternalBook(0.0, {"A": 300.0, "B": 600.0})
    px = {"A": 100.0, "B": 50.0}
    w = {"s1": {"B": 0.5}, "s2": {"A": 0.5}}  # a swap: everything crosses
    rep = step(st, bk, w, {"s1": 0.5, "s2": 0.5}, px, adv={"A": 0.0, "B": 0.0}, part=0.1)
    assert rep.fills == []
    assert st.sleeves["s1"].shares["B"] == pytest.approx(600.0)
    assert st.sleeves["s2"].shares["A"] == pytest.approx(300.0)


def test_crossing_combined_with_external_partial_fill():
    st = PortfolioState({"s1": SleeveState(0.0, {"X": 100.0}), "s2": SleeveState(3000.0, {})}, 0.0)
    bk = ExternalBook(3000.0, {"X": 100.0})
    px = {"X": 10.0}
    # s1 sells all 100; s2 wants 400 (100 crossed + 300 from the market, capped at 50)
    rep = step(
        st, bk, {"s1": {}, "s2": {"X": 4000 / 4000}}, {"s1": 0.0, "s2": 1.0}, px, adv={"X": 1000.0}, part=0.5
    )
    assert rep.crosses[0]["shares"] == pytest.approx(100.0)
    assert [(f["side"], f["shares"]) for f in rep.fills] == [("buy", pytest.approx(50.0))]
    assert st.sleeves["s2"].shares["X"] == pytest.approx(150.0)
    short = next(r for r in rep.shortfalls if r["reason"] == "participation")
    assert short["wanted"] == pytest.approx(400.0) and short["filled"] == pytest.approx(150.0)


def test_rich_costs_with_minimum_commission_reconcile_and_stay_feasible():
    st, bk = one(A=1000.0)
    px = {"A": 100.0, "B": 50.0, "C": 20.0}
    rep = step(
        st,
        bk,
        {"s": {"B": 0.5, "C": 0.5}},
        {"s": 1.0},
        px,
        cm=RICH,
        adv={"A": 5e4, "B": 1e7, "C": 2e3},
        part=0.2,
        dvol={"A": 0.02, "B": 0.02, "C": 0.03},
    )
    assert rep.external_cost > 3.0  # three fills, $1 minimum each at least
    assert sum(rep.sleeve_costs.values()) == pytest.approx(rep.external_cost)


def test_minimum_commission_larger_than_sale_proceeds_drops_the_sale():
    st, bk = one(X=0.05)  # $0.50 position, no cash anywhere
    rep = step(
        st, bk, {"s": {}}, {"s": 1.0}, {"X": 10.0}, cm=CostModel(0.0, impact_coef=0.0, min_commission=1.0)
    )
    assert rep.fills == []
    assert ("s", "X", "cost_exceeds_proceeds") in reasons(rep)


def test_zero_available_liquidity_trades_nothing_externally():
    st, bk = one(cash=10_000.0)
    rep = step(st, bk, {"s": {"X": 1.0}}, {"s": 1.0}, {"X": 10.0}, adv={"X": 0.0}, part=0.1)
    assert rep.fills == [] and bk.cash == pytest.approx(10_000.0)
    assert ("s", "X", "adv_unavailable") in reasons(rep)


@pytest.mark.parametrize("adv", [{}, {"X": float("nan")}])
def test_missing_adv_means_zero_capacity_only_when_participation_is_set(adv):
    st, bk = one(cash=10_000.0)
    rep = step(st, bk, {"s": {"X": 1.0}}, {"s": 1.0}, {"X": 10.0}, adv=adv, part=0.1)
    assert rep.fills == []
    st, bk = one(cash=10_000.0)
    rep = step(st, bk, {"s": {"X": 1.0}}, {"s": 1.0}, {"X": 10.0}, adv=adv, part=None)
    assert bk.shares["X"] == pytest.approx(1000.0, rel=1e-9)


def test_integer_shares_with_partial_fills_and_crossing():
    st = PortfolioState(
        {
            "s1": SleeveState(0.0, {"X": 7.0}),
            "s2": SleeveState(0.0, {"X": 0.0}),
            "s3": SleeveState(0.0, {"X": 0.0}),
        },
        1000.0,
    )
    bk = ExternalBook(1000.0, {"X": 7.0})
    px = {"X": 10.0}
    w = {"s1": {}, "s2": {"X": 0.5}, "s3": {"X": 0.5}}
    rep = step(st, bk, w, {"s1": 0.0, "s2": 0.5, "s3": 0.5}, px, adv={"X": 33.0}, part=1.0, rnd=True)
    for st_ in st.sleeves.values():
        assert all(float(q).is_integer() for q in st_.shares.values())
    for f in rep.fills:
        assert float(f["shares"]).is_integer()


def test_budget_cut_with_illiquid_holdings_leaves_recorded_residual_exposure():
    st = PortfolioState({"old": SleeveState(0.0, {"A": 800.0}), "new": SleeveState(20_000.0, {})}, 0.0)
    bk = ExternalBook(20_000.0, {"A": 800.0})
    px = {"A": 100.0, "B": 10.0}
    w = {"old": {}, "new": {"B": 1.0}}  # liquidate "old", give everything to "new"
    rep = step(st, bk, w, {"old": 0.0, "new": 1.0}, px, adv={"A": 5000.0, "B": 1e12}, part=1.0)
    assert bk.shares["A"] == pytest.approx(750.0)
    res = {(r["sleeve"], r["symbol"]) for r in rep.residual}
    assert ("old", "A") in res
    # "new" spends its own cash plus the $5,000 that actually came in, no more
    assert bk.shares["B"] * 10 == pytest.approx(25_000.0, rel=1e-9)


@pytest.mark.parametrize("seed", range(60))
def test_random_execution_is_cash_feasible_and_conserves_value(seed):
    rng = np.random.default_rng(1000 + seed)
    assets = ["A", "B", "C", "D"]
    sleeves = ["s1", "s2", "s3"]
    px = {a: float(rng.uniform(5, 200)) for a in assets}
    if rng.random() < 0.2:
        px["D"] = float("nan")
    rnd = bool(rng.random() < 0.3)
    hold = {
        s: {a: float(np.floor(rng.uniform(0, 300))) if rng.random() < 0.6 else 0.0 for a in assets}
        for s in sleeves
    }
    st = PortfolioState(
        {s: SleeveState(float(rng.uniform(0, 5000)), hold[s]) for s in sleeves}, float(rng.uniform(0, 5000))
    )
    tot = {a: sum(hold[s][a] for s in sleeves) for a in assets}
    bk = ExternalBook(st.cash, tot)
    budgets = dict(zip(sleeves, rng.dirichlet(np.ones(3)) * rng.uniform(0.5, 1.0), strict=True))
    w = {}
    for s in sleeves:
        k = rng.integers(0, 4)
        names = list(rng.choice(assets, size=k, replace=False))
        ws = rng.dirichlet(np.ones(k)) * budgets[s] * rng.uniform(0.3, 1.0) if k else []
        w[s] = {a: float(x) for a, x in zip(names, ws, strict=True)}
    adv = {}
    for a in assets:
        u = rng.random()
        adv[a] = 0.0 if u < 0.15 else (float("nan") if u < 0.25 else float(rng.uniform(1e2, 1e6)))
    part = None if rng.random() < 0.2 else float(rng.uniform(0.01, 0.5))
    cm = RICH if rng.random() < 0.5 else CostModel(half_spread_bps=float(rng.uniform(0, 20)), impact_coef=0.1)
    dvol = {a: float(rng.uniform(0.005, 0.05)) for a in assets}
    marks = {a: (v if math.isfinite(v) else 0.0) for a, v in px.items()}
    before = st.equity(marks)
    rep = step(st, bk, w, budgets, px, cm=cm, adv=adv, part=part, rnd=rnd, dvol=dvol)
    assert st.equity(marks) == pytest.approx(before - rep.external_cost, abs=1e-6)
    assert all(f["symbol"] != "D" or math.isfinite(px["D"]) for f in rep.fills)


# ---------- 1.2 missing and stale prices ----------


def flat(n=10, cols=("A", "B")):
    idx = pd.bdate_range("2024-01-01", periods=n)
    return pd.DataFrame({c: 100.0 for c in cols}, index=idx)


def hold_a(idx):
    return {idx[0]: PortfolioTargets(idx[0], {"s": {"A": 1.0}}, {"s": 1.0})}


def test_temporarily_missing_close_is_carried_not_zero():
    close = flat()
    close.iloc[4, 0] = np.nan
    r = run_portfolio(close, close, hold_a(close.index), cost_model=FREE)
    assert r.equity.min() == pytest.approx(100_000.0)
    assert r.mark_age.iloc[4, 0] == 1.0
    assert r.stale_value.iloc[4] == pytest.approx(100_000.0)
    assert any(f["kind"] == "stale_mark" for f in r.flags)


def test_legacy_policy_keeps_the_simulator_zero_mark_for_comparison():
    close = flat()
    close.iloc[4, 0] = np.nan
    t = pd.DataFrame({"A": [1.0], "B": [0.0]}, index=close.index[:1])
    legacy = simulate(close, close, t, cost_model=FREE)
    assert legacy.equity.iloc[4] == pytest.approx(0.0, abs=1e-6)  # documented legacy behaviour
    r = run_portfolio(close, close, hold_a(close.index), cost_model=FREE, price_policy=PricePolicy.legacy())
    assert np.allclose(r.equity, legacy.equity)


def test_stale_beyond_limit_raises_or_flags():
    close = flat(14)
    close.iloc[3:12, 0] = np.nan
    with pytest.raises(StalePriceError):
        run_portfolio(close, close, hold_a(close.index), cost_model=FREE)
    r = run_portfolio(
        close,
        close,
        hold_a(close.index),
        cost_model=FREE,
        price_policy=PricePolicy(max_stale_sessions=3, on_stale_limit="carry_flagged"),
    )
    assert any(f["kind"] == "stale_beyond_limit" for f in r.flags)
    assert r.equity.min() == pytest.approx(100_000.0)


def test_stale_limit_ignores_assets_not_held():
    close = flat(14)
    close.iloc[2:, 1] = np.nan  # B never trades again but is not held
    r = run_portfolio(close, close, hold_a(close.index), cost_model=FREE)
    assert r.equity.iloc[-1] == pytest.approx(100_000.0)


@pytest.mark.parametrize("value", [0.0, 40.0])
def test_delisting_is_the_only_way_to_a_write_off(value):
    close = flat()
    close.iloc[5:, 0] = np.nan
    r = run_portfolio(
        close, close, hold_a(close.index), cost_model=FREE, delistings={"A": Delisting(close.index[5], value)}
    )
    assert r.equity.iloc[5:].tolist() == pytest.approx([1000.0 * value] * 5, abs=1e-6)
    assert r.positions["A"].iloc[-1] == 0.0
    assert [f["kind"] for f in r.flags if f["symbol"] == "A"].count("delisted") == 1


@pytest.mark.parametrize("bad", [0.0, -5.0, np.inf])
def test_non_positive_or_infinite_close_is_missing_not_a_loss(bad):
    close = flat()
    close.iloc[4, 0] = bad
    r = run_portfolio(close, close, hold_a(close.index), cost_model=FREE)
    assert r.equity.iloc[4] == pytest.approx(100_000.0)


def test_missing_open_means_no_trade_for_that_asset_only():
    close = flat()
    open_ = close.copy()
    open_.iloc[1, 0] = np.nan  # A has no open on the execution session
    sched = {close.index[0]: PortfolioTargets(close.index[0], {"s": {"A": 0.5, "B": 0.5}}, {"s": 1.0})}
    r = run_portfolio(open_, close, sched, cost_model=FREE)
    assert set(r.trades.symbol) == {"B"}
    assert ("s", "A", "no_execution_price") in reasons(r.reports[0])
    legacy = run_portfolio(open_, close, sched, cost_model=FREE, price_policy=PricePolicy.legacy())
    assert set(legacy.trades.symbol) == {"A", "B"}  # legacy fills A at the close


def test_sizing_uses_the_last_mark_for_assets_that_cannot_trade():
    close = flat()
    open_ = close.copy()
    idx = close.index
    sched = {idx[0]: PortfolioTargets(idx[0], {"s": {"A": 0.5}}, {"s": 1.0})}
    sched[idx[3]] = PortfolioTargets(idx[3], {"s": {"A": 0.25, "B": 0.5}}, {"s": 1.0})
    open_.loc[idx[4], "A"] = np.nan  # A cannot trade on the execution session
    r = run_portfolio(open_, close, sched, cost_model=FREE)
    # equity is $100k (A carried at its last close), so B gets $50k, paid from cash
    assert r.positions["B"].iloc[4] * 100 == pytest.approx(50_000.0, rel=1e-9)
    assert r.positions["A"].iloc[4] == pytest.approx(500.0)
    assert ("s", "A", "no_execution_price") in reasons(r.reports[1])
    legacy = run_portfolio(open_, close, sched, cost_model=FREE, price_policy=PricePolicy.legacy())
    # the legacy convention fills A at the close instead, so it cannot be compared here;
    # with the zero-mark sizing and no fallback, B would have been sized on $50k
    assert set(legacy.trades[legacy.trades.session == idx[4]].symbol) == {"A", "B"}


def test_missing_price_report_counts_gaps():
    close = flat(8)
    close.iloc[2:5, 0] = np.nan
    rep = missing_price_report(close, close)
    assert rep.loc["A", "missing_close"] == 3 and rep.loc["A", "longest_gap"] == 3
    assert rep.loc["B", "missing_close"] == 0


def test_non_finite_targets_and_budgets_are_rejected():
    for w, b in [
        ({"s": {"A": float("nan")}}, {"s": 1.0}),
        ({"s": {}}, {"s": float("nan")}),
        ({"s": {"A": float("inf")}}, {"s": 1.0}),
        ({"s": {}}, {"s": -0.1}),
    ]:
        with pytest.raises(ValueError):
            PortfolioTargets(D, w, b)


def test_post_trade_breach_is_recorded_when_a_sale_cannot_fill():
    from pts.portfolio import ConstraintSet

    idx = pd.bdate_range("2024-01-01", periods=6)
    close = pd.DataFrame({"A": 100.0, "B": 100.0}, index=idx)
    volume = pd.DataFrame({"A": 1e9, "B": 1e9}, index=idx)
    volume.iloc[2:, 0] = 10.0  # A can sell only $1,000 a day from the second decision on
    sched = {
        idx[0]: PortfolioTargets(idx[0], {"s": {"A": 0.4}}, {"s": 1.0}),
        idx[2]: PortfolioTargets(idx[2], {"s": {"A": 0.2, "B": 0.5}}, {"s": 1.0}),
    }
    cs = ConstraintSet(max_single_name=0.3)
    r = run_portfolio(
        close,
        close,
        sched,
        cost_model=FREE,
        volume=volume,
        participation=1.0,
        adv_window=1,
        post_trade_constraints=cs,
    )
    breaches = [f for f in r.flags if f["kind"] == "post_trade_breach"]
    # the first target (0.4) breaks the 0.3 cap by itself; the second complies on paper
    # but the market takes only $1,000 of A, so A stays at 0.39 after execution
    assert [f["session"] for f in breaches] == [idx[1], idx[3]]
    assert any(sf["reason"] == "participation" for sf in breaches[1]["shortfalls"])


def test_cost_follows_filled_shares_with_integer_split():
    st = PortfolioState({"s1": SleeveState(500.0, {}), "s2": SleeveState(500.0, {})}, 0.0)
    bk = ExternalBook(1000.0, {})
    px = {"X": 10.0}
    rep = step(
        st,
        bk,
        {"s1": {"X": 0.5}, "s2": {"X": 0.5}},
        {"s1": 0.5, "s2": 0.5},
        px,
        cm=CostModel(0.0, impact_coef=0.0, min_commission=1.0),
        adv={"X": 30.0},
        part=1.0,
        rnd=True,
    )
    q1, q2 = st.sleeves["s1"].shares["X"], st.sleeves["s2"].shares["X"]
    assert q1 + q2 == 3.0
    c = rep.sleeve_costs
    assert c["s1"] / q1 == pytest.approx(c["s2"] / q2)


# ---------- 1.3 timing and causal integrity ----------


def test_future_dated_targets_under_an_earlier_key_are_rejected():
    close = flat()
    idx = close.index
    with pytest.raises(ValueError, match="must match"):
        run_portfolio(close, close, {idx[0]: PortfolioTargets(idx[3], {"s": {"A": 1.0}}, {"s": 1.0})})
    with pytest.raises(ValueError, match="must match"):
        run_portfolio(close, close, {idx[3]: PortfolioTargets(idx[0], {"s": {"A": 1.0}}, {"s": 1.0})})


def test_duplicate_unsorted_and_misaligned_inputs_are_rejected():
    close = flat()
    dup = pd.concat([close.iloc[:3], close.iloc[2:]])
    with pytest.raises(ValueError, match="duplicate"):
        run_portfolio(dup, dup, {})
    with pytest.raises(ValueError, match="increasing"):
        run_portfolio(close.iloc[::-1], close.iloc[::-1], {})
    with pytest.raises(ValueError, match="same index"):
        run_portfolio(close.iloc[1:], close, {})
    with pytest.raises(ValueError, match="same index"):
        run_portfolio(close, close, {}, volume=close.iloc[1:])
    with pytest.raises(ValueError, match="lacks"):
        run_portfolio(close[["A"]], close, {})
    with pytest.raises(ValueError, match="not in price index"):
        d = pd.Timestamp("2030-01-01")
        run_portfolio(close, close, {d: PortfolioTargets(d, {"s": {"A": 1.0}}, {"s": 1.0})})


def test_last_session_decision_is_flagged_not_silently_dropped():
    close = flat(5)
    d = close.index[-1]
    r = run_portfolio(close, close, {d: PortfolioTargets(d, {"s": {"A": 1.0}}, {"s": 1.0})})
    assert any(f["kind"] == "decision_not_executed" for f in r.flags)


def gbm(n=150, k=3, seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2024-01-01", periods=n)
    cols = [chr(65 + i) for i in range(k)]
    close = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0, 0.015, (n, k)), 0)), index=idx, columns=cols)
    open_ = close.shift(1).fillna(close) * (1 + rng.normal(0, 0.003, (n, k)))
    volume = pd.DataFrame(rng.uniform(1e3, 1e5, (n, k)), index=idx, columns=cols)
    return open_, close, volume


def sched_for(close, every=7, seed=2):
    rng = np.random.default_rng(seed)
    out = {}
    for d in close.index[25::every]:
        w = rng.dirichlet(np.ones(close.shape[1])) * 0.95
        out[d] = PortfolioTargets(
            d,
            {
                "x": {a: float(v) * 0.6 for a, v in zip(close.columns, w, strict=True)},
                "y": {close.columns[0]: 0.3},
            },
            {"x": 0.6, "y": 0.4},
        )
    return out


@pytest.mark.parametrize("what", ["open", "close", "volume"])
def test_future_perturbation_changes_nothing_up_to_the_cut(what):
    open_, close, volume = gbm()
    sched = sched_for(close)
    kw = dict(cost_model=RICH, volume=volume, participation=0.05, vol_window=30, adv_window=10)
    base = run_portfolio(open_, close, sched, **kw)
    cut = close.index[90]
    o2, c2, v2 = open_.copy(), close.copy(), volume.copy()
    after = close.index > cut
    rng = np.random.default_rng(7)
    target = {"open": o2, "close": c2, "volume": v2}[what]
    target.loc[after] = target.loc[after] * rng.uniform(0.3, 3.0, target.loc[after].shape)
    sched2 = {d: t for d, t in sched.items() if d <= cut}  # decisions after the cut may differ
    sched2.update({d: t for d, t in sched.items() if d > cut})
    alt = run_portfolio(o2, c2, sched2, **kw)
    upto = close.index <= cut
    assert np.allclose(base.equity[upto], alt.equity[upto], rtol=0, atol=1e-9)
    tb = base.trades[base.trades.session <= cut].reset_index(drop=True)
    ta = alt.trades[alt.trades.session <= cut].reset_index(drop=True)
    pd.testing.assert_frame_equal(tb, ta)


def test_irregular_calendar_executes_on_the_next_row():
    idx = pd.DatetimeIndex(["2024-01-02", "2024-01-03", "2024-01-08", "2024-01-09", "2024-01-15"])
    close = pd.DataFrame({"A": [10.0, 10.0, 11.0, 12.0, 12.0]}, index=idx)
    open_ = pd.DataFrame({"A": [10.0, 10.0, 10.5, 12.0, 12.0]}, index=idx)
    sched = {idx[1]: PortfolioTargets(idx[1], {"s": {"A": 1.0}}, {"s": 1.0})}
    r = run_portfolio(open_, close, sched, cost_model=FREE)
    assert r.trades.session.tolist() == [idx[2]]
    assert r.trades.price.tolist() == [10.5]


def test_rerun_is_deterministic():
    open_, close, volume = gbm(seed=4)
    sched = sched_for(close, seed=5)
    kw = dict(cost_model=RICH, volume=volume, participation=0.1, round_shares=True)
    a = run_portfolio(open_, close, sched, **kw)
    b = run_portfolio(open_, close, sched, **kw)
    pd.testing.assert_series_equal(a.equity, b.equity)
    pd.testing.assert_frame_equal(a.trades, b.trades)
