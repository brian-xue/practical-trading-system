"""Revision 4 checks: reverse-DCF family, clustered pass rates, the E7-2 skill gate, contract sizing."""

import importlib.util
import math
from pathlib import Path

import numpy as np
from scipy.stats import binom

from pts.research.e72_gate import Forecaster, World, season_rescale, simulate, t4_logscore
from pts.research.options_econ import Costs, ThesisWorld, evaluate_instruments

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("p6p7_rev4", ROOT / "scripts" / "p6p7_rev4.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- P0.1 valuation


def test_three_growth_paths_give_the_same_value():
    m = _load()
    g = m.constant_growth_for(40.0, 0.09, 0.025)
    assert abs(m.dcf_multiple_path([g] * 10, 0.09) - 40.0) < 1e-8
    for g1 in (0.0, 0.30):
        g2 = m.later_growth_for(g1, 40.0, 0.09)
        assert abs(m.dcf_multiple_path([g1] + [g2] * 9, 0.09) - 40.0) < 1e-8
    assert m.later_growth_for(0.0, 40.0, 0.09) > g > m.later_growth_for(0.30, 40.0, 0.09)


def test_year1_growth_moves_value_far_less_than_later_years():
    fam = _load().rdcf_family()
    assert fam["value_change_pct_per_point_year1"] < 1.0
    assert fam["value_change_pct_per_point_years2_10"] > 5 * fam["value_change_pct_per_point_year1"]


def test_consensus_alone_can_pass_the_revision3_comparison():
    res = _load().benchmark_simulation(400)["results"]
    assert res["consensus"]["rev3_vs_reverse_dcf_pass"] > 0.2  # no skill, frequent pass
    assert res["consensus"]["rev4_vs_best_benchmark_pass"] < 0.02
    assert res["consensus_plus_avg_beat"]["rev4_vs_best_benchmark_pass"] < 0.08
    assert res["informed_q50"]["rev4_vs_best_benchmark_pass"] > 0.2


# ---------------------------------------------------------------- P1.2 dependence


def test_betabinomial_reduces_to_binomial_and_sums_to_one():
    m = _load()
    for mm in (1, 3, 10):
        assert abs(m.betabin_pmf(mm, 0.5, 0.2).sum() - 1) < 1e-12
        assert np.allclose(m.betabin_pmf(mm, 0.6, 0.0), binom.pmf(np.arange(mm + 1), mm, 0.6))
    assert abs(m.pass_prob([1] * 30, 0.5, 0.0, 20) - binom.sf(19, 30, 0.5)) < 1e-12


def test_shared_drivers_inflate_the_20_of_30_gate():
    m = _load()
    base = m.pass_prob([1] * 30, 0.5, 0.0, 20)
    assert m.pass_prob([5] * 6, 0.5, 0.2, 20) > 2 * base
    assert m.pass_prob([10] * 3, 0.5, 0.2, 20) > m.pass_prob([5] * 6, 0.5, 0.2, 20)


def test_exact_and_monte_carlo_clustered_rates_agree():
    m = _load()
    rng = np.random.default_rng(1)
    exact = m.pass_prob([5] * 6, 0.5, 0.2, 20)
    mc = m.simulate_clustered_pass([5] * 6, 0.5, 0.2, 20, 100_000, rng)
    assert abs(exact - mc) < 0.006


def test_capped_design_keeps_false_pass_under_5pct_up_to_rho_03():
    m = _load()
    sizes = [3] * 12
    for rho in (0.0, 0.1, 0.2, 0.3):
        assert m.pass_prob(sizes, 0.5, rho, 25) <= 0.05
    thr, _ = m.smallest_threshold(sizes, 0.5, 0.2)
    assert thr == 25


# ---------------------------------------------------------------- P0.2 E7-2


def test_season_rescale_is_the_maximum_likelihood_shift():
    rng = np.random.default_rng(3)
    ls = np.log(0.05) + rng.normal(0, 0.3, (2, 27))
    x2 = (np.exp(ls) * 1.3 * rng.standard_t(4, (2, 27)) / math.sqrt(2)) ** 2
    out = season_rescale(x2, ls)
    k = (out - ls)[:, :1]
    for d in (-0.01, 0.01):
        assert (t4_logscore(x2, out).sum(-1) >= t4_logscore(x2, ls + k + d).sum(-1) - 1e-9).all()


def test_mechanical_haircuts_pass_rev3_rule_but_not_rev4_skill_gate():
    r = simulate(World(c0=0.8), Forecaster("fixed", c=0.8), reps=400, burn=0, seed=11)
    assert r["rev3_full"] > 0.4
    assert r["rev4_skill"] == 0.0
    for fc in (Forecaster("rolling"), Forecaster("name_rolling", k=2.0), Forecaster("blend", w=0.6, c=0.9)):
        r = simulate(World(c0=0.85, sd_a=0.1, sd_b=0.08), fc, reps=300, seed=12)
        assert r["rev4_skill"] <= 0.02


def test_event_information_passes_the_skill_gate():
    r = simulate(
        World(c0=0.85, sd_a=0.1, sd_b=0.08, tau=0.4), Forecaster("informative", q=0.5), reps=400, seed=13
    )
    assert r["rev4_skill"] > 0.5


# ---------------------------------------------------------------- P1.1 contracts


def test_paths_argument_leaves_results_unchanged_and_reports_unit_costs():
    w = ThesisWorld(p_right=0.6)
    a, _ = evaluate_instruments(w, 1.0, 0.4, Costs(), n=4_000)
    paths = {}
    b, _ = evaluate_instruments(w, 1.0, 0.4, Costs(), n=4_000, paths=paths)
    for k in a:
        assert a[k].mean_ret == b[k].mean_ret and a[k].cvar5 == b[k].cvar5
    assert set(paths) == set(a) - {"cash"}
    assert np.allclose(paths["call_atm"]["ret"].mean(), a["call_atm"].mean_ret)
    assert (
        paths["call_otm_120"]["unit_cost"]
        < paths["call_atm"]["unit_cost"]
        < paths["protective_put_90"]["unit_cost"]
    )
    assert 100 * 100 < paths["protective_put_90"]["unit_cost"]


def test_one_otm_call_does_not_fit_small_accounts():
    out = _load().reproduce_contracts()
    by = out["executable_by_account"]
    assert out["cells"] > 0
    assert by["5000"] == by["10000"] == by["25000"] == 0
    assert by["100000"] >= by["50000"]
