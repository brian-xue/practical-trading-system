"""Tests for the Phase 6/7 analytical helpers (src/pts/research/options_econ.py)."""

import math

import numpy as np
import pytest

from pts.research.options_econ import (
    ThesisWorld,
    bs_delta,
    bs_price,
    bs_vega,
    dcf_value_multiple,
    evaluate_instruments,
    fair_implied_vol,
    reverse_dcf_growth,
    short_put_tail,
    straddle_breakeven_ratio,
    straddle_edge,
)


def test_bs_known_value_and_parity():
    c = float(bs_price(100, 100, 1.0, 0.05, 0.2))
    assert c == pytest.approx(10.4506, abs=1e-3)  # textbook value
    for K, T, q in ((90, 0.5, 0.0), (110, 2.0, 0.02), (100, 0.1, 0.01)):
        c = float(bs_price(100, K, T, 0.03, 0.3, q))
        p = float(bs_price(100, K, T, 0.03, 0.3, q, "put"))
        assert c - p == pytest.approx(100 * math.exp(-q * T) - K * math.exp(-0.03 * T), abs=1e-9)


def test_bs_greeks_match_finite_differences():
    h = 1e-4
    d = float(bs_delta(100, 105, 0.75, 0.02, 0.4))
    fd = (float(bs_price(100 + h, 105, 0.75, 0.02, 0.4)) - float(bs_price(100 - h, 105, 0.75, 0.02, 0.4))) / (
        2 * h
    )
    assert d == pytest.approx(fd, abs=1e-6)
    v = float(bs_vega(100, 105, 0.75, 0.02, 0.4))
    fv = (float(bs_price(100, 105, 0.75, 0.02, 0.4 + h)) - float(bs_price(100, 105, 0.75, 0.02, 0.4 - h))) / (
        2 * h
    )
    assert v == pytest.approx(fv, rel=1e-6)


def test_expiry_is_intrinsic():
    assert float(bs_price(np.array(120.0), 100, 0.0, 0.05, 0.3)) == 20.0
    assert float(bs_price(np.array(80.0), 100, 0.0, 0.05, 0.3, kind="put")) == 20.0


def test_reverse_dcf_inverts_forward_model():
    for g in (-0.02, 0.05, 0.12, 0.25):
        m = dcf_value_multiple(g, 0.09)
        assert reverse_dcf_growth(m, 0.09) == pytest.approx(g, abs=1e-8)
    with pytest.raises(ValueError):
        dcf_value_multiple(0.05, 0.02)


def test_market_p_makes_jump_zero_ev():
    w = ThesisWorld()
    p = w.market_p()
    ev = p * math.exp(w.jump_right) + (1 - p) * math.exp(w.jump_wrong)
    assert ev == pytest.approx(1.0)


def test_fair_iv_exceeds_diffusion_vol_only_when_catalyst_can_hit():
    w = ThesisWorld(tau_lo=0.5, tau_hi=2.0)
    assert fair_implied_vol(w, 0.25) == pytest.approx(w.sigma)
    assert fair_implied_vol(w, 1.0) > w.sigma


def test_no_edge_no_drift_options_lose_costs_only():
    # zero equity premium, no view, IV = fair: every bought option loses about its costs on average
    w = ThesisWorld(p_right=ThesisWorld().market_p(), mu=0.04, r=0.04, tau_lo=0.25, tau_hi=0.75)
    iv = fair_implied_vol(w, 1.0)
    res, _ = evaluate_instruments(w, 1.0, iv, n=200_000, seed=3)
    assert res["cash"].mean_ret == 0.0
    assert abs(res["stock"].mean_ret) < 0.01
    # lognormal BS pricing vs a jump mixture is not exact; costs dominate the sign
    assert res["call_atm"].mean_ret < 0.03


def test_straddle_breakeven_is_spread_ratio():
    for hs in (0.02, 0.05, 0.1):
        assert straddle_breakeven_ratio(hs) == pytest.approx((1 + hs) / (1 - hs), abs=0.01)
    r = straddle_edge(0.06, 0.06, half_spread_pct=0.0, tail_df=None, n=100_000)
    assert r["mean_ret"] == pytest.approx(0.0, abs=1e-9)


def test_short_put_has_higher_win_rate_and_fatter_tail_than_matched_index():
    res = short_put_tail(paths=400, months=120)
    sp, m = res["short_put"], res["index_delta_matched"]
    assert sp["win_rate_month"] > m["win_rate_month"]
    assert sp["worst_month"] < m["worst_month"]
    assert sp["skew_month"] < m["skew_month"]


# --- revision 2 (2026-12-29 review): model-consistent option prices -------------------------


def test_bs_implied_vol_inverts_price():
    from pts.research.options_econ import bs_implied_vol

    for K, T, sig, kind in ((100, 1.0, 0.2, "call"), (120, 0.5, 0.45, "call"), (90, 0.25, 0.3, "put")):
        p = float(bs_price(100, K, T, 0.04, sig, 0.0, kind))
        assert bs_implied_vol(p, 100, K, T, 0.04, 0.0, kind) == pytest.approx(sig, abs=1e-6)
    # below intrinsic has no implied vol
    assert math.isnan(bs_implied_vol(0.0, 100, 50, 1.0, 0.04, 0.0, "call"))


def test_model_option_price_martingale_and_parity():
    from pts.research.options_econ import model_option_price

    w = ThesisWorld(tau_lo=0.25, tau_hi=0.75)
    T, K = 1.0, 100.0
    c, se_c = model_option_price(w, T, K, "call", n=400_000, seed=3)
    p, se_p = model_option_price(w, T, K, "put", n=400_000, seed=3)
    # same seed -> parity holds up to MC error on the forward
    assert c - p == pytest.approx(100.0 - K * math.exp(-w.r * T), abs=4 * (se_c + se_p))
    # a deep in-the-money call is worth about the discounted forward minus strike
    c0, se0 = model_option_price(w, T, 1.0, "call", n=400_000, seed=5)
    assert c0 == pytest.approx(100.0 - math.exp(-w.r * T), abs=5 * se0 + 0.05)


def test_variance_matched_vol_underprices_calls_in_early_window():
    from pts.research.options_econ import model_fair_iv

    w = ThesisWorld(tau_lo=0.25, tau_hi=0.75)
    flat = fair_implied_vol(w, 1.0)
    iv120 = model_fair_iv(w, 1.0, 120.0, "call", n=400_000)
    # the review's point: one variance-matched vol is below the model's own price for this strike
    assert iv120 > flat


def test_evaluate_instruments_accepts_per_strike_vol():
    w = ThesisWorld()
    flat, _ = evaluate_instruments(w, 1.0, 0.4, n=20_000, seed=1)
    same, _ = evaluate_instruments(w, 1.0, lambda K, kind: 0.4, n=20_000, seed=1)
    for k in flat:
        a = flat[k].extra.get("mean_log_account_risk_budget")
        b = same[k].extra.get("mean_log_account_risk_budget")
        assert (a is None and b is None) or a == pytest.approx(b, rel=1e-12)
    rich, _ = evaluate_instruments(w, 1.0, lambda K, kind: 0.6 if K > 100 else 0.4, n=20_000, seed=1)
    # stock and ETF do not depend on option prices
    assert rich["stock"].extra.get("mean_log_account_risk_budget") == pytest.approx(
        flat["stock"].extra.get("mean_log_account_risk_budget"), rel=1e-12
    )


def test_jump_index_put_fair_iv_below_variance_matched():
    from pts.research.options_econ import jump_index_put_price

    out = jump_index_put_price(n=1_000_000)
    assert out["implied_vol"] < out["variance_matched_vol"]
    assert out["price"] < out["price_at_variance_matched_vol"]
    assert out["implied_vol"] == pytest.approx(0.160, abs=0.003)
