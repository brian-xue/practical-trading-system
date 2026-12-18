"""C-1 implementation on synthetic data with known truth (no market data read)."""

import numpy as np
import pandas as pd
import pytest

from pts.methods import c1_event as c1

SESS = pd.bdate_range("2017-01-02", "2021-12-31")


def flat_panel(symbols, sessions=SESS, price=100.0):
    df = pd.DataFrame(price, index=sessions, columns=symbols)
    return c1.Prices(
        open=df.copy(), close=df.copy(), volume=pd.DataFrame(1e6, index=sessions, columns=symbols)
    )


def spy(sessions=SESS):
    df = pd.DataFrame({"SPY": 300.0}, index=sessions)
    return c1.Prices(open=df.copy(), close=df.copy())


def ev(event_id, sym, entry, hyp="H-E1", issuer=None, successors=()):
    return {
        "event_id": event_id,
        "hypothesis": hyp,
        "issuer": issuer or sym,
        "symbol": sym,
        "successors": list(successors),
        "entry": pd.Timestamp(entry),
    }


# ------------------------------------------------------------------ valuation and exits


def test_exit_bar_return_and_benchmark_alignment():
    px, b = flat_panel(["A"]), spy()
    e = pd.DataFrame([ev("e1", "A", "2018-03-01")])
    i0 = SESS.get_loc(pd.Timestamp("2018-03-01"))
    px.close.iloc[i0 + 20, 0] = 110.0
    b.close.iloc[i0 + 20, 0] = 303.0
    v = c1.value_events(e, px, b)
    assert v.loc[0, "exit_class"] == "exit_bar"
    assert v.loc[0, "scheduled_exit"] == SESS[i0 + 20]
    assert v.loc[0, "ar"] == pytest.approx(0.10 - 0.01)


def test_stopped_trading_keeps_the_position_and_books_the_delisting_return():
    px, b = flat_panel(["A"]), spy()
    i0 = SESS.get_loc(pd.Timestamp("2019-05-01"))
    px.close.iloc[i0 + 5 :, 0] = np.nan  # the stock disappears (merger) in the window
    px.open.iloc[i0 + 5 :, 0] = np.nan
    b.close.iloc[i0 + 4, 0] = 306.0
    e = pd.DataFrame([ev("e1", "A", SESS[i0])])
    v = c1.value_events(e, px, b, {"A": -0.30})
    assert v.loc[0, "exit_class"] == "stopped_trading"
    assert v.loc[0, "valuation_session"] == SESS[i0 + 4]
    assert v.loc[0, "ar"] == pytest.approx(-0.30 - 0.02)
    v0 = c1.value_events(e, px, b)  # acquisition-like: no delisting loss
    assert v0.loc[0, "ar"] == pytest.approx(-0.02)


def test_late_exit_and_ticker_change():
    px, b = flat_panel(["A", "B", "C"]), spy()
    i0 = SESS.get_loc(pd.Timestamp("2020-06-01"))
    x = i0 + 20
    px.close.iloc[x : x + 3, 0] = np.nan  # suspension over the exit
    px.close.iloc[x + 3, 0] = 120.0
    b.close.iloc[x + 3, 0] = 330.0
    # B renamed to C: B stops after i0+10 at 100, C starts at 50 (same value, 2:1) and ends at 60
    px.close.iloc[i0 + 11 :, 1] = np.nan
    px.close.iloc[: i0 + 11, 2] = np.nan
    px.close.iloc[i0 + 11 :, 2] = 50.0
    px.close.iloc[x, 2] = 60.0
    e = pd.DataFrame([ev("late", "A", SESS[i0]), ev("tc", "B", SESS[i0], successors=["C"])])
    v = c1.value_events(e, px, b).set_index("event_id")
    assert v.at["late", "exit_class"] == "late_exit_gap"
    assert v.at["late", "valuation_session"] == SESS[x + 3]
    assert v.at["late", "ar"] == pytest.approx(0.20 - 0.10)
    assert v.at["tc", "exit_class"] == "ticker_change_followed"
    assert v.at["tc", "ar"] == pytest.approx(0.20)


def test_missing_entry_open_is_an_error_not_a_silent_drop():
    px, b = flat_panel(["A"]), spy()
    px.open.loc[pd.Timestamp("2018-03-01"), "A"] = np.nan
    with pytest.raises(ValueError, match="ex ante"):
        c1.value_events(pd.DataFrame([ev("e1", "A", "2018-03-01")]), px, b)


def test_removing_a_future_exit_bar_changes_the_valuation_never_the_entry():
    px, b = flat_panel(["A"]), spy()
    e = pd.DataFrame([ev("e1", "A", "2018-03-01")])
    before = c1.value_events(e, px, b)
    i0 = SESS.get_loc(pd.Timestamp("2018-03-01"))
    px.close.iloc[i0 + 20, 0] = np.nan
    after = c1.value_events(e, px, b)
    assert len(before) == len(after) == 1
    assert before.loc[0, "entry"] == after.loc[0, "entry"]
    assert after.loc[0, "exit_class"] != "exit_bar"


def test_locked_period_cannot_be_reached():
    px, b = flat_panel(["A"]), spy()
    with pytest.raises(ValueError, match="past the price index"):
        c1.value_events(pd.DataFrame([ev("e1", "A", "2021-12-20")]), px, b)


# ------------------------------------------------------------------ inference


def synthetic_ar(rng, mu=(0.0, 0.0), n=(600, 900), month_shock=0.01, rho=0.0, issuers=200, sigma=0.08):
    months = pd.period_range("2017-01", "2021-12", freq="M")
    common = rng.standard_normal(len(months))
    rows = []
    for h, (m_h, n_h) in zip(("H-E1", "H-N2"), zip(mu, n, strict=True), strict=True):
        own = rng.standard_normal(len(months))
        shock = month_shock * (np.sqrt(rho) * common + np.sqrt(1 - rho) * own)
        mi = rng.integers(0, len(months), n_h)
        iss = rng.integers(0, issuers, n_h)
        ar = m_h + shock[mi] + sigma * rng.standard_normal(n_h)
        rows.append(pd.DataFrame({"hypothesis": h, "month": months[mi], "issuer": iss, "ar": ar}))
    return pd.concat(rows, ignore_index=True), months


def test_bootstrap_is_reproducible_with_its_seed():
    ar, months = synthetic_ar(np.random.default_rng(1))
    a = c1.joint_maxt(ar, months=months, draws=400, seed=7)
    b = c1.joint_maxt(ar, months=months, draws=400, seed=7)
    assert a.p_maxt == b.p_maxt and a.crit_maxt == b.crit_maxt


def test_zero_effect_family_wise_error_is_near_five_percent():
    rng = np.random.default_rng(2)
    rej = 0
    reps = 120
    for _ in range(reps):
        ar, months = synthetic_ar(rng, rho=0.5)
        r = c1.joint_maxt(ar, months=months, draws=300, seed=int(rng.integers(1e9)))
        rej += any(p < 0.05 for p in r.p_maxt.values())
    assert rej / reps < 0.12  # 5% nominal; loose bound for 120 replications


def test_known_positive_and_negative_effects_are_found_with_correct_signs():
    ar, months = synthetic_ar(np.random.default_rng(3), mu=(0.02, -0.02))
    r = c1.joint_maxt(ar, months=months, draws=500)
    assert r.p_maxt["H-E1"] < 0.05 and r.estimate["H-E1"] > 0
    assert r.p_maxt["H-N2"] < 0.05 and r.estimate["H-N2"] < 0
    assert r.ci_simultaneous["H-E1"][0] > 0 and r.ci_simultaneous["H-N2"][1] < 0
    # simultaneous intervals are wider than marginal ones
    for h in r.hypotheses:
        assert (r.ci_simultaneous[h][1] - r.ci_simultaneous[h][0]) >= (
            r.ci_marginal[h][1] - r.ci_marginal[h][0]
        ) * 0.95


def test_correlated_families_lower_the_maxt_critical_value_below_bonferroni_independence():
    rng = np.random.default_rng(4)
    ar_c, months = synthetic_ar(rng, rho=1.0, month_shock=0.05, sigma=0.01)
    ar_i, _ = synthetic_ar(rng, rho=0.0, month_shock=0.05, sigma=0.01)
    rc = c1.joint_maxt(ar_c, months=months, draws=2000, seed=1)
    ri = c1.joint_maxt(ar_i, months=months, draws=2000, seed=1)
    assert rc.crit_maxt < ri.crit_maxt


def test_tost_and_margin_flags():
    rng = np.random.default_rng(5)
    ar, months = synthetic_ar(rng, mu=(0.0, 0.0), n=(20000, 20000), month_shock=0.001, sigma=0.02)
    r = c1.joint_maxt(ar, months=months, draws=300)
    assert all(r.tost_equivalent.values())
    ar2, _ = synthetic_ar(rng, mu=(0.03, 0.0), n=(20000, 20000), month_shock=0.001, sigma=0.02)
    r2 = c1.joint_maxt(ar2, months=months, draws=300)
    assert r2.lower_bound_above_margin["H-E1"] and not r2.tost_equivalent["H-E1"]


def test_repeated_issuers_raise_the_issuer_clustered_error():
    rng = np.random.default_rng(6)
    n = 1000
    iss = rng.integers(0, 20, n)  # 20 issuers, each with a persistent effect
    issuer_effect = 0.03 * rng.standard_normal(20)
    ar = pd.DataFrame(
        {
            "issuer": iss,
            "month": pd.period_range("2017-01", "2021-12", freq="M")[rng.integers(0, 60, n)],
            "ar": issuer_effect[iss] + 0.02 * rng.standard_normal(n),
        }
    )
    t = c1.clustered_t(ar)
    assert t["issuer"]["se"] > 2 * t["month"]["se"]
    assert t["two_way"]["se"] >= t["issuer"]["se"] * 0.9


def test_holm_is_monotone():
    p = c1.holm({"a": 0.01, "b": 0.04})
    assert p == {"a": 0.02, "b": 0.04}


# ------------------------------------------------------------------ portfolio


def portfolio_case(effect):
    px, b = flat_panel(["A", "B"]), spy()
    rows = []
    for k, start in enumerate(pd.bdate_range("2018-01-02", "2018-12-01", freq="10B")):
        sym = "A" if k % 2 == 0 else "B"
        rows.append(ev(f"e{k}", sym, start))
    e = pd.DataFrame(rows)
    # each event's stock gains `effect` spread evenly over its 21 sessions
    for r in e.itertuples():
        i0 = SESS.get_loc(r.entry)
        step = (1 + effect) ** (1 / 21)
        base = px.close[r.symbol].iloc[i0 - 1] if i0 > 0 else 100.0
        for j in range(21):
            px.close.iloc[i0 + j, px.close.columns.get_loc(r.symbol)] = base * step ** (j + 1)
        px.open.iloc[i0, px.open.columns.get_loc(r.symbol)] = base
        # keep the panel flat outside windows by resetting after
        px.close.iloc[i0 + 21 :, px.close.columns.get_loc(r.symbol)] = base
        px.open.iloc[i0 + 1 :, px.open.columns.get_loc(r.symbol)] = base
    v = c1.value_events(e, px, b)
    paths = c1.position_paths(v, px, b, e)
    return v, paths, px


def test_calendar_portfolio_costs_directions_and_break_even():
    v, paths, px = portfolio_case(0.02)
    side = c1.side_costs(v, px, c1.Costs())
    lg = c1.calendar_portfolio(paths, side, "long_event")
    sh = c1.calendar_portfolio(paths, side, "short_event")
    assert lg["gross_monthly"]["mean"] > 0 > sh["gross_monthly"]["mean"]
    assert lg["net_monthly"]["mean"] < lg["gross_monthly"]["mean"]
    assert sh["net_monthly"]["mean"] < sh["gross_monthly"]["mean"]
    assert lg["break_even_stock_cost_per_side"] > 0
    assert lg["max_drawdown_net"] <= 0
    stress = c1.calendar_portfolio(
        paths, c1.side_costs(v, px, c1.Costs(flat_stock_side=0.0025)), "long_event"
    )
    assert stress["net_monthly"]["mean"] < lg["net_monthly"]["mean"]
    with pytest.raises(ValueError):
        c1.calendar_portfolio(paths, side, "best")


def test_direction_selection_safeguard_on_zero_effect():
    # sign(mean) x mean = |mean| > 0 even when nothing is there; the diagnostic must say so
    rng = np.random.default_rng(8)
    picks = []
    for _ in range(200):
        m = rng.standard_normal(50).mean()
        picks.append(np.sign(m) * m)
    assert np.mean(picks) > 0  # the bias Brian described, reproduced
    v, paths, px = portfolio_case(0.0)
    side = c1.side_costs(v, px, c1.Costs())
    lg = c1.calendar_portfolio(paths, side, "long_event")
    sh = c1.calendar_portfolio(paths, side, "short_event")
    d = c1.direction_selected_diagnostic(-0.001, lg, sh)
    assert d["chosen_direction"] == "short_event"
    assert d["independent_evidence_of_profitability"] is False
    assert d["selected_from_full_sample"] is True


def test_overlapping_positions_are_averaged_and_stopped_positions_earn_zero_after_stop():
    px, b = flat_panel(["A", "B"]), spy()
    i0 = SESS.get_loc(pd.Timestamp("2019-02-01"))
    px.close.iloc[i0 + 3 :, 1] = np.nan
    e = pd.DataFrame([ev("a", "A", SESS[i0]), ev("b", "B", SESS[i0 + 2])])
    v = c1.value_events(e, px, b, {"B": -0.5})
    paths = c1.position_paths(v, px, b, e)
    pb = paths[paths["event_id"] == "b"].set_index("session")["hedged"]
    assert pb.loc[SESS[i0 + 2]] == pytest.approx(-0.5)  # last close day books the delisting loss
    assert (pb.loc[SESS[i0 + 3] :] == 0).all()
    assert len(pb) == 21  # exposure kept to the scheduled exit
    n_open = paths.groupby("session").size()
    assert n_open.max() == 2


def test_analytical_power_table():
    t = c1.analytical_power(1424)
    p = [t["by_true_effect"][k]["power_reject_zero"] for k in ("0.0025", "0.0050", "0.0075", "0.0100")]
    assert p == sorted(p) and 0.75 < p[-1] < 0.9
    assert 0.0 <= t["prob_tost_pass_at_zero"] < 0.05  # H-E1 can hardly pass TOST at planning sigma
    t2 = c1.analytical_power(2144)
    assert t2["prob_tost_pass_at_zero"] > t["prob_tost_pass_at_zero"]


def issuer_persistent_ar(rng, sd_iss=0.03, n_iss=150, mu=(0.0, 0.0)):
    months = pd.period_range("2017-01", "2021-12", freq="M")
    eff = sd_iss * rng.standard_normal(n_iss)
    rows = []
    for (h, n), m in zip((("H-E1", 1424), ("H-N2", 2144)), mu, strict=True):
        iss = rng.integers(0, n_iss, n)
        mi = rng.integers(0, 60, n)
        rows.append(
            pd.DataFrame(
                {
                    "hypothesis": h,
                    "month": months[mi],
                    "issuer": iss,
                    "ar": m + eff[iss] + 0.08 * rng.standard_normal(n),
                }
            )
        )
    return pd.concat(rows, ignore_index=True), months


def test_issuer_persistence_breaks_calendar_blocks_and_the_decision_rule_holds_the_error_rate():
    # calibration recorded in the pre-registration (section 5): 300 replications each
    rng = np.random.default_rng(9)
    boot_rej = rule_rej = 0
    reps = 60
    for _ in range(reps):
        ar, months = issuer_persistent_ar(rng)
        b = c1.joint_maxt(ar, months=months, draws=300, seed=int(rng.integers(1e9)))
        d = c1.decide(b, c1.two_way_maxt(ar))
        boot_rej += any(p < 0.05 for p in b.p_maxt.values())
        rule_rej += any(v["statistical"] == "established" for v in d.values())
    assert boot_rej / reps > 0.12  # the block bootstrap alone over-rejects here
    assert rule_rej / reps < 0.12


def test_two_way_maxt_sees_shared_issuers_and_months():
    rng = np.random.default_rng(10)
    ar, _ = issuer_persistent_ar(rng, sd_iss=0.05, n_iss=100)
    tw = c1.two_way_maxt(ar)
    assert tw["correlation"] > 0.2  # same issuers in both families
    assert 1.96 < tw["crit_maxt"] < 2.25  # between one test and Bonferroni over two


def test_decision_levels_distinguish_point_estimate_from_interval_beyond_margin():
    rng = np.random.default_rng(12)
    ar, months = synthetic_ar(rng, mu=(0.03, 0.0), n=(20000, 20000), month_shock=0.001, sigma=0.02)
    d = c1.decide(c1.joint_maxt(ar, months=months, draws=300), c1.two_way_maxt(ar))
    assert d["H-E1"]["evidence_level"] == "level_2_economic_magnitude_interval_beyond_margin"
    assert d["H-E1"]["outcome"] == "continue"
    assert d["H-N2"]["outcome"] == "reject_equivalent"
    ar2, _ = synthetic_ar(rng, mu=(0.006, 0.0), n=(1424, 2144), month_shock=0.0, sigma=0.02)
    d2 = c1.decide(c1.joint_maxt(ar2, months=months, draws=300), c1.two_way_maxt(ar2))
    assert d2["H-E1"]["evidence_level"] == "level_2_economic_magnitude_point_estimate_only"
    # executable profitability is never a level this function can award
    assert all("level_3" not in v["evidence_level"] for v in {**d, **d2}.values())
