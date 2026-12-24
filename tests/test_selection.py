"""Tests for the standalone opportunity-selection model (pts.selection)."""

from __future__ import annotations

import math
from dataclasses import replace

import numpy as np
import pytest

from pts.selection import (
    POLICIES,
    Quality,
    Research,
    Setting,
    draw,
    evaluate,
    expected_max_normal,
    gaussian_threshold,
    gaussian_top1,
    optimal_breadth_fixed_budget,
    run_setting,
)

ORACLES = {"oracle_topk", "oracle_all"}


def _st(**kw) -> Setting:
    base = {"name": "t", "n": 20, "quality": Quality("gaussian", 0.0, 1.0), "research": Research(s=1.0)}
    base.update(kw)
    return Setting(**base)


# --------------------------------------------------------------------- analytics


def test_expected_max_normal_known_values():
    assert expected_max_normal(1) == 0.0
    assert expected_max_normal(2) == pytest.approx(1 / math.sqrt(math.pi), abs=1e-9)
    assert expected_max_normal(3) == pytest.approx(1.5 / math.sqrt(math.pi), abs=1e-9)


@pytest.mark.parametrize("n", [5, 50])
def test_top1_simulation_matches_closed_form(n):
    st = _st(n=n, n_paths=20000)
    r = run_setting(st, ["top1"])["policies"]["top1"]
    a = gaussian_top1(n, 0.0, 1.0, 1.0)
    for key, sim in (("e_theta_sel", "theta_selected"), ("e_curse", "curse")):
        assert abs(r[sim]["mean"] - a[key]) < 4 * r[sim]["se"], (key, r[sim], a[key])
    se_best = math.sqrt(a["p_pick_best"] * (1 - a["p_pick_best"]) / 20000)
    assert abs(r["picked_best"]["mean"] - a["p_pick_best"]) < 4 * se_best


def test_threshold_simulation_matches_closed_form_and_is_flat_in_n():
    a = gaussian_threshold(0.0, 1.0, 1.0, c=0.0)
    assert a["precision"] == pytest.approx(0.75, abs=1e-6)  # P(theta>0 | x>0) for rho^2 = 1/2
    for n in (5, 100):
        r = run_setting(_st(n=n, n_paths=5000), ["threshold"])["policies"]["threshold"]
        assert r["pooled_theta_selected"] == pytest.approx(a["e_theta_sel"], abs=0.02)
        assert 1 - r["pooled_fdp"] == pytest.approx(a["precision"], abs=0.01)


def test_zero_edge_curse_grows_while_selected_edge_stays_zero():
    for n in (5, 100):
        a = gaussian_top1(n, 0.0, 0.0, 1.0)
        assert a["e_theta_sel"] == 0.0 and a["e_curse"] == pytest.approx(expected_max_normal(n))
        r = run_setting(_st(n=n, quality=Quality("zero"), n_paths=4000), ["top1"])["policies"]["top1"]
        assert abs(r["theta_selected"]["mean"]) < 1e-12
        assert r["curse"]["mean"] == pytest.approx(a["e_curse"], abs=4 * r["curse"]["se"])


def test_curse_and_selected_edge_rise_together_when_quality_varies():
    lo, hi = gaussian_top1(5, 0, 1, 1), gaussian_top1(100, 0, 1, 1)
    assert hi["e_curse"] > lo["e_curse"] and hi["e_theta_sel"] > lo["e_theta_sel"]


def test_fixed_budget_has_interior_optimum():
    res = optimal_breadth_fixed_budget(20.0, 0.0, 1.0, 1.0)
    assert res["best_n"] not in (2, 1000)
    vals = res["e_theta_sel"]
    assert vals[1000] < vals[res["best_n"]] and vals[2] < vals[res["best_n"]]


# --------------------------------------------------------------------- draws and CRN


def test_draws_nest_across_universe_size():
    small, big = draw(_st(n=10, n_paths=50)), draw(_st(n=40, n_paths=50))
    np.testing.assert_array_equal(small.theta, big.theta[:, :10])
    np.testing.assert_array_equal(small.x, big.x[:, :10])
    np.testing.assert_array_equal(small.x2, big.x2[:, :10])


def test_noise_level_changes_only_the_error_scale():
    a, b = draw(_st(research=Research(s=1.0))), draw(_st(research=Research(s=2.0)))
    np.testing.assert_array_equal(a.theta, b.theta)
    np.testing.assert_allclose(b.x - b.theta, 2 * (a.x - a.theta))


def test_duplicates_share_theta_and_copula_keeps_marginals():
    c = draw(_st(n=12, quality=Quality("gaussian", 0, 1, n_clusters=3, within_corr=1.0), n_paths=4000))
    np.testing.assert_allclose(c.theta[:, 0], c.theta[:, 3])
    np.testing.assert_allclose(c.theta[:, 0], c.theta[:, 9])
    assert abs(c.theta[:, 1].std() - 1) < 0.05
    sp = draw(_st(n=200, quality=Quality("sparse", p_good=0.1, good=1.0), n_paths=200))
    assert abs((sp.theta == 1.0).mean() - 0.1) < 0.01
    hv = draw(_st(n=200, quality=Quality("heavy", 0.0, 1.0, df=4.0), n_paths=200))
    assert abs(hv.theta.std() - 1) < 0.1


def test_common_error_leaves_ranking_unchanged_but_moves_thresholds():
    base = _st(research=Research(s=1.0), n_paths=500)
    shifted = _st(research=Research(s=1.0, bias=0.5), n_paths=500)
    a, b = draw(base), draw(shifted)
    np.testing.assert_array_equal(np.argsort(a.x, axis=1), np.argsort(b.x, axis=1))
    assert (b.x > 0).mean() > (a.x > 0).mean()


def test_budget_sets_effort_and_spend():
    st = _st(n=50, research=Research(s=1.0, budget=10.0, cost_per_unit=0.01), n_paths=100)
    c = draw(st)
    assert c.effort == pytest.approx(0.2)
    np.testing.assert_allclose(c.s_true, math.sqrt(5.0))
    m = evaluate(st, c, *POLICIES["top1"](c, st))
    np.testing.assert_allclose(m["research_spend"], 0.01 * 10.0)


# --------------------------------------------------------------------- policies


def test_ordinary_policies_never_read_theta():
    st = _st(n=30, n_paths=200, k=5)
    c = draw(st)
    c2 = replace(c, theta=c.theta + 100.0 * np.random.default_rng(0).standard_normal(c.theta.shape))
    for name, fn in POLICIES.items():
        if name in ORACLES:
            continue
        s1, _ = fn(c, st)
        s2, _ = fn(c2, st)
        np.testing.assert_array_equal(s1, s2, err_msg=name)


def test_two_stage_reads_x2_only_inside_shortlist():
    st = _st(n=30, n_paths=200, k=5)
    c = draw(st)
    short = POLICIES["topk"](c, st)[0]
    x2 = np.where(short, c.x2, np.nan)  # anything outside the shortlist is unreadable
    for name in ("two_stage", "two_stage_pooled"):
        a = POLICIES[name](c, st)[0]
        b = POLICIES[name](replace(c, x2=x2), st)[0]
        np.testing.assert_array_equal(a, b, err_msg=name)


def test_independent_confirmation_removes_stage2_curse_correlated_does_not():
    def stage2_curse(r12):
        st = _st(n=50, n_paths=4000, k=5, research=Research(s=1.0, s2=1.0, r12=r12))
        c = draw(st)
        short = POLICIES["topk"](c, st)[0]
        return float(((c.x2 - c.theta) * short).sum() / short.sum())

    assert abs(stage2_curse(0.0)) < 0.02
    assert stage2_curse(0.8) > 0.5


def test_eb_abstains_when_everything_is_worthless_after_costs():
    st = _st(n=50, quality=Quality("zero"), research=Research(s=1.0), trade_cost=0.5, n_paths=2000)
    r = run_setting(st, ["top1", "eb_top1_abstain"])["policies"]
    # Method-of-moments tau^2 is noisy at N=50, so EB still trades on ~12% of paths.
    assert r["eb_top1_abstain"]["abstain"]["mean"] > 0.8
    assert r["top1"]["net_value"]["mean"] == pytest.approx(-0.5)
    assert r["eb_top1_abstain"]["net_value"]["mean"] > -0.1  # vs -0.5 for top-1


def test_oracles_bound_value_and_cash_is_zero():
    st = _st(n=40, n_paths=1000, trade_cost=0.2)
    r = run_setting(st)["policies"]
    assert r["cash"]["net_value"]["mean"] == 0.0
    best = r["oracle_all"]["net_value"]["mean"]
    for name, s in r.items():
        assert s["net_value"]["mean"] <= best + 1e-12, name


def test_paired_difference_against_reference_is_reported():
    r = run_setting(_st(n=20, n_paths=300))
    d = r["policies"]["topk"]["paired_net_value_vs_ref"]
    assert d["n"] == 300 and d["se"] is not None
    assert r["policies"]["eb_top1_abstain"]["paired_net_value_vs_ref"]["mean"] == 0.0


@pytest.mark.parametrize(
    "bad",
    [
        lambda: Quality("weird"),
        lambda: Quality(within_corr=1.5),
        lambda: Quality("heavy", df=2.0),
        lambda: Research(common=0.7, cluster_err=0.5),
        lambda: Research(r12=1.2),
        lambda: Research(budget=0.0),
    ],
)
def test_invalid_configs_raise(bad):
    with pytest.raises(ValueError):
        bad()
