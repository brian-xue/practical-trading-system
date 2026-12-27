"""Phase 4 Experiment 2: environments, exit / re-entry policies, breakdown detectors."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from test_position_sim import synth

from pts.portfolio.position import breakdown as B
from pts.portfolio.position import dynamic as D
from pts.portfolio.position import env2 as E
from pts.portfolio.position import managers as M
from pts.portfolio.position import sim

START = 252


def _small(spec, seed=3, paths=40):
    return E.generate(replace(spec, n_days=252 + 2 * 252), seed, paths)


# --------------------------------------------------------------------------- environments
def test_generation_is_deterministic_and_seeded():
    s = E.Env2Spec("t", trend_phi=0.99, trend_r2=0.01, jump_prob=0.01, jump_mean=-0.05, jump_sd=0.02)
    a1, _ = _small(s, 7)
    a2, _ = _small(s, 7)
    a3, _ = _small(s, 8)
    assert np.array_equal(a1.close, a2.close) and np.array_equal(a1.open, a2.open)
    assert not np.array_equal(a1.close, a3.close)


def test_open_is_previous_close_times_the_overnight_move_and_jumps_are_overnight():
    s = E.Env2Spec("t", jump_prob=0.05, jump_mean=-0.10, jump_sd=0.0, vol=0.10)
    a, _ = _small(s, 1, 30)
    gap = np.log(a.open[:, 1:, 0] / a.close[:, :-1, 0])
    intraday = np.log(a.close[:, 1:, 0] / a.open[:, 1:, 0])
    assert gap.min() < -0.08  # the -10% jumps show up between a close and the next open
    assert intraday.min() > -0.08


def test_signal_ic_matches_its_setting_and_inversion_flips_it():
    s = E.Env2Spec("t", signal=E.SignalEnv(ic=0.10, fs_corr=0.9))
    a, tr = E.generate(replace(s, n_days=252 + 4 * 252), 5, 200)
    f = a.forecast[:, :-1, 0].ravel()
    r = np.diff(np.log(a.close[:, :, 0]), axis=1).ravel()
    assert abs(np.corrcoef(f, r)[0, 1] - 0.10) < 0.02
    inv = replace(s, signal=replace(s.signal, kind="invert", tau_range=(0.2, 0.25)))
    a, tr = E.generate(replace(inv, n_days=252 + 4 * 252), 5, 200)
    lo = int(0.25 * a.close.shape[1]) + 5
    f = a.forecast[:, lo:-1, 0].ravel()
    r = np.diff(np.log(a.close[:, lo:, 0]), axis=1).ravel()
    assert np.corrcoef(f, r)[0, 1] < -0.07
    assert ((tr.tau >= int(0.2 * a.close.shape[1])) & (tr.tau < int(0.25 * a.close.shape[1]))).all()


def test_permanent_impairment_does_not_recover_and_v_episodes_do():
    for rec, sign in ((30, 0), (None, -1)):
        s = E.Env2Spec(
            "t", vol=0.0001, mu=0.0, rf=0.0, episodes=E.Episodes(rate=50, depth=0.2, fall=10, recover=rec)
        )
        a, _tr = E.generate(replace(s, n_days=600), 2, 3)
        lc = np.log(a.close[:, -1, 0] / a.close[:, 0, 0])
        if sign == 0:
            assert np.all(np.abs(lc) < 0.25)  # at most one episode in progress at the end
        else:
            assert np.all(lc < -1.0)


# --------------------------------------------------------------------------- exit / re-entry
def _grid():
    out = [D.StopPolicy()]
    for ex in (
        D.Exit("fixed", L=0.05),
        D.Exit("trailing", L=0.05),
        D.Exit("voltrail", k=2.0),
        D.Exit("time", n=21),
        D.Exit("trend", n=50),
        D.Exit("trailing", L=0.05, cut_to=0.5),
    ):
        for re in (
            D.Reentry("immediate"),
            D.Reentry("cooldown", n=5),
            D.Reentry("recover", h=0.02),
            D.Reentry("trend", n=20),
            D.Reentry("volnorm"),
            D.Reentry("recover", ramp=5),
        ):
            out.append(D.StopPolicy(ex, re))
    return [*out, D.Progressive(), D.DrawdownCap(), D.Constant(0.4)]


@pytest.mark.parametrize("t_cut", [300, 400])
def test_every_policy_is_causal(t_cut):
    a, _ = _small(E.Env2Spec("t", vol=0.30), 11, 20)
    C = a.close[:, :, 0].copy()
    C2 = C.copy()
    rng = np.random.default_rng(0)
    C2[:, t_cut + 1 :] *= np.exp(np.cumsum(rng.normal(0, 0.05, C2[:, t_cut + 1 :].shape), axis=1))
    for p in _grid():
        w1 = p.weights(D.Obs.build(C), START)
        w2 = p.weights(D.Obs.build(C2), START)
        assert np.array_equal(w1[:, : t_cut + 1], w2[:, : t_cut + 1]), p.label


def test_trailing_stop_exits_at_the_decision_close_and_re_enters_on_recovery():
    T = 300
    C = np.full(T, 100.0)
    C[260:] = 110.0  # new peak
    C[270:] = 98.0  # 10.9% below the peak: a 10% trailing stop fires at the close of 270
    C[280:] = 111.0  # back above the exit close
    p = D.StopPolicy(D.Exit("trailing", L=0.10), D.Reentry("recover", h=0.05))
    w = p.weights(D.Obs.build(C[None]), START)[0]
    assert w[269] == 1 and w[270] == 0 and w[279] == 0
    assert w[280] == 1  # 111 >= 98 x 1.05


def test_partial_cut_and_gradual_rebuild():
    T = 300
    C = np.full(T, 100.0)
    C[270:] = 85.0
    C[280:] = 101.0
    p = D.StopPolicy(D.Exit("fixed", L=0.10, cut_to=0.5), D.Reentry("recover", h=0.0, ramp=4))
    w = p.weights(D.Obs.build(C[None]), START)[0]
    assert w[270] == 0.5
    assert (w[271:280] == 0.5).all()
    assert w[280] == 0.25 and w[283] == 1


def test_a_stop_is_filled_at_the_next_open_after_a_gap_not_at_the_stop_level():
    T = 280
    C = np.full(T, 100.0)
    OP = np.full(T, 100.0)
    C[270] = 89.0  # 11% below entry: a 10% fixed stop fires at the close of 270
    OP[271] = 70.0  # the asset gaps down overnight
    C[271:] = 70.0
    OP[272:] = 70.0
    p = D.StopPolicy(D.Exit("fixed", L=0.10), D.Reentry("never"))
    w = p.weights(D.Obs.build(C[None]), START)
    a = synth(OP[:, None], C[:, None])
    cfg = sim.SimConfig(hard_cap=None, max_gross=1.0, k_real_bps=0.0, warmup=START)
    a = D.desired_to_arrays(a, w)
    pol = M.Policy("p", trade=M.Band(b=0.02, to="target", zero_exit=True))
    r = sim.run(a, pol, D.Desired(1.0), cfg)
    ref = sim.reference_run(a, 0, pol, D.Desired(1.0), cfg)
    assert np.allclose(r.wealth[0], ref, rtol=1e-12, atol=1e-6)
    W = r.wealth[0]
    i270 = 270 - START
    # sold at the 70 open: wealth falls by 70/89 from the 270 close, not to the 90 stop level
    assert W[i270 + 1] / W[i270] == pytest.approx(70 / 89, rel=1e-6)
    assert W[-1] == pytest.approx(W[i270 + 1], rel=1e-9)  # in cash afterwards (rf = 0)


def test_both_executors_agree_on_a_dynamic_policy_with_costs_and_small_account():
    a, _ = _small(E.Env2Spec("t", vol=0.25, jump_prob=0.01, jump_mean=-0.06, jump_sd=0.02), 4, 3)
    o = D.Obs.build(a.close[:, :, 0])
    w = D.StopPolicy(D.Exit("trailing", L=0.05), D.Reentry("cooldown", n=5)).weights(o, START)
    a = D.desired_to_arrays(a, w)
    pol = M.Policy("p", trade=M.Band(b=0.02, to="target", zero_exit=True))
    for cfg in (
        sim.SimConfig(hard_cap=None, max_gross=1.0, k_real_bps=5.0),
        sim.SimConfig(
            hard_cap=None, max_gross=1.0, k_real_bps=5.0, capital=10_000, fee_min=1.0, integer_shares=True
        ),
    ):
        r = sim.run(a, pol, D.Desired(1.0), cfg)
        for p in range(3):
            ref = sim.reference_run(a, p, pol, D.Desired(1.0), cfg)
            assert np.allclose(r.wealth[p], ref, rtol=1e-12, atol=1e-6)


def test_shuffled_keeps_exposure_paths_and_moves_them_to_other_markets():
    w = np.arange(12.0).reshape(3, 4)
    s = D.shuffled(w)
    assert sorted(map(tuple, s)) == sorted(map(tuple, w)) and not np.array_equal(s, w)


def test_episode_stats_count_whipsaw_and_avoided_loss():
    T = 300
    C = np.full((1, T), 100.0)
    w = np.ones((1, T))
    w[0, 260:270] = 0  # exit at 260 (close 100), back at 270
    C[0, 270:] = 90.0  # re-entered 10% lower: loss avoided
    w[0, 280:285] = 0
    C[0, 285:] = 95.0  # exit at 280 (90), back at 285 (95): bought back higher
    st = D.episodes_stats(C, w, START)
    assert st["n"] == 2 and st["whipsaw_frac"] == 0.5
    assert st["avoided_loss_per_year"] > 0 and st["missed_recovery_per_year"] > 0


# --------------------------------------------------------------------------- breakdown
def _u(P=200, T=252 + 2520, mu=0.05, shift_at=None, mu1=0.0, seed=0):
    rng = np.random.default_rng(seed)
    u = rng.standard_normal((P, T)) + mu
    if shift_at is not None:
        u[:, shift_at:] += mu1 - mu
    u[:, : START + 1] = 0.0
    return u


@pytest.mark.parametrize("det", [B.Cusum(h=8.0), B.RollMean(n=126, h=2.0), B.HMMSwitch(h=0.2)])
def test_switch_detectors_are_causal(det):
    u = _u(P=20, T=900)
    u2 = u.copy()
    u2[:, 600:] = -3.0
    a1 = det.alarms(u, START, 0.05)
    a2 = det.alarms(u2, START, 0.05)
    assert np.array_equal(a1[:, :600], a2[:, :600]) and a2[:, 700:].all()


@pytest.mark.parametrize("det", [B.BayesSlope(252), B.HMMGradual(), B.BOCPD(H=500, R=200)])
def test_gradual_detectors_are_causal_and_fall_after_an_inversion(det):
    u = _u(P=10, T=1400, mu=0.2, shift_at=900, mu1=-0.2)
    u2 = u.copy()
    u2[:, 1000:] = 0.0
    s1 = det.scale(u, START, 0.2)
    s2 = det.scale(u2, START, 0.2)
    assert np.array_equal(s1[:, :1000], s2[:, :1000])
    assert s1[:, 600:880].mean() > 0.6 and s1[:, 1200:].mean() < 0.3


def test_calibrated_cusum_meets_its_false_alarm_target_and_detects_a_clear_shift():
    u = _u(P=400, mu=0.10, seed=1)
    h = B.calibrate_threshold(lambda h: B.Cusum(h=h), u, START, 0.10, 0.2, 0.5, 200.0)
    fa = B.Cusum(h=h).alarms(_u(P=400, mu=0.10, seed=2), START, 0.10).any(1).mean()
    assert 0.12 < fa < 0.28
    inv = _u(P=200, mu=0.10, shift_at=1000, mu1=-0.10, seed=3)
    al = B.Cusum(h=h).alarms(inv, START, 0.10)
    assert al[:, -1].mean() > 0.9


def test_detectors_keep_running_while_suspended():
    a, _tr = E.generate(
        replace(
            E.Env2Spec("t", signal=E.SignalEnv(ic=0.1, fs_corr=0.9, kind="temporary", fail_days=252)),
            n_days=252 + 1260,
        ),
        9,
        30,
    )
    si = B.SignalInputs.build(a.close[:, :, 0], a.forecast[:, :, 0], START)
    st = B.Strategy()
    det = B.Cusum(h=6.0)
    w_s, s_s = B.BreakdownPolicy(st, det, B.Response("suspend"), "s").weights(si, START, 0.1)
    w_f, s_f = B.BreakdownPolicy(st, det, B.Response("fallback"), "f").weights(si, START, 0.1)
    assert np.array_equal(s_s, s_f)  # the alarm path does not depend on what was held
    assert (w_s[s_s > 0] == 0).all() and (w_f[s_f > 0] == st.w0).all()
    resumed = ((s_s[:, 1:] == 0) & (s_s[:, :-1] == 1)).any()
    assert resumed  # recoveries are seen from the hypothetical record while out


def test_skill_increment_uses_only_published_data():
    a, _ = _small(E.Env2Spec("t", signal=E.SignalEnv(ic=0.05)), 3, 10)
    si = B.SignalInputs.build(a.close[:, :, 0], a.forecast[:, :, 0], START)
    C2 = a.close[:, :, 0].copy()
    C2[:, 400:] *= 1.5
    f2 = a.forecast[:, :, 0].copy()
    f2[:, 400:] = 9.0
    si2 = B.SignalInputs.build(C2, f2, START)
    assert np.array_equal(si.u[:, :400], si2.u[:, :400]) and np.array_equal(
        si.zbar[:, :400], si2.zbar[:, :400]
    )


def test_detection_stats_on_a_hand_made_path():
    T = 600
    tau = np.array([400, -1])
    loading = np.ones((2, T))
    loading[0, 400:500] = 0.0
    state = np.zeros((2, T))
    state[0, 450:520] = 1
    state[1, 300:310] = 1
    d = B.detection_stats(state, tau, loading, START)
    assert d["delay_median"] == 50 and d["false_alarm"] == 0.5
    assert d["recovery_delay_median"] == 20
