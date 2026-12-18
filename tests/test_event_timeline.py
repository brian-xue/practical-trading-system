"""One timeline for the historical counts, the C-1 run and the forward collectors (Brian
2026-12-18 05:31Z, item 4). Each case gives the acceptance time and the expected sessions."""

import pandas as pd
import pytest

from pts.data import edgar
from pts.data.checks import expected_sessions

SESSIONS = expected_sessions(pd.Timestamp("2019-01-01"), pd.Timestamp("2022-03-31"))
CLOSES = edgar.session_close_hours(SESSIONS)

# acceptance (New York), first response, first executable open, reaction start, reaction end,
# reaction entry
CASES = [
    ("pre-market", "2021-03-08 08:00", "2021-03-08", "2021-03-08", "2021-03-05", "2021-03-09", "2021-03-10"),
    (
        "just before the open",
        "2021-03-08 09:15",
        "2021-03-08",
        "2021-03-09",
        "2021-03-05",
        "2021-03-09",
        "2021-03-10",
    ),
    ("intraday", "2021-03-08 11:00", "2021-03-08", "2021-03-09", "2021-03-05", "2021-03-09", "2021-03-10"),
    (
        "just before the close",
        "2021-03-08 15:55",
        "2021-03-08",
        "2021-03-09",
        "2021-03-05",
        "2021-03-09",
        "2021-03-10",
    ),
    ("after hours", "2021-03-08 16:30", "2021-03-09", "2021-03-09", "2021-03-08", "2021-03-10", "2021-03-11"),
    (
        "late evening",
        "2021-03-08 21:00",
        "2021-03-09",
        "2021-03-09",
        "2021-03-08",
        "2021-03-10",
        "2021-03-11",
    ),
    (
        "Friday after the close",
        "2021-03-12 17:00",
        "2021-03-15",
        "2021-03-15",
        "2021-03-12",
        "2021-03-16",
        "2021-03-17",
    ),
    ("Saturday", "2021-03-13 11:00", "2021-03-15", "2021-03-15", "2021-03-12", "2021-03-16", "2021-03-17"),
    (
        "exchange holiday (Good Friday)",
        "2021-04-02 10:00",
        "2021-04-05",
        "2021-04-05",
        "2021-04-01",
        "2021-04-06",
        "2021-04-07",
    ),
    (
        "evening before a holiday",
        "2021-04-01 16:30",
        "2021-04-05",
        "2021-04-05",
        "2021-04-01",
        "2021-04-06",
        "2021-04-07",
    ),
    (
        "Monday holiday (MLK day)",
        "2021-01-18 12:00",
        "2021-01-19",
        "2021-01-19",
        "2021-01-15",
        "2021-01-20",
        "2021-01-21",
    ),
    (
        "before a 13:00 early close",
        "2019-11-29 12:30",
        "2019-11-29",
        "2019-12-02",
        "2019-11-27",
        "2019-12-02",
        "2019-12-03",
    ),
    (
        "after a 13:00 early close",
        "2019-11-29 13:30",
        "2019-12-02",
        "2019-12-02",
        "2019-11-29",
        "2019-12-03",
        "2019-12-04",
    ),
    (
        "window ends on an early close",
        "2019-11-27 10:00",
        "2019-11-27",
        "2019-11-29",
        "2019-11-26",
        "2019-11-29",
        "2019-12-02",
    ),
]


@pytest.mark.parametrize(("name", "acc", "fms", "exe", "start", "end", "rentry"), CASES)
def test_timeline_cases(name, acc, fms, exe, start, end, rentry):
    local = pd.Series(pd.to_datetime([acc]))
    m = edgar.event_timeline(local, SESSIONS, CLOSES, estimand="mean").iloc[0]
    r = edgar.event_timeline(local, SESSIONS, CLOSES, estimand="reaction").iloc[0]
    day = lambda x: str(pd.Timestamp(x).date())  # noqa: E731
    assert day(m["first_market_response_session"]) == fms, name
    assert day(m["first_executable_open"]) == exe, name
    assert day(m["portfolio_entry_session"]) == exe, name
    assert day(r["reaction_window_start"]) == start, name
    assert day(r["reaction_window_end"]) == end, name
    assert day(r["portfolio_entry_session"]) == rentry, name
    # the reaction signal is known only after the window's last close, and entry is after that
    assert r["signal_available_timestamp"] > pd.Timestamp(end) + pd.Timedelta(hours=13)
    assert (
        pd.Timestamp(r["portfolio_entry_session"]) + pd.Timedelta(hours=9.5)
        >= r["signal_available_timestamp"]
    )
    # the mean trade never opens before the acceptance time plus the processing delay
    assert pd.Timestamp(m["portfolio_entry_session"]) + pd.Timedelta(hours=9.5) >= pd.Timestamp(
        acc
    ) + pd.Timedelta(minutes=30)
    # exit is the 21st session counted from entry
    pos = SESSIONS.get_loc(pd.Timestamp(m["portfolio_entry_session"]))
    assert m["portfolio_exit_session"] == SESSIONS[pos + 20]


def test_intraday_example_from_the_review():
    """Monday 11:00: the reaction window is anchored on Monday (the market's first response),
    the mean trade opens Tuesday, the reaction trade Wednesday."""
    local = pd.Series(pd.to_datetime(["2021-03-08 11:00"]))
    r = edgar.event_timeline(local, SESSIONS, CLOSES, estimand="reaction").iloc[0]
    assert r["first_market_response_session"] == pd.Timestamp("2021-03-08")
    assert r["first_executable_open"] == pd.Timestamp("2021-03-09")
    assert r["portfolio_entry_session"] == pd.Timestamp("2021-03-10")


@pytest.mark.parametrize(
    ("raw", "local", "exe"),
    [
        ("2021-03-12T13:15:00Z", "2021-03-12 08:15", "2021-03-12"),  # EST, UTC-5: 08:15, trades that open
        ("2021-03-15T13:15:00Z", "2021-03-15 09:15", "2021-03-16"),  # EDT, UTC-4: 09:15, next open
        ("2021-11-05T13:15:00Z", "2021-11-05 09:15", "2021-11-08"),  # EDT before the switch back
        ("2021-11-08T14:15:00Z", "2021-11-08 09:15", "2021-11-09"),  # EST after it
    ],
)
def test_daylight_saving_transitions(raw, local, exe):
    loc = edgar.acceptance_local(pd.Series([raw]), "utc")
    assert loc.iloc[0] == pd.Timestamp(local)
    m = edgar.event_timeline(loc, SESSIONS, CLOSES, estimand="mean").iloc[0]
    assert m["first_executable_open"] == pd.Timestamp(exe)


def test_appending_a_later_filing_does_not_change_an_earlier_timeline():
    a = pd.Series(pd.to_datetime(["2021-03-08 16:30"]))
    b = pd.Series(pd.to_datetime(["2021-03-08 16:30", "2021-03-09 11:00"]))
    one = edgar.event_timeline(a, SESSIONS, CLOSES, estimand="reaction")
    two = edgar.event_timeline(b, SESSIONS, CLOSES, estimand="reaction")
    pd.testing.assert_frame_equal(one, two.iloc[:1])


def test_unknown_estimand_is_refused():
    with pytest.raises(ValueError):
        edgar.event_timeline(pd.Series(pd.to_datetime(["2021-03-08 11:00"])), SESSIONS, CLOSES, estimand="x")
