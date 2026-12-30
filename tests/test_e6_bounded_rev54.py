"""Revision 5.4: E6-1 / E6-2 tests that need no symmetry, the single interim point and the
human-AI design (stratified permuted blocks with a re-randomisation test)."""

from __future__ import annotations

import importlib.util
import itertools
import sys
from pathlib import Path

import numpy as np
import pytest

from pts.research import e6_bounded as eb
from pts.research import e61_eval as ev

ROOT = Path(__file__).resolve().parents[1]


def _stats_module():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "p6p7_rev54_stats", ROOT / "scripts" / "p6p7_rev54_stats.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules["p6p7_rev54_stats"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_interim_is_two_thirds_everywhere():
    assert [ev.interim_cards(n) for n in (36, 72, 96)] == [24, 48, 64]
    rng = np.random.default_rng(0)
    n, g = 72, 24
    drv = np.arange(n) % g
    bench = rng.standard_normal((5, 50, n))
    f = rng.standard_normal((50, n))
    s = np.ones(n)
    assert np.array_equal(
        ev.interim_futile(f, bench, s, drv), ev.interim_futile(f, bench, s, drv, n_interim=48)
    )


def test_reviewer_skewed_counterexample_fails_signflip_not_bounded():
    res = _stats_module().e61_counterexample()["36 cards"]
    fp = res["exact_false_pass"]
    assert res["no_rare_outcome_path_passes"]["signflip"] is True
    assert fp["signflip"] > 0.2  # the review's finding, reproduced exactly
    assert fp["hoeffding"] <= 0.05 and fp["betting"] <= 0.05


def test_reviewer_linked_calls_counterexample():
    res = _stats_module().e62_counterexample()
    assert res["calls"] == 21 and res["rev5_mcnemar"] > 0.2
    assert res["rev54_hoeffding"] <= 0.05 and res["rev54_betting"] <= 0.05


def test_copy_of_a_benchmark_never_passes():
    rng = np.random.default_rng(1)
    n, g = 36, 12
    drv = np.arange(n) % g
    bench = rng.standard_normal((5, 20, n))
    f = bench[0].copy()
    for m in ("hoeffding", "betting"):
        r = eb.evaluate_bounded(f, bench, np.ones(n), drv, method=m)
        assert not r["pass"].any()
    i = r["labels"].index("BA")
    assert np.allclose(r["e"][i], 1.0)


def test_bounded_tests_hold_level_under_skewed_nulls():
    """Independent drivers, two-point differentials with mean exactly 0 and the review's skew."""
    rng = np.random.default_rng(2)
    reps, g = 20000, 12
    c = np.full((reps, g), 1.8)
    m = np.where(rng.random((reps, g)) < 0.9, 0.2, -1.8)
    pres = np.ones((reps, g), bool)
    assert np.mean(eb.betting_e(m, c, pres) >= 20) <= 0.05
    assert np.mean(eb.hoeffding_p(m, c, pres) <= 0.05) <= 0.05
    # A shift that makes the forecast truly better is detected more often than the null.
    m1 = np.where(rng.random((reps, g)) < 0.9, 1.0, -1.0)
    assert np.mean(eb.betting_e(m1, c, pres) >= 20) > np.mean(eb.betting_e(m, c, pres) >= 20)


def test_bounds_hold_on_every_card():
    rng = np.random.default_rng(3)
    xf, xb, y, s = rng.standard_normal((4, 1000))
    s = np.abs(s) + 0.1
    d = (np.abs(xb - y) - np.abs(xf - y)) / s
    assert np.all(np.abs(d) <= np.abs(xf - xb) / s + 1e-12)


def test_e62_linked_calls_count_once():
    """Tripling every call inside its driver changes nothing in the driver-level test."""
    driver = np.arange(8)
    ys = np.array(list(itertools.product([-1.0, 1.0], repeat=8)))
    b = np.array([0.0, -1.0, -1.0, -1.0, -1.0])[:, None, None] - ys
    f = 1 - ys
    one = np.ones_like(ys)
    d3 = np.repeat(driver, 3)
    ys3 = ys[:, d3]
    b3 = np.array([0.0, -1.0, -1.0, -1.0, -1.0])[:, None, None] - ys3
    ok1 = eb.e62_bounded_pass(np.repeat(f, 1, -1), b, driver, margin=0.25, scale=one)[0]
    ok3 = eb.e62_bounded_pass(1 - ys3, b3, d3, margin=0.25, scale=np.ones_like(ys3))[0]
    assert ok3.mean() <= 0.05
    assert not ok1.any()  # 8 calls < 20: not enough calls, as in revision 5


def test_block_assignment_is_balanced_within_strata():
    rng = np.random.default_rng(4)
    strata = rng.integers(0, 3, 40)
    arm = eb.block_assign(strata, rng)
    for s in range(3):
        idx = np.nonzero(strata == s)[0]
        full = idx[: idx.size // 4 * 4].reshape(-1, 4)
        assert np.all(arm[full].sum(-1) == 2)


def test_rerandomisation_test_is_valid_under_the_sharp_null():
    rng = np.random.default_rng(5)
    n, reps = 36, 400
    strata = rng.integers(0, 3, n)
    imp = rng.standard_normal((reps, n)) + rng.standard_normal((reps, 1))  # dependent cards
    arms = np.stack([eb.block_assign(strata, rng) for _ in range(reps)])
    p = eb.rerandomization_p(imp, arms, strata, rng, n_draws=199)
    assert np.all((p > 0) & (p <= 1))
    assert np.mean(p <= 0.05) <= 0.05 + 3 * np.sqrt(0.05 * 0.95 / reps)


def test_unknown_method_rejected():
    with pytest.raises(ValueError):
        eb.evaluate_bounded(np.zeros(36), np.zeros((5, 36)), np.ones(36), np.arange(36) % 12, method="t")
