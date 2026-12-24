"""Phase 3 M1: sleeve accounting, netting and reconciliation."""

import math

import numpy as np
import pandas as pd
import pytest

from pts.backtest.costs import CostModel
from pts.backtest.simulator import simulate
from pts.portfolio import (
    CASH,
    AccountingError,
    ExternalBook,
    PortfolioState,
    PortfolioTargets,
    PricePolicy,
    SleeveState,
    SleeveTarget,
    cash_only,
    check_invariants,
    rebalance,
    run_portfolio,
    single_sleeve_schedule,
)

D = pd.Timestamp("2024-01-02")
FREE = CostModel(half_spread_bps=0.0, impact_coef=0.0)


def prices(n=120, k=3, seed=0, start=100.0, vol=0.01):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2024-01-01", periods=n)
    cols = [chr(65 + i) for i in range(k)]
    close = pd.DataFrame(start * np.exp(np.cumsum(rng.normal(0, vol, (n, k)), 0)), index=idx, columns=cols)
    open_ = close.shift(1).fillna(close) * (1 + rng.normal(0, 0.002, (n, k)))
    return open_, close


def two_sleeves(a_shares, b_shares, px=10.0):
    st = PortfolioState({"A": SleeveState(0.0, {"X": a_shares}), "B": SleeveState(0.0, {"X": b_shares})}, 0.0)
    return st, ExternalBook(0.0, {"X": a_shares + b_shares}), {"X": px}


def targets_for(state, px, want):  # want: sleeve -> desired shares of X, all capital in X
    eq = state.equity(px)
    w = {s: {"X": q * px["X"] / eq} for s, q in want.items()}
    return PortfolioTargets(D, w, {s: v["X"] for s, v in w.items()})


def ok(state, book, px, rep):
    return check_invariants(
        state, book, px, cost_charged=rep.external_cost, cost_allocated=sum(rep.sleeve_costs.values())
    )


# ---------- single sleeve: identical to the existing simulator ----------


@pytest.mark.parametrize("fill", ["next_open", "next_close"])
@pytest.mark.parametrize("band", [0.0, 0.02])
def test_single_sleeve_matches_simulator(fill, band):
    open_, close = prices(200, 4, seed=3)
    rng = np.random.default_rng(9)
    vol = pd.DataFrame(5e4, index=close.index, columns=close.columns)
    t = pd.DataFrame(rng.dirichlet(np.ones(4), 40) * 0.97, index=close.index[::5], columns=close.columns)
    rate = pd.Series(0.0001, index=close.index)
    cm = CostModel(half_spread_bps=5.0, impact_coef=0.1, sell_fee_bps=0.3)
    a = simulate(open_, close, t, cost_model=cm, fill=fill, band=band, cash_rate=rate, volume=vol)
    b = run_portfolio(
        open_,
        close,
        single_sleeve_schedule(t),
        cost_model=cm,
        fill=fill,
        band=band,
        cash_rate=rate,
        volume=vol,
        price_policy=PricePolicy.legacy(),
    )
    assert np.allclose(a.equity, b.equity, rtol=1e-12, atol=1e-7)
    assert np.allclose(a.positions, b.positions, atol=1e-8)
    assert np.allclose(a.costs, b.costs, atol=1e-9)
    real = a.trades[a.trades.notional > 1e-4]  # the simulator also makes ~1e-7-dollar trades
    assert len(real) == len(b.trades)
    assert np.allclose(real.notional.to_numpy(), b.trades.notional.to_numpy(), rtol=1e-9)


def test_single_asset_hand_calc():
    idx = pd.bdate_range("2024-01-01", periods=4)
    close = pd.DataFrame({"A": [10.0, 11.0, 12.0, 12.0]}, index=idx)
    open_ = pd.DataFrame({"A": [10.0, 10.5, 11.5, 12.0]}, index=idx)
    sched = {idx[0]: PortfolioTargets(idx[0], {"s": {"A": 1.0}}, {"s": 1.0})}
    r = run_portfolio(open_, close, sched, cost_model=CostModel(10.0, impact_coef=0.0), initial_cash=1000.0)
    shares = 1000 * (1 - 1e-12) / (10.5 * 1.001)
    assert r.positions["A"].iloc[1] == pytest.approx(shares, rel=1e-12)
    assert r.equity.iloc[0] == 1000.0
    assert r.sleeve_equity["s"].iloc[-1] + r.sleeve_equity[CASH].iloc[-1] == pytest.approx(r.equity.iloc[-1])


# ---------- netting ----------


def test_opposing_orders_net_to_external_sale_of_20():
    st, bk, px = two_sleeves(200.0, 100.0)
    rep = rebalance(st, bk, targets_for(st, px, {"A": 100.0, "B": 180.0}), px, session=D, cost_model=FREE)
    assert [(f["side"], f["shares"]) for f in rep.fills] == [("sell", pytest.approx(20.0))]
    assert rep.crosses[0]["shares"] == pytest.approx(80.0)
    assert st.sleeves["A"].shares["X"] == pytest.approx(100.0)
    assert st.sleeves["B"].shares["X"] == pytest.approx(180.0)
    assert bk.shares["X"] == pytest.approx(280.0)
    assert ok(st, bk, px, rep) == []


def test_complete_internal_netting_has_no_external_trade_or_cost():
    st, bk, px = two_sleeves(150.0, 50.0)
    eq_before = st.equity(px)
    tg = targets_for(st, px, {"A": 100.0, "B": 100.0})
    rep = rebalance(st, bk, tg, px, session=D, cost_model=CostModel(25.0, impact_coef=0.5))
    assert rep.fills == [] and rep.external_cost == 0.0 and rep.sleeve_costs == {}
    assert st.equity(px) == pytest.approx(eq_before, abs=1e-9)  # internal transfer is equity-neutral
    assert st.sleeve_equity("A", px) == pytest.approx(1000.0) and st.sleeve_equity("B", px) == pytest.approx(
        1000.0
    )
    assert ok(st, bk, px, rep) == []


def test_partial_netting_charges_cost_once_to_net_side():
    cm = CostModel(half_spread_bps=20.0, impact_coef=0.0)
    st, bk, px = two_sleeves(300.0, 100.0)
    rep = rebalance(st, bk, targets_for(st, px, {"A": 100.0, "B": 200.0}), px, session=D, cost_model=cm)
    ext = rep.fills[0]
    assert ext["side"] == "sell" and ext["shares"] == pytest.approx(100.0, rel=1e-6)
    assert ext["cost"] == pytest.approx(cm.cost("X", ext["notional"], 10.0, is_sell=True))
    assert set(rep.sleeve_costs) == {"A"}  # only the net seller pays
    assert sum(rep.sleeve_costs.values()) == pytest.approx(rep.external_cost)
    assert ok(st, bk, px, rep) == []


def test_changing_budgets_moves_cash_without_changing_equity():
    open_, close = prices(30, 2, seed=1)
    d0, d1 = close.index[0], close.index[10]
    sched = {
        d0: PortfolioTargets(d0, {"A": {"A": 0.6}, "B": {"B": 0.2}}, {"A": 0.6, "B": 0.4}),
        d1: PortfolioTargets(d1, {"A": {"A": 0.2}, "B": {"B": 0.6}}, {"A": 0.2, "B": 0.8}),
    }
    r = run_portfolio(open_, close, sched, cost_model=FREE)
    rep = r.reports[1]
    assert any(t["reason"] == "budget" for t in rep.transfers)
    day = close.index[11]
    w = r.weights.loc[day]
    assert w["A"] == pytest.approx(0.2, abs=0.02) and w["B"] == pytest.approx(0.6, abs=0.02)
    assert r.sleeve_equity.loc[day, "B"] / r.equity.loc[day] == pytest.approx(0.8, abs=0.02)


def test_unchanged_sleeve_keeps_shares_and_inactive_sleeve_liquidates():
    open_, close = prices(30, 2, seed=2)
    d0, d1, d2 = close.index[0], close.index[5], close.index[10]
    sched = {
        d0: PortfolioTargets(d0, {"A": {"A": 0.5}, "B": {"B": 0.5}}, {"A": 0.5, "B": 0.5}),
        d1: PortfolioTargets(d1, {"A": {"A": 0.4}}, {"A": 0.5}),  # B absent: unchanged
        d2: PortfolioTargets(d2, {"B": {}}, {"B": 0.0}),  # B inactive: liquidate
    }
    r = run_portfolio(open_, close, sched, cost_model=FREE)
    b_rows = r.trades[r.trades.symbol == "B"]
    assert list(b_rows.session) == [close.index[1], close.index[11]]
    assert r.positions["B"].iloc[-1] == pytest.approx(0.0, abs=1e-9)


# ---------- cash, interest, costs ----------


def test_cash_only_portfolio_is_flat_and_never_trades():
    open_, close = prices(40, 3)
    sched = {d: cash_only(d, ["s"]) for d in close.index[::3]}
    r = run_portfolio(open_, close, sched)
    assert r.trades.empty and np.allclose(r.equity, 100_000.0)


def test_cash_interest_accrues_in_every_account():
    open_, close = prices(10, 1)
    rate = pd.Series(0.001, index=close.index)
    d0 = close.index[0]
    sched = {d0: PortfolioTargets(d0, {"A": {"A": 0.0}}, {"A": 0.5})}
    r = run_portfolio(open_, close, sched, cash_rate=rate, initial_cash=1000.0)
    assert r.equity.iloc[-1] == pytest.approx(1000.0 * 1.001**9)
    assert r.sleeve_equity["A"].iloc[-1] == pytest.approx(500.0 * 1.001**8 * 1.001**0 * 1.001, rel=1e-9)


def test_insufficient_cash_scales_buys_and_never_goes_negative():
    # A is fully invested and must sell to pay its own cost; B wants everything it has
    cm = CostModel(half_spread_bps=30.0, impact_coef=0.0)
    st = PortfolioState({"A": SleeveState(0.0, {"X": 100.0, "Y": 0.0}), "B": SleeveState(1000.0, {})}, 0.0)
    bk = ExternalBook(1000.0, {"X": 100.0})
    px = {"X": 10.0, "Y": 10.0}
    tg = PortfolioTargets(D, {"A": {"Y": 0.5}, "B": {"X": 0.25, "Y": 0.25}}, {"A": 0.5, "B": 0.5})
    rep = rebalance(st, bk, tg, px, session=D, cost_model=cm)
    assert ok(st, bk, px, rep) == []
    assert min(s.cash for s in st.sleeves.values()) >= -1e-9 and bk.cash >= -1e-9


def test_no_trade_band_skips_small_changes():
    open_, close = prices(30, 2)
    d0, d1 = close.index[0], close.index[5]
    sched = {
        d0: PortfolioTargets(d0, {"s": {"A": 0.5, "B": 0.5}}, {"s": 1.0}),
        d1: PortfolioTargets(d1, {"s": {"A": 0.505, "B": 0.495}}, {"s": 1.0}),
    }
    r = run_portfolio(open_, close, sched, band=0.02, cost_model=CostModel(1.0, impact_coef=0.0))
    assert set(r.trades.session) == {close.index[1]}


def test_missing_fill_price_leaves_asset_untouched():
    open_, close = prices(10, 2)
    open_.iloc[1, 1] = np.nan
    close.iloc[1, 1] = np.nan
    d0 = close.index[0]
    r = run_portfolio(open_, close, {d0: PortfolioTargets(d0, {"s": {"A": 0.5, "B": 0.5}}, {"s": 1.0})})
    assert list(r.trades.symbol) == ["A"]


def test_drift_after_price_moves_without_trading():
    idx = pd.bdate_range("2024-01-01", periods=4)
    close = pd.DataFrame({"A": [10.0, 10.0, 20.0, 20.0], "B": [10.0] * 4}, index=idx)
    sched = {idx[0]: PortfolioTargets(idx[0], {"s": {"A": 0.5, "B": 0.5}}, {"s": 1.0})}
    r = run_portfolio(close, close, sched, cost_model=FREE)
    assert r.weights["A"].iloc[2] == pytest.approx(2 / 3, rel=1e-9)
    assert len(r.trades) == 2


def test_repeated_identical_inputs_create_no_new_trades():
    idx = pd.bdate_range("2024-01-01", periods=8)
    close = pd.DataFrame({"A": [10.0] * 8, "B": [5.0] * 8}, index=idx)
    tg = {"s": {"A": 0.4, "B": 0.4}}
    sched = {d: PortfolioTargets(d, tg, {"s": 0.9}) for d in idx}
    r = run_portfolio(close, close, sched, cost_model=FREE)
    assert set(r.trades.session) == {idx[1]}
    # with costs, equity shrinks by the first trade's cost (~4e-4); a band above that drift absorbs it
    r2 = run_portfolio(close, close, sched, cost_model=CostModel(5.0, impact_coef=0.0), band=1e-3)
    assert set(r2.trades.session) == {idx[1]}


# ---------- execution limits ----------


def test_participation_cap_records_shortfall_and_reconciles():
    open_, close = prices(40, 1, seed=5)
    volume = pd.DataFrame(10.0, index=close.index, columns=close.columns)  # ~$1,000 ADV
    d = close.index[25]
    r = run_portfolio(
        open_,
        close,
        {d: PortfolioTargets(d, {"s": {"A": 1.0}}, {"s": 1.0})},
        volume=volume,
        participation=0.1,
    )
    rep = r.reports[0]
    assert rep.shortfalls and rep.fills[0]["notional"] <= 0.1 * 1500  # well under the wanted $100k
    assert r.weights["A"].iloc[-1] < 0.01


def test_round_shares_gives_whole_external_quantities():
    open_, close = prices(20, 3, seed=8)
    d = close.index[0]
    r = run_portfolio(
        open_,
        close,
        {
            d: PortfolioTargets(
                d, {"a": {"A": 0.3, "B": 0.2}, "b": {"B": 0.25, "C": 0.2}}, {"a": 0.5, "b": 0.5}
            )
        },
        round_shares=True,
        initial_cash=25_000.0,
        cost_model=CostModel(2.0, impact_coef=0.0),
    )
    assert np.allclose(r.trades.shares, np.round(r.trades.shares))


# ---------- properties and the checker itself ----------


@pytest.mark.parametrize("seed", range(8))
def test_random_multi_sleeve_runs_reconcile(seed):
    rng = np.random.default_rng(seed)
    open_, close = prices(80, 5, seed=seed, vol=0.03)
    volume = pd.DataFrame(rng.uniform(1e3, 1e5, close.shape), index=close.index, columns=close.columns)
    sched = {}
    for d in close.index[: -1 : int(rng.integers(1, 5))]:
        sleeves = [s for s in "abc" if rng.random() < 0.8]
        b = rng.dirichlet(np.ones(len(sleeves) + 1))[:-1] if sleeves else []
        w = {
            s: {
                a: float(x)
                for a, x in zip(close.columns, rng.dirichlet(np.ones(5)) * bs * rng.random(), strict=True)
                if rng.random() < 0.6
            }
            for s, bs in zip(sleeves, b, strict=True)
        }
        sched[d] = PortfolioTargets(d, w, {s: float(x) for s, x in zip(sleeves, b, strict=True)})
    r = run_portfolio(
        open_,
        close,
        sched,
        cost_model=CostModel(10.0, impact_coef=0.2),
        volume=volume,
        band=float(rng.choice([0, 0.01])),
        participation=float(rng.choice([0.05, 1.0])),
        round_shares=bool(seed % 2),
        initial_cash=float(rng.choice([25e3, 1e5, 1e6])),
        cash_rate=pd.Series(0.0001, index=close.index),
    )
    assert (r.positions >= -1e-9).all().all() and (r.cash >= -1e-6).all()
    assert r.sleeve_costs.sum().sum() == pytest.approx(r.costs.sum(), rel=1e-12, abs=1e-9)
    assert np.allclose(r.sleeve_equity.sum(axis=1), r.equity, rtol=1e-10)


def test_checker_catches_broken_books():
    st, bk, px = two_sleeves(10.0, 5.0)
    assert check_invariants(st, bk, px) == []
    st.sleeves["A"].shares["X"] += 1
    assert any("sum to" in p for p in check_invariants(st, bk, px))
    st.sleeves["A"].shares["X"] -= 1
    st.sleeves["B"].cash -= 5
    assert any("negative" in p for p in check_invariants(st, bk, px))
    assert check_invariants(PortfolioState({}, 0.0), bk, px, cost_charged=1.0, cost_allocated=0.0)


def test_strict_run_raises_on_broken_invariant(monkeypatch):
    import pts.portfolio.engine as eng

    open_, close = prices(5, 1)
    monkeypatch.setattr(eng, "accrue_interest", lambda state, book, r: setattr(book, "cash", book.cash + 1.0))
    with pytest.raises(AccountingError):
        run_portfolio(open_, close, {close.index[0]: cash_only(close.index[0])})


def test_input_types_reject_bad_values():
    with pytest.raises(ValueError):
        SleeveTarget("s", {"A": -0.1})
    with pytest.raises(ValueError):
        SleeveTarget("s", {"A": 0.7, "B": 0.4})
    with pytest.raises(ValueError):
        PortfolioTargets(D, {"s": {"A": 0.6}}, {"s": 0.5})
    with pytest.raises(ValueError):
        PortfolioTargets(D, {"s": {"A": 0.1}, "t": {}}, {"s": 0.6, "t": 0.6})
    assert math.isclose(PortfolioTargets(D, {"s": {"A": 0.25}}, {"s": 0.5}).sleeve_weights("s")["A"], 0.5)
