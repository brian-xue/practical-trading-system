"""Analytical checks behind the Phase 4 demonstrations (scripts/p4_demos.py)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import p4_demos as p  # noqa: E402


@pytest.mark.parametrize("w", [0.0, 0.3, 0.5, 0.8, 1.0])
@pytest.mark.parametrize("x", [0.05, 0.2, 0.5, -0.3])
def test_one_cycle_identity(w: float, x: float) -> None:
    # price 1 -> 1 - x -> 1, rebalanced to w after the first move, zero cash rate
    S = np.array([[1.0, 1.0 - x, 1.0]])
    W, _ = p.constant_mix(S, w, every=1)
    # the simulator does not rebalance on the last day, which does not matter here
    assert W[0, -1] == pytest.approx(1 + w * (1 - w) * x**2 / (1 - x), rel=1e-12)


def test_rebalancing_loses_when_the_move_repeats() -> None:
    w, x = 0.5, 0.2
    S = np.array([[1.0, 1 - x, (1 - x) ** 2]])
    W, _ = p.constant_mix(S, w)
    assert W[0, -1] < p.buy_hold(S, w)[0, -1]


def test_constant_mix_beats_buy_hold_on_pure_oscillation_and_loses_on_trend() -> None:
    t = np.arange(253)
    osc = np.exp(0.1 * np.sin(2 * np.pi * t / 21))[None, :]
    trend = np.exp(np.log(1.5) * t / 252)[None, :]
    assert p.constant_mix(osc, 0.5)[0][0, -1] > p.buy_hold(osc, 0.5)[0, -1]
    assert p.constant_mix(trend, 0.5)[0][0, -1] < p.buy_hold(trend, 0.5)[0, -1]


def test_martingale_expected_wealth_is_unchanged_by_dynamic_rules() -> None:
    S = p.gbm(6000, 126, mu=0.0, sigma=0.3, seed=7)
    for W in (
        p.constant_mix(S, 0.5)[0],
        p.grid(S, 0.05, 10)["W"],
        p.trailing_stop(S, 0.1, 10)["W"],
        p.dca(S, 6),
    ):
        m, se = W[:, -1].mean(), W[:, -1].std(ddof=1) / math.sqrt(W.shape[0])
        assert abs(m - 1.0) < 4 * se


def test_grid_wealth_is_marked_to_market() -> None:
    path = p.declining_oscillation(504)
    g = p.grid(path, 0.05, 10)
    # realized gains are positive while total wealth falls; realized + unrealized = total change
    assert g["realized"][0] > 0
    assert g["W"][0, -1] < 1
    assert g["realized"][0] + g["unrealized"][0] == pytest.approx(g["W"][0, -1] - 1)


def test_stop_fill_is_the_breaching_close_not_the_trigger() -> None:
    # a gap from 1.00 to 0.70 through a 10% stop fills at 0.70
    S = np.array([[1.0, 1.0, 0.7, 0.7, 0.7]])
    st = p.trailing_stop(S, 0.10, cooldown=10)
    assert st["W"][0, 2] == pytest.approx(0.7)
    assert st["W"][0, -1] == pytest.approx(0.7)


# --- corrections 2026-12-24 (independent review) ---------------------------------------
def test_grid_slots_occupied_is_not_cash_exhaustion() -> None:
    # the reviewer's reproduction on the constructed declining path: every level is held at
    # some point, yet about 11.9% of capital is still in cash
    path = p.declining_oscillation(504)
    g = p.grid(path, 0.05, 10)
    assert g["all_slots_occupied"][0]
    assert not g["insufficient_cash_event"][0]
    assert not g["cash_depleted"][0]
    assert g["min_cash"][0] == pytest.approx(0.1191, abs=5e-4)
    assert g["realized"][0] == pytest.approx(0.1313, abs=5e-4)
    assert g["W"][0, -1] == pytest.approx(0.78695, abs=5e-5)


def test_grid_partial_funding_buys_highest_levels_first() -> None:
    S = np.array([[1.0, 0.70, 0.70]])
    g = p.grid(S, 0.05, 10, capital=0.35)
    # levels 1..6 are at or above 0.70; 0.35 pays for 3 lots of 0.1
    assert g["max_inventory"][0] == pytest.approx(0.3)
    assert g["unfunded_lots"][0] == 3
    assert g["insufficient_cash_event"][0]
    assert g["cash_below_one_lot"][0]
    assert g["min_cash"][0] == pytest.approx(0.05)
    # wealth is conserved at the fill (no costs): cash + lots marked at 0.70
    assert g["W"][0, 1] == pytest.approx(0.35, rel=1e-12)


def test_grid_with_full_capital_never_short_of_cash_without_costs() -> None:
    S = p.gbm(500, 252, mu=0.0, sigma=0.4, seed=11)
    g = p.grid(S, 0.05, 10)
    assert not g["insufficient_cash_event"].any()
    assert (g["min_cash"] >= -1e-12).all()


def test_costed_constant_exposure_matches_frictionless_at_zero_cost_and_pays_costs() -> None:
    S = p.gbm(200, 252, mu=0.05, sigma=0.3, seed=3)
    a = p.constant_exposure(S, 0.6)
    b = p.constant_exposure(S, 0.6, cost=0.0)
    c = p.constant_exposure(S, 0.6, cost=0.001)
    assert np.allclose(a, b)
    assert (c[:, -1] < a[:, -1]).all()
    # one-asset check of the exact cost solve: after one move and a rebalance the weight is w
    S1 = np.array([[1.0, 1.2, 1.2]])
    W = p.constant_exposure(S1, 0.5, cost=0.01)
    # pre-trade: wealth 1.1, stock weight 0.6/1.1; selling: e = W (1 - k cur) / (1 - k w)
    cur = 0.6 / 1.1
    assert W[0, 1] == pytest.approx(1.1 * (1 - 0.01 * cur) / (1 - 0.01 * 0.5), rel=1e-12)


def test_demo_output_is_strict_json(tmp_path: Path) -> None:
    from pts.strict_json import dumps_strict, loads_strict

    d = {"a": float("nan"), "b": [np.float64(np.inf), np.int64(3)], "c": np.array([1.0, np.nan])}
    s = dumps_strict(d)
    assert loads_strict(s) == {"a": None, "b": [None, 3], "c": [1.0, None]}
    with pytest.raises(ValueError):
        loads_strict('{"x": NaN}')


def test_committed_phase4_json_is_strict() -> None:
    from pts.strict_json import find_non_strict

    assert find_non_strict(ROOT / "docs" / "phase4") == []
