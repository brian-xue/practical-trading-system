"""Phase 7 options-as-information prototype: recovery, refusals and failure cases."""

from __future__ import annotations

import importlib.util
import json
import math
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pts.research.options_info import audit_sims as sims
from pts.research.options_info import chain as ch
from pts.research.options_info import events as ev
from pts.research.options_info import pricing as pr
from pts.research.options_info import saved_files
from pts.research.options_info import snapshot as sn
from pts.research.options_info import surface as sf
from pts.research.options_info import synthetic as sy

_spec = importlib.util.spec_from_file_location(
    "p7_check_saved_chain", Path(__file__).parents[1] / "scripts/p7_check_saved_chain.py"
)
checker = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(checker)

S0 = date(2027, 3, 10)  # a Wednesday
E1, E2, E3 = date(2027, 3, 12), date(2027, 3, 19), date(2027, 4, 16)
ANN = datetime(2027, 3, 10, 16, 5, tzinfo=ch.NY)
EVENT = sn.EventSpec("Q4 report", ANN, date(2027, 3, 11))


def event_chain(o=0.02, j=0.06, expiries=(E1, E2, E3), **kw):
    ex = {}
    for e in expiries:
        n = ch.trading_days(S0, e)
        ex[e] = (n * ev.DAY, (e - S0).days / 365, math.sqrt((n * o * o + j * j) / (n * ev.DAY)))
    return sy.make_chain(session=S0, expiries=ex, **kw)


def snap(c, **kw):
    disc, fwd = sn.carry(100.0, 0.04, S0, kw.pop("dividends", None))
    kw.setdefault("event", EVENT)
    kw.setdefault("reference_time", ch.session_close(S0))
    return sn.snapshot(c, discount=disc, carry_forward=fwd, **kw)


# ---------------------------------------------------------------- pricing
@pytest.mark.parametrize("cp", [1, -1])
@pytest.mark.parametrize("T", [1 / 252, 5 / 252, 0.25, 2.0])
@pytest.mark.parametrize("sigma", [0.05, 0.3, 1.5, 5.0])
def test_implied_vol_round_trip(cp, T, sigma):
    for k in (80.0, 100.0, 125.0):
        px = pr.black(100.0, k, T, sigma, 0.99, cp)
        v, status = pr.implied_vol(px, 100.0, k, T, 0.99, cp)
        tv = px - 0.99 * max(cp * (100.0 - k), 0)
        if status == "no_time_value":
            assert tv < 1e-6
        elif status == "ok" and tv > 1e-5:
            assert v == pytest.approx(sigma, rel=1e-4)
        else:
            assert status == "ok"


@pytest.mark.parametrize(
    ("price", "T", "want"),
    [
        (math.nan, 0.1, "missing"), (None, 0.1, "missing"), (2.0, 0.0, "expired"), (2.0, -0.1, "expired"),
        (9.0, 0.1, "below_intrinsic"), (10.0, 0.1, "no_time_value"), (100.0, 0.1, "above_bound"),
        (math.inf, 0.1, "missing"),
    ],
)  # fmt: skip
def test_bad_prices_get_a_reason_not_a_number(price, T, want):
    v, status = pr.implied_vol(price, 100.0, 90.0, T)
    assert status == want and math.isnan(v)


def test_black_parity_and_limits():
    c, p = pr.black(101, 95, 0.3, 0.4, 0.98, 1), pr.black(101, 95, 0.3, 0.4, 0.98, -1)
    assert c - p == pytest.approx(0.98 * 6, abs=1e-12)
    assert pr.black(101, 95, 0.0, 0.4, 0.98, 1) == pytest.approx(0.98 * 6)
    assert pr.atm_straddle_vol(2 * pr.black(100, 100, 0.1, 0.5), 100, 0.1) == pytest.approx(0.5)


def test_american_tree_converges_and_orders():
    T, r, v = 0.25, 0.04, 0.3
    D = math.exp(-r * T)
    eu = pr.american_tree(100, 100, T, r, v, -1, american=False, steps=1000)
    assert eu == pytest.approx(pr.black(100 / D, 100, T, v, D, -1), abs=0.01)
    assert pr.american_tree(100, 100, T, r, v, -1, steps=1000) > eu
    # no dividend: an American call is never exercised early
    a = pr.american_tree(100, 100, T, r, v, 1, steps=500)
    assert a == pytest.approx(pr.american_tree(100, 100, T, r, v, 1, steps=500, american=False), abs=1e-9)
    # a large dividend makes early exercise of an in-the-money call valuable
    kw = dict(divs=((0.1, 3.0),), steps=500)
    assert pr.american_tree(110, 90, T, r, 0.2, 1, **kw) > pr.american_tree(
        110, 90, T, r, 0.2, 1, american=False, **kw
    )
    with pytest.raises(ValueError, match="dividends"):
        pr.american_tree(1, 100, T, r, v, 1, divs=((0.1, 3.0),))


# ---------------------------------------------------------------- normalization and quote flags
RAW = pd.DataFrame(
    {
        "sym": ["ZZTEST"] * 2, "day": ["2027-03-10"] * 2, "exp": ["2027-03-12"] * 2, "k": ["100", "100"],
        "side": ["call", "Put"], "b": [1.0, 1.1], "a": [1.1, 1.2], "t": ["2027-03-10T16:00:00-05:00"] * 2,
    }
)  # fmt: skip
MAP = {"symbol": "sym", "session": "day", "expiry": "exp", "strike": "k", "right": "side", "bid": "b",
       "ask": "a", "quote_time": "t"}  # fmt: skip


def test_normalize_types_and_zone():
    df = ch.normalize(RAW, MAP, source="x", time_basis="snapshot")
    assert list(df["right"]) == ["C", "P"] and df["strike"].dtype == float
    assert str(df["quote_time"].iloc[0]) == "2027-03-10 21:00:00+00:00"
    assert (df["multiplier"] == 100).all() and df["open_interest"].isna().all()


def test_normalize_refuses_what_it_cannot_know():
    with pytest.raises(ValueError, match="timezone"):
        ch.normalize(RAW.assign(t="2027-03-10 16:00:00"), MAP, source="x", time_basis="quote")
    with pytest.raises(ValueError, match="missing required"):
        ch.normalize(RAW.drop(columns="b"), MAP, source="x", time_basis="quote")
    with pytest.raises(ValueError, match="right"):
        ch.normalize(RAW.assign(side="x"), MAP, source="x", time_basis="quote")
    with pytest.raises(ValueError, match="time_basis"):
        ch.normalize(RAW, MAP, source="x", time_basis="eod")
    m = {k: v for k, v in MAP.items() if k != "quote_time"}
    assert set(ch.normalize(RAW, m, source="x", time_basis="quote")["time_basis"]) == {"unknown"}


@pytest.mark.parametrize(
    ("change", "flag"),
    [
        ({"bid": 0.0}, "q_zero_bid"), ({"bid": 0.0, "ask": 0.0}, "q_zero_ask"), 
        ({"bid": np.nan}, "q_missing"),
        ({"bid": 3.0, "ask": 2.0}, "q_crossed"), ({"bid": 1.0, "ask": 1.5}, "q_wide"),
        ({"bid": 0.01, "ask": 0.01}, "q_sub_tick"), ({"multiplier": 10.0}, "q_nonstandard"),
    ],
)  # fmt: skip
def test_each_quote_defect_is_flagged_and_unusable(change, flag):
    c = event_chain()
    i = c.index[(c["strike"] == 100) & (c["right"] == "C")][0]
    for k, v in change.items():
        c.loc[i, k] = v
    q = ch.flag_quotes(c)
    assert q.loc[i, flag] and not q.loc[i, "usable"]
    assert len(q) == len(c)  # nothing is dropped


def test_duplicates_expired_and_staleness():
    c = event_chain()
    q = ch.flag_quotes(pd.concat([c, c.iloc[[0]]], ignore_index=True))
    assert q["q_duplicate"].sum() == 2
    c["expiry"] = date(2027, 3, 9)
    assert ch.flag_quotes(c)["q_expired"].all()
    c = event_chain()
    c.loc[0, "quote_time"] -= pd.Timedelta(minutes=16)
    c.loc[1, "quote_time"] += pd.Timedelta(minutes=1)
    q = ch.flag_quotes(c, reference_time=ch.session_close(S0))
    assert q["q_stale"].sum() == 1 and q["q_after_reference"].sum() == 1
    with pytest.raises(ValueError, match="timezone"):
        ch.flag_quotes(c, reference_time=datetime(2027, 3, 10, 16))


def test_report_stamp_never_passes_as_a_staleness_check():
    q = ch.flag_quotes(event_chain(time_basis="report"), reference_time=ch.session_close(S0))
    assert q["q_age_unknown"].all() and not q["q_stale"].any()


def test_strike_order_uses_executable_prices():
    c = event_chain()
    assert ch.monotonicity_violations(ch.flag_quotes(c)) == 0
    i = c.index[(c["strike"] == 105) & (c["right"] == "C") & (c["expiry"] == E1)][0]
    c.loc[i, ["bid", "ask"]] = [30.0, 31.0]
    assert ch.monotonicity_violations(ch.flag_quotes(c)) >= 1


# ---------------------------------------------------------------- time and availability
def test_trading_days_boundaries():
    assert ch.trading_days(S0, S0) == 0
    assert ch.trading_days(S0, E1) == 2
    assert ch.trading_days(date(2027, 3, 12), date(2027, 3, 15)) == 1  # over a weekend
    assert ch.trading_days(date(2027, 3, 25), date(2027, 3, 29), [date(2027, 3, 26)]) == 1
    assert ch.trading_days(E1, S0) == -2


def test_point_in_time_rules():
    close = ch.session_close(S0)
    late = pd.Timestamp(datetime(2027, 3, 10, 17, 15, tzinfo=ch.NY))
    assert ch.usable_before_event(close, "snapshot", ANN).ok
    assert ch.usable_before_event(late, "report", ANN).reason == "ambiguous_time"
    assert ch.usable_before_event(late, "quote", ANN).reason == "after_event"
    assert ch.usable_before_event(ANN, "quote", ANN).ok is False  # a tie is refused
    assert ch.usable_before_event(None, "quote", ANN).reason == "no_quote_time"
    assert ch.usable_before_event(close, "unknown", ANN).reason == "no_quote_time"
    with pytest.raises(ValueError, match="timezone"):
        ch.usable_before_event(close, "quote", datetime(2027, 3, 10, 16, 5))


def test_quote_time_is_not_availability():
    """A free feed with a one-day delay: last night's quote can't inform a before-open decision."""
    release = pd.Timestamp(datetime(2027, 3, 11, 9, 30, 1, tzinfo=ch.NY))
    before_open = datetime(2027, 3, 11, 7, 0, tzinfo=ch.NY)
    assert ch.available_at_decision(release, before_open).reason == "not_yet_available"
    assert ch.available_at_decision(release, datetime(2027, 3, 11, 15, 0, tzinfo=ch.NY)).ok
    assert ch.available_at_decision(pd.NaT, before_open).reason == "availability_unknown"


def test_close_follows_daylight_saving():
    assert ch.session_close(date(2027, 1, 5)).hour == 21
    assert ch.session_close(date(2027, 7, 6)).hour == 20


# ---------------------------------------------------------------- forward, volatility, skew
def one_slice(c, e=E3, usable=True):
    q = ch.flag_quotes(c)
    return q[q["expiry"] == e]


def test_forward_and_vol_recovered_with_dividend():
    divs = {date(2027, 3, 25): 1.5}
    c = event_chain(dividends=divs)
    disc, fwd = sn.carry(100.0, 0.04, S0, divs)
    T = ch.trading_days(S0, E3) * ev.DAY
    s = sf.build_slice(one_slice(c), T, disc(E3), carry_forward=fwd(E3))
    assert s.forward.forward == pytest.approx(fwd(E3), rel=5e-4)
    assert abs(s.forward.carry_gap) < 5e-4
    true = math.sqrt((27 * 0.02**2 + 0.06**2) / T)
    assert s.atm_vol == pytest.approx(true, rel=0.01)
    # ignoring the dividend: the parity forward disagrees with the carry forward, which is the alarm
    _, no_div = sn.carry(100.0, 0.04, S0)
    s2 = sf.build_slice(one_slice(c), T, disc(E3), carry_forward=no_div(E3))
    assert s2.forward.carry_gap < -0.01


def test_stale_leg_is_invisible_to_one_strike_and_visible_to_several():
    c = event_chain()
    i = c.index[(c["strike"] == 100) & (c["right"] == "C") & (c["expiry"] == E2)][0]
    c.loc[i, ["bid", "ask"]] *= 0.8
    sl = one_slice(c, E2)
    only = sl[sl["strike"] == 100]
    f1 = sf.estimate_forward(only, 1.0)
    assert f1.method == "parity_single" and math.isnan(f1.residual) and "unverified" in f1.flags
    # parity at that strike with that forward holds exactly: nothing is being checked
    m = only.set_index("right")["mid"]
    assert m["C"] - m["P"] - (f1.forward - 100.0) == pytest.approx(0.0, abs=1e-12)
    f5 = sf.estimate_forward(sl, 1.0)
    assert "parity_residual" in f5.flags
    assert abs(f5.forward / 100.1 - 1) < 0.001 < abs(f1.forward / 100.1 - 1)


def test_skew_sign_and_no_extrapolation():
    c = event_chain(skew=-0.10)
    disc, fwd = sn.carry(100.0, 0.04, S0)
    T = ch.trading_days(S0, E3) * ev.DAY
    s = sf.build_slice(one_slice(c), T, disc(E3), carry_forward=fwd(E3))
    assert s.skew25 > 0 and s.put25 > s.atm_vol > s.call25
    narrow = event_chain(strikes=[97.5, 100.0, 102.5])
    s = sf.build_slice(one_slice(narrow), T, disc(E3))
    assert math.isnan(s.skew25) and "no_25_delta" in s.flags and math.isfinite(s.atm_vol)
    assert math.isnan(sf.risk_neutral_prob_below(s, 0.8))


def test_empty_slice_has_reasons():
    c = event_chain()
    c["bid"] = 0.0
    s = sf.build_slice(one_slice(c), 0.1, 1.0)
    assert math.isnan(s.atm_vol) and {"no_parity_pair", "no_forward"} <= set(s.flags)


def test_risk_neutral_probability_matches_flat_smile():
    c = event_chain(skew=0.0, curvature=0.0, rel_half=0.0, min_half=0.0, strikes=np.arange(60, 141, 1.0))
    c[["bid", "ask"]] = c[["bid", "ask"]].clip(lower=0.0)
    disc, fwd = sn.carry(100.0, 0.04, S0)
    T = ch.trading_days(S0, E3) * ev.DAY
    s = sf.build_slice(one_slice(c), T, disc(E3), carry_forward=fwd(E3))
    sd = math.sqrt(27 * 0.02**2 + 0.06**2)
    from scipy.stats import norm

    assert sf.risk_neutral_prob_below(s, 0.9) == pytest.approx(
        norm.cdf((math.log(0.9) + sd**2 / 2) / sd), abs=0.005
    )
    probs = [sf.risk_neutral_prob_below(s, x) for x in (0.75, 0.8, 0.9, 1.0, 1.1)]
    assert probs == sorted(probs)


# ---------------------------------------------------------------- event variance
@pytest.mark.parametrize(("n1", "n2"), [(1, 6), (3, 8), (8, 28), (17, 37)])
def test_two_expiry_exact_under_its_own_assumptions(n1, n2):
    o, j = 0.02, 0.06
    v = [math.sqrt((n * o * o + j * j) / (n * ev.DAY)) for n in (n1, n2)]
    m = ev.two_expiry(v[0], n1 * ev.DAY, v[1], n2 * ev.DAY)
    assert m.status == "ok"
    assert m.sd == pytest.approx(math.hypot(o, j), rel=1e-9)
    assert m.ordinary_daily_sd == pytest.approx(o, rel=1e-9)
    assert m.k == pytest.approx((n1 - 1) / (n2 - n1))


def test_error_range_grows_with_k():
    o, j = 0.02, 0.06
    w = []
    for n1, n2 in ((3, 8), (17, 37)):
        v = [math.sqrt((n * o * o + j * j) / (n * ev.DAY)) for n in (n1, n2)]
        m = ev.two_expiry(v[0], n1 * ev.DAY, v[1], n2 * ev.DAY, err1=0.05 * v[0], err2=0.05 * v[1])
        w.append((m.sd_high - m.sd_low) / m.sd)
        assert m.sd_low < math.hypot(o, j) < m.sd_high
    assert w[1] > 3 * w[0]


def test_event_failures_are_named():
    D = ev.DAY
    assert ev.two_expiry(0.9, 5 * D, 0.5, 10 * D).status == "negative_forward_variance"
    low = ev.two_expiry(0.30, 5 * D, 0.32, 10 * D)
    assert low.status == "below_ordinary" and math.isnan(low.sd) and low.sd_high > 0
    assert ev.two_expiry(0.5, 10 * D, 0.5, 5 * D).status == "invalid"
    assert ev.two_expiry(0.5, 0.0, 0.5, 5 * D).status == "invalid"
    assert ev.two_expiry(math.nan, D, 0.5, 5 * D).status == "invalid"
    assert ev.one_expiry(0.5, 5 * D, math.nan).status == "invalid"


def test_second_event_between_expiries_can_break_the_formula():
    """Counterexample: a court ruling after the first expiry makes a 6% report unmeasurable."""
    o, j, e, n1, n2 = 0.02, 0.06, 0.08, 17, 37
    v1 = math.sqrt((n1 * o * o + j * j) / (n1 * ev.DAY))
    v2 = math.sqrt((n2 * o * o + j * j + e * e) / (n2 * ev.DAY))
    m = ev.two_expiry(v1, n1 * ev.DAY, v2, n2 * ev.DAY, other_events=(("ruling", "between"),))
    assert m.status == "below_ordinary" and m.flags == ("other_event_between:ruling",)
    one = ev.one_expiry(v1, n1 * ev.DAY, o)
    assert one.sd == pytest.approx(math.hypot(o, j))


# ---------------------------------------------------------------- snapshot
def test_clean_snapshot_recovers_truth():
    r = snap(event_chain(), decision_time=datetime(2027, 3, 10, 16, 2, tzinfo=ch.NY))
    assert r["grade"] == "A" and r["expiry_1"] == str(E1) and r["expiry_2"] == str(E2)
    assert r["event_move"]["sd"] == pytest.approx(math.hypot(0.02, 0.06), rel=0.01)
    assert [t["trading_days"] for t in r["term_structure"]] == [2, 7, 27]


def test_snapshot_refuses_report_stamped_record_on_event_day():
    c = event_chain(time_basis="report")
    c["quote_time"] = pd.Timestamp(datetime(2027, 3, 10, 17, 15, tzinfo=ch.NY)).tz_convert("UTC")
    r = snap(c)
    assert r["grade"] == "F" and "point_in_time:ambiguous_time" in r["reasons"]


def test_snapshot_grades_and_reasons():
    r = snap(event_chain(expiries=(E1,)))
    assert "no_second_expiry" in r["reasons"] and r["event_move"] is None and r["grade"] == "B"
    r = snap(event_chain(), other_events=(("rate decision", date(2027, 3, 17)),))
    assert "other_event_between:rate decision" in r["reasons"]
    r = snap(event_chain(), event=sn.EventSpec("Q4", ANN, date(2027, 5, 3)))
    assert r["grade"] == "F" and "no_expiry_after_event" in r["reasons"]
    r = snap(event_chain(), event=sn.EventSpec("Q4", ANN, date(2027, 3, 11), time_confirmed=False))
    assert "event_time_unconfirmed" in r["reasons"]
    c = event_chain()
    c["available_at"] = c["quote_time"] + pd.Timedelta(hours=17)
    r = snap(c, decision_time=datetime(2027, 3, 10, 20, 0, tzinfo=ch.NY))
    assert r["grade"] == "F" and "not_yet_available" in r["reasons"]


def test_snapshot_rejects_mixed_input():
    c = event_chain()
    d = c.assign(session=c["session"].map(lambda x: x + timedelta(days=1)))
    with pytest.raises(ValueError, match="one symbol"):
        snap(pd.concat([c, d]))


def test_expiry_rule_respects_next_report_and_gap():
    ex = [E1, date(2027, 3, 17), E2, E3]
    assert sn.choose_expiries(ex, S0, date(2027, 3, 11), next_event=None)[:2] == (E1, E2)
    assert sn.choose_expiries(ex, S0, date(2027, 3, 11), next_event=E2)[2] == "no_second_expiry"
    assert sn.choose_expiries([S0], S0, S0, next_event=None)[2] == "no_expiry_after_event"


# ---------------------------------------------------------------- audit simulations
def test_normal_jumps_have_no_shape_bias_and_t4_does():
    rows = {(r["nu"], r["pair"], r["j"]): r["ratio"] for r in sims.shape_bias()}
    for p in sims.PAIRS:
        assert rows[(math.inf, p, 0.06)] == pytest.approx(1.0, abs=2e-3)
    assert 0.88 < rows[(4.0, "weekly, 1 and 6 days", 0.06)] < 0.94


def test_circular_check_never_fires():
    r = sims.parity_circularity(reps=2_000)["one_leg_low"]
    assert all(v["single_strike_filter_rejects"] == 0 for v in r.values())
    assert r["0%"]["leave_one_out_rejects"] < 0.01 and r["20%"]["leave_one_out_rejects"] > 0.99


def test_contaminated_record_looks_usable():
    r = {(x["event_variance_left"], x["pair"]): x for x in sims.contamination()}
    left = r[(0.2, "weekly, 1 and 6 days")]
    assert not left["excluded"] and left["sd_ratio"] < 0.6


def test_gate_direction_small_run():
    base = sims.gate_cell("fixed 0.8 haircut", False, 400)
    clean = sims.gate_cell("cleaner reading, extraction noise 0.25", False, 400)
    fixed = sims.gate_cell("cleaner reading, extraction noise 0.25", True, 400)
    assert base < 0.02 < 0.15 < clean and fixed < clean


def test_simulations_reproduce_exactly():
    a = sims.stage1_gate(reps=500)
    assert a == sims.stage1_gate(reps=500)


# ---------------------------------------------------------------- saved files (offline checker)
def saved(tmp_path, clock=365, **change):
    """A file in the documented MarketData.app layout, filled from a synthetic chain."""
    c = event_chain()
    iv = []
    for _, r in c.iterrows():
        cal = (r["expiry"] - r["session"]).days
        T = cal / 365 if clock == 365 else ch.trading_days(r["session"], r["expiry"]) / 252
        D = math.exp(-0.04 * cal / 365)
        v, _ = pr.implied_vol(
            (r["bid"] + r["ask"]) / 2, 100 / D, r["strike"], T, D, 1 if r["right"] == "C" else -1
        )
        iv.append(None if math.isnan(v) else v)
    n = len(c)
    obj = {
        "s": "ok", "underlying": ["ZZTEST"] * n, "side": ["call" if x == "C" else "put" for x in c["right"]],
        "expiration": [int(ch.session_close(e).timestamp()) for e in c["expiry"]],
        "strike": list(c["strike"]), "bid": list(c["bid"]), "ask": list(c["ask"]), "bidSize": [5] * n,
        "askSize": [5] * n, "openInterest": [10] * n, "volume": [0] * n, "underlyingPrice": [100.0] * n,
        "updated": [int(ch.session_close(S0).timestamp())] * n, "iv": iv,
    }  # fmt: skip
    obj.update(change)
    p = tmp_path / "ZZTEST_2027-03-10.json"
    p.write_text(json.dumps(obj))
    return p


def test_saved_file_end_to_end(tmp_path):
    p = saved(tmp_path)
    events = {"ZZTEST": [EVENT]}
    r = checker.check(p, 0.04, events)
    assert r["grade"] == "A" and r["stamp_is_close"] and r["symbol"] == "ZZTEST"
    assert r["event_move"]["sd"] == pytest.approx(math.hypot(0.02, 0.06), rel=0.01)
    assert r["provider_iv"]["clock"] == "calendar_365"
    json.dumps(checker.clean(r), allow_nan=False)


def test_provider_clock_is_identified_not_assumed(tmp_path):
    c = saved_files.read_marketdata(saved(tmp_path, clock=252))
    assert saved_files.provider_clock(c, 0.04)["clock"] == "trading_252"
    c["provider_iv"] *= 1.4
    assert saved_files.provider_clock(c, 0.04)["clock"] == "unclear"
    c["provider_iv"] = np.nan
    assert saved_files.provider_clock(c, 0.04)["clock"] == "no_provider_iv"


def test_saved_file_problems_are_reported(tmp_path):
    r = checker.check(saved(tmp_path, s="no_data"), 0.04, {})
    assert r["grade"] == "F" and "no_data" in r["reasons"][0]
    assert checker.check(saved(tmp_path, bid=[1.0]), 0.04, {})["grade"] == "F"
    late = [int(ch.session_close(S0).timestamp()) + 600]
    n = len(event_chain())
    r = checker.check(saved(tmp_path, updated=late * n), 0.04, {"ZZTEST": [EVENT]})
    assert r["grade"] == "F" and not r["stamp_is_close"]


def test_events_need_a_timezone(tmp_path):
    p = tmp_path / "e.csv"
    p.write_text("symbol,announcement,window_end\nZZTEST,2027-03-10T16:05,2027-03-11\n")
    with pytest.raises(ValueError, match="timezone"):
        checker.load_events(p)


def test_checker_has_no_network_code():
    root = Path(__file__).parents[1]
    for f in [
        root / "scripts/p7_check_saved_chain.py",
        *(root / "src/pts/research/options_info").glob("*.py"),
    ]:
        text = f.read_text()
        assert not any(w in text for w in ("requests", "urllib", "httpx", "socket", "http.client")), f.name


def test_proposed_gate_separates_good_from_bad():
    r = {(x["true_usable_rate"], x["day_outage"]): x for x in sims.proposed_gate(reps=4_000)}
    assert r[(0.95, 0.05)]["both"] > 0.85 and r[(0.70, 0.0)]["both"] < 0.02
