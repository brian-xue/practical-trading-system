"""Boundary cases for filing timestamps and the first executable session (Stage 2 audit, item 4)."""

import pandas as pd
import pytest

from pts.data import edgar
from pts.data.checks import expected_sessions

SESSIONS = expected_sessions(pd.Timestamp("2019-01-01"), pd.Timestamp("2022-01-31"))
CLOSES = edgar.session_close_hours(SESSIONS)


def ts(*xs):
    return pd.Series(pd.to_datetime(list(xs)))


def test_early_close_hours_are_known():
    assert CLOSES[pd.Timestamp("2019-12-24")] == 13.0
    assert CLOSES[pd.Timestamp("2019-11-29")] == 13.0  # day after Thanksgiving
    assert CLOSES[pd.Timestamp("2019-12-23")] == 16.0


def test_first_tradable_session_boundaries():
    got = edgar.first_tradable_session(
        ts(
            "2021-03-10 15:59:59",  # before the close: same day
            "2021-03-10 16:00:00",  # exactly at the close: next session
            "2021-03-10 08:00:00",  # pre-market: same day
            "2021-03-13 11:00:00",  # Saturday: Monday
            "2021-04-02 10:00:00",  # Good Friday holiday: Monday
            "2019-12-24 14:00:00",  # after a 13:00 early close: next session
            "2019-12-24 12:30:00",  # before the early close: same day
        ),
        SESSIONS,
        close_hours=CLOSES,
    )
    assert list(got.dt.strftime("%Y-%m-%d")) == [
        "2021-03-10",
        "2021-03-11",
        "2021-03-10",
        "2021-03-15",
        "2021-04-05",
        "2019-12-26",
        "2019-12-24",
    ]


def test_without_close_hours_an_early_close_is_missed():
    # the old behaviour, kept as the default for earlier reports: treats 14:00 on 24 Dec as before the close
    got = edgar.first_tradable_session(ts("2019-12-24 14:00:00"), SESSIONS)
    assert got.iloc[0] == pd.Timestamp("2019-12-24")


def test_utc_reading_handles_daylight_saving():
    raw = pd.Series(
        [
            "2021-03-12T21:05:00.000Z",  # EST (UTC-5): 16:05 New York
            "2021-03-15T20:05:00.000Z",  # EDT (UTC-4): 16:05 New York
            "2021-11-08T02:30:00.000Z",  # after midnight UTC: 21:30 on 7 Nov New York
        ]
    )
    loc = edgar.acceptance_local(raw, "utc")
    assert list(loc.dt.strftime("%Y-%m-%d %H:%M")) == [
        "2021-03-12 16:05",
        "2021-03-15 16:05",
        "2021-11-07 21:30",
    ]
    east = edgar.acceptance_local(raw, "eastern")
    assert east.iloc[0].hour == 21  # the Eastern reading puts the same filing five hours later


def test_choose_reading_prefers_the_one_matching_filing_dates():
    # filings truly accepted at 16:30-19:00 New York, written as UTC with a Z
    ny = pd.to_datetime(["2021-03-10 16:30", "2021-03-10 18:00", "2021-07-01 19:00", "2021-07-02 09:15"])
    raw = pd.Series(ny.tz_localize("America/New_York").tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%S.000Z"))
    filing = pd.Series(pd.to_datetime(["2021-03-10", "2021-03-11", "2021-07-02", "2021-07-02"]))
    bdays = edgar.edgar_business_days(pd.Timestamp("2021-01-01"), pd.Timestamp("2021-12-31"))
    reading, match = edgar.choose_acceptance_reading(raw, filing, bdays, min_match=0.95)
    assert reading == "utc" and match["utc"] == 1.0 and match["eastern"] < 1.0


def test_executable_session_uses_the_next_open_after_processing():
    got = edgar.executable_session(
        ts(
            "2021-03-10 09:10:00",  # 09:40 after processing: missed the open, next day
            "2021-03-10 08:45:00",  # 09:15: same day's open
            "2021-03-10 16:05:00",  # after the close: next open
            "2021-03-12 18:00:00",  # Friday evening: Monday
        ),
        SESSIONS,
        processing_minutes=30,
    )
    assert list(got.dt.strftime("%Y-%m-%d")) == ["2021-03-11", "2021-03-10", "2021-03-11", "2021-03-15"]


def test_reaction_window_and_trade_after_it():
    fts = ts("2021-03-10")
    w = edgar.reaction_window(fts, SESSIONS)
    assert w.loc[0, "base_close"] == pd.Timestamp("2021-03-08")
    assert w.loc[0, "end_close"] == pd.Timestamp("2021-03-11")
    assert w.loc[0, "executable"] == pd.Timestamp("2021-03-12")
    # an after-close announcement on Friday: day 0 is Monday, trade Wednesday
    fts2 = edgar.first_tradable_session(ts("2021-03-12 16:05"), SESSIONS, close_hours=CLOSES)
    w2 = edgar.reaction_window(fts2, SESSIONS)
    assert w2.loc[0, "executable"] == pd.Timestamp("2021-03-17")


def test_date_only_information_is_never_early():
    # an XBRL filing dated Friday is used from Monday's open
    got = edgar.date_only_executable(ts("2021-03-12", "2021-04-01"), SESSIONS)
    assert list(got.dt.strftime("%Y-%m-%d")) == ["2021-03-15", "2021-04-05"]


@pytest.mark.parametrize("processing", [0, 30, 120])
def test_compound_signal_waits_for_its_latest_input(processing):
    ear = edgar.reaction_window(ts("2021-03-10"), SESSIONS)["executable"]
    sue = edgar.date_only_executable(ts("2021-03-19"), SESSIONS)
    both = pd.concat([ear, sue], axis=1).max(axis=1)
    assert both.iloc[0] == pd.Timestamp("2021-03-22")
