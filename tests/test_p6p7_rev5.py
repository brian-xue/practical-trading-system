"""Revision 5 regression tests: E6-1/E6-2 evaluation, calibrated agent votes, human-AI contrasts."""

from __future__ import annotations

import numpy as np
import pytest

from pts.research import e61_eval as ev
from pts.research.agent_votes import latent_for_observed, majority_accuracy, observed_corr


def _review_journal():
    """The independent review's 36-card counterexample (margins in pp, every rule present)."""
    obs = np.array([12, 12, 16] * 11 + [12, 12, 12], float)
    rules = (10, 10, 15, 9, 8)  # BA, BB, BG, BH, BS
    bench = np.stack([np.full(36, v) - obs for v in rules])
    drv = np.arange(36) // 3
    return bench, np.ones(36), drv


def test_review_counterexample_old_rule_passes_new_rule_fails():
    bench, sc, drv = _review_journal()
    user = bench[0].copy()  # copies consensus exactly
    # Copying consensus loses on total error to guidance (116 vs 86) ...
    assert np.abs(bench[0]).sum() > np.abs(bench[2]).sum()
    # ... yet the revision 4 rule passes it with 25 wins.
    old, wins = ev.old_rule_pass(user, bench)
    assert bool(old) and int(wins) == 25
    r = ev.evaluate(user, bench, sc, drv)
    assert not bool(r["pass"])
    assert r["p"][r["labels"].index("BA")] == pytest.approx(1.0)
    assert bool(ev.interim_futile(user, bench, sc, drv))


@pytest.mark.parametrize("k", range(5))
def test_copy_of_any_single_benchmark_never_passes(k):
    bench, sc, drv = _review_journal()
    r = ev.evaluate(bench[k].copy(), bench, sc, drv)
    assert not bool(r["pass"])


def test_copy_of_any_set_member_never_passes():
    rng = np.random.default_rng(3)
    n = 36
    drv = np.arange(n) % 12
    bench = rng.standard_normal((5, n)) * np.array([1.0, 1.1, 1.2, 1.4, 1.4])[:, None]
    bench[2, rng.random(n) < 0.3] = np.nan  # guidance missing on some cards
    errs, labels = ev.benchmark_set(bench)
    sc = np.full(n, 2.0)
    for j, lab in enumerate(labels):
        f = errs[j].copy()
        if np.isnan(f).any():  # a set member with gaps: the copier uses consensus there
            f = np.where(np.isnan(f), bench[0], f)
        r = ev.evaluate(f, bench, sc, drv)
        assert not bool(r["pass"]), lab


def test_strict_improvement_passes():
    rng = np.random.default_rng(4)
    n = 36
    drv = np.arange(n) % 12
    bench = rng.standard_normal((5, n)) * 3.0
    user = np.zeros(n)  # perfect forecasts
    r = ev.evaluate(user, bench, np.ones(n), drv)
    assert bool(r["pass"])


def test_scale_invariance_across_units():
    """Recording a card in basis points instead of percent must not change the verdict."""
    rng = np.random.default_rng(5)
    n = 36
    drv = np.arange(n) % 12
    bench = rng.standard_normal((5, n))
    user = 0.4 * rng.standard_normal(n)
    sc = np.full(n, 1.0)
    r1 = ev.evaluate(user, bench, sc, drv)
    mult = np.where(np.arange(n) % 2 == 0, 100.0, 1.0)  # half the cards in bp
    r2 = ev.evaluate(user * mult, bench * mult, sc * mult, drv)
    np.testing.assert_allclose(r1["p"], r2["p"])
    assert bool(r1["pass"]) == bool(r2["pass"])


def test_one_huge_card_cannot_dominate_native_totals():
    """Old rule: one large-unit card decides benchmark selection; scaled loss does not."""
    bench, _sc, drv = _review_journal()
    bench = bench.copy()
    bench[:, 0] = [500.0, 500.0, -1.0, 500.0, 500.0]  # one card in bp where guidance was exact
    user = bench[0].copy()
    user[0] = -1.0
    r = ev.evaluate(user, bench, np.where(np.arange(36) == 0, 100.0, 1.0), drv)
    assert not bool(r["pass"])


def test_benchmark_with_low_coverage_is_not_eligible():
    bench, sc, drv = _review_journal()
    bench = bench.copy()
    bench[2, 6:] = np.nan  # guidance on only 6 of 36 cards
    r = ev.evaluate(bench[0].copy(), bench, sc, drv)
    i = r["labels"].index("BG")
    assert not bool(r["eligible"][i])
    assert not bool(r["pass"])  # BA is still eligible and the copy cannot beat it


def test_no_eligible_benchmark_cannot_pass():
    bench, sc, drv = _review_journal()
    bench = np.full_like(bench, np.nan)
    r = ev.evaluate(np.zeros(36), bench, sc, drv)
    assert not bool(r["pass"])


def test_averages_are_in_the_set():
    bench, sc, drv = _review_journal()
    errs, labels = ev.benchmark_set(bench)
    assert "0.5*BA+0.5*BG" in labels or any("BA" in x and "BG" in x for x in labels)
    i = next(i for i, x in enumerate(labels) if "BA" in x and "BG" in x and "0.5" in x)
    f = errs[i].copy()
    assert not bool(ev.evaluate(f, bench, sc, drv)["pass"])


def test_driver_cluster_sign_flip_is_exact():
    # 12 drivers all better by the same amount: smallest possible p is 1 / 2^12.
    bench, sc, drv = _review_journal()
    user = bench.min(0) * 0.0
    r = ev.evaluate(user, bench, sc, drv, with_set=False)
    assert r["p"].min() >= 1 / 2**12 - 1e-12


def test_win_count_iut_fails_copy():
    bench, sc, drv = _review_journal()
    assert not bool(ev.win_iut_pass(bench[0].copy(), bench, sc, drv))


def test_convex_guard_fails_in_sample_combination():
    rng = np.random.default_rng(8)
    n = 36
    drv = np.arange(n) % 12
    bench = rng.standard_normal((5, n))
    f = 0.25 * bench[0] + 0.75 * bench[3]
    assert not bool(ev.convex_guard_pass(f, bench, np.ones(n), drv))


# ---------------------------------------------------------------------- E6-2


def test_e62_copy_of_history_cannot_pass_new_rule():
    rng = np.random.default_rng(9)
    reps, n = 200, 60
    drv = np.arange(n) % 15
    bench = rng.standard_normal((5, reps, n))
    bench[0] -= 0.3  # consensus biased low: the old side-of-consensus test rewards copying BH
    f = bench[3].copy()
    new, _ = ev.e62_numeric_pass(f, bench, drv, margin=0.25, scale=np.ones((reps, n)))
    assert new.mean() == 0.0


def test_e62_needs_enough_differing_calls():
    rng = np.random.default_rng(10)
    n = 60
    drv = np.arange(n) % 15
    bench = rng.standard_normal((5, n))
    f = bench[0].copy()
    f[:5] = 0.0  # only 5 differing calls
    ok, ndiff = ev.e62_numeric_pass(f, bench, drv, margin=0.25, scale=np.ones(n))
    assert int(ndiff) <= 5 and not bool(ok)


# ---------------------------------------------------------------------- agent votes


def test_calibration_matches_closed_form_check():
    # Two-agent check: observed error correlation from a latent 0.6 at p = 0.7.
    assert observed_corr(0.6, 0.7) == pytest.approx(0.39404, abs=1e-4)
    lat = latent_for_observed(0.6, 0.7)
    assert observed_corr(lat, 0.7) == pytest.approx(0.6, abs=1e-9)
    assert lat == pytest.approx(0.82065, abs=1e-4)


def test_calibrated_majority_is_lower_than_uncalibrated():
    lat = latent_for_observed(0.6, 0.7)
    assert majority_accuracy(9, 0.7, lat) < majority_accuracy(9, 0.7, 0.6)
    assert majority_accuracy(9, 0.7, lat) == pytest.approx(0.7152, abs=1e-3)


def test_independent_agents_match_binomial():
    from scipy.stats import binom

    assert majority_accuracy(9, 0.7, 0.0) == pytest.approx(binom.sf(4, 9, 0.7), abs=1e-10)
    assert majority_accuracy(9, 0.7, 1.0) == pytest.approx(0.7, abs=1e-10)


def test_monte_carlo_agrees_with_quadrature():
    rng = np.random.default_rng(11)
    p, n = 0.7, 5
    lat = latent_for_observed(0.3, p)
    from scipy.special import ndtri

    f = rng.standard_normal((200_000, 1))
    z = np.sqrt(lat) * f + np.sqrt(1 - lat) * rng.standard_normal((200_000, n))
    right = z < ndtri(p)
    e = ~right
    obs = np.corrcoef(e[:, 0], e[:, 1])[0, 1]
    assert obs == pytest.approx(0.3, abs=0.01)
    assert (right.sum(1) >= 3).mean() == pytest.approx(majority_accuracy(n, p, lat), abs=0.004)


# ---------------------------------------------------------------------- human-AI


def test_copying_wrong_ai_forecast_is_penalised():
    """The review's F1 example: outcome 10, H1 11, A2 = H2 = 16."""
    y, h1, a2, h2 = 10.0, 11.0, 16.0, 16.0
    assert abs(h2 - y) - abs(h1 - y) == 5.0  # H2 worse than H1: no assistance gain
    assert abs(h2 - y) - abs(a2 - y) == 0.0  # ties A2: no human-judgement gain


def test_e72_final_protocol_mechanical_rows_stay_under_five_percent():
    """P1.3: under the final 16-scored-season protocol with futility, no mechanical or null
    forecaster in the revision 4.1 run passes the skill gate in 5% or more of simulated studies."""
    import json
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "docs" / "phase6_7" / "results" / "p6p7_rev41.json"
    data = json.loads(path.read_text())
    rows = data["e7_2_scenarios"] + data["e7_2_long_history"]
    mech = [r for r in rows if r["class"] not in ("event", "company") and r["scored_seasons"] == 16]
    assert len(mech) == 21
    assert max(r["rev41_set"]["skill_pass_after_futility"] for r in mech) < 0.05


def test_rev41_averages_do_not_fix_the_copy_problem():
    """The review's journal is against revision 4 (best single rule). Revision 4.1's averages defeat
    that particular journal, but not the flaw: consensus is slightly closer on 25 cards and far off
    on 11, guidance has the lowest total, and a copy of consensus wins 25 of 36 against it."""
    obs = np.zeros(36)
    near = np.arange(36) < 25
    ba = np.where(near, 1.0, 50.0)
    bg = np.where(near, 2.0, 0.0)
    bh = np.full(36, 3.0)
    bench = np.stack([ba, ba, bg, bh, bh]) - obs  # BA, BB, BG, BH, BS
    drv = np.arange(36) // 3
    old41, wins = ev.old_rule_pass(ba.copy(), bench, with_combos=True)
    assert old41 and wins == 25
    assert not ev.protocol_pass(ba.copy(), bench, np.ones(36), drv)
