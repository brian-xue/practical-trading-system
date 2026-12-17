import numpy as np
import pytest

from pts.methods import selection_mc as mc


def small(**kw):
    return mc.Scenario(**{"name": "t", "reps": 120, "boot": 40, "seed": 7, **kw})


def test_unadjusted_per_test_size_near_nominal_with_independent_nulls():
    r = mc.run_scenario(small(k=20, t_disc=240, t_conf=60))
    fpr = r["decisions"]["unadjusted"]["per_test_false_positive_rate"]
    assert 0.03 < fpr < 0.08


def test_winner_is_biased_upward_under_nulls_and_shrinkage_reduces_it():
    r = mc.run_scenario(small(k=30))
    assert r["estimators"]["unadjusted"]["bias_t"] > 1.0
    for name in ("eb_grand", "eb_morris", "eb_zero", "bootstrap"):
        assert abs(r["estimators"][name]["bias_t"]) < r["estimators"]["unadjusted"]["bias_t"]


def test_selected_nulls_rarely_replicate():
    r = mc.run_scenario(small(k=30))
    assert r["estimators"]["unadjusted"]["realised_replication"] < 0.15


def test_bh_fdr_controlled_in_a_sparse_independent_mixture():
    r = mc.run_scenario(small(k=40, t_disc=240, pi1=0.2, effect_t=(3.0, 4.0)))
    assert r["decisions"]["bh_t"]["fdr"] <= 0.15
    assert r["decisions"]["bh_t"]["power"] > 0.5


def test_neff_formulas():
    assert mc.neff_mean_rho(np.eye(10)) == pytest.approx(10)
    c = np.full((10, 10), 0.999)
    np.fill_diagonal(c, 1)
    assert mc.neff_mean_rho(c) == pytest.approx(1, abs=0.02)
    assert mc.neff_eigen(np.eye(10)) == pytest.approx(10)


def test_noise_has_the_requested_correlation_and_overlap():
    s = mc.Scenario(name="x", k=4, corr="equi", rho=0.5)
    chol = np.linalg.cholesky(mc.correlation_matrix(s))
    z = mc.noise(np.random.default_rng(0), chol, 20000, 0.0, 3)
    c = np.corrcoef(z, rowvar=False)
    assert c[0, 1] == pytest.approx(0.5, abs=0.05)
    ac1 = np.corrcoef(z[1:, 0], z[:-1, 0])[0, 1]
    assert ac1 == pytest.approx(2 / 3, abs=0.05)
    assert z.std() == pytest.approx(1, abs=0.05)


def test_shrink_to_zero_and_morris_shapes():
    t = np.array([3.0, 0.5, -0.2, 1.0, 0.1, -0.4])
    est, sd = mc.eb_zero(t)
    assert np.all(np.abs(est) <= np.abs(t) + 1e-12)
    assert np.all(sd > 0)
    est, sd = mc.eb_morris(t)
    assert est.argmax() == 0 and np.all(sd > 0)


def test_runs_are_reproducible_and_summary_covers_all_methods():
    a = mc.run_scenario(small(k=10, reps=30))
    b = mc.run_scenario(small(k=10, reps=30))
    assert a["estimators"] == b["estimators"]
    s = mc.summarize([a, mc.run_scenario(small(k=10, reps=30, pi1=0.3))])
    assert set(s["estimators"]) == set(mc.ESTIMATORS)
    assert set(s["decisions"]) == set(mc.DECISIONS)
    assert s["n_null"] == 1 and s["n_mixture"] == 1


def test_bad_inputs_rejected():
    with pytest.raises(ValueError):
        mc.correlation_matrix(mc.Scenario(name="x", corr="nope"))
    with pytest.raises(ValueError):
        mc.effect_path(np.zeros(3), mc.Scenario(name="x", k=3, regime="nope"))
