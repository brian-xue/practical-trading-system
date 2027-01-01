"""The sizing framework: causality, accounting, optimisers and the reported statistics."""

import numpy as np
import pytest
from scipy.optimize import minimize

from pts.research.position_sizing import engine, envs, policies, summary
from pts.research.position_sizing.envs import MONTH, Env

RULES = [
    "ew",
    "fixed60",
    "invvol",
    "erc",
    "minvar",
    "voltarget",
    "kelly100",
    "kelly50",
    "kelly25",
    "bayes100",
    "bayes50",
    "robust",
    "linear_sig",
    "kelly_sig",
    "kelly_conf",
    "shuffled_sig",
]


@pytest.fixture(scope="module")
def panel():
    return envs.generate(envs.MIXED, 1, 6, hist_years=10, eval_years=3)


def test_weights_ignore_the_future(panel):
    m = 14  # a decision inside the evaluation window
    day = (panel.hist_m + m) * MONTH
    before = policies.targets(panel, RULES)
    rng = np.random.default_rng(3)
    changed = envs.Panel(**{k: getattr(panel, k) for k in panel.__dataclass_fields__})
    changed.ret = panel.ret.copy()
    changed.ret[:, day:] = rng.normal(0, 0.05, changed.ret[:, day:].shape)
    changed.signal = panel.signal.copy()
    changed.signal[:, panel.hist_m + m + 1 :] += 1.0
    changed.true_mu, changed.true_cov = panel.true_mu * 9, panel.true_cov * 9
    after = policies.targets(changed, RULES)
    for s in RULES:
        np.testing.assert_allclose(before[s][:, : m + 1], after[s][:, : m + 1], atol=1e-9, err_msg=s)
        if s not in ("ew", "fixed60"):
            assert np.abs(before[s][:, m + 1 :] - after[s][:, m + 1 :]).max() > 1e-4, s


@pytest.mark.parametrize("rule", list(policies.CALLBACKS))
def test_path_rules_ignore_the_future(panel, rule):
    seen = []

    def spy(st):
        w = policies.CALLBACKS[rule](st)
        seen.append(None if w is None else w.copy())
        return w

    def go(ret):
        seen.clear()
        p = envs.Panel(**{k: getattr(panel, k) for k in panel.__dataclass_fields__})
        p.ret = ret
        if rule == "noadd":  # the engine supplies past returns to the registered function only
            old = policies.CALLBACKS[rule]
            try:
                policies.CALLBACKS[rule] = lambda st: (seen.append(w := old(st)), w)[1]
                engine.run(p, policies.CALLBACKS[rule])
            finally:
                policies.CALLBACKS[rule] = old
        else:
            engine.run(p, spy)
        return list(seen)

    m = 20
    a = go(panel.ret)
    ret = panel.ret.copy()
    ret[:, (panel.hist_m + m) * MONTH :] *= -2
    b = go(ret)
    for x, y in zip(a[: m + 1], b[: m + 1], strict=True):
        assert (x is None) == (y is None)
        if x is not None:
            np.testing.assert_allclose(x, y, atol=1e-12)


@pytest.mark.parametrize("rule", RULES)
def test_weights_are_feasible(panel, rule):
    w = policies.targets(panel, [rule])[rule]
    assert w.min() >= -1e-12 and w.sum(-1).max() <= 1 + 1e-6
    if rule not in ("invvol", "erc"):
        assert w.max() <= policies.NAME_CAP + 1e-9


def test_optimiser_matches_a_reference_solver():
    rng = np.random.default_rng(0)
    for _ in range(20):
        b = rng.normal(size=(8, 3)) * 0.15
        c = b @ b.T + np.diag(rng.uniform(0.03, 0.16, 8))
        m = rng.normal(0.05, 0.08, 8)
        w = policies.maximise(m[None], c[None])[0]
        ref = minimize(
            lambda x, m=m, c=c: -(x @ m - x @ c @ x / 2),
            np.full(8, 0.05),
            bounds=[(0, 0.25)] * 8,
            method="SLSQP",
            constraints={"type": "ineq", "fun": lambda x: 1 - x.sum()},
            options={"ftol": 1e-12, "maxiter": 400},
        )
        assert -(w @ m - w @ c @ w / 2) - ref.fun < 1e-8


def test_equal_risk_contributions_are_equal():
    rng = np.random.default_rng(1)
    b = rng.normal(size=(5, 9, 3)) * 0.15
    c = b @ b.swapaxes(1, 2) + np.eye(9) * 0.04
    w = policies.equal_risk(c)
    rc = w * np.einsum("pij,pj->pi", c, w)
    np.testing.assert_allclose(rc / rc.sum(1, keepdims=True), 1 / 9, atol=1e-6)


def _flat(ret, **kw):
    P, D, N = ret.shape
    M = D // MONTH
    z = np.zeros((P, M, N))
    return envs.Panel(ret, 0, M, z, z, np.full((P, M, N), -1), kw.get("gap", 0.0), 0.03 / 252)


def test_accounting_by_hand():
    ret = np.zeros((1, 2 * MONTH, 2))
    ret[0, 3, 0] = 0.10
    p = _flat(ret)
    r = engine.run(p, np.full((1, 2, 2), 0.5), cost_bp=10)[0]
    w = 1 - 0.001
    w *= 1.05
    traded = abs(0.5 - 0.55 / 1.05) * 2
    w *= 1 - traded * 0.001
    assert r[summary.IX["terminal"]] == pytest.approx(w, rel=1e-12)
    assert r[summary.IX["turnover"]] == pytest.approx((1 + traded) / (2 * MONTH / 252))


def test_cash_and_borrowing_rates():
    p = _flat(np.zeros((1, 12 * MONTH, 1)))
    cash = engine.run(p, np.zeros((1, 12, 1)))[0, summary.IX["terminal"]]
    assert cash == pytest.approx((1 + 0.03 / 252) ** 252)
    lev = engine.run(p, np.full((1, 12, 1), 2.0), cost_bp=0)[0, summary.IX["terminal"]]
    assert lev == pytest.approx((2 - (1 + 0.045 / 252) ** MONTH) ** 12)


def test_event_rule_cuts_only_the_report_day():
    ret = np.zeros((1, MONTH, 1))
    ret[0, 5, 0] = -0.20
    ret[0, 9, 0] = -0.10
    p = _flat(ret, gap=0.08)
    p.earn_day = np.full((1, 1, 1), 5)
    r = engine.run(p, np.ones((1, 1, 1)), cost_bp=0, event_budget=0.0132 * 5)  # keeps half
    day = 1 - 0.5 * 0.20 + 0.5 * 0.03 / 252
    assert r[0, summary.IX["terminal"]] == pytest.approx(day * 0.9, rel=1e-9)


@pytest.mark.parametrize(
    "env", [envs.MIXED, Env("x", impair_rate=0.02), Env("y", crash_rate=0.1), Env("z", tail_df=4)]
)
def test_simulated_means_and_risks_match_the_stated_truth(env):
    p = envs.generate(
        envs.variant(env, env.name, premium_sd=0.0, alpha_sd=0.0), 5, 300, hist_years=1, eval_years=9
    )
    ex = (p.ret - p.rf_d).mean(1) * 252
    gap = ex.mean(1) - p.true_mu.mean((1, 2))
    assert abs(gap.mean()) < 3.5 * gap.std() / np.sqrt(len(gap))
    sim = p.ret.var(1).mean() * 252
    true = np.einsum("pmii->", p.true_cov) / np.prod(p.true_mu.shape)
    assert sim == pytest.approx(true, rel=0.12)


def test_same_seed_same_paths():
    a, b = (envs.generate(envs.MIXED, 4, 3, 1, 1) for _ in range(2))
    np.testing.assert_array_equal(a.ret, b.ret)


def test_development_and_evaluation_do_not_overlap():
    dev = {e.name for e in envs.DEVELOPMENT}
    assert not dev & {e.name for e in envs.EVALUATION}


def test_matched_reproduces_the_grid(panel):
    res = engine.evaluate(panel, ["ew", "fixed60"])
    np.testing.assert_allclose(engine.matched(res, 0.6), res["fixed60"], atol=1e-9)
    np.testing.assert_allclose(engine.matched(res, 1.0), res["ew"], atol=1e-9)


def test_verdicts():
    assert summary.verdict(0.003, 0.004) == "better"
    assert summary.verdict(-0.004, -0.003) == "worse"
    assert summary.verdict(-0.001, 0.001) == "equivalent"
    assert summary.verdict(-0.001, 0.004) == "inconclusive"


def test_drawdown_metrics():
    nav = np.array([[1, 1.2, 0.9, 0.6, 1.3, 1.3] + [1.3] * 40])
    m = engine.path_metrics(nav, 0.0, np.zeros(1), np.zeros(1), np.ones(1))[0]
    assert m[summary.IX["max_dd"]] == pytest.approx(-0.5)
    assert m[summary.IX["dd_years"]] == pytest.approx(2 / 252)
    assert m[summary.IX["min_wealth"]] == pytest.approx(0.6)


def test_recovery_times_the_largest_fall():
    day = 252
    up = np.linspace(1, 2, day + 1)
    down = np.linspace(2, 1, day + 1)[1:]
    back = np.linspace(1, 2.5, 3 * day + 1)[1:]
    won = np.concatenate([up, down, back])
    lost = np.concatenate([up, down, np.full(3 * day, 1.5)])
    got = engine.recovery(np.stack([won, lost]))
    assert got[0] == pytest.approx([1, 2, 1], abs=0.01)
    assert got[1] == pytest.approx([1, 3, 0], abs=0.01)
