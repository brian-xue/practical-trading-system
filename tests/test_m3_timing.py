"""M3.0 timing semantics (2026-12-24 review): exposure-matched benchmarks, the holding
interval each decision can earn, oracle information sets, total-loss paths, and weight
validation in M3.1 holdings.

Most tests are analytical: deterministic markets where the right answer is known exactly,
or identities that must hold on any path (a single-asset market lets the gross
exposure-matched benchmark replicate any strategy with zero costs)."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pytest

from pts.portfolio.harness import (
    BuyAndHold,
    Cash,
    EqualWeight,
    EventSpec,
    ExecutionSpec,
    ExperimentConfig,
    LiquiditySpec,
    MarketSpec,
    ParameterOracleThresholdEW,
    PerfectForesightBest,
    Policy,
    Regime,
    SignalSpec,
    StatedEventEW,
    decide_path,
    evaluate_path,
    execute,
    generate,
    replay,
    run_experiment,
)
from pts.portfolio.harness.policies import Observation
from pts.portfolio.harness.runner import (
    _oracle,
    expected_hold,
    holding_window,
    implementable_benchmark,
    paired,
    summarize,
)
from pts.portfolio.scenario import Holdings

YEAR = 252


# ----------------------------------------------------------------------------- 1.1
def test_reviewer_reproduction_deterministic_drift_has_zero_excess():
    """The reviewer's case: one asset, +0.1% a day, no volatility, costs or cash, daily
    rebalancing, five sessions, warmup 1. Equal weight and its exposure-matched benchmark
    hold the same thing, so the excess must be zero (it was +8.40% a year)."""
    m = MarketSpec(n_assets=1, n_days=5, factor_vol=0.0, idio_vol=0.0, alpha=0.001 * YEAR)
    cfg = ExperimentConfig("r", m, ExecutionSpec(rebalance_every=1, warmup=1), n_paths=1)
    r = replay(cfg, EqualWeight(), 0).metrics
    assert r["ann_log_growth"] == pytest.approx(0.251874, abs=1e-6)
    assert r["exposure_matched_log_growth"] == pytest.approx(r["ann_log_growth"], abs=1e-12)
    assert abs(r["excess_vs_exposure_matched"]) < 1e-12
    assert abs(r["excess_vs_implementable"]) < 1e-12


@dataclass
class Schedule(Policy):
    """Deterministic exposure path: gross g_i at the i-th decision (cycled); None = hold."""

    name: str = "schedule"
    grosses: tuple = (1.0, None, 0.0, 0.5, None, 0.3, 1.0, 0.0)

    def reset(self, assets, rng):
        self._i = 0

    def decide(self, obs, oracle):
        g = self.grosses[self._i % len(self.grosses)]
        self._i += 1
        return None if g is None else ({obs.assets[0]: g} if g > 0 else {})


ONE = MarketSpec(
    n_assets=1,
    n_days=160,
    premium=0.06,
    cash_rate=0.03,
    factor_vol=0.2,
    idio_vol=0.1,
    jump_prob=0.05,
    jump_mean=-0.02,
    jump_vol=0.06,
    events=EventSpec(per_year=20),
)


@pytest.mark.parametrize(
    "pol", [EqualWeight(), EqualWeight(name="half", gross=0.4), BuyAndHold(), Schedule()]
)
@pytest.mark.parametrize("every", [1, 3])
def test_single_asset_gross_benchmark_replicates_any_strategy_without_costs(pol, every):
    """Entry, exit, partial and changing exposure, overnight gaps and jumps: with one asset
    and no costs the benchmark holds exactly what the strategy holds, overnight and intraday."""
    ex = ExecutionSpec(rebalance_every=every, warmup=10)
    for path in range(3):
        w = generate(ONE, 5, path)
        tg = decide_path(w, pol, ex)
        met = evaluate_path(w, execute(w, tg, ex), tg, ex)
        assert abs(met["excess_vs_exposure_matched"]) < 1e-10, (pol.name, every, path)
        assert abs(met["excess_vs_implementable"]) < 1e-10, (pol.name, every, path)


def test_single_asset_benchmark_replicates_constrained_engine_execution():
    """Partial fills under a participation limit: the benchmark follows the realized
    post-trade exposure, not the target."""
    m = MarketSpec(
        n_assets=1, n_days=120, premium=0.05, cash_rate=0.02, liquidity=LiquiditySpec(adv_shares=600.0)
    )
    ex = ExecutionSpec(mode="engine", rebalance_every=2, warmup=10, participation=0.1)
    w = generate(m, 3, 0)
    tg = decide_path(w, Schedule(), ex)
    run = execute(w, tg, ex)
    assert run.engine is not None
    assert [x for r in run.engine.reports for x in r.shortfalls]  # the limit binds
    met = evaluate_path(w, run, tg, ex)
    assert abs(met["excess_vs_exposure_matched"]) < 1e-9
    assert met["mean_gross_intraday"] < 0.6  # realized, not the scheduled 1.0 peaks


def test_single_asset_with_costs_gross_benchmark_gap_is_the_cost_and_implementable_matches():
    ex = ExecutionSpec(rebalance_every=1, warmup=10, cost_bps=20.0)
    w = generate(ONE, 5, 1)
    tg = decide_path(w, Schedule(), ex)
    met = evaluate_path(w, execute(w, tg, ex), tg, ex)
    assert abs(met["excess_vs_implementable"]) < 1e-10
    # gross benchmark pays no costs: the gap is about the cost drag (log vs simple: close)
    assert met["excess_vs_exposure_matched"] == pytest.approx(-met["cost_drag_ann"], rel=0.05)


def test_multi_asset_equal_weight_without_costs_matches_gross_benchmark_daily():
    """Daily equal weight over all assets is what the benchmark spreads its exposure over."""
    m = MarketSpec(n_assets=4, n_days=120, premium=0.05, cash_rate=0.02, jump_prob=0.02, jump_vol=0.05)
    ex = ExecutionSpec(rebalance_every=1, warmup=5)
    w = generate(m, 9, 0)
    tg = decide_path(w, EqualWeight(), ex)
    met = evaluate_path(w, execute(w, tg, ex), tg, ex)
    # EW rebalanced at each open earns the EW average of the intraday moves exactly; it
    # carries drifted (not equal) weights through the gap, so only near equality there
    assert abs(met["excess_vs_exposure_matched"]) < 2e-3


def test_cash_policy_benchmarks_are_cash():
    ex = ExecutionSpec(rebalance_every=5, warmup=10)
    w = generate(ONE, 5, 0)
    tg = decide_path(w, Cash(), ex)
    run = execute(w, tg, ex)
    met = evaluate_path(w, run, tg, ex)
    assert met["exposure_matched_log_growth"] == pytest.approx(met["ann_log_growth"], abs=1e-12)
    eq = implementable_benchmark(w, run, tg, ex)
    assert np.allclose(eq, run.equity)


# ----------------------------------------------------------------------------- 1.2
def _flat_world(n_days=40, h_assets=2, **kw):
    """Zero-volatility world whose expected parts we then set by hand."""
    m = MarketSpec(n_assets=h_assets, n_days=n_days, factor_vol=0.0, idio_vol=0.0, **kw)
    return generate(m, 0, 0)


def test_holding_window_excludes_the_gap_before_the_fill_and_includes_the_exit_gap():
    sess, gaps, at_open = holding_window(40, 10, 5)
    assert sess.tolist() == [11, 12, 13, 14, 15]
    assert gaps.tolist() == [12, 13, 14, 15, 16]  # 16: the gap before the exit open
    assert at_open
    sess, gaps, at_open = holding_window(14, 10, 5)  # path ends first: exit at the last close
    assert sess.tolist() == [11, 12, 13] and gaps.tolist() == [12, 13] and not at_open


def test_isolated_overnight_event_counts_only_inside_the_holding_interval():
    w = _flat_world()
    t, h = 10, 1
    gap = w.truth.components["gap"]
    for session, inside in ((t + 1, False), (t + 2, True), (t + 3, False)):
        gap.iloc[:, :] = 0.0
        gap.iloc[session, 0] = 0.10
        hold, _cash, _s1, n = expected_hold(w, t, h)
        assert n == 1
        assert hold[0] == pytest.approx(0.10 if inside else 0.0), session
        assert hold[1] == 0.0


def test_intraday_drift_compounds_over_the_sessions_held():
    a = 0.001 * YEAR
    w = _flat_world(alpha=a, cash_rate=0.0252)
    for h in (1, 5, 21):
        hold, cash, s1, n = expected_hold(w, 5, h)
        rf = 0.0252 / YEAR
        assert n == h
        assert hold == pytest.approx(np.full(2, (1 + rf + 0.001) ** h - 1))
        assert cash == pytest.approx((1 + rf) ** h - 1)
        assert s1 == pytest.approx(np.full(2, rf + 0.001))


def test_predictive_part_uses_expected_not_realized_future_states():
    sig = SignalSpec(pred_vol=0.002, persistence=0.7, noise_ratio=0.0)
    m = MarketSpec(n_assets=3, n_days=60, factor_vol=0.1, signal=sig)
    w = generate(m, 1, 0)
    t, h = 20, 4
    s_t = w.truth.latent.to_numpy()[t]
    k = w.truth.coef.to_numpy()
    want = np.prod([1 + k[j] * 0.7 ** (j - 1 - t) * s_t for j in range(t + 1, t + 1 + h)], axis=0) - 1
    hold, _, s1, _ = expected_hold(w, t, h)
    assert hold == pytest.approx(want, rel=1e-12)
    assert s1 == pytest.approx(k[t + 1] * s_t)
    # realized future states must not matter
    before = _oracle(w, t, ExecutionSpec(rebalance_every=h, warmup=5), "parameter_oracle")
    w.truth.latent.iloc[t + 1 :] = w.truth.latent.iloc[t + 1 :] * 50.0
    after = _oracle(w, t, ExecutionSpec(rebalance_every=h, warmup=5), "parameter_oracle")
    assert before.mu_hold.equals(after.mu_hold)


def test_oracle_holds_current_regime_while_evaluation_uses_actual():
    m = MarketSpec(
        n_assets=1, n_days=40, factor_vol=0.0, idio_vol=0.0, regimes=(Regime(0, 0.10), Regime(13, -0.40))
    )
    w = generate(m, 0, 0)
    cur, _, _, _ = expected_hold(w, 10, 5, regimes="current")
    act, _, _, _ = expected_hold(w, 10, 5, regimes="actual")
    assert cur[0] == pytest.approx((1 + 0.10 / YEAR) ** 5 - 1)
    assert act[0] == pytest.approx((1 + 0.10 / YEAR) ** 2 * (1 - 0.40 / YEAR) ** 3 - 1)


def test_perfect_foresight_interval_is_open_to_open_and_ignores_the_prior_gap():
    m = MarketSpec(n_assets=2, n_days=50, premium=0.05, jump_prob=0.1, jump_vol=0.1)
    w = generate(m, 2, 0)
    o = w.observable
    t, h = 20, 3
    info = _oracle(w, t, ExecutionSpec(rebalance_every=h, warmup=5), "perfect_foresight")
    want = o.open.iloc[t + 1 + h] / o.open.iloc[t + 1] - 1
    assert np.allclose(info.realized_hold, want)
    assert info.hold_sessions == h and info.mu_hold is None


def test_oracle_threshold_skips_an_asset_whose_only_edge_is_before_the_fill():
    """Asset A01 has a large expected gap into t+1 (before the fill) and nothing after: the
    corrected oracle must not buy it; the session-only variant ignores gaps as well."""
    w = _flat_world(n_days=30, cash_rate=0.0)
    gap = w.truth.components["gap"]
    gap.iloc[:, :] = 0.0
    gap.iloc[11, 1] = 0.05  # into session 11 = t + 1 for t = 10
    gap.iloc[12, 0] = 0.02  # into session 12: carried by a fill at the open of 11
    ex = ExecutionSpec(rebalance_every=1, warmup=5)
    info = _oracle(w, 10, ex, "parameter_oracle")
    obs = Observation(w.observable, 10)
    assert ParameterOracleThresholdEW().decide(obs, info) == {"A00": 1.0}
    assert ParameterOracleThresholdEW(horizon="session").decide(obs, info) == {}


def test_selection_stats_score_event_rules_on_the_gap_they_carry():
    m = MarketSpec(
        n_assets=4, n_days=300, cash_rate=0.0, events=EventSpec(per_year=40, p_low=0.2, p_high=0.8)
    )
    ex = ExecutionSpec(rebalance_every=1, warmup=5)
    w = generate(m, 4, 0)
    tg = decide_path(w, StatedEventEW(), ex)
    met = evaluate_path(w, execute(w, tg, ex), tg, ex)
    # calibrated stated p: every selected event has p * 0.15 - (1 - p) * 0.15 > 0
    assert met["sel_precision"] == 1.0
    assert met["sel_true_edge_selected"] > 0


# ----------------------------------------------------------------------------- 1.3
DEATH = MarketSpec(
    n_assets=1,
    n_days=200,
    factor_vol=0.1,
    idio_vol=0.1,
    cash_rate=0.02,
    events=EventSpec(per_year=6, p_low=0.0, p_high=0.0, up=0.0, down=1.0),
)


def _death_paths(spec, warmup, n):
    """Paths whose asset dies after the first possible trade."""
    out = []
    for path in range(200):
        c = generate(spec, 0, path).observable.close.to_numpy()[:, 0]
        if (c <= 0).any() and np.argmax(c <= 0) > warmup + 1:
            out.append(path)
        if len(out) == n:
            return out
    raise AssertionError("no such paths")


def test_total_loss_path_is_ruined_not_dropped_or_floored():
    ex = ExecutionSpec(rebalance_every=1, warmup=5)
    cfg = ExperimentConfig("death", DEATH, ex, n_paths=4)
    res = run_experiment(cfg, [Cash(), EqualWeight()], references=("cash",), paths=_death_paths(DEATH, 5, 4))
    pp = res.per_path.set_index(["policy", "path"])
    ew = pp.loc["equal_weight"]
    assert (ew["ruined"] == 1.0).all() and (ew["terminal_wealth_multiple"] == 0.0).all()
    assert np.isneginf(ew["ann_log_growth"]).all() and (ew["max_drawdown"] == -1.0).all()
    assert (pp.loc["cash"]["ruined"] == 0.0).all()
    st = res.summary["equal_weight"]
    assert st["ruin"]["n_ruined"] == 4 and st["ruin"]["p_ruin"] == 1.0
    assert st["ann_log_growth"]["mean"] == -math.inf and st["ann_log_growth"]["n_survivors"] == 0
    assert st["terminal_wealth_multiple"]["mean"] == 0.0
    p = res.paired["cash"]["equal_weight"]
    assert p["n"] == 0 and p["n_ruin_policy_only"] == 4


def test_dead_asset_cannot_be_bought_and_the_rest_survives():
    m = MarketSpec(n_assets=2, n_days=200, factor_vol=0.1, idio_vol=0.1, events=DEATH.events)
    ex = ExecutionSpec(rebalance_every=1, warmup=5)
    for path in range(200):
        w = generate(m, 0, path)
        dead = w.observable.close.to_numpy()[-1] <= 0
        if dead.sum() == 1:
            j = int(np.argmax(dead))
            d = int(np.argmax(w.observable.close.to_numpy()[:, j] <= 0))
            if d > ex.warmup + 1:
                break
    else:
        raise AssertionError("no path where exactly one asset dies after the first trade")
    tg = decide_path(w, EqualWeight(), ex)
    run = execute(w, tg, ex)
    met = evaluate_path(w, run, tg, ex)
    assert np.isfinite(run.equity).all() and (run.equity > 0).all() and met["ruined"] == 0.0
    # from the death on, the dead asset's share count is frozen and its half stays in cash
    assert np.all(run.shares[d:, j] == run.shares[d, j])
    assert run.cash[d + 1] > 0.3 * run.equity[d + 1]


def test_summary_mixes_ruined_and_surviving_paths_explicitly():
    df = pd.DataFrame(
        {
            "policy": ["a"] * 4 + ["b"] * 4,
            "path": [0, 1, 2, 3] * 2,
            "ann_log_growth": [0.1, -math.inf, 0.05, 0.2, 0.0, 0.0, 0.0, 0.0],
            "ruined": [0, 1, 0, 0, 0, 0, 0, 0],
            "terminal_wealth_multiple": [1.2, 0.0, 1.1, 1.5, 1.0, 1.0, 1.0, 1.0],
            "max_drawdown": [-0.1, -1.0, -0.2, -0.05, 0, 0, 0, 0],
        }
    )
    st = summarize(df)["a"]
    assert st["ruin"]["p_ruin"] == 0.25 and st["ruin"]["n_ruined"] == 1
    assert st["ann_log_growth"]["mean"] == -math.inf
    assert st["ann_log_growth"]["mean_survivors"] == pytest.approx(np.mean([0.1, 0.05, 0.2]))
    assert st["ann_log_growth"]["median"] == pytest.approx(0.075)
    assert st["terminal_wealth_multiple"]["mean"] == pytest.approx(0.95)
    p = paired(df, "b")["a"]
    assert p["n"] == 3 and p["n_ruin_policy_only"] == 1 and p["n_ruin_reference_only"] == 0


def test_turnover_is_one_way_and_round_trips_are_half():
    ex = ExecutionSpec(rebalance_every=5, warmup=10)
    w = generate(ONE, 5, 0)
    tg = decide_path(w, BuyAndHold(), ex)
    run = execute(w, tg, ex)
    met = evaluate_path(w, run, tg, ex)
    years = (ONE.n_days - 1 - 10) / YEAR
    mean_eq = run.equity[10:].mean()
    entry_equity = run.cash[10]  # all cash until the first fill at the open of session 11
    # one purchase of the whole book, nothing else
    assert np.count_nonzero(run.traded) == 1
    assert met["turnover_ann"] == pytest.approx(entry_equity / mean_eq / years, rel=1e-9)
    assert met["round_trips_ann"] == pytest.approx(met["turnover_ann"] / 2)


@pytest.mark.parametrize(
    "weights, msg",
    [
        ({"s": {"A": float("nan")}}, "finite"),
        ({"s": {"A": float("inf")}}, "finite"),
        ({"s": {"A": -0.2, "B": 0.5}}, "negative"),
    ],
)
def test_holdings_from_weights_rejects_invalid_weights(weights, msg):
    with pytest.raises(ValueError, match=msg):
        Holdings.from_weights(weights, "2031-01-02")


def test_holdings_from_weights_still_drops_negligible_and_zero_weights():
    h = Holdings.from_weights({"s": {"A": 0.5, "B": 0.0, "C": 1e-15, "D": -1e-15}}, "2031-01-02")
    assert set(a for _, a in h.values) == {"A"}


def test_perfect_foresight_never_picks_a_dead_asset():
    w = generate(DEATH, 0, _death_paths(DEATH, 5, 1)[0])
    ex = ExecutionSpec(rebalance_every=1, warmup=5)
    tg = decide_path(w, PerfectForesightBest(), ex)
    run = execute(w, tg, ex)
    assert (run.equity > 0).all()


def test_engine_mode_treats_a_zero_price_as_a_worthless_delisting_and_matches_fast():
    m2 = MarketSpec(n_assets=2, n_days=200, factor_vol=0.1, idio_vol=0.1, cash_rate=0.02, events=DEATH.events)
    for path in range(200):
        w = generate(m2, 0, path)
        c = w.observable.close.to_numpy()
        dead = c[-1] <= 0
        if dead.sum() == 1 and np.argmax(c[:, np.argmax(dead)] <= 0) > 7:
            break
    out = {}
    for mode in ("fast", "engine"):
        ex = ExecutionSpec(mode=mode, rebalance_every=1, warmup=5)
        tg = decide_path(w, EqualWeight(), ex)
        out[mode] = evaluate_path(w, execute(w, tg, ex), tg, ex)
    assert out["engine"]["ann_log_growth"] == pytest.approx(out["fast"]["ann_log_growth"], abs=1e-9)
    # one asset that dies: ruined in both modes
    p = _death_paths(DEATH, 5, 1)[0]
    w = generate(DEATH, 0, p)
    for mode in ("fast", "engine"):
        ex = ExecutionSpec(mode=mode, rebalance_every=1, warmup=5)
        tg = decide_path(w, EqualWeight(), ex)
        assert evaluate_path(w, execute(w, tg, ex), tg, ex)["ruined"] == 1.0, mode
