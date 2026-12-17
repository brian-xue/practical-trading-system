import numpy as np
import pandas as pd
import pytest

from pts.features import event_dependence as ed


def frame(rows):
    df = pd.DataFrame(rows, columns=["cik", "session"])
    df["month"] = df["session"] // 21
    return df


def test_independent_events_have_no_design_effect():
    df = frame([(i, i * 30) for i in range(50)])
    p = ed.dependence_profile(df)
    assert p["deff_issuer_overlap"] == 1.0
    assert p["events_per_session"]["weighted"] == 1.0
    r = p["by_assumed_same_day_correlation"]["rho_0.05"]
    assert r["deff_two_way"] == 1.0 and r["effective_n"] == 50


def test_shared_dates_inflate_the_design_effect():
    df = frame([(i, 100) for i in range(20)] + [(100 + i, 200 + 30 * i) for i in range(20)])
    p = ed.dependence_profile(df, date_rhos=(0.1,))
    assert p["events_per_session"]["weighted"] == pytest.approx((400 + 20) / 40)
    assert p["by_assumed_same_day_correlation"]["rho_0.1"]["deff_date"] == pytest.approx(
        1 + (10.5 - 1) * 0.1, abs=0.01
    )
    assert p["share_on_sessions_with_5plus"] == 0.5


def test_overlapping_windows_of_one_issuer():
    assert ed.overlap_pairs({1: np.array([0, 10])}, 21) == pytest.approx(1 - 10 / 21)
    assert ed.overlap_pairs({1: np.array([0, 30])}, 21) == 0
    df = frame([(1, 0), (1, 10), (2, 500)])
    p = ed.dependence_profile(df)
    assert p["same_issuer_window_overlap_share"] == pytest.approx(2 / 3, abs=1e-3)
    assert p["deff_issuer_overlap"] == pytest.approx(1 + 2 * (11 / 21) / 3, abs=1e-3)


def test_sic_division_and_concentration():
    assert ed.sic_division(6022) == "H_finance"
    assert ed.sic_division("3674") == "D_manufacturing"
    assert ed.sic_division(None) == "unknown"
    c = ed.concentration(pd.Series(["a", "a", "b", "c"]))
    assert c["largest"] == "a" and c["hhi"] == pytest.approx(0.25 + 0.0625 * 2)


def test_simultaneity_counts_same_filing_and_neighbouring_days():
    ev = pd.DataFrame(
        {
            "cik": [1, 1, 1, 2],
            "filing_date": pd.to_datetime(["2015-01-05", "2015-01-06", "2015-03-01", "2015-01-05"]),
            "earnings": [True, False, False, False],
            "management_change": [False, True, True, True],
        }
    )
    s = ed.simultaneity(ev, ["management_change"])
    assert s["management_change"]["with_earnings_share"] == pytest.approx(1 / 3, abs=1e-3)


def test_missing_events_and_timestamps():
    ev = pd.DataFrame(
        {
            "cik": [1, 1, 1, 1, 2],
            "year": [2015] * 5,
            "earnings": [True, True, True, True, False],
            "filing_date": pd.to_datetime(["2015-01-05"] * 4 + ["2015-01-10"]),
            "acceptance_local": pd.to_datetime(
                ["2015-01-05 16:05", "2015-01-05 08:00", None, "2015-01-05 00:00", "2015-01-10 09:00"]
            ),
        }
    )
    my = pd.DataFrame({"cik": [1, 2, 3], "year": [2015] * 3})
    m = ed.missing_events(ev, my)
    assert m["no_8k_share"] == pytest.approx(1 / 3, abs=1e-3)
    assert m["under_3_earnings_8k_share"] == pytest.approx(2 / 3, abs=1e-3)
    t = ed.timestamp_quality(ev, pd.DatetimeIndex(["2015-01-05"]))
    assert t["acceptance_missing_share"] == 0.2
    assert t["filed_on_non_session_day_share"] == 0.2
    assert t["date_only_share"] == 0.25
