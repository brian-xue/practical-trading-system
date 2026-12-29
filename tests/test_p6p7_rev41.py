"""Revision 4.1 checks: longer-history blends in the E7-2 skill set, benchmark averages in E6-1."""

import importlib.util
import sys
from pathlib import Path

import numpy as np

from pts.research.e72_gate import Forecaster, World, simulate

ROOT = Path(__file__).resolve().parents[1]


def _load():
    name = "p6p7_rev41_under_test"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "p6p7_rev41.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- E7-2


def test_default_history_set_reproduces_revision4():
    """hist_set=(8,) and the default give the same numbers, so revision 4 results stay valid."""
    w = World(c0=0.85, sd_a=0.1, sd_b=0.08, tau=0.3)
    fc = Forecaster("informative", q=0.5)
    a = simulate(w, fc, reps=120, scored=12, seed=5)
    b = simulate(w, fc, reps=120, scored=12, seed=5, hist_set=(8,))
    assert a == b


def test_long_history_blend_passes_the_revision4_set_but_not_the_extended_set():
    w = World(c0=0.85, sd_a=0.2, sd_b=0.3)
    fc = Forecaster("blend", w=0.5, hist_n=40)
    old = simulate(w, fc, reps=600, scored=16, seed=13, hist_set=(8,))
    new = simulate(w, fc, reps=600, scored=16, seed=13, hist_set=(8, 20, 40))
    assert old["rev4_skill"] > 0.05
    assert new["rev4_skill"] <= 0.01


def test_extended_set_costs_some_power_but_not_all():
    w = World(c0=0.85, sd_a=0.1, sd_b=0.08, tau=0.3)
    fc = Forecaster("informative", q=0.5)
    old = simulate(w, fc, reps=600, scored=16, seed=17, hist_set=(8,))
    new = simulate(w, fc, reps=600, scored=16, seed=17, hist_set=(8, 20, 40))
    assert new["rev4_skill"] <= old["rev4_skill"] + 0.03
    assert new["rev4_skill"] > 0.4


# ---------------------------------------------------------------- E6-1


def test_e6_1_pass_counts_wins_against_the_ex_post_best_benchmark():
    m = _load()
    f = np.array([[1.0, 1.0, 5.0]])
    b = np.stack([np.array([[2.0, 2.0, 2.0]]), np.array([[0.5, 0.5, 9.0]])])
    # benchmark 0 total 6 < benchmark 1 total 10, so it is the comparison; f wins cards 1 and 2
    passed, wins = m.e6_1_pass(f, b, threshold=2)
    assert wins.tolist() == [2] and passed.tolist() == [True]
    passed, _ = m.e6_1_pass(f, b, threshold=3)
    assert passed.tolist() == [False]


def test_mechanical_average_beats_single_benchmarks_but_not_the_combined_set():
    m = _load()
    rng = np.random.default_rng(3)
    e1, e2 = m._two_bench(rng, 4000, 36, 6.0, 6.0, 0.3)
    single, combos = m._sets(e1, e2)
    avg = 0.75 * e1 + 0.25 * e2
    p_single, _ = m.e6_1_pass(avg, single)
    p_comb, _ = m.e6_1_pass(avg, combos)
    assert p_single.mean() > 0.05
    # it equals a pre-declared average (a tie, which loses) or a nearby average is the benchmark
    assert p_comb.mean() < 0.005


def test_driver_shocks_correlate_cards_within_a_driver_only():
    m = _load()
    z = m._std(np.random.default_rng(1), 20000, 6, 0.3)
    c = np.corrcoef(z.T)
    assert abs(c[0, 1] - 0.3) < 0.03 and abs(c[0, 3]) < 0.03
