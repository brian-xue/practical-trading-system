"""Tests for the two-source fusion analytics and the shortlist-then-confirm simulation."""

from __future__ import annotations

import numpy as np
import pytest

from pts.fusion import analytics as A
from pts.fusion import sim as S


def test_s6_coefficients_match_brief():
    # Brief: posterior = [1,1] @ inv([[2, 1+0.5 r], [1+0.5 r, 1.25]]) @ X, tau=1, s1=1, s2=0.5.
    for r in (0.0, 0.3, 0.6, 0.9):
        cov_x = np.array([[2.0, 1 + 0.5 * r], [1 + 0.5 * r, 1.25]])
        want = np.ones(2) @ np.linalg.inv(cov_x)
        got = A.posterior(A.error_cov([1.0, 0.5], r), tau=1.0)["c"]
        assert np.allclose(got, want, atol=1e-12)
    c = A.posterior(A.error_cov([1.0, 0.5], 0.9), 1.0)["c"]
    assert c[0] == pytest.approx(-0.503, abs=1e-3) and c[1] == pytest.approx(1.384, abs=1e-3)


def test_negative_weight_threshold_and_information_minimum():
    s1, s2 = 1.0, 0.5
    r0 = A.negative_weight_threshold(s1, s2)
    assert r0 == 0.5
    w_lo = A.gls_weights(A.error_cov([s1, s2], r0 - 0.01))
    w_hi = A.gls_weights(A.error_cov([s1, s2], r0 + 0.01))
    assert w_lo[0] > 0 > w_hi[0]
    rs = np.linspace(-0.95, 0.95, 381)
    info = [A.information_two(s1, s2, r) for r in rs]
    assert rs[int(np.argmin(info))] == pytest.approx(r0, abs=0.006)
    assert min(info) == pytest.approx(1 / s2**2, rel=1e-3)  # the noisier source adds nothing there
    for r in (0.0, 0.3, 0.6, 0.9):  # closed form agrees with 1' S^-1 1
        assert A.information_two(s1, s2, r) == pytest.approx(A.error_information(A.error_cov([s1, s2], r)))
    assert [round(A.information_two(1, 0.5, r), 2) for r in (0, 0.3, 0.6, 0.9)] == [5.0, 4.18, 4.06, 7.37]


def test_equal_variances_never_negative_and_unbounded_only_when_unequal():
    for r in np.linspace(-0.9, 0.9, 19):
        assert np.allclose(A.gls_weights(A.error_cov([1, 1], r)), [0.5, 0.5])
    assert A.information_two(1, 1, 0.999) < 2.01  # equal SDs: correlation only hurts
    assert A.information_two(1, 0.5, 0.999) > 100  # unequal SDs: near-perfect cancellation


def test_equal_loading_shared_error_cannot_be_cancelled():
    S_ = A.loading_cov([1, 1], common_sd=0.7, idio_sds=[1.0, 0.5])
    w = A.gls_weights(S_)
    assert A.common_error_passthrough(w, [1, 1]) == pytest.approx(1.0)
    S2 = A.loading_cov([1, 0.5], common_sd=0.7, idio_sds=[0.3, 0.3])
    w2 = A.gls_weights(S2)
    assert abs(A.common_error_passthrough(w2, [1, 0.5])) < 0.5  # unequal loading: partly removed


def test_efficiency_and_validation():
    S_ = A.error_cov([1, 0.5], 0.9)
    assert A.efficiency(A.gls_weights(S_), S_) == pytest.approx(1.0)
    assert A.efficiency([0.5, 0.5], S_) < 1
    with pytest.raises(ValueError):
        A.efficiency([0.6, 0.6], S_)
    with pytest.raises(ValueError):
        A.error_information(A.error_cov([1, 1], 1.0 - 1e-17))
    with pytest.raises(ValueError):
        A.information_two(1, 0.5, 1.0)
    with pytest.raises(ValueError):
        A.error_cov([1, -1], 0.2)


def test_value_of_acting_matches_monte_carlo():
    g = np.random.default_rng(0)
    p = g.normal(0, 0.8, 400_000)
    mc = np.maximum(p - 0.25, 0).mean()
    assert A.value_of_acting(0.8, 0.25) == pytest.approx(mc, rel=0.01)


def test_simulation_layout_and_common_random_numbers():
    w = S.World(n=30, k=5, r=0.6, n_cal=50)
    a = S.simulate(w, 250, seed=7, rules=["x1_only", "oracle_bayes"])
    b = S.simulate(w, 250, seed=7, rules=["oracle_bayes", "average", "x1_only"])
    assert np.array_equal(
        a["value"]["oracle_bayes"], b["value"]["oracle_bayes"]
    )  # rule set does not move paths
    assert np.array_equal(a["value"]["x1_only"], b["value"]["x1_only"])
    with pytest.raises(ValueError):
        S.simulate(w, 100, seed=7)


def test_oracle_bayes_is_best_under_gaussian_known_covariance():
    w = S.World(r=0.9)
    sm = S.summarize(
        S.simulate(
            w, 1000, seed=99991231, rules=["x1_only", "x2_only", "average", "oracle_bayes", "oracle_theta"]
        )
    )
    ob = sm["oracle_bayes"]["mean"]
    assert sm["oracle_theta"]["mean"] >= ob
    for nm in ("x1_only", "x2_only", "average"):
        assert ob - sm[nm]["mean"] > -2 * sm[nm]["diff_se_vs_oracle_bayes"]


def test_in_shortlist_regression_recovers_posterior_coefficients():
    # Selection on X1 is ignorable for E[theta | X1, X2]: a regression of Y on (X1, X2) within the
    # shortlist recovers the unconditional posterior coefficients (up to MC error).
    w = S.World(r=0.9, n_cal=2000, sigma_y=0.5)
    cal = S.draw_calibration(w, seed=5, chunk=0, p=40)
    beta, _, _ = S._ols(cal["y"], [cal["x1"], cal["x2"]])
    c = A.posterior(A.error_cov([1, 0.5], 0.9), 1.0)["c"]
    assert beta[:, 1].mean() == pytest.approx(c[0], abs=0.03)
    assert beta[:, 2].mean() == pytest.approx(c[1], abs=0.03)
    assert abs(beta[:, 0].mean()) < 0.1
