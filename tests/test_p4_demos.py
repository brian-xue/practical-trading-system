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
