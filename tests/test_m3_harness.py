"""M3.0 synthetic harness: reproducibility, information separation, causality, execution
equivalence with the M1-M2 engine, evaluation and calibration."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import pytest

from pts.portfolio.allocation import InverseVolConfig, inverse_vol_weights
from pts.portfolio.harness import (
    BuyAndHold,
    Cash,
    EqualWeight,
    EventSpec,
    ExecutionSpec,
    ExperimentConfig,
    ForecastThresholdEW,
    ForecastTopKEW,
    InverseVol,
    LiquiditySpec,
    MarketSpec,
    ParameterOracleThresholdEW,
    PerfectForesightBest,
    Policy,
    Regime,
    SignalSpec,
    StatedEventEW,
    StressWindow,
    decide_path,
    evaluate_path,
    execute,
    generate,
    replay,
    run_experiment,
    stream,
)
from pts.portfolio.harness.calibration import run_calibration
from pts.portfolio.harness.policies import Observation
from pts.portfolio.harness.rng import spawn_key
from pts.portfolio.harness.runner import decision_positions, execute_engine, execute_fast, expected_hold

SIG = SignalSpec(pred_vol=0.002, persistence=0.8, noise_ratio=1.0)
RICH = MarketSpec(
    n_assets=4,
    n_days=200,
    premium=0.05,
    cash_rate=0.02,
    signal=SIG,
    events=EventSpec(per_year=6),
    jump_prob=0.005,
    jump_mean=-0.03,
    jump_vol=0.05,
)
EX = ExecutionSpec(rebalance_every=5, warmup=40, cost_bps=5.0)


def all_policies() -> list[Policy]:
    return [
        Cash(),
        EqualWeight(),
        BuyAndHold(),
        InverseVol(lookback=30, min_obs=20),
        ForecastThresholdEW(),
        StatedEventEW(),
        ParameterOracleThresholdEW(),
        PerfectForesightBest(),
    ]


# ----------------------------------------------------------------------------- streams
def test_streams_are_stable_named_and_independent():
    a = stream(7, "path", 3, "market").standard_normal(5)
    assert np.array_equal(a, stream(7, "path", 3, "market").standard_normal(5))
    assert not np.array_equal(a, stream(7, "path", 4, "market").standard_normal(5))
    assert not np.array_equal(a, stream(8, "path", 3, "market").standard_normal(5))
    assert spawn_key(3) != spawn_key("3")
    assert spawn_key(2**40) != spawn_key(2**40 + 1)
    with pytest.raises(TypeError):
        spawn_key(True)
    with pytest.raises(ValueError):
        stream(-1, "x")


def test_paths_depend_only_on_spec_seed_and_path():
    w1, w2 = generate(RICH, 11, 5), generate(RICH, 11, 5)
    for f in ("open", "close", "volume", "forecast"):
        assert getattr(w1.observable, f).equals(getattr(w2.observable, f))
    assert w1.observable.events.equals(w2.observable.events)
    assert not generate(RICH, 11, 6).observable.close.equals(w1.observable.close)


def test_switching_a_component_keeps_other_draws():
    """Each component has its own stream: adding jumps leaves factor and idio shocks alone."""
    a = generate(MarketSpec(n_assets=3, n_days=100), 1, 0)
    b = generate(MarketSpec(n_assets=3, n_days=100, jump_prob=0.05, jump_vol=0.05, signal=SIG), 1, 0)
    for k in ("factor", "idio"):
        assert np.allclose(a.truth.shocks[k], b.truth.shocks[k])


# ----------------------------------------------------------------------------- CRN and ids
def test_policy_order_and_count_do_not_change_results():
    cfg = ExperimentConfig("order", RICH, EX, n_paths=4, seed=2)
    pols = all_policies()
    r1 = run_experiment(cfg, pols).per_path
    r2 = run_experiment(cfg, pols[::-1]).per_path
    r3 = run_experiment(cfg, [InverseVol(lookback=30, min_obs=20)]).per_path
    key = ["policy", "path"]
    pd.testing.assert_frame_equal(
        r1.sort_values(key).reset_index(drop=True), r2.sort_values(key).reset_index(drop=True)
    )
    a = r1[r1.policy == "inverse_vol"].reset_index(drop=True)
    pd.testing.assert_frame_equal(a, r3.reset_index(drop=True))


def test_experiment_id_covers_market_and_execution_only():
    c1 = ExperimentConfig("x", RICH, EX, n_paths=4, seed=2)
    assert c1.experiment_id == ExperimentConfig("x", RICH, EX, n_paths=4, seed=2).experiment_id
    assert c1.experiment_id != ExperimentConfig("x", RICH, EX, n_paths=4, seed=3).experiment_id
    assert (
        c1.experiment_id != ExperimentConfig("x", MarketSpec(n_days=200), EX, n_paths=4, seed=2).experiment_id
    )


def test_replay_reproduces_a_path_and_results_save(tmp_path):
    cfg = ExperimentConfig("replay", RICH, EX, n_paths=3, seed=9)
    res = run_experiment(cfg, [EqualWeight(), ForecastThresholdEW()])
    rp = replay(cfg, ForecastThresholdEW(), 2)
    row = res.per_path.query("policy == 'forecast_threshold' and path == 2").iloc[0]
    for k, v in rp.metrics.items():
        assert row[k] == pytest.approx(v, nan_ok=True)
    d = res.save(tmp_path)
    blob = json.loads((d / "result.json").read_text())
    assert blob["experiment_id"] == cfg.experiment_id
    assert {"python", "numpy", "pandas", "harness"} <= set(blob["environment"])
    assert len(pd.read_csv(d / "per_path.csv")) == 6


def test_duplicate_policy_names_rejected():
    with pytest.raises(ValueError, match="unique"):
        run_experiment(ExperimentConfig("d", RICH, EX, n_paths=1), [Cash(), Cash()])


# ----------------------------------------------------------------------------- information
@dataclass
class Spy(Policy):
    name: str = "spy"
    access: str = "observable"
    seen: list = field(default_factory=list)

    def decide(self, obs, oracle):
        self.seen.append((obs.t, len(obs.close), len(obs.open), len(obs.volume), oracle))
        assert not hasattr(obs, "truth")
        assert obs.close.index[-1] == obs.date < obs.next_session
        if obs.forecast is not None:
            assert len(obs.forecast) == obs.t + 1
        return {}


def test_ordinary_policies_get_no_truth_and_no_future_rows():
    w = generate(RICH, 4, 0)
    spy = Spy()
    decide_path(w, spy, EX)
    assert spy.seen
    for t, nc, no, nv, oracle in spy.seen:
        assert nc == no == nv == t + 1
        assert oracle is None


def test_oracle_access_levels_are_separate():
    w = generate(RICH, 4, 0)
    po = Spy(name="po", access="parameter_oracle")
    pf = Spy(name="pf", access="perfect_foresight")
    decide_path(w, po, EX)
    decide_path(w, pf, EX)
    o1 = po.seen[0][4]
    o2 = pf.seen[0][4]
    assert o1.mu_hold is not None and o1.realized_hold is None
    assert o2.realized_hold is not None and o2.mu_hold is None and o2.mu_session is None
    t = po.seen[0][0]
    hold, cash, _s1, n = expected_hold(w, t, EX.rebalance_every, regimes="current")
    assert np.array_equal(o1.mu_hold.to_numpy(), hold) and o1.cash_hold == cash
    assert o1.hold_sessions == o2.hold_sessions == n == EX.rebalance_every


def test_unknown_access_level_refused():
    with pytest.raises(ValueError, match="access"):
        decide_path(generate(RICH, 4, 0), Spy(name="bad", access="peek"), EX)


@pytest.mark.parametrize(
    "pol",
    [
        EqualWeight(),
        InverseVol(lookback=30, min_obs=20),
        ForecastThresholdEW(),
        ForecastTopKEW(k=2),
        StatedEventEW(),
    ],
)
def test_future_perturbation_does_not_change_past_decisions(pol):
    w = generate(RICH, 13, 1)
    base = decide_path(w, pol, EX)
    cut = 120
    rng = np.random.default_rng(0)
    o = w.observable
    for name in ("open", "close", "volume", "forecast"):
        f = getattr(o, name).copy()
        f.iloc[cut + 1 :] = f.iloc[cut + 1 :] * rng.uniform(0.5, 1.5, f.iloc[cut + 1 :].shape)
        setattr(o, name, f)
    after = decide_path(w, pol, EX)
    for t in base:
        if t <= cut:
            assert _same_decision(base[t], after[t]), (pol.name, t, base[t], after[t])


# A leak of the perturbed future (prices scaled by 0.5-1.5) would move weights by far more
# than this; copying a frame can change memory layout and so the summation order inside
# numpy reductions, which moves results by a few units in the last place (~1e-16). The
# eligible set must match exactly; only the weight values get the tolerance.
DECISION_TOL = 1e-12


def _same_decision(a, b) -> bool:
    if a is None or b is None:
        return a is b
    if set(a) != set(b):
        return False
    return all(abs(a[k] - b[k]) <= DECISION_TOL for k in a)


def test_same_decision_tolerance_is_strict_on_sets_and_loose_only_on_rounding():
    assert _same_decision({"A": 0.5, "B": 0.5}, {"A": 0.5 + 3e-16, "B": 0.5 - 3e-16})
    assert not _same_decision({"A": 0.5, "B": 0.5}, {"A": 0.5})
    assert not _same_decision({"A": 0.5}, {"A": 0.5 + 1e-9})
    assert not _same_decision(None, {})
    assert _same_decision(None, None)


def test_bad_weights_refused():
    class Lever(Policy):
        name = "lever"

        def decide(self, obs, oracle):
            return {"A00": 0.7, "A01": 0.6}

    class Short(Policy):
        name = "short"

        def decide(self, obs, oracle):
            return {"A00": -0.1}

    class Ghost(Policy):
        name = "ghost"

        def decide(self, obs, oracle):
            return {"ZZZ": 0.1}

    w = generate(RICH, 1, 0)
    for p, msg in ((Lever(), "no leverage"), (Short(), ">= 0"), (Ghost(), "unknown asset")):
        with pytest.raises(ValueError, match=msg):
            decide_path(w, p, EX)


def test_inverse_vol_fast_path_matches_m2_allocator():
    w = generate(RICH, 3, 0)
    pol = InverseVol(lookback=30, min_obs=20)
    tg = decide_path(w, pol, EX)
    cfg = InverseVolConfig(lookback=30, min_obs=20, vol_floor=pol.vol_floor)
    for t, wt in tg.items():
        ref = inverse_vol_weights(w.observable.close, w.observable.close.index[t], w.spec.names, cfg)
        assert wt.keys() == ref.keys()
        for a in ref:
            assert wt[a] == pytest.approx(ref[a], rel=1e-12)


# ----------------------------------------------------------------------------- execution
@pytest.mark.parametrize(
    "pol", [EqualWeight(), BuyAndHold(), ForecastThresholdEW(), InverseVol(lookback=30, min_obs=20)]
)
def test_fast_book_matches_engine_without_costs(pol):
    ex = ExecutionSpec(rebalance_every=5, warmup=40, cost_bps=0.0)
    w = generate(RICH, 21, 0)
    tg = decide_path(w, pol, ex)
    f, e = execute_fast(w, tg, ex), execute_engine(w, tg, ex)
    np.testing.assert_allclose(f.equity, e.equity, rtol=1e-9)
    np.testing.assert_allclose(f.shares, e.shares, rtol=1e-8, atol=1e-9)
    assert f.cost.sum() == e.cost.sum() == 0.0


def test_fast_book_matches_engine_within_cost_term():
    ex = ExecutionSpec(rebalance_every=5, warmup=40, cost_bps=10.0)
    w = generate(RICH, 22, 0)
    tg = decide_path(w, ForecastThresholdEW(), ex)
    f, e = execute_fast(w, tg, ex), execute_engine(w, tg, ex)
    total_cost = e.cost.sum()
    assert total_cost > 0
    assert abs(f.cost.sum() - total_cost) <= 0.01 * total_cost
    assert np.max(np.abs(f.equity - e.equity)) <= 0.01 * total_cost + 1e-6
    assert (f.cash >= 0).all()


def test_fast_mode_refuses_engine_only_settings():
    with pytest.raises(ValueError, match="engine"):
        ExecutionSpec(mode="fast", participation=0.05)


def test_engine_mode_records_liquidity_shortfalls():
    liq = LiquiditySpec(adv_shares=2_000.0, volume_vol=0.1, stress=(StressWindow(80, 30, 0.05, -0.1),))
    m = MarketSpec(n_assets=3, n_days=150, liquidity=liq)
    ex = ExecutionSpec(mode="engine", participation=0.05, round_shares=True, rebalance_every=5, warmup=40)
    w = generate(m, 5, 0)
    tg = decide_path(w, InverseVol(lookback=30, min_obs=20), ex)
    run = execute(w, tg, ex)
    short = [s for r in run.engine.reports for s in r.shortfalls]
    assert short, "thin volume must leave unfilled quantities, recorded as shortfalls"
    assert (run.cash >= -1e-6).all()


# ----------------------------------------------------------------------------- evaluation
def test_cash_policy_attribution_is_cash_only():
    w = generate(RICH, 2, 0)
    tg = decide_path(w, Cash(), EX)
    m = evaluate_path(w, execute(w, tg, EX), tg, EX)
    assert m["attr_premium"] == m["attr_alpha"] == m["attr_predictive"] == 0.0
    assert m["mean_gross"] == 0.0
    assert m["excess_log_growth"] == pytest.approx(0.0, abs=1e-12)
    assert m["attr_noise"] == pytest.approx(0.0, abs=1e-12)


def test_attribution_parts_add_up_to_arithmetic_return():
    w = generate(RICH, 2, 0)
    tg = decide_path(w, ForecastThresholdEW(), EX)
    run = execute(w, tg, EX)
    m = evaluate_path(w, run, tg, EX)
    E = run.equity[EX.warmup :]
    years = (len(run.equity) - 1 - EX.warmup) / 252
    total = (E[1:] / E[:-1] - 1).sum() / years
    parts = sum(v for k, v in m.items() if k.startswith("attr_"))
    assert parts == pytest.approx(total, rel=1e-12, abs=1e-12)


def test_zero_alpha_has_no_alpha_or_predictive_attribution():
    m = MarketSpec(n_assets=4, n_days=150, premium=0.08)
    w = generate(m, 1, 0)
    tg = decide_path(w, EqualWeight(), EX)
    met = evaluate_path(w, execute(w, tg, EX), tg, EX)
    assert met["attr_alpha"] == 0.0 and met["attr_predictive"] == 0.0
    assert met["attr_premium"] == pytest.approx(0.08 * met["mean_gross"], rel=0.05)


def test_parameter_oracle_has_perfect_precision_and_noise_creates_winners_curse():
    cfg = ExperimentConfig("sel", MarketSpec(n_assets=8, n_days=200, signal=SIG), EX, n_paths=6, seed=1)
    res = run_experiment(cfg, [ForecastThresholdEW(), ParameterOracleThresholdEW()])
    s = res.summary
    assert s["oracle_threshold"]["sel_precision"]["mean"] == 1.0
    assert s["oracle_threshold"]["sel_fp_rate"]["mean"] == 0.0
    assert 0.5 < s["forecast_threshold"]["sel_precision"]["mean"] < 1.0
    assert s["forecast_threshold"]["sel_winners_curse"]["mean"] > 0.0  # selected forecasts overstate s


def test_topk_picks_highest_forecasts_breaks_ties_by_name_and_refuses_bad_k():
    w = generate(RICH, 3, 0)
    t = 100
    f = w.observable.forecast
    f.iloc[t] = [0.003, 0.001, 0.003, -0.002]  # A00 and A02 tie at the top; A03 below zero
    obs = Observation(w.observable, t)
    assert ForecastTopKEW(k=1).decide(obs, None) == {"A00": 1.0}
    assert ForecastTopKEW(k=3).decide(obs, None) == {"A00": 1 / 3, "A01": 1 / 3, "A02": 1 / 3}
    f.iloc[t] = [-0.001] * 4
    assert ForecastTopKEW(k=2).decide(obs, None) == {}
    with pytest.raises(ValueError, match="k must be"):
        ForecastTopKEW(k=0)


def test_topk_winners_curse_grows_with_candidates_threshold_does_not():
    curse = {}
    for n in (4, 24):
        cfg = ExperimentConfig(
            f"curse{n}", MarketSpec(n_assets=n, n_days=200, signal=SIG), EX, n_paths=8, seed=3
        )
        s = run_experiment(cfg, [ForecastThresholdEW(), ForecastTopKEW(k=1)]).summary
        curse[n] = {p: s[p]["sel_winners_curse"]["mean"] for p in s}
    assert curse[24]["forecast_topk"] > 1.5 * curse[4]["forecast_topk"]
    assert curse[24]["forecast_threshold"] == pytest.approx(curse[4]["forecast_threshold"], rel=0.3)


def test_event_policy_targets_the_first_gap_the_position_carries():
    """A decision at close t fills at the open of t+1, after that session's gap, so the event
    it can capture is the one in the gap into t+2 (regression for the next_session bug)."""
    spec = MarketSpec(n_assets=4, n_days=300, events=EventSpec(per_year=12, p_low=0.6, p_high=0.9))
    w = generate(spec, 5, 0)
    ev = w.observable.events
    idx = w.observable.close.index
    t = next(int(idx.get_loc(s_)) - 2 for s_ in ev["session"] if idx.get_loc(s_) >= 2)
    got = StatedEventEW().decide(Observation(w.observable, t), None)
    want = set(ev.loc[ev["session"] == idx[t + 2], "asset"])
    assert set(got) == want and want
    daily = ExecutionSpec(rebalance_every=1, warmup=5, cost_bps=5.0)
    cfg = ExperimentConfig("ev", spec, daily, n_paths=20, seed=4)
    s = run_experiment(cfg, [Cash(), StatedEventEW()]).summary
    assert s["stated_event"]["attr_gap_expected"]["mean"] > 0.05  # captures the edge
    assert s["stated_event"]["ann_log_growth"]["mean"] > s["cash"]["ann_log_growth"]["mean"]


def test_event_policy_fixed_weight_each_is_capped_by_gross():
    """weight_each gives every selected event the same size, independent of its edge, and
    shrinks evenly when the selected events would exceed gross (no leverage)."""
    spec = MarketSpec(n_assets=4, n_days=300, events=EventSpec(per_year=12, p_low=0.6, p_high=0.9))
    w = generate(spec, 5, 0)
    ev = w.observable.events
    idx = w.observable.close.index
    t = next(int(idx.get_loc(s_)) - 2 for s_ in ev["session"] if idx.get_loc(s_) >= 2)
    obs = Observation(w.observable, t)
    names = set(StatedEventEW().decide(obs, None))
    got = StatedEventEW(weight_each=0.25).decide(obs, None)
    assert set(got) == names and all(x == 0.25 for x in got.values())
    capped = StatedEventEW(weight_each=0.9, gross=1.0).decide(obs, None)
    assert sum(capped.values()) <= 1.0 + 1e-12
    assert len(set(capped.values())) == 1
    assert StatedEventEW(weight_each=0.25, hurdle=10.0).decide(obs, None) == {}


def test_summary_reports_tail_sample_sizes_and_paired_differences():
    cfg = ExperimentConfig("tails", MarketSpec(n_assets=3, n_days=120), EX, n_paths=40, seed=1)
    res = run_experiment(cfg, [Cash(), EqualWeight()])
    t = res.summary["equal_weight"]["tails"]
    assert t["es05_n_tail"] == 2 and t["es01_n_tail"] == 1
    p = res.paired["cash"]["equal_weight"]
    d = res.per_path.pivot(index="path", columns="policy", values="ann_log_growth")
    assert p["mean_diff"] == pytest.approx((d["equal_weight"] - d["cash"]).mean())
    assert p["se"] > 0


def test_decision_positions():
    assert decision_positions(20, ExecutionSpec(rebalance_every=5, warmup=3)) == [3, 8, 13, 18]


def test_regime_jitter_moves_the_switch_reproducibly():
    m = MarketSpec(n_assets=2, n_days=300, regimes=(Regime(0, 0.1), Regime(150, -0.1)), regime_jitter=30)
    starts = {int(np.argmax(generate(m, 3, p).truth.regime.to_numpy() == 1)) for p in range(10)}
    assert len(starts) > 1 and all(120 <= s <= 180 for s in starts)
    assert generate(m, 3, 0).truth.regime.equals(generate(m, 3, 0).truth.regime)


def test_spec_validation():
    with pytest.raises(ValueError):
        MarketSpec(n_assets=2, beta=(1.0, 1.0, 1.0))
    with pytest.raises(ValueError):
        MarketSpec(regimes=(Regime(5, 0.0),))
    with pytest.raises(ValueError):
        MarketSpec(n_assets=3, duplicates=((1, 0), (0, 2)))
    with pytest.raises(ValueError):
        MarketSpec(tails="t", t_dof=2.0)


# ----------------------------------------------------------------------------- calibration
def test_calibration_suite_passes():
    bad = [c.as_dict() for c in run_calibration(n_paths=60, seed=777) if not c.passed]
    assert not bad, bad
