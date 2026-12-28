"""Phase 4 Experiment 4: analytic helpers, paired statistics and verdict rules."""

from __future__ import annotations

import itertools
import math

import numpy as np
import pytest

from pts.portfolio.position import exp4 as X
from pts.portfolio.position import policies4 as PL


def test_delay_and_dca_formulas_hand_values():
    assert X.delay_cost_lump(0.05, 12) == pytest.approx(1 - math.exp(-0.05))
    # 12 monthly installments: mean of exp(-0.05 * k / 12), k = 0..11
    hand = sum(math.exp(-0.05 * k / 12) for k in range(12)) / 12
    assert X.dca_expected_ratio(0.05, 12) == pytest.approx(hand)
    assert 1 - X.dca_expected_ratio(0.05, 12) == pytest.approx(0.0226, abs=5e-4)
    assert X.dca_expected_ratio(0.0, 24) == pytest.approx(1.0)
    assert X.dca_expected_ratio(-0.03, 12) > 1.0


def test_first_passage_matches_brownian_simulation():
    rng = np.random.default_rng(7)
    d, years, mu, sig = 0.10, 2.0, 0.05, 0.18
    n, P = 504 * 4, 20000  # fine grid approximates continuous monitoring
    dt = years / n
    nu = X.RF + mu - 0.5 * sig**2
    x = np.cumsum(nu * dt + sig * math.sqrt(dt) * rng.standard_normal((P, n)), axis=1)
    hit = (x.min(1) <= math.log(1 - d)).mean()
    assert hit == pytest.approx(X.first_passage_prob(d, years, mu, sig), abs=0.02)


def test_wait_for_dip_ratio_limits():
    # deeper dips cost more; zero premium costs nothing
    r = [X.wait_for_dip_ratio(d, 5, 0.05, 0.18) for d in (0.05, 0.10, 0.15, 0.20)]
    assert all(a > b for a, b in itertools.pairwise(r)) and r[0] < 1.0
    assert X.wait_for_dip_ratio(0.10, 5, 0.0, 0.18) == pytest.approx(1.0, abs=1e-9)
    # never forced, very deep dip: almost never arrives, cost close to a full delay
    assert X.wait_for_dip_ratio(0.9, 5, 0.05, 0.18) == pytest.approx(math.exp(-0.25), abs=1e-3)


def test_merton_and_feasibility():
    assert X.merton_share(0.05, 0.18, 3) == pytest.approx(0.05 / (3 * 0.0324))
    tg = np.array([0.6, 0.4])
    assert X.no_sell_feasible(np.array([60.0, 40.0]), tg, 0.0)
    assert not X.no_sell_feasible(np.array([70.0, 30.0]), tg, 10.0)  # needs 70 / 0.6 - 100 = 16.7
    assert X.no_sell_feasible(np.array([70.0, 30.0]), tg, 16.7)


@pytest.mark.parametrize(
    "d,se,expect",
    [
        (0.02, 0.005, "Better"),
        (-0.02, 0.005, "Worse"),
        (0.0, 0.001, "Equivalent"),
        (0.004, 0.005, "Inconclusive"),
    ],
)
def test_verdict_outcomes(d, se, expect):
    assert X.verdict(d, se, 0.005, 1.96)[0] == expect


def test_verdict_endpoints_and_exhaustive():
    z = 2.0
    # an interval with both ends exactly on the margins is Equivalent (endpoints included)
    assert X.verdict(0.0, 0.0025, 0.005, z)[0] == "Equivalent"
    rng = np.random.default_rng(1)
    for _ in range(2000):
        d, se = rng.normal(0, 0.01), abs(rng.normal(0, 0.005))
        v, lo, hi = X.verdict(d, se, 0.005, z)
        assert v in {"Better", "Worse", "Equivalent", "Inconclusive"}
        assert (v == "Better") == (lo > 0.005)
        assert (v == "Worse") == (hi < -0.005)


def test_z_simultaneous_bonferroni():
    assert X.z_simultaneous(1) == pytest.approx(1.959964, abs=1e-5)
    assert X.z_simultaneous(10) > X.z_simultaneous(2)


def test_paired_identical_policies_is_exactly_zero():
    res = X.run_cell("A1_iid_pos", 1, X.flows_lump(), {"a": PL.Immediate, "b": PL.Immediate}, 99, 50)
    p = X.paired(res["a"], res["b"])
    assert p["d_log"] == 0.0 and p["se"] == 0.0 and p["p_trail"] == 0.0


def test_run_cell_same_paths_for_every_policy():
    res = X.run_cell("A1_iid_pos", 1, X.flows_lump(), {"a": PL.CashOnly, "b": PL.CashOnly}, 5, 30)
    assert np.array_equal(res["a"].a["liquidation"], res["b"].a["liquidation"])
    # cash only: liquidation equals the cash account, identical on every path
    liq = res["a"].a["liquidation"]
    assert np.allclose(liq, liq[0])


def test_px_scale_keeps_returns():
    a = X.market("A1_iid_pos", 1, 3, 4)
    b = X.market("A1_iid_pos", 1, 3, 4, px_scale=5.0)
    assert np.allclose(b.close / 5.0, a.close)
