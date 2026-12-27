"""Phase 4 Experiment 2, correction round v2: regression tests for the four review findings."""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest

from pts.portfolio.position import breakdown as B
from pts.portfolio.position import dynamic as D
from pts.portfolio.position import env2 as E
from pts.portfolio.position import managers as M
from pts.portfolio.position import sim

START = 252
ROOT = Path(__file__).resolve().parents[1]


def _signal_inputs(kind="invert", ic=0.10, paths=12, seed=5, years=4):
    spec = E.Env2Spec("t", n_days=252 + years * 252, signal=E.SignalEnv(ic=ic, fs_corr=0.9, kind=kind))
    arr, truth = E.generate(spec, seed, paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], START)
    w_act = B.Strategy().active(si)
    return si, w_act, truth


def _alarms(det, si, w_act, rows=slice(None)):
    return det.alarms(si.u[rows], START, 0.1, w_act=w_act[rows], r=si.r[rows], w0=0.5)


# --------------------------------------------------------------------------- finding 1
@pytest.mark.parametrize("h", [0.8, 1.5, 3.0])
def test_causal_active_drawdown_is_prefix_invariant(h):
    """Changing anything after session s leaves every alarm up to s unchanged."""
    si, w_act, _ = _signal_inputs()
    det = B.ActiveDrawdown(h=h, init="causal")
    base = _alarms(det, si, w_act)
    for s in (START + 1, START + 30, START + 300):
        r2, w2 = si.r.copy(), w_act.copy()
        rng = np.random.default_rng(s)
        r2[:, s + 1 :] = rng.normal(0, 0.05, r2[:, s + 1 :].shape)
        w2[:, s + 1 :] = rng.uniform(0, 1, w2[:, s + 1 :].shape)
        alt = det.alarms(si.u, START, 0.1, w_act=w2, r=r2, w0=0.5)
        assert np.array_equal(base[:, : s + 1], alt[:, : s + 1])


@pytest.mark.parametrize("h", [0.8, 1.5, 3.0])
def test_causal_active_drawdown_is_batch_invariant(h):
    """A path's alarms do not depend on which other paths are in the batch."""
    si, w_act, _ = _signal_inputs(paths=12)
    det = B.ActiveDrawdown(h=h, init="causal")
    full = _alarms(det, si, w_act)
    for p in (0, 5, 11):
        alone = _alarms(det, si, w_act, slice(p, p + 1))
        assert np.array_equal(full[p : p + 1], alone)
    sub = _alarms(det, si, w_act, slice(3, 7))
    assert np.array_equal(full[3:7], sub)


def test_frozen_v1_initialisation_is_neither_prefix_nor_batch_invariant():
    """Documents the defect: the v1 rule looked 63 sessions ahead and pooled across paths."""
    si, w_act, _ = _signal_inputs(paths=12, seed=9)
    rng = np.random.default_rng(0)
    found_prefix = found_batch = False
    for h in np.linspace(0.3, 3.0, 28):
        det = B.ActiveDrawdown(h=h, init="pooled_v1")
        base = _alarms(det, si, w_act)
        r2 = si.r.copy()
        r2[:, START + 10 :] *= rng.uniform(0.2, 3.0)
        alt = det.alarms(si.u, START, 0.1, w_act=w_act, r=r2, w0=0.5)
        found_prefix |= not np.array_equal(base[:, : START + 10], alt[:, : START + 10])
        found_batch |= any(
            not np.array_equal(base[p : p + 1], _alarms(det, si, w_act, slice(p, p + 1))) for p in range(12)
        )
    assert found_prefix and found_batch


def _reference_warm_statistic(w_act, r, w0=0.5):
    """Independent restatement of the reviewer's per-path warm-up statistic."""
    active = (w_act[:, :-1] - w0) * r[:, 1:]
    v = (active[:, :START] ** 2).mean(axis=1) + 1e-12
    z = np.zeros_like(w_act)
    cum = np.zeros(len(v))
    peak = np.zeros(len(v))
    lam = 0.5 ** (1 / 252)
    for t in range(START + 1, w_act.shape[1]):
        x = active[:, t - 1]
        v = lam * v + (1 - lam) * x * x
        cum = cum + x
        peak = np.maximum(peak, cum)
        z[:, t] = (peak - cum) / np.sqrt(252 * v)
    return z


def test_causal_active_drawdown_matches_the_reviewer_statistic():
    si, w_act, _ = _signal_inputs(paths=20, seed=11)
    z = _reference_warm_statistic(w_act, si.r)
    for h in (0.8, 1.5, 3.0):
        ref = np.zeros_like(z, dtype=bool)
        for t in range(START + 1, z.shape[1]):
            ref[:, t] = (ref[:, t - 1] & (z[:, t] >= h / 2)) | (z[:, t] > h)
        got = _alarms(B.ActiveDrawdown(h=h, init="causal"), si, w_act)
        assert np.array_equal(got, ref)


def test_default_is_causal_and_v1_helper_reproduces_the_frozen_detector():
    sys.path.insert(0, str(ROOT / "scripts"))
    import p4e2_common as C

    assert B.ActiveDrawdown().init == "causal"
    v1 = {n: mk for n, mk, _, _ in C.switch_detectors()}
    v2 = {n: mk for n, mk, _, _ in C.switch_detectors("v2")}
    assert v1["active_dd"](1.0).init == "pooled_v1" and v2["active_dd"](1.0).init == "causal"
    with pytest.raises(ValueError):
        B.ActiveDrawdown(init="future").alarms(
            np.zeros((1, 300)), START, 0.1, w_act=np.zeros((1, 300)), r=np.zeros((1, 300))
        )


# --------------------------------------------------------------------------- finding 3
def _hand_made():
    """Six paths, T = 800, failure window [400, 500) on paths 0-4, no breakdown on path 5."""
    T = 800
    tau = np.array([400, 400, 400, 400, 400, -1])
    loading = np.ones((6, T))
    loading[:5, 400:500] = 0.0
    s = np.zeros((6, T))
    s[0, 450:520] = 1  # timely, delay 50, in alarm at the recovery, resumes 20 after
    s[1, 380:420] = 1  # pre-existing (a false alarm still on at tau)
    s[2, 600:650] = 1  # late: first raised 100 sessions after the signal recovered
    s[3, 300:310] = 1  # false alarm before tau, then never
    s[4, 470:] = 1  # timely, never resumes
    s[5, 300:310] = 1  # false alarm, no breakdown
    return s, tau, loading


def test_detection_v2_classes_are_exclusive_and_exhaustive():
    s, tau, loading = _hand_made()
    d = B.detection_stats_v2(s, tau, loading, START)
    assert d["breakdown_paths"] == 5
    assert d["timely"] == 2 / 5 and d["pre_existing"] == 1 / 5
    assert d["late_after_recovery"] == 1 / 5 and d["never"] == 1 / 5
    assert d["missed"] == 2 / 5
    total = d["timely"] + d["pre_existing"] + d["late_after_recovery"] + d["never"]
    assert total == pytest.approx(1.0)
    assert d["delay_median"] == 60  # paths 0 and 4: 50 and 70
    assert d["late_lag_median"] == 100
    assert d["false_alarm"] == pytest.approx(3 / 6)  # paths 1, 3, 5 alarm before tau


def test_detection_v2_recovery_delay_is_conditional_on_being_in_alarm():
    s, tau, loading = _hand_made()
    d = B.detection_stats_v2(s, tau, loading, START)
    assert d["temporary_paths"] == 5
    assert d["alarmed_at_recovery"] == 2 / 5  # paths 0 and 4 only
    assert d["recovery_delay_median"] == 20  # path 0; paths not in alarm are not counted as 0
    assert d["never_resumed"] == 0.5 and d["resumed_share"] == 0.5
    v1 = B.detection_stats(s, tau, loading, START)
    assert v1["recovery_delay_median"] == 0  # the v1 defect: three zeros from paths not in alarm


def test_detection_v2_onset_at_tau_is_not_a_response():
    T = 600
    tau = np.array([400])
    loading = np.ones((1, T))
    loading[0, 400:] = -1.0
    s = np.zeros((1, T))
    s[0, 400:] = 1  # raised at the close of tau: the break has not reached any return yet
    d = B.detection_stats_v2(s, tau, loading, START)
    assert d["pre_existing"] == 1.0 and d["timely"] == 0.0
    s[0, 400] = 0
    d = B.detection_stats_v2(s, tau, loading, START)
    assert d["timely"] == 1.0 and d["delay_median"] == 1
    assert "temporary_paths" not in d  # a permanent break has no recovery


def test_detection_v2_gradual_decay_has_an_open_window():
    """A decay's loading is still 1 at tau; its window must not close at tau (found in the v2 run)."""
    T = 900
    tau = np.array([400, 400])
    tt = np.arange(T)
    frac = np.clip((tt - 400) / 252, 0.0, 1.0)
    loading = np.tile(np.where(tt >= 400, 1.0 - frac, 1.0), (2, 1))
    assert loading[0, 400] == 1.0
    s = np.zeros((2, T))
    s[0, 600:] = 1  # raised 200 sessions into the decay
    d = B.detection_stats_v2(s, tau, loading, START)
    assert d["timely"] == 0.5 and d["never"] == 0.5 and d["late_after_recovery"] == 0.0
    assert d["delay_median"] == 200
    assert "temporary_paths" not in d


def test_detection_v2_without_breakdowns_reports_false_alarms_only():
    s = np.zeros((3, 600))
    s[0, 300] = 1
    d = B.detection_stats_v2(s, np.full(3, -1), np.ones((3, 600)), START)
    assert d["false_alarm"] == pytest.approx(1 / 3) and "timely" not in d


# --------------------------------------------------------------------------- finding 2
def _state(wealth, w_pre, w_tgt=1.0):
    P = len(wealth)
    z = np.zeros((P, 1))
    return M.DecisionState(
        t=300,
        w_pre=np.asarray(w_pre, float).reshape(P, 1),
        wealth=np.asarray(wealth, float),
        cash=np.zeros(P),
        shares=z,
        price=np.ones((P, 1)),
        tradable=np.ones((P, 1), bool),
        f=z,
        w_tgt=np.full((P, 1), w_tgt),
        w_raw=z,
        var=z,
        tvar=z,
        phi=np.zeros(P),
        k_est=0.0005,
        days_since_trade=z,
        unfilled=z,
    )


def test_executed_cap_uses_the_running_maximum_of_executed_wealth():
    rule = D.ExecutedDrawdownCap(alpha=0.8, mult=3.0)
    rule.reset(2, 1)
    assert np.allclose(rule(_state([100.0, 100.0], [0.0, 0.0])).ravel(), [0.6, 0.6])
    out = rule(_state([110.0, 90.0], [0.6, 0.6])).ravel()
    # path 0: new peak 110, cap 0.6; path 1: M = 100, cap = 3 (1 - 0.8 x 100 / 90) = 0.333
    assert out[0] == pytest.approx(0.6) and out[1] == pytest.approx(3 * (1 - 0.8 * 100 / 90))
    out = rule(_state([100.0, 81.0], [0.6, 0.5])).ravel()
    assert out[0] == pytest.approx(3 * (1 - 0.8 * 110 / 100)) and out[1] == pytest.approx(0.0, abs=0.04)


def test_executed_cap_always_cuts_a_holding_above_the_cap_even_inside_the_band():
    rule = D.ExecutedDrawdownCap(alpha=0.8, mult=3.0)
    rule.reset(1, 1)
    rule(_state([100.0], [0.0]))
    cap = 3 * (1 - 0.8 * 100 / 85)
    out = rule(_state([85.0], [cap + 0.015])).ravel()  # inside the 2% band, above cap + tol
    assert out[0] == pytest.approx(cap)
    rule.reset(1, 1)
    rule(_state([100.0], [0.0]))
    out = rule(_state([85.0], [cap + 0.003])).ravel()  # within tolerance: the band may keep it
    assert out[0] == pytest.approx(cap + 0.003)


def test_executed_cap_in_the_simulator_reads_the_account_after_costs():
    sys.path.insert(0, str(ROOT / "scripts"))
    import p4e2_common as C

    spec = replace(C.ENVS["regime_bear"], n_days=252 + 3 * 252)
    arr, _ = E.generate(spec, 21, 60)
    w = np.ones(arr.close.shape[:2])
    w[:, :START] = 0.0
    rows = {}
    for k in (5.0, 100.0):
        cfg = C.sim_cfg(k)
        r = sim.run(
            D.desired_to_arrays(arr, w),
            M.Policy("desired", trade=D.ExecutedDrawdownCap()),
            D.Desired(1.0),
            cfg,
        )
        dd = (1 - r.wealth / np.maximum.accumulate(r.wealth, 1)).max(1)
        rows[k] = (dd, r)
    # higher costs lower executed wealth, so the executed cap holds less (it sees the fees)
    assert rows[100.0][1].gross.mean() < rows[5.0][1].gross.mean()
    assert rows[5.0][0].max() < 0.215


def test_paper_cap_docstring_no_longer_claims_a_guarantee():
    doc = D.DrawdownCap.__doc__.lower()
    assert "not a guarantee" in doc and "so that wealth stays above" not in doc
