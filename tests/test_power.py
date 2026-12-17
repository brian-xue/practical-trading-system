"""Regression tests for the minimum detectable effect calculations (Stage 2 audit, item 1)."""

import math

import numpy as np
import pandas as pd
import pytest

from pts.features import power


def test_one_sample_mde():
    assert power.mde_one_sample(400, 0.08) == pytest.approx(2.8 * 0.08 / 20)
    assert power.mde_one_sample(705, 0.08, inflation=1.5) == pytest.approx(0.0127, abs=5e-5)


def test_two_sample_mde_matches_brians_reference():
    # 19,926 SUE values, top and bottom deciles of 1,993 each, sigma 8%, allowance 1.5
    n = 19926 // 10
    mde = power.mde_two_sample(n, n, 0.08, inflation=1.5)
    assert mde == pytest.approx(0.0106, abs=1e-4)
    # the C-0 run's number: the two tails pooled as one sample of n/5
    wrong = power.mde_one_sample(19926 // 5, 0.08, inflation=1.5)
    assert wrong == pytest.approx(0.0053, abs=1e-4)
    assert mde / wrong == pytest.approx(2.0, rel=0.01)


def test_power_is_80_percent_at_the_mde():
    mde = power.mde_two_sample(1000, 1000, 0.08)
    assert power.power_from_mde(mde, mde) == pytest.approx(0.80, abs=0.005)
    assert power.power_from_mde(mde / 2, mde) < 0.35


def _events(sessions, ciks):
    return pd.DataFrame({"session": sessions, "cik": ciks})


def test_factor_variance_reduces_to_independent_case():
    ev = _events(np.arange(0, 100 * 30, 30), np.arange(100))  # no overlap, distinct issuers
    v = power.factor_variance(power.mean_weights(ev), rho=0.1, sigma=0.08)
    assert v == pytest.approx(0.08**2 / 100)


def test_same_session_events_are_equicorrelated():
    n, rho = 50, 0.05
    ev = _events(np.zeros(n, dtype=int), np.arange(n))
    v = power.factor_variance(power.mean_weights(ev), rho=rho, sigma=0.08)
    assert v == pytest.approx(0.08**2 * (rho + (1 - rho) / n))


def test_same_issuer_overlap_counts_as_shared_days():
    ev = _events([0, 7], [1, 1])  # one issuer, windows overlap 14 of 21 days
    v = power.factor_variance(power.mean_weights(ev), rho=0.0, sigma=1.0)
    corr = 14 / 21
    assert v == pytest.approx((2 + 2 * corr) / 4)


def test_spread_cancels_shared_shocks():
    top = _events(np.zeros(20, dtype=int), np.arange(20))
    bot = _events(np.zeros(20, dtype=int), np.arange(20, 40))
    prof = power.spread_profile(top, bot, sigma=0.08, rhos=(0.1,))
    r = prof["by_assumed_rho"]["rho_0.1"]
    # same-day common shocks cancel in the spread: Var = sigma^2 (1 - rho) (2 / 20)
    assert r["deff_spread"] == pytest.approx(0.9, abs=1e-3)
    assert r["deff_no_cross_covariance_bound"] > 1.0
    assert prof["written_rule_two_sample_mde"] == pytest.approx(
        2.8 * 0.08 * 1.5 * math.sqrt(2 / 20), abs=1e-4
    )


def test_pit_tails_use_only_earlier_days():
    dates = pd.Series(pd.date_range("2020-01-01", periods=400, freq="D"))
    vals = pd.Series(np.arange(400, dtype=float))
    tails = power.pit_tails(vals, dates, q=0.1, lookback_days=365, min_ref=50)
    assert tails.iloc[:50].isna().all()  # too few earlier values
    # a rising series is always above every earlier value, so later days are all top
    assert (tails.iloc[60:] == "top").all()
    # appending later values cannot change an earlier label
    more = power.pit_tails(
        pd.concat([vals, pd.Series([-1e9] * 50)], ignore_index=True),
        pd.concat([dates, pd.Series(pd.date_range("2021-02-05", periods=50, freq="D"))], ignore_index=True),
        q=0.1,
        lookback_days=365,
        min_ref=50,
    )
    assert (more.iloc[:400].fillna("na") == tails.fillna("na")).all()


def test_power_tiers():
    assert power.power_tier(0.85).startswith("confirmation")
    assert power.power_tier(0.6).startswith("limited")
    assert power.power_tier(0.3).startswith("feasibility")
