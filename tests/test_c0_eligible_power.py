"""Eligible-sample power (C-0 Amendment 4): filters, taxonomy and timing, on synthetic events."""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import c0_eligible_power as ep  # noqa: E402

from pts.data import edgar, eightk  # noqa: E402
from pts.data.checks import expected_sessions  # noqa: E402

SESSIONS = expected_sessions(pd.Timestamp("2016-06-01"), pd.Timestamp("2022-03-31"))


def frame(rows):
    out = pd.DataFrame(rows, columns=["cik", "accession", "filing_date", "accept", "items"])
    out["filing_date"] = pd.to_datetime(out["filing_date"])
    out["acceptance_local"] = pd.to_datetime(out["accept"])
    its = out["items"].map(ep.item_set)
    out["earnings"] = its.map(lambda s: "2.02" in s)
    out["material_agreement"] = its.map(lambda s: "1.01" in s)
    out["new_obligation"] = its.map(lambda s: bool(s & {"2.03", "2.04"}))
    return out


def test_subtype_order_first_match_wins():
    assert ep.subtype("1.01,2.03,9.01", ep.MA_SUBTYPES) == "financing_to_new_obligations"
    assert ep.subtype("1.01,2.01", ep.MA_SUBTYPES) == "acquisition_completed_2_01"
    assert ep.subtype("1.01,5.02", ep.MA_SUBTYPES) == "routine_compensation_5_02"
    assert ep.subtype("1.01,9.01", ep.MA_SUBTYPES) == "core"
    assert ep.subtype("2.03,2.04", ep.NO_SUBTYPES) == "triggering_event_2_04"
    assert ep.subtype("2.03", ep.NO_SUBTYPES) == "direct_obligation_2_03"
    assert ep.subtype("", ep.NO_SUBTYPES) is None


def test_expost_symmetric_diagnostic_still_looks_both_ways():
    f = frame(
        [
            (1, "e", "2019-05-02", "2019-05-02 16:05", "2.02,9.01"),
            (1, "a", "2019-05-03", "2019-05-03 08:00", "1.01"),  # one day after earnings
            (1, "b", "2019-05-06", "2019-05-06 08:00", "1.01"),  # four days after
            (2, "c", "2019-05-03", "2019-05-03 08:00", "1.01"),  # other issuer
            (3, "d", "2019-05-02", "2019-05-02 08:00", "1.01"),
            (3, "f", "2019-05-03", "2019-05-03 16:05", "2.02"),  # earnings the day AFTER d
        ]
    )
    near = eightk.earnings_within_days_expost(f, 1)
    assert list(near) == [True, True, False, False, True, True]


MONDAY_AFTER_CLOSE = (7, "ma", "2021-03-01", "2021-03-01 16:30", "1.01")
TUESDAY_AFTER_CLOSE_EARNINGS = (7, "earn", "2021-03-02", "2021-03-02 16:30", "2.02,9.01")


def test_later_earnings_cannot_change_an_earlier_executable_decision():
    """Material agreement Monday after close -> entry Tuesday open; earnings Tuesday after close.
    Appending the later announcement must not change the Monday event's executable decision."""
    alone, _ = ep.eligible_frame(frame([MONDAY_AFTER_CLOSE]), SESSIONS)
    both, _ = ep.eligible_frame(frame([MONDAY_AFTER_CLOSE, TUESDAY_AFTER_CLOSE_EARNINGS]), SESSIONS)
    a = alone.set_index("accession").loc["ma"]
    b = both.set_index("accession").loc["ma"]
    assert a["exec"] == b["exec"] == pd.Timestamp("2021-03-02")
    assert not a["confounded_mean"] and not b["confounded_mean"]
    # the old symmetric rule would have dropped it; that is now only the ex-post diagnostic
    assert b["confounded_expost"] and not a["confounded_expost"]
    ra = ep.family_report(alone, alone["material_agreement"], ep.MA_SUBTYPES, SESSIONS, 1)
    rb = ep.family_report(both, both["material_agreement"], ep.MA_SUBTYPES, SESSIONS, 1)
    assert ra["filters"]["mean_after_window_ends_in_2021"] == 1
    assert rb["filters"]["mean_after_window_ends_in_2021"] == 1
    assert rb["filters"]["expost_diagnostic_symmetric_exclusion_would_leave"] == 0


def test_reaction_estimand_excludes_earnings_known_before_its_later_entry():
    """The reaction spread enters two sessions later (Thursday open), by which time Tuesday's
    earnings are public, so the same event is confounded for that estimand only."""
    both, _ = ep.eligible_frame(frame([MONDAY_AFTER_CLOSE, TUESDAY_AFTER_CLOSE_EARNINGS]), SESSIONS)
    b = both.set_index("accession").loc["ma"]
    assert b["reaction_entry"] == pd.Timestamp("2021-03-04")
    assert b["confounded_reaction"] and not b["confounded_mean"]


def test_earnings_known_before_entry_still_excludes():
    rows = [
        (7, "ma", "2021-03-01", "2021-03-01 16:30", "1.01"),
        (7, "earn", "2021-03-01", "2021-03-01 17:00", "2.02"),  # Monday evening: public by Tuesday open
        (8, "ma2", "2021-03-01", "2021-03-01 10:00", "1.01"),
        (8, "old", "2021-02-25", "2021-02-25 16:05", "2.02"),  # more than a day before: not counted
    ]
    f = frame(rows)
    flags = eightk.earnings_known_at_entry(
        f, edgar.executable_session(f["acceptance_local"], SESSIONS, 30.0), SESSIONS
    )
    assert dict(zip(f["accession"], flags, strict=False))["ma"] is True
    assert dict(zip(f["accession"], flags, strict=False))["ma2"] is False


def test_appending_any_later_filing_never_flips_an_earlier_flag():
    base = [
        (9, f"m{i}", f"2020-0{m}-1{d}", f"2020-0{m}-1{d} {h}", "1.01")
        for i, (m, d, h) in enumerate([(2, 3, "16:30"), (3, 1, "09:00"), (4, 5, "12:00")])
    ]
    later = [(9, "late", "2020-06-01", "2020-06-01 08:00", "2.02")]
    f1 = frame(base)
    f2 = frame(base + later)
    e1 = edgar.executable_session(f1["acceptance_local"], SESSIONS, 30.0)
    e2 = edgar.executable_session(f2["acceptance_local"], SESSIONS, 30.0)
    k1 = eightk.earnings_known_at_entry(f1, e1, SESSIONS)
    k2 = eightk.earnings_known_at_entry(f2, e2, SESSIONS).iloc[: len(base)]
    assert list(k1) == list(k2)


def test_window_must_end_in_2021_and_years_filter():
    f = frame(
        [
            (1, "a", "2016-12-29", "2016-12-29 09:00", "1.01"),  # 2016: out of years
            (1, "b", "2021-06-01", "2021-06-01 10:00", "1.01"),  # fits
            (2, "c", "2021-12-10", "2021-12-10 10:00", "1.01"),  # window runs into 2022
            (3, "d", "2021-12-01", "2021-12-01 10:00", "1.01"),  # mean fits, reaction does not
        ]
    )
    g, base = ep.eligible_frame(f, SESSIONS)
    assert base["original_8ks_in_years"] == 3
    fits = dict(
        zip(g["accession"], zip(g["mean_window_fits"], g["reaction_window_fits"], strict=False), strict=False)
    )
    assert fits["b"] == (True, True)
    assert fits["c"] == (False, False)
    assert fits["d"][0] and not fits["d"][1]
    last = ep.edgar.shift_sessions(g.loc[g["accession"] == "b", "exec"], SESSIONS, ep.WINDOW - 1).iloc[0]
    assert last <= ep.LAST_ELIGIBLE_DAY


def test_dedup_and_confounding_steps_and_gate():
    rows = [(1, "e", "2019-05-02", "2019-05-02 16:05", "2.02")]
    rows += [(1, "x1", "2019-05-02", "2019-05-02 17:00", "1.01")]  # earnings same day
    rows += [(5, "y1", "2019-03-04", "2019-03-04 10:00", "1.01")]
    rows += [(5, "y2", "2019-03-04", "2019-03-04 10:05", "1.01,9.01")]  # same issuer and session
    f = frame(rows)
    g, _ = ep.eligible_frame(f, SESSIONS)
    rep = ep.family_report(g, g["material_agreement"], ep.MA_SUBTYPES, SESSIONS, 1)
    assert rep["filters"]["family_filings"] == 3
    assert rep["filters"]["after_issuer_session_dedup"] == 2
    assert rep["filters"]["after_earnings_exclusion"] == 1
    assert rep["subtypes"]["core"]["mean_events"] == 1
    assert rep["all_subtypes"]["mean"]["gate_passes"] is False  # far below 300 events


def test_multiplicity_k1_matches_written_z():
    m = ep.multiplicity(0.01)
    assert abs(m["k_1"]["mde"] - 0.01) < 2e-4
    assert m["k_4"]["mde"] > m["k_2"]["mde"] > m["k_1"]["mde"]


def test_balanced_split_spread_is_about_twice_the_mean_mde():
    n = 2000
    rows = [
        (i, f"a{i}", d.strftime("%Y-%m-%d"), f"{d:%Y-%m-%d} 10:00", "1.01")
        for i, d in enumerate(pd.date_range("2017-02-01", "2021-06-30", periods=n))
    ]
    f = frame(rows)
    g, _ = ep.eligible_frame(f, SESSIONS)
    rep = ep.family_report(g, g["material_agreement"], ep.MA_SUBTYPES, SESSIONS, 3)
    mean_mde = rep["all_subtypes"]["mean"]["written_rule_mde"]
    sp = rep["all_subtypes"]["reaction_spread"]["by_split"]["long_share_0.5"]["written_rule_two_sample_mde"]
    assert 1.8 < sp / mean_mde < 2.2


def _priced_frame():
    f = frame(
        [
            (1, "a1", "2019-03-04", "2019-03-04 16:30", "1.01"),  # priced symbol
            (2, "a2", "2019-03-04", "2019-03-04 16:30", "1.01"),  # symbol with no bars
            (3, "a3", "2019-03-04", "2019-03-04 16:30", "1.01"),  # exit bar missing
            (4, "a4", "2019-03-04", "2019-03-04 16:30", "1.01"),  # two share classes, one priced
        ]
    )
    g, _ = ep.eligible_frame(f, SESSIONS)
    cmap = pd.DataFrame(
        {
            "symbol": ["AAA", "BBB", "CCC", "DDD", "DDDA"],
            "start": pd.to_datetime(["2010-01-01"] * 5),
            "end": pd.NaT,
            "cik": [1, 2, 3, 4, 4],
        }
    )
    return g, cmap


def _days():
    return SESSIONS[(SESSIONS >= "2019-01-02") & (SESSIONS <= "2019-12-31")]


def test_entry_needs_only_the_entry_bar_and_any_share_class():
    g, cmap = _priced_frame()
    days = _days()
    exit_day = edgar.shift_sessions(g["exec"].iloc[:1], SESSIONS, ep.WINDOW - 1).iloc[0]
    have = {("AAA", d) for d in days} | {("DDDA", d) for d in days}
    have |= {("CCC", d) for d in days if d != exit_day}
    out = ep.entry_and_exit(g, cmap, have, SESSIONS)
    assert dict(zip(out["accession"], out["entry_ok_mean"], strict=False)) == {
        "a1": True,
        "a2": False,  # no bars at all: no fill, known at the entry open
        "a3": True,  # exit bar missing: still entered (Amendment 7)
        "a4": True,
    }
    assert out.set_index("accession").loc["a3", "exit_mean"] == "late_exit_gap"
    assert out.set_index("accession").loc["a1", "exit_mean"] == "exit_bar"
    assert pd.isna(out.set_index("accession").loc["a2", "exit_mean"])
    assert len(out) == len(g)  # two share classes do not duplicate an event


def test_removing_a_future_exit_bar_never_changes_the_entry_decision():
    """Regression (Brian, 2026-12-18 04:02Z): the entry decision may use only what is known at
    the entry timestamp, so deleting any bar after entry leaves it unchanged."""
    g, cmap = _priced_frame()
    days = _days()
    full = {(s, d) for s in ("AAA", "BBB", "CCC", "DDD", "DDDA") for d in days}
    before = ep.entry_and_exit(g, cmap, full, SESSIONS)
    for k in range(1, ep.WINDOW + 5):
        cut = {d for d in days if d >= edgar.shift_sessions(g["exec"].iloc[:1], SESSIONS, k).iloc[0]}
        after = ep.entry_and_exit(g, cmap, {x for x in full if x[1] not in cut}, SESSIONS)
        assert after["entry_ok_mean"].tolist() == before["entry_ok_mean"].tolist()
    # the reaction entry is two sessions later; bars after it do not matter either
    cut = {d for d in days if d > g["reaction_entry"].iloc[0]}
    after = ep.entry_and_exit(g, cmap, {x for x in full if x[1] not in cut}, SESSIONS)
    assert after["entry_ok_reaction"].tolist() == before["entry_ok_reaction"].tolist()
    assert set(after["exit_reaction"]) == {"stopped_trading"}


def test_exit_classes_ticker_change_gap_and_stopped():
    f = frame([(5, "t1", "2019-03-04", "2019-03-04 16:30", "1.01")])
    g, _ = ep.eligible_frame(f, SESSIONS)
    cmap = pd.DataFrame(
        {
            "symbol": ["OLD", "NEW"],
            "start": pd.to_datetime(["2010-01-01", "2019-03-20"]),
            "end": pd.to_datetime(["2019-03-19", None]),
            "cik": [5, 5],
        }
    )
    days = _days()
    xd = edgar.shift_sessions(g["exec"], SESSIONS, ep.WINDOW - 1).iloc[0]
    old = {("OLD", d) for d in days if d < pd.Timestamp("2019-03-20")}
    new = {("NEW", d) for d in days if d >= pd.Timestamp("2019-03-20")}
    assert ep.entry_and_exit(g, cmap, old | new, SESSIONS)["exit_mean"].iloc[0] == "ticker_change_followed"
    out = ep.entry_and_exit(g, cmap, old, SESSIONS)
    assert out["exit_mean"].iloc[0] == "stopped_trading"
    assert bool(out["stopped_removed_mean"].iloc[0])  # OLD's spell ended inside the window
    gap = {("OLD", d) for d in days if d != xd}
    cm2 = cmap.iloc[:1].assign(end=pd.NaT)
    assert ep.entry_and_exit(g, cm2, gap, SESSIONS)["exit_mean"].iloc[0] == "late_exit_gap"


def test_entry_filter_is_a_step_after_the_window_check_and_exits_are_counted():
    g, cmap = _priced_frame()
    days = _days()
    exit_day = edgar.shift_sessions(g["exec"].iloc[:1], SESSIONS, ep.WINDOW - 1).iloc[0]
    have = {("AAA", d) for d in days} | {("CCC", d) for d in days if d < exit_day}
    out = ep.entry_and_exit(g, cmap, have, SESSIONS)
    steps, mean, _react = ep._steps(out)
    assert steps["mean_after_window_ends_in_2021"] == 4
    assert steps["mean_without_entry_bar"] == 2
    assert steps["mean_after_entry_bar"] == 2
    assert steps["mean_exit"]["exit_bar"] == 1
    assert steps["mean_exit"]["stopped_trading"] == 1
    assert mean["accession"].tolist() == ["a1", "a3"]


def test_overlap_report_counts_shared_issuers_and_windows():
    sess = SESSIONS
    d = sess[sess >= "2019-03-01"]
    a = pd.DataFrame({"cik": [1, 2, 3], "accession": ["x", "y", "z"], "exec": [d[0], d[0], d[100]]})
    b = pd.DataFrame({"cik": [1, 2, 4], "accession": ["p", "q", "r"], "exec": [d[10], d[40], d[100]]})
    r = ep.overlap_report(a, b, sess)
    assert r["shared_filings"] == 0
    assert r["issuers_in_both"] == 2
    assert r["h_e1_events_with_same_issuer_h_n2_window_overlap"] == 1  # cik 1 within 20 sessions


def test_bar_index_drops_bad_closes_and_keeps_presence_only():
    cmap = pd.DataFrame(
        {"symbol": ["AAA"], "start": pd.to_datetime(["2010-01-01"]), "end": pd.NaT, "cik": [1]}
    )
    d = SESSIONS[(SESSIONS >= "2019-03-01") & (SESSIONS <= "2019-03-08")]
    bars = pd.DataFrame({"symbol": "AAA", "session": d, "close": [10.0, float("nan"), 0.0, 11.0, 12.0, 13.0]})
    have = ep.bar_index(bars, cmap, SESSIONS)
    assert have == {("AAA", d[0]), ("AAA", d[3]), ("AAA", d[4]), ("AAA", d[5])}


def test_identity_swap_bars_before_the_takeover_of_the_ticker_are_absent():
    cmap = pd.DataFrame(
        {"symbol": ["IR"], "start": pd.to_datetime(["2010-01-01"]), "end": pd.NaT, "cik": [9]}
    )
    d = SESSIONS[(SESSIONS >= "2020-02-26") & (SESSIONS <= "2020-03-04")]
    bars = pd.DataFrame({"symbol": "IR", "session": d, "close": 30.0})
    have = ep.bar_index(bars, cmap, SESSIONS)
    assert sorted(x[1] for x in have) == [x for x in d if x >= pd.Timestamp("2020-03-02")]


def test_counts_use_the_shared_timeline_and_match_the_old_session_rules():
    # C-1 readiness item 4: the historical counts, the C-1 run and the forward collector read the
    # same edgar.event_timeline; switching to it must not move any session
    stamps = [
        "2019-03-04 07:00",
        "2019-03-04 09:15",
        "2019-03-04 11:00",
        "2019-03-04 15:55",
        "2019-03-04 16:30",
        "2019-03-08 17:00",
        "2019-03-09 12:00",
        "2019-04-18 18:00",
        "2019-11-29 12:30",
        "2019-11-29 14:00",
        "2019-03-11 02:00",
    ]
    rows = [[1, f"a{i}", s[:10], s, "1.01"] for i, s in enumerate(stamps)]
    orig = frame(rows)
    closes = edgar.session_close_hours(SESSIONS)
    f, _ = ep.eligible_frame(orig, SESSIONS, closes)
    acc = orig.set_index("accession")["acceptance_local"]
    old_exe = edgar.executable_session(acc, SESSIONS, ep.PROCESSING_MINUTES)
    old_fts = edgar.first_tradable_session(acc, SESSIONS, close_hours=closes)
    old_rent = edgar.shift_sessions(old_fts, SESSIONS, ep.REACTION_SESSIONS)
    g = f.set_index("accession")
    for a in g.index:
        assert g.at[a, "exec"] == old_exe[a]
        assert g.at[a, "fts"] == old_fts[a]
        assert g.at[a, "reaction_entry"] == old_rent[a]
