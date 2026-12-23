"""M3.1 scenario risk reporting: analytical cases, reconciliation, stages and inputs."""

from __future__ import annotations

import itertools
import json
import math

import numpy as np
import pandas as pd
import pytest

from pts.backtest.costs import CostModel
from pts.portfolio import (
    ConstraintSet,
    ExternalBook,
    PortfolioState,
    PortfolioTargets,
    SleeveState,
    rebalance,
)
from pts.portfolio.scenario import (
    FLOOR_GRID,
    PORTFOLIO,
    Holdings,
    Liquidity,
    Scenario,
    compare_stages,
    floor_sensitivity,
    residual_exposure,
    risk_report,
    scenario_loss,
    standard_scenarios,
)

D = pd.Timestamp("2031-03-03")
TAGS = {
    "AVGO": {"ai_capex", "semis", "networking"},
    "NVDA": {"ai_capex", "semis"},
    "MSFT": {"ai_capex", "cloud"},
    "XOM": {"energy"},
    "TLT": set(),
}


def H(weights, stage="target", equity=1.0):
    return Holdings.from_weights(weights, D, stage=stage, equity=equity)


# ----------------------------------------------------------------------------- basics
def test_cash_only_portfolio():
    h = H({})
    r = risk_report(h, standard_scenarios(h, TAGS), TAGS)
    assert r.invested_weight == r.gross_exposure == r.max_possible_loss == 0.0
    assert r.cash_weight == 1.0
    assert r.scenario("total loss").loss == 0.0
    assert r.worst_scenario == ("total loss", 0.0)


def test_partially_invested_total_loss_equals_invested_weight():
    h = H({"s": {"AVGO": 0.2, "XOM": 0.1}})
    r = risk_report(h, [Scenario("total loss", {}, "floor", -1.0)])
    assert r.scenario("total loss").loss == pytest.approx(0.3)
    assert r.max_possible_loss == pytest.approx(0.3)
    assert r.cash_weight == pytest.approx(0.7)


def test_single_asset_shock_and_gain():
    h = H({"s": {"AVGO": 0.2, "XOM": 0.1}})
    assert scenario_loss(h, Scenario.single_asset("AVGO", -0.5)).loss == pytest.approx(0.10)
    assert scenario_loss(h, Scenario.single_asset("XOM", 0.3)).loss == pytest.approx(-0.03)
    assert scenario_loss(h, Scenario.single_asset("ZZZ", -0.9)).loss == 0.0  # not held


# ----------------------------------------------------------------------------- overlap
def test_overlapping_drivers_are_reported_but_never_summed():
    h = H({"s": {"AVGO": 0.2, "NVDA": 0.15, "MSFT": 0.1, "XOM": 0.05}})
    r = risk_report(h, standard_scenarios(h, TAGS, driver_shock=-0.25), TAGS)
    assert r.driver_exposure["ai_capex"] == pytest.approx(0.45)
    assert r.driver_exposure["semis"] == pytest.approx(0.35)
    assert r.driver_exposure["networking"] == pytest.approx(0.20)
    assert sum(r.driver_exposure.values()) > r.invested_weight  # overlap
    assert any("overlap" in n for n in r.notes)
    # AVGO appears in three drivers but each driver scenario shocks it once
    assert r.scenario("ai_capex -25%").loss == pytest.approx(0.25 * 0.45)
    assert r.scenario("semis -25%").loss == pytest.approx(0.25 * 0.35)
    # worst across standalone scenarios is a maximum, not a sum
    assert r.worst_scenario[1] == pytest.approx(max(s.loss for s in r.scenarios))
    assert r.worst_scenario[1] <= r.max_possible_loss


def test_combined_drivers_take_the_worst_shock_once_per_asset():
    h = H({"s": {"AVGO": 0.2, "NVDA": 0.15, "MSFT": 0.1, "XOM": 0.05}})
    sc = Scenario.combined_drivers("ai+semis", {"ai_capex": -0.2, "semis": -0.3}, TAGS)
    assert sc.shocks == {"AVGO": -0.3, "NVDA": -0.3, "MSFT": -0.2}
    res = scenario_loss(h, sc)
    assert res.loss == pytest.approx(0.2 * 0.3 + 0.15 * 0.3 + 0.1 * 0.2)
    # summing the two standalone driver losses would overstate it
    standalone = (
        scenario_loss(h, Scenario.driver("ai_capex", -0.2, TAGS)).loss
        + scenario_loss(h, Scenario.driver("semis", -0.3, TAGS)).loss
    )
    assert res.loss < standalone


def test_joint_scenario_rejects_an_asset_listed_twice():
    with pytest.raises(ValueError, match="more than one shock"):
        Scenario.joint("bad", [("AVGO", -0.2), ("NVDA", -0.3), ("AVGO", -0.4)])


def test_missing_shock_is_not_zero():
    h = H({"s": {"AVGO": 0.2, "XOM": 0.1}})
    sc = Scenario.joint("ai only", [("AVGO", -0.4)])  # default None: XOM unknown
    res = scenario_loss(h, sc)
    assert not res.complete and res.loss is None
    assert res.missing_assets == ("XOM",)
    assert res.loss_missing_at_zero == pytest.approx(0.08)
    assert res.loss_missing_at_total_loss == pytest.approx(0.18)
    explicit = scenario_loss(h, Scenario.joint("ai only, XOM flat", [("AVGO", -0.4), ("XOM", 0.0)]))
    assert explicit.complete and explicit.loss == pytest.approx(0.08)
    r = risk_report(h, [sc, Scenario.single_asset("AVGO", -0.1)])
    assert r.incomplete_scenarios == ["ai only"]
    assert r.worst_scenario[0] == "AVGO -10%"  # an incomplete scenario is never chosen


# ----------------------------------------------------------------------------- sleeves
def test_shared_asset_across_sleeves_reconciles():
    h = H({"core": {"AVGO": 0.1, "MSFT": 0.1}, "event": {"AVGO": 0.05, "XOM": 0.05}})
    r = risk_report(
        h, [*standard_scenarios(h, TAGS), Scenario.combined_drivers("j", {"ai_capex": -0.3}, TAGS)], TAGS
    )
    assert r.asset_weights["AVGO"] == pytest.approx(0.15)
    for s in r.scenarios:
        assert sum(s.by_asset.values()) == pytest.approx(s.loss, abs=1e-15)
        assert sum(s.by_sleeve.values()) == pytest.approx(s.loss, abs=1e-15)
    j = r.scenario("j")
    assert j.by_sleeve["core"] == pytest.approx(0.3 * 0.2)
    assert j.by_sleeve["event"] == pytest.approx(0.3 * 0.05)


def test_random_books_reconcile_and_respect_bounds():
    rng = np.random.default_rng(31)
    assets = list(TAGS)
    for _ in range(300):
        w = rng.dirichlet(np.ones(len(assets) + 1))[:-1] * rng.uniform(0, 1)
        sleeves = {"a": {}, "b": {}}
        for x, a in zip(w, assets, strict=True):
            split = rng.uniform()
            if x > 1e-6:
                sleeves["a"][a] = x * split
                sleeves["b"][a] = x * (1 - split)
        h = H(sleeves)
        shocks = {a: float(rng.uniform(-1, 0.5)) for a in assets}
        res = scenario_loss(h, Scenario("rand", shocks, default=0.0))
        assert sum(res.by_asset.values()) == pytest.approx(res.loss, abs=1e-12)
        assert sum(res.by_sleeve.values()) == pytest.approx(res.loss, abs=1e-12)
        assert res.loss <= h.invested_value / h.equity + 1e-12  # never beyond max possible loss
        assert res.loss >= -0.5 * h.invested_value / h.equity - 1e-12


# ----------------------------------------------------------------------------- states and stages
def test_from_state_values_cash_and_shares():
    st = PortfolioState(
        {"s": SleeveState(1_000.0, {"A": 100.0}), "t": SleeveState(0.0, {"A": 50.0, "B": 10.0})}, 500.0
    )
    h = Holdings.from_state(st, {"A": 20.0, "B": 100.0}, D, "realized", "valuation close")
    assert h.equity == pytest.approx(1_500.0 + 3_000.0 + 1_000.0)
    assert h.values == {("s", "A"): 2_000.0, ("t", "A"): 1_000.0, ("t", "B"): 1_000.0}
    with pytest.raises(ValueError, match="no valid mark"):
        Holdings.from_state(st, {"A": 20.0}, D, "realized", "valuation close")
    with pytest.raises(ValueError, match="no valid mark"):
        Holdings.from_state(st, {"A": 20.0, "B": float("nan")}, D, "realized", "valuation close")


def test_from_positions_uses_portfolio_label():
    h = Holdings.from_positions({"A": 10.0, "B": 0.0}, {"A": 50.0}, 500.0, D, "realized", "close")
    assert h.values == {(PORTFOLIO, "A"): 500.0}
    assert h.equity == 1_000.0


def test_trapped_position_target_vs_executed_vs_drifted():
    """The Part 1 reproduction: A can only be sold for $1,000. Target says 50% in B; the
    executed book keeps $49,000 of A. The report shows the trapped exposure instead of
    presenting the target as done, and a later price move shows drift."""
    st = PortfolioState({"s": SleeveState(0.0, {"A": 500.0})}, 50_000.0)
    bk = ExternalBook(st.cash, {"A": 500.0})
    px = {"A": 100.0, "B": 100.0}
    pre = Holdings.from_state(st, px, D, "pre", "decision close")
    tg = PortfolioTargets(D, {"s": {"B": 0.5}}, {"s": 0.5})
    rep = rebalance(
        st,
        bk,
        tg,
        px,
        session=D,
        cost_model=CostModel(half_spread_bps=0.0, impact_coef=0.0),
        adv={"A": 1_000.0, "B": 1e12},
        participation=1.0,
        limits=ConstraintSet(max_gross=0.5),
    )
    assert rep.shortfalls
    tags = {"A": {"old_theme"}, "B": {"new_theme"}}
    target = Holdings.from_targets(tg, pre.equity)
    executed = Holdings.from_state(st, px, D + pd.Timedelta(days=1), "executed", "fill price")
    drifted = Holdings.from_state(
        st, {"A": 80.0, "B": 110.0}, D + pd.Timedelta(days=5), "drifted", "valuation close"
    )
    scs = [Scenario.driver("old_theme", -0.5, tags), Scenario.driver("new_theme", -0.5, tags)]
    reps = {h.stage: risk_report(h, scs, tags) for h in (pre, target, executed, drifted)}
    assert reps["target"].driver_exposure == {"new_theme": 0.5, "old_theme": 0.0}
    assert reps["executed"].driver_exposure["old_theme"] == pytest.approx(0.49)
    assert reps["executed"].driver_exposure["new_theme"] == pytest.approx(0.01)
    assert reps["executed"].scenario("old_theme -50%").loss == pytest.approx(0.245)
    assert reps["target"].scenario("old_theme -50%").loss == 0.0
    res = residual_exposure(executed, target)
    assert res[("s", "A")] == pytest.approx(0.49)
    assert res[("s", "B")] == pytest.approx(-0.49)
    tab = compare_stages(reps)
    assert tab.loc["executed", "residual_invested"] == pytest.approx(0.0)
    assert tab.loc["drifted", "invested_weight"] == pytest.approx(
        (490 * 80 + 10 * 110) / (50_000 + 490 * 80 + 10 * 110)
    )
    assert tab.loc["drifted", "price_basis"] == "valuation close"


def test_passive_breach_is_visible_after_drift():
    st = PortfolioState({"s": SleeveState(0.0, {"A": 100.0, "B": 100.0})}, 8_000.0)
    h0 = Holdings.from_state(st, {"A": 10.0, "B": 10.0}, D, "realized", "close")
    h1 = Holdings.from_state(st, {"A": 40.0, "B": 10.0}, D, "drifted", "close")
    assert risk_report(h0).asset_weights["A"] == pytest.approx(0.1)
    assert risk_report(h1).asset_weights["A"] == pytest.approx(4_000 / 13_000)


def test_stale_marks_are_carried_into_the_report():
    st = PortfolioState({"s": SleeveState(0.0, {"A": 10.0})}, 0.0)
    h = Holdings.from_state(
        st, {"A": 10.0}, D, "realized", "close (A carried 2 sessions)", stale_assets={"A"}
    )
    r = risk_report(h)
    assert r.stale_assets == ["A"] and any("stale" in n for n in r.notes)


# ----------------------------------------------------------------------------- liquidity and floors
def test_days_to_exit_and_missing_adv():
    h = H({"s": {"AVGO": 0.2, "XOM": 0.1}}, equity=1_000_000.0)
    r = risk_report(h, liquidity=Liquidity({"AVGO": 100_000.0, "XOM": float("nan")}, participation=0.1))
    assert r.days_to_exit["AVGO"] == pytest.approx(200_000 / 10_000)
    assert r.days_to_exit["XOM"] is None and r.liquidity_missing == ["XOM"]


def test_floor_sensitivity_grid():
    h = H({"s": {"AVGO": 0.2, "NVDA": 0.15, "MSFT": 0.1, "XOM": 0.05}})
    t = floor_sensitivity(h, tags=TAGS)
    assert tuple(t.index) == FLOOR_GRID == (0.20, 0.35, 0.50, 0.75, 1.00)
    for f, row in t.iterrows():
        assert row.worst_single_name_loss == pytest.approx(0.2 * f)
        assert row.worst_driver == "ai_capex"
        assert row.worst_driver_loss == pytest.approx(0.45 * f)
        assert row.all_names_loss == pytest.approx(0.5 * f)
        assert row.max_possible_loss == pytest.approx(0.5)
        assert (
            row.worst_single_name_loss <= row.worst_driver_loss <= row.all_names_loss <= row.max_possible_loss
        )
    assert t.loc[1.0, "all_names_loss"] == t.loc[1.0, "max_possible_loss"]


# ----------------------------------------------------------------------------- malformed input
@pytest.mark.parametrize("bad", [-1.01, float("nan"), float("inf"), True, "0.1"])
def test_bad_shocks_refused(bad):
    with pytest.raises(ValueError):
        Scenario("x", {"A": bad})


def test_bad_holdings_refused():
    with pytest.raises(ValueError, match="equity"):
        Holdings("t", D, "x", 0.0, {})
    with pytest.raises(ValueError, match="long-only"):
        Holdings("t", D, "x", 1.0, {("s", "A"): -0.1})
    with pytest.raises(ValueError, match="leverage"):
        Holdings("t", D, "x", 1.0, {("s", "A"): 0.7, ("s", "B"): 0.4})
    with pytest.raises(ValueError, match="pairs"):
        Holdings("t", D, "x", 1.0, {"A": 0.1})
    with pytest.raises(ValueError, match="short"):
        Holdings.from_state(
            PortfolioState({"s": SleeveState(0.0, {"A": -1.0})}, 10.0), {"A": 1.0}, D, "x", "y"
        )
    with pytest.raises(ValueError, match="unique"):
        risk_report(H({}), [Scenario("a", {}), Scenario("a", {})])
    with pytest.raises(ValueError, match="participation"):
        Liquidity({}, participation=0.0)


def test_report_is_pure_and_serializable():
    st = PortfolioState({"s": SleeveState(0.0, {"A": 10.0})}, 100.0)
    before = st.copy()
    h = Holdings.from_state(st, {"A": 10.0}, D, "realized", "close")
    r = risk_report(h, standard_scenarios(h, {"A": {"x"}}), {"A": {"x"}}, Liquidity({"A": 1e6}))
    assert st.sleeves["s"].shares == before.sleeves["s"].shares and st.residual_cash == before.residual_cash
    d = r.as_dict()
    json.dumps(d)  # machine-readable
    assert d["denominator"].startswith("equity")


def test_exhaustive_small_books_worst_never_exceeds_max_possible():
    grid = [0.0, 0.1, 0.25, 0.5]
    for wa, wb, wc in itertools.product(grid, repeat=3):
        if wa + wb + wc > 1:
            continue
        h = H({"s": {k: v for k, v in (("AVGO", wa), ("NVDA", wb), ("XOM", wc)) if v}})
        r = risk_report(h, standard_scenarios(h, TAGS, single_name_floor=1.0, driver_shock=-1.0), TAGS)
        assert r.worst_scenario[1] <= r.max_possible_loss + 1e-15
        assert math.isclose(r.scenario("total loss").loss, wa + wb + wc, abs_tol=1e-15)
