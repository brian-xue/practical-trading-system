"""Tests for the exposure-matched sizing decomposition (pts.portfolio.harness.gq) and the
analytical equivalences the Kelly decomposition study relies on (KELLY_DECOMPOSITION.md)."""

from __future__ import annotations

import numpy as np
import pytest
from scipy.optimize import nnls

from pts.portfolio.harness.dgp import MarketSpec, SignalSpec, generate
from pts.portfolio.harness.gq import (
    Ctx,
    GBreadth,
    GConst,
    GKelly,
    GQPolicy,
    QAboveMean,
    QCovKelly,
    QDiagKelly,
    QEqual,
    QInvVol,
    QKellyExact,
    QKellyRef,
    QLinear,
    QRank,
    QRankPreserving,
    QShuffled,
    QSigVol,
    QSupportEqual,
    QSupportShuffled,
    QTopFixed,
    QTopK,
    active_set_kelly,
    cap_fill,
    concentration,
    exact_box_kelly,
    risk_vol,
)
from pts.portfolio.harness.policies import Observation
from pts.portfolio.harness.runner import ExecutionSpec, decide_path
from pts.portfolio.harness.sizing import EdgeAbove, Estimates, ForecastEstimator, KellySizer, SizedPolicy


def _est(mu, var=None, cov=None, beta=None):
    mu = np.asarray(mu, float)
    m = len(mu)
    var = np.full(m, 0.01) if var is None else np.asarray(var, float)
    cov = np.diag(var) if cov is None else np.asarray(cov, float)
    return Estimates([f"A{i}" for i in range(m)], mu, var, cov, beta)


def _ctx(e, ok=None, seed=0, state=None):
    ok = (e.mu > 0) if ok is None else np.asarray(ok, bool)
    return Ctx(e, ok, 5, None, np.random.default_rng(seed), {} if state is None else state)


# ---------------------------------------------------------------- analytical equivalences
def test_linear_equals_diag_kelly_when_variances_equal():
    e = _est([0.03, 0.01, -0.02, 0.05], var=[0.02] * 4)
    c = _ctx(e)
    assert np.allclose(QLinear()(c), QDiagKelly()(c), atol=1e-15)
    # and full-covariance Kelly with a diagonal covariance
    assert np.allclose(QCovKelly()(c), QDiagKelly()(c), atol=1e-12)


def test_linear_differs_from_diag_kelly_when_variances_differ():
    e = _est([0.03, 0.03], var=[0.01, 0.04])
    c = _ctx(e)
    assert np.allclose(QLinear()(c), [0.5, 0.5])
    assert np.allclose(QDiagKelly()(c), [0.8, 0.2])
    assert np.allclose(QSigVol()(c), [2 / 3, 1 / 3])


def test_inverse_vol_is_equal_risk_contribution_under_equal_correlation():
    """With all pairwise correlations equal (rho >= 0), inverse-vol weights equalize each asset's
    risk contribution w_i (Sigma w)_i: the textbook special case where it is risk parity."""
    sd = np.array([0.1, 0.2, 0.4, 0.25])
    rho = 0.3
    C = np.full((4, 4), rho) + (1 - rho) * np.eye(4)
    S = np.outer(sd, sd) * C
    e = _est([0.01] * 4, var=sd**2, cov=S)
    w = QInvVol()(_ctx(e))
    rc = w * (S @ w)
    assert np.allclose(rc, rc.mean(), rtol=1e-12)
    # with unequal correlations it is not
    C2 = C.copy()
    C2[0, 1] = C2[1, 0] = 0.9
    rc2 = w * ((np.outer(sd, sd) * C2) @ w)
    assert not np.allclose(rc2, rc2.mean(), rtol=1e-3)


def test_fractional_and_full_kelly_identical_after_normalization_when_nothing_binds():
    rng = np.random.default_rng(3)
    A = rng.normal(size=(5, 5))
    S = (A @ A.T / 5 + np.eye(5)) * 0.02
    mu = np.array([0.002, 0.001, 0.003, 0.0015, 0.0005])
    e = _est(mu, var=np.diag(S), cov=S)
    ok = np.ones(5, bool)
    full = KellySizer(1.0, cap=None, gross=100.0)(e, ok)
    half = KellySizer(0.5, cap=None, gross=100.0)(e, ok)
    assert full.sum() < 100 and full.max() > 0
    assert np.allclose(half, 0.5 * full)
    assert np.allclose(half / half.sum(), full / full.sum())


def test_fractional_and_full_kelly_differ_after_normalization_when_cap_binds():
    e = _est([0.04, 0.01, 0.01], var=[0.04] * 3)
    ok = np.ones(3, bool)
    full = KellySizer(1.0, cap=0.25)(e, ok)
    half = KellySizer(0.5, cap=0.25)(e, ok)
    assert not np.allclose(full / full.sum(), half / half.sum())


def test_uniform_shrinkage_preserves_rank_and_normalized_linear_weights():
    e = _est([0.03, 0.01, 0.02, -0.01])
    es = _est(0.4 * e.mu)
    c, cs = _ctx(e), _ctx(es)
    assert np.array_equal(QRank()(c), QRank()(cs))
    assert np.allclose(QLinear()(c), QLinear()(cs))
    assert np.allclose(QDiagKelly()(c), QDiagKelly()(cs))
    # but non-uniform (precision-dependent) shrinkage can reorder
    en = _est(e.mu * np.array([0.2, 1.0, 1.0, 1.0]))
    assert not np.array_equal(QRank()(_ctx(en)), QRank()(c))


# ---------------------------------------------------------------- Kelly audit
def _nnqp(mu, S):
    L = np.linalg.cholesky(S)
    w, _ = nnls(L.T, np.linalg.solve(L, mu))
    return w


def test_active_set_matches_exact_nnqp_on_diagonal_and_mild_correlation():
    rng = np.random.default_rng(11)
    for _ in range(200):
        n = 6
        sd = rng.uniform(0.1, 0.4, n)
        C = 0.5 * np.eye(n) + 0.5 * (0.3 * np.ones((n, n)) + 0.7 * np.eye(n))
        S = np.outer(sd, sd) * C
        mu = rng.normal(0.01, 0.01, n)
        x = active_set_kelly(mu, S, np.ones(n, bool))
        assert np.allclose(x, _nnqp(mu, S), atol=1e-10)


def test_active_set_can_miss_the_nonnegative_optimum_under_strong_correlation():
    """Documented limitation (KELLY_DECOMPOSITION.md, audit A): dropping every negative at once
    is not an exact non-negative QP solver. Counterexample found by random search."""
    mu = np.array([0.5636, 0.1335, 1.1705])
    S = np.array([[2.1057, -0.8596, -0.0195], [-0.8596, 4.5632, 1.6348], [-0.0195, 1.6348, 0.7781]])
    x = active_set_kelly(mu, S, np.ones(3, bool))
    y = _nnqp(mu, S)

    def q(w):
        return w @ mu - 0.5 * w @ S @ w

    assert x[0] == 0 and y[0] > 0.2
    assert q(y) > q(x) + 0.05


def test_kelly_sizer_clip_then_scale_is_not_the_constrained_optimum():
    e = _est([0.02, 0.019, 0.004], var=[0.01, 0.01, 0.01])
    ok = np.ones(3, bool)
    w_s = KellySizer(0.5, cap=0.25)(e, ok)
    w_x = exact_box_kelly(e.mu, e.cov, 0.5, 0.25, 1.0, w_s)
    assert np.allclose(w_s, [0.25, 0.25, 0.2])  # raw half Kelly 1.0, 0.95, 0.2 -> clipped
    assert np.allclose(w_x, [0.25, 0.25, 0.2], atol=1e-6)  # here clipping is optimal
    # a case where clip-then-scale is not optimal: gross binds after clipping
    e2 = _est([0.02, 0.02, 0.02, 0.02, 0.019], var=[0.01] * 5)
    w2 = KellySizer(0.5, cap=0.25)(e2, np.ones(5, bool))
    x2 = exact_box_kelly(e2.mu, e2.cov, 0.5, 0.25, 1.0, w2)
    assert np.allclose(w2.sum(), 1.0) and np.allclose(w2, 0.2)
    assert x2[4] < x2[0] - 1e-3  # the optimum gives the weaker asset less

    def f(w):
        return 0.5 * w @ e2.mu - 0.5 * w @ e2.cov @ w

    assert f(x2) >= f(w2) - 1e-12


def test_kelly_ref_with_gkelly_reproduces_sized_kelly_policy_exactly():
    mk = MarketSpec(n_assets=6, n_days=420, signal=SignalSpec(pred_vol=0.001, persistence=0.9))
    ex = ExecutionSpec(rebalance_every=5, warmup=252)
    world = generate(mk, 5, 0)
    a = decide_path(world, SizedPolicy(name="k", sizer=KellySizer(0.5)), ex)
    b = decide_path(world, GQPolicy("gq", QKellyRef(), GKelly(), rebalance_every=5), ex)
    assert a.keys() == b.keys()
    for t in a:
        assert a[t].keys() == b[t].keys()
        for k in a[t]:
            assert a[t][k] == pytest.approx(b[t][k], abs=1e-14)


def test_exact_kelly_respects_constraints():
    rng = np.random.default_rng(2)
    for _ in range(50):
        n = 5
        A = rng.normal(size=(n, n))
        S = (A @ A.T / n + np.eye(n)) * 0.003
        mu = np.abs(rng.normal(0.004, 0.003, n))
        w = exact_box_kelly(mu, S, 0.5, 0.25, 1.0)
        assert (w >= -1e-12).all() and (w <= 0.25 + 1e-12).all() and w.sum() <= 1 + 1e-9


# ---------------------------------------------------------------- cap_fill
def test_cap_fill_redistributes_and_preserves_gross():
    q = np.array([0.6, 0.2, 0.1, 0.1, 0.0])
    w, short = cap_fill(0.8, q, 0.25)
    assert short == 0 and w.sum() == pytest.approx(0.8)
    assert w.max() <= 0.25 + 1e-15 and w[4] == 0
    # asset 0 caps first, the spill then caps asset 1, the rest splits in proportion to q
    assert np.allclose(w, [0.25, 0.25, 0.15, 0.15, 0.0])


def test_cap_fill_infeasible_records_shortfall():
    q = np.array([0.5, 0.5, 0.0])
    w, short = cap_fill(0.9, q, 0.25)
    assert np.allclose(w, [0.25, 0.25, 0.0]) and short == pytest.approx(0.4)


def test_cap_fill_no_cap_and_zero_gross():
    q = np.array([0.7, 0.3])
    assert np.allclose(cap_fill(0.5, q, None)[0], [0.35, 0.15])
    assert np.allclose(cap_fill(0.0, q, 0.25)[0], 0.0)


# ---------------------------------------------------------------- shuffles and rank preservation
def test_shuffled_preserves_weight_distribution_and_concentration():
    e = _est([0.04, 0.02, 0.01, 0.005, -0.01, 0.03], var=[0.01, 0.02, 0.01, 0.03, 0.01, 0.02])
    c = _ctx(e)
    base = QKellyRef()
    b = base(c)
    for mode in ("fresh", "persistent", "slow"):
        st: dict = {}
        for s in range(5):
            qs = QShuffled(base, mode)(_ctx(e, seed=s, state=st))
            assert np.allclose(np.sort(qs), np.sort(b))
            assert concentration(qs)["herfindahl"] == pytest.approx(concentration(b)["herfindahl"])
            assert concentration(qs)["n_nonzero"] == concentration(b)["n_nonzero"]
            assert (qs[~c.ok] == 0).all()


def test_shuffled_assignment_is_unrelated_to_mu_on_average():
    e = _est(np.linspace(0.001, 0.02, 8), var=[0.01] * 8)
    top = []
    for s in range(400):
        qs = QShuffled(QLinear(), "fresh")(_ctx(e, seed=s))
        top.append(int(np.argmax(qs)))
    counts = np.bincount(top, minlength=8)
    assert counts.min() > 20  # every asset gets the largest weight sometimes


def test_persistent_shuffle_keeps_assignment_and_fresh_changes_it():
    e = _est([0.01, 0.02, 0.03, 0.04], var=[0.01] * 4)
    st: dict = {}
    rng = np.random.default_rng(0)
    p1 = QShuffled(QLinear(), "persistent")(Ctx(e, e.mu > 0, 5, None, rng, st))
    p2 = QShuffled(QLinear(), "persistent")(Ctx(e, e.mu > 0, 5, None, rng, st))
    assert np.array_equal(p1, p2)
    st2: dict = {}
    f = [tuple(QShuffled(QLinear(), "fresh")(Ctx(e, e.mu > 0, 5, None, rng, st2))) for _ in range(10)]
    assert len(set(f)) > 1


def test_rank_preserving_assigns_largest_weight_to_largest_mu():
    e = _est([0.01, 0.05, 0.02, 0.03, -0.01], var=[0.04, 0.01, 0.01, 0.02, 0.01])
    c = _ctx(e)
    b = QDiagKelly()(c)
    r = QRankPreserving(QDiagKelly())(c)
    assert np.allclose(np.sort(r), np.sort(b))
    order_mu = np.argsort(-np.where(c.ok, e.mu, -np.inf))[: int(c.ok.sum())]
    assert np.all(np.diff(r[order_mu]) <= 1e-15)


def test_support_equal_spreads_over_kelly_support():
    rng = np.random.default_rng(4)
    A = rng.normal(size=(5, 5))
    S = A @ A.T * 0.01 + np.eye(5) * 0.01
    e = _est([0.01, 0.012, 0.011, 0.002, 0.01], var=np.diag(S), cov=S)
    c = _ctx(e)
    k = QKellyRef()(c)
    s = QSupportEqual()(c)
    assert np.array_equal(s > 0, k > 0)
    assert np.allclose(s[s > 0], 1.0 / (k > 0).sum())


def test_rank_and_equal_rules():
    e = _est([0.03, 0.01, 0.02, -0.01])
    c = _ctx(e)
    assert np.allclose(QEqual()(c), [1 / 3, 1 / 3, 1 / 3, 0])
    assert np.allclose(QRank()(c), [3 / 6, 1 / 6, 2 / 6, 0])


# ---------------------------------------------------------------- g rules and risk matching
def test_g_rules():
    e = _est([0.03, 0.01, -0.02, -0.01])
    c = _ctx(e)
    assert GConst(0.7)(c) == 0.7
    assert GBreadth()(c) == 0.5
    assert GConst(0.7)(_ctx(_est([-0.01, -0.02]))) == 0.0


def test_vol_matched_policy_hits_reference_ex_ante_vol():
    mk = MarketSpec(n_assets=6, n_days=420, signal=SignalSpec(pred_vol=0.001, persistence=0.9))
    ex = ExecutionSpec(rebalance_every=5, warmup=252)
    world = generate(mk, 9, 0)
    pol = GQPolicy("vk", QEqual(), GKelly(), match=("vol", QKellyRef(), GKelly()), rebalance_every=5)
    decide_path(world, pol, ex)
    est, rule = ForecastEstimator(), EdgeAbove(0.0)
    checked = 0
    for d in pol.diag:
        e = est(Observation(world.observable, d["t"]), None, 5)
        ok = rule(e, 5)
        if not ok.any():
            continue
        kw = KellySizer(0.5)(e, ok)
        w, _ = cap_fill(d["g_target"], QEqual()(_ctx(e, ok)), 0.25)
        if d["g_target"] < 1 - 1e-9 and d["shortfall"] == 0:
            assert risk_vol(w, e) == pytest.approx(risk_vol(kw, e), rel=1e-9)
            checked += 1
    assert checked > 5


def test_gq_policy_is_deterministic_given_seed():
    mk = MarketSpec(n_assets=5, n_days=380, signal=SignalSpec(pred_vol=0.001))
    ex = ExecutionSpec(rebalance_every=5, warmup=252)
    world = generate(mk, 1, 0)

    def run():
        p = GQPolicy("s", QShuffled(QKellyRef(), "fresh"), GKelly(), rebalance_every=5)
        p.reset([f"A{i}" for i in range(5)], np.random.default_rng(42))
        return decide_path(world, p, ex)

    assert run() == run()


def test_exact_kelly_rule_normalizes():
    e = _est([0.02, 0.01, 0.015], var=[0.01, 0.02, 0.01])
    q = QKellyExact()(_ctx(e))
    assert q.sum() == pytest.approx(1.0) and (q >= 0).all()


def test_one_factor_covariance_kelly_is_linear_in_mu_minus_a_constant():
    """With Sigma = d I + s2 beta beta' and equal betas, Sherman-Morrison gives
    Sigma^-1 mu = (mu - c 1) / d on the active set A, c = s2 b^2 sum_A mu / (d + |A| s2 b^2):
    covariance Kelly is linear weighting on forecasts shifted down by a common amount, so it
    drops below-average forecasts and concentrates on the best ones (KELLY_DECOMPOSITION.md)."""
    rng = np.random.default_rng(7)
    n, d, s2, b = 8, 0.004, 0.003, 1.0
    S = d * np.eye(n) + s2 * b * b * np.ones((n, n))
    for _ in range(50):
        mu = rng.normal(0.004, 0.003, n)
        ok = mu > 0
        x = active_set_kelly(mu, S, ok)
        A = x > 0
        c = s2 * b * b * mu[A].sum() / (d + A.sum() * s2 * b * b)
        assert np.allclose(x[A], (mu[A] - c) / d, rtol=1e-10)
        # everything dropped had a forecast at or below the shift
        assert (mu[ok & ~A] <= c + 1e-12).all()


# ---------------------------------------------------------------- selection vs sizing (closeout)
def _factor_est(mu, d=0.004, s2=0.003):
    n = len(mu)
    S = d * np.eye(n) + s2 * np.ones((n, n))
    return _est(mu, var=np.diag(S), cov=S)


def test_support_shuffle_keeps_support_values_and_concentration():
    e = _est([0.04, 0.02, 0.01, 0.005, -0.01, 0.03], var=[0.01, 0.02, 0.01, 0.03, 0.01, 0.02])
    base = QDiagKelly()
    b = base(_ctx(e))
    for s in range(10):
        q = QSupportShuffled(base)(_ctx(e, seed=s))
        assert np.array_equal(q > 0, b > 0)  # same held set, never an unheld eligible asset
        assert np.allclose(np.sort(q[q > 0]), np.sort(b[b > 0]))
        assert concentration(q)["herfindahl"] == pytest.approx(concentration(b)["herfindahl"])


def test_support_shuffle_with_given_priorities_pairs_largest_weight_with_highest_priority():
    e = _est([0.04, 0.03, 0.02, 0.01], var=[0.01] * 4)
    prio = np.array([0.1, 0.9, 0.5, 0.3])  # asset 1 highest, then 2, 3, 0
    q = QSupportShuffled(QLinear(), prio=prio)(_ctx(e))
    lin = QLinear()(_ctx(e))
    assert q[1] == pytest.approx(lin.max())
    assert np.all(np.diff(q[[1, 2, 3, 0]]) <= 1e-15)
    # the reviewer's construction: default_rng(48720 + path).random(n), persistent per path
    st: dict = {}
    pr = np.random.default_rng(48720 + 3).random(4)
    a = QSupportShuffled(QLinear(), prio=pr)(_ctx(e, state=st))
    b = QSupportShuffled(QLinear(), prio=pr)(_ctx(e, state=st))
    assert np.array_equal(a, b)


def test_support_shuffle_equals_support_equal_when_every_holding_is_at_the_cap():
    """When Kelly holds k names all at the 25% cap, its weights are already equal on its
    support: within-support reshuffling and support equal weighting change nothing. In the
    base market this is 42% of decisions (docs/phase3/m32/support_followup.json)."""
    e = _factor_est([0.03, 0.028, 0.027, 0.001, 0.0005])
    c = _ctx(e)
    k = QKellyRef(KellySizer(0.5, cap=0.25))
    w = k.weights(c)
    held = w > 0
    assert np.allclose(w[held], 0.25)
    assert np.allclose(QSupportShuffled(k)(c), QSupportEqual(k)(c))
    assert np.allclose(k(c), QSupportEqual(k)(c))


def test_one_factor_equal_idio_kelly_support_is_the_top_k_forecasts():
    """Sherman-Morrison: with a common factor and equal idiosyncratic variance, covariance
    Kelly holds exactly the assets with mu above a common shift, i.e. the top k forecasts.
    Support agreement with top-k is then mechanical; only unequal estimated variances or
    betas can break it."""
    rng = np.random.default_rng(11)
    for _ in range(100):
        mu = rng.normal(0.003, 0.003, 8)
        e = _factor_est(mu)
        c = _ctx(e)
        k = QKellyRef(KellySizer(0.5, cap=None))
        assert np.array_equal(QTopK(k)(c) > 0, k(c) > 0)


def test_diagonal_kelly_never_drops_an_eligible_asset():
    """With a diagonal covariance and eligibility mu > 0, every eligible asset gets a positive
    Kelly weight: the second-stage selection in the experiments comes from the covariance."""
    rng = np.random.default_rng(12)
    for _ in range(50):
        mu = rng.normal(0.002, 0.004, 8)
        e = _est(mu, var=rng.uniform(0.005, 0.02, 8))
        c = _ctx(e)
        w = KellySizer(0.5, cap=None, use_cov=False)(e, c.ok)
        assert np.array_equal(w > 0, c.ok)


def test_top_k_uses_base_count_and_forecast_order():
    e = _est([0.01, 0.05, 0.02, 0.03, -0.01], var=[0.01] * 5)
    c = _ctx(e)
    q = QTopK(QSupportEqual(QTopFixed(2)))(c)
    assert set(np.nonzero(q)[0]) == {1, 3}
    assert np.allclose(q[[1, 3]], 0.5)
    assert QTopK(QEqual())(_ctx(e, ok=[False] * 5)).sum() == 0.0


def test_top_fixed_and_above_mean_rules():
    e = _est([0.01, 0.05, 0.02, 0.03, -0.01], var=[0.01] * 5)
    c = _ctx(e)
    assert set(np.nonzero(QTopFixed(3)(c))[0]) == {1, 2, 3}
    assert set(np.nonzero(QTopFixed(10)(c))[0]) == {0, 1, 2, 3}  # fewer eligible than k
    am = QAboveMean("equal")(c)  # eligible mean = 0.0275 -> {1, 3}
    assert set(np.nonzero(am)[0]) == {1, 3} and np.allclose(am[[1, 3]], 0.5)
    al = QAboveMean("linear")(c)
    assert al[1] / al[3] == pytest.approx(0.05 / 0.03)
    with pytest.raises(ValueError):
        QAboveMean("other")(c)
