"""Eligible-sample power (C-0 Amendment 4): filters, taxonomy and timing, on synthetic events."""

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import c0_eligible_power as ep  # noqa: E402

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


def test_earnings_within_one_day_either_side():
    f = frame(
        [
            (1, "e", "2019-05-02", "2019-05-02 16:05", "2.02,9.01"),
            (1, "a", "2019-05-03", "2019-05-03 08:00", "1.01"),  # one day after earnings
            (1, "b", "2019-05-06", "2019-05-06 08:00", "1.01"),  # four days after
            (2, "c", "2019-05-03", "2019-05-03 08:00", "1.01"),  # other issuer
        ]
    )
    near = ep.earnings_within(f, 1)
    assert list(near) == [True, True, False, False]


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
