"""Checks for the offline AI cost and decision-economics model (Phase 6 Part 2)."""

import importlib.util
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("p6_ai_costs", ROOT / "scripts" / "p6_ai_costs.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["p6_ai_costs"] = mod  # dataclasses look the module up by name
    spec.loader.exec_module(mod)
    return mod


M = _load()


def test_required_return_is_annual_cost_over_capital():
    assert math.isclose(M.required_return(25, 10_000), 0.03)
    assert math.isclose(M.required_return(10, 2_500), 0.048)


def test_batch_halves_and_cache_lowers_cost():
    s = M.Stage("x", 100, 10_000, 500, cached_share=0.5)
    m = M.MODELS["claude-sonnet-5-6"]
    full = M.stage_cost(s, m, use_batch=False, use_cache=False)
    assert math.isclose(full, 100 * (10_000 * 2.0 + 500 * 10.0) / 1e6)
    assert math.isclose(M.stage_cost(s, m, use_batch=True, use_cache=False), full / 2)
    assert M.stage_cost(s, m, use_batch=False, use_cache=True) < full
    # a model with no batch API gets no discount
    d = M.MODELS["deepseek-flash-peak"]
    assert math.isclose(M.stage_cost(s, d, True, False), M.stage_cost(s, d, False, False))


def test_rules_only_costs_nothing_and_cascade_beats_flagship_everything():
    w = M.Workload()
    stack = M.PROVIDER_STACKS["anthropic"]
    assert M.arch_cost("A0_rules_and_human", stack, w)["total_usd"] == 0
    assert (
        M.arch_cost("A3_cascade", stack, w)["total_usd"]
        < M.arch_cost("A1_flagship_everything", stack, w)["total_usd"] / 10
    )


def test_local_filter_reduces_paid_calls():
    w = M.Workload()
    stack = M.PROVIDER_STACKS["anthropic"]
    a3 = M.arch_cost("A3_cascade", stack, w)
    a4 = M.arch_cost("A4_cascade_local_filter", stack, w)
    calls3 = sum(x["calls"] for x in a3["stages"])
    calls4 = sum(x["calls"] for x in a4["stages"])
    assert calls4 < calls3
    assert a4["local_power_usd"] > 0


def test_audits_needed_matches_geometric_formula():
    n = M.audits_needed(0.01, 0.1, 0.9, power=0.8)
    p = 0.01 * 0.1 / 0.9
    assert math.isclose(1 - (1 - p) ** n, 0.8, rel_tol=1e-9)


def test_zero_miss_upper_bound_is_rule_of_three_like():
    assert abs(M.recall_ci_upper_zero_misses(100) - 0.0295) < 1e-3


def test_correlated_votes_add_less_than_independent_votes():
    rng = np.random.default_rng(1)
    ind = M.majority_accuracy(5, 0.7, 0.0, 100_000, rng)
    cor = M.majority_accuracy(5, 0.7, 0.9, 100_000, rng)
    assert ind > 0.82 and abs(cor - 0.7) < 0.02


def test_voi_break_even_and_sample_sizes():
    assert math.isclose(M.voi_break_even(2_000, 0.10, 0.5), 0.0025)
    assert abs(M.n_paired_brier(0.01, 0.1, design_effect=2.0) - 2 * M.n_paired_brier(0.01, 0.1)) <= 1
    assert M.n_two_props(0.9, 0.95) > M.n_two_props(0.8, 0.9)


def test_experiment_costs_are_small_and_positive():
    rows = {r["experiment"]: r for r in M.experiment_costs()}
    assert all(r["total_usd"] > 0 for r in rows.values())
    assert sum(r["total_usd"] for k, r in rows.items() if not k.startswith("X3")) < 25
