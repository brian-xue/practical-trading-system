"""Phase 3 M2: baseline allocators and hard constraints."""

import numpy as np
import pandas as pd
import pytest

from pts.portfolio import (
    AllocationLog,
    Budget,
    ConstraintSet,
    DriverLimit,
    InverseVolConfig,
    PortfolioTargets,
    allocate,
    apply_constraints,
    cash_only,
    violations,
)
from pts.portfolio.allocation import equal_weights, inverse_vol_weights

IDX = pd.bdate_range("2024-01-01", periods=120)


def gbm(vols, seed=0, n=120):
    rng = np.random.default_rng(seed)
    cols = [chr(65 + i) for i in range(len(vols))]
    r = rng.normal(0, 1, (n, len(vols))) * np.asarray(vols)
    return pd.DataFrame(100 * np.exp(np.cumsum(r, 0)), index=IDX[:n], columns=cols)


T = IDX[99]


# ---------- allocators ----------


def test_equal_volatility_gives_near_equal_weights():
    close = gbm([0.01, 0.01, 0.01], seed=1)
    w = inverse_vol_weights(close, T, ["A", "B", "C"])
    assert sum(w.values()) == pytest.approx(1.0)
    assert max(w.values()) - min(w.values()) < 0.08


def test_weights_proportional_to_inverse_vol():
    close = gbm([0.005, 0.01, 0.02], seed=2)
    log = AllocationLog()
    w = inverse_vol_weights(close, T, ["A", "B", "C"], sleeve="s", log=log)
    v = log.vols["s"]
    for a in w:
        assert w[a] * v[a] == pytest.approx(w["A"] * v["A"], rel=1e-12)  # equal vol contribution
    assert w["A"] > w["B"] > w["C"]


def test_near_zero_volatility_is_floored():
    close = gbm([0.01, 0.01], seed=3)
    close["B"] = 50.0  # constant price
    w = inverse_vol_weights(close, T, ["A", "B"], InverseVolConfig(vol_floor=0.002))
    assert w["B"] < 0.9 and w["B"] > w["A"]


def test_insufficient_history_and_stale_prices_are_excluded():
    close = gbm([0.01, 0.01, 0.01], seed=4)
    close.loc[: IDX[80], "B"] = np.nan  # 19 returns only
    close.loc[IDX[95] :, "C"] = np.nan  # stale for 5 sessions
    log = AllocationLog()
    w = inverse_vol_weights(close, T, ["A", "B", "C"], sleeve="s", log=log)
    assert list(w) == ["A"] and w["A"] == pytest.approx(1.0)
    reasons = {e["asset"]: e["reason"] for e in log.excluded}
    assert "insufficient" in reasons["B"] and "stale" in reasons["C"]


def test_missing_observation_inside_window_is_tolerated():
    close = gbm([0.01, 0.01], seed=5)
    close.loc[IDX[90], "A"] = np.nan
    w = inverse_vol_weights(close, T, ["A", "B"])
    assert set(w) == {"A", "B"}


def test_no_eligible_assets_means_cash_and_one_eligible_means_whole_sleeve():
    close = gbm([0.01, 0.02], seed=6)
    t = allocate(
        T,
        close,
        Budget({"s": 0.6, "u": 0.4}),
        {"s": [], "u": ["B"]},
        {"s": "inverse_vol", "u": "inverse_vol"},
    )
    assert t.weights["s"] == {} and t.weights["u"] == {"B": pytest.approx(0.4)}
    t2 = allocate(T, close, Budget({"s": 1.0}), {}, {"s": "equal"})
    assert t2.weights["s"] == {}
    co = cash_only(T, ["s"])
    assert co.weights == {"s": {}} and co.budgets == {"s": 0.0}


def test_conflicting_eligibility_masks_stay_per_sleeve():
    close = gbm([0.01, 0.01, 0.01], seed=7)
    t = allocate(
        T,
        close,
        Budget({"s": 0.5, "u": 0.5}),
        {"s": ["A", "B"], "u": ["B", "C", "Z"]},
        {"s": "equal", "u": "equal"},
    )
    assert set(t.weights["s"]) == {"A", "B"}
    # "Z" has no price column; equal weight is told it is eligible, so it is kept (no data check);
    # inverse vol checks data and drops it
    log = AllocationLog()
    t2 = allocate(T, close, Budget({"u": 1.0}), {"u": ["B", "C", "Z"]}, {"u": "inverse_vol"}, log=log)
    assert set(t2.weights["u"]) == {"B", "C"} and log.excluded[0]["asset"] == "Z"


def test_allocation_is_causal_and_deterministic():
    close = gbm([0.01, 0.015, 0.02], seed=8)
    w1 = inverse_vol_weights(close, T, ["C", "A", "B"])
    future = close.copy()
    future.loc[IDX[100] :] *= np.random.default_rng(0).uniform(0.5, 2.0, future.loc[IDX[100] :].shape)
    w2 = inverse_vol_weights(future, T, ["A", "B", "C"])
    w3 = inverse_vol_weights(close.loc[:T], T, ["B", "C", "A"])
    assert w1 == w2 == w3


def test_equal_weights_helper():
    assert equal_weights(["B", "A", "B"]) == {"A": 0.5, "B": 0.5}
    assert equal_weights([]) == {}


def test_unknown_decision_date_raises():
    close = gbm([0.01], seed=9)
    with pytest.raises(ValueError):
        inverse_vol_weights(close, pd.Timestamp("2030-01-01"), ["A"])


# ---------- constraints ----------


def tg(weights, budgets):
    return PortfolioTargets(T, weights, budgets)


def test_single_name_cap_sums_across_sleeves_and_leaves_cash():
    t = tg({"a": {"X": 0.3, "Y": 0.2}, "b": {"X": 0.3}}, {"a": 0.5, "b": 0.5})
    out, log = apply_constraints(t, ConstraintSet(max_single_name=0.4))
    assert out.asset_totals()["X"] == pytest.approx(0.4)
    assert out.weights["a"]["X"] == pytest.approx(0.2) and out.weights["b"]["X"] == pytest.approx(0.2)
    assert log.unallocated == pytest.approx(0.2)
    assert log.binding[("a", "X")] == ["single_name:X"]


def test_overlapping_drivers_are_all_enforced_without_summing():
    drivers = {
        "NVDA": frozenset({"ai_capex", "semis"}),
        "MU": frozenset({"semis", "memory"}),
        "MSFT": frozenset({"ai_capex", "cloud"}),
        "XOM": frozenset(),
    }
    cs = ConstraintSet(
        driver_limits=(DriverLimit("ai_capex", 0.3), DriverLimit("semis", 0.25)), drivers=drivers
    )
    t = tg({"s": {"NVDA": 0.25, "MU": 0.2, "MSFT": 0.25, "XOM": 0.3}}, {"s": 1.0})
    out, _log = apply_constraints(t, cs)
    tot = out.asset_totals()
    assert tot["NVDA"] + tot["MSFT"] <= 0.3 + 1e-12
    assert tot["NVDA"] + tot["MU"] <= 0.25 + 1e-12
    assert tot["XOM"] == pytest.approx(0.3)  # untagged asset untouched; capital is not redistributed
    assert violations(out, cs) == []
    assert all(
        o >= f for o, f in zip(t.weights["s"].values(), (tot.get(a, 0) for a in t.weights["s"]), strict=True)
    )


def test_infeasible_full_investment_keeps_residual_cash():
    t = tg({"s": {"A": 0.25, "B": 0.25, "C": 0.25, "D": 0.25}}, {"s": 1.0})
    out, log = apply_constraints(t, ConstraintSet(max_single_name=0.1))
    assert sum(out.asset_totals().values()) == pytest.approx(0.4)
    assert log.unallocated == pytest.approx(0.6)


def test_liquidity_cap_and_unknown_adv():
    t = tg({"s": {"A": 0.5, "B": 0.5}}, {"s": 1.0})
    out, _log = apply_constraints(
        t, ConstraintSet(max_adv_fraction=0.05), equity=100_000.0, adv={"A": 200_000.0}
    )
    assert out.asset_totals() == {"A": pytest.approx(0.1)}  # $10k = 5% of $200k ADV; B has no ADV data
    with pytest.raises(ValueError):
        apply_constraints(t, ConstraintSet(max_adv_fraction=0.05))


def test_gross_and_simultaneously_binding_constraints():
    drivers = {"A": frozenset({"d"}), "B": frozenset({"d"})}
    cs = ConstraintSet(
        max_gross=0.6, max_single_name=0.35, driver_limits=(DriverLimit("d", 0.4),), drivers=drivers
    )
    t = tg({"s": {"A": 0.4, "B": 0.3, "C": 0.3}}, {"s": 1.0})
    out, log = apply_constraints(t, cs)
    assert violations(out, cs) == []
    steps = [a["constraint"] for a in log.adjustments]
    assert steps[0] == "single_name:A" and "driver:d" in steps and steps[-1] == "gross"
    rows = {r["asset"]: r for r in log.rows()}
    assert "single_name:A" in rows["A"]["binding"] and "gross" in rows["C"]["binding"]


def test_fixed_exposure_from_unchanged_sleeves_counts_but_is_not_cut():
    t = tg({"s": {"A": 0.2}}, {"s": 0.5})
    out, _log = apply_constraints(t, ConstraintSet(max_single_name=0.3), fixed={"A": 0.25})
    assert out.asset_totals()["A"] == pytest.approx(0.05)
    out2, log2 = apply_constraints(t, ConstraintSet(max_single_name=0.3), fixed={"A": 0.4})
    assert out2.weights["s"] == {} and log2.drift_breaches


@pytest.mark.parametrize("seed", range(25))
def test_random_constraints_always_feasible_and_only_scale_down(seed):
    rng = np.random.default_rng(seed)
    assets = [f"S{i}" for i in range(8)]
    names = ["d1", "d2", "d3"]
    drivers = {a: frozenset(n for n in names if rng.random() < 0.4) for a in assets}
    sleeves = ["a", "b", "c"]
    b = rng.dirichlet(np.ones(4))[:3]
    w = {
        s: {
            a: float(x)
            for a, x in zip(assets, rng.dirichlet(np.ones(8)) * bs, strict=True)
            if rng.random() < 0.7
        }
        for s, bs in zip(sleeves, b, strict=True)
    }
    t = tg(w, {s: float(x) for s, x in zip(sleeves, b, strict=True)})
    cs = ConstraintSet(
        max_gross=float(rng.uniform(0.3, 1.0)),
        max_single_name=float(rng.uniform(0.05, 0.3)),
        driver_limits=tuple(DriverLimit(n, float(rng.uniform(0.05, 0.5))) for n in names),
        drivers=drivers,
        max_adv_fraction=0.1,
    )
    adv = {a: float(rng.uniform(1e4, 1e6)) for a in assets}
    equity = float(rng.choice([25e3, 1e5, 1e6]))
    out, log = apply_constraints(t, cs, equity=equity, adv=adv)
    assert violations(out, cs, equity=equity, adv=adv) == []
    for s in w:
        for a, x in w[s].items():
            assert out.weights[s].get(a, 0.0) <= x + 1e-15
    assert log.unallocated >= -1e-12
    out2, _ = apply_constraints(t, cs, equity=equity, adv=adv)
    assert out2.weights == out.weights  # deterministic
