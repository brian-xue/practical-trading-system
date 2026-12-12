from datetime import UTC, date, datetime

import pandas as pd

from pts.data import tiingo
from pts.data.checks import expected_sessions, validate_bars
from pts.data.store import resolve_snapshot, write_snapshot

SAMPLE = [
    {
        "date": "2008-10-09T00:00:00.000Z",
        "open": 95.0,
        "high": 97.0,
        "low": 90.0,
        "close": 91.0,
        "volume": 1000.0,
        "adjOpen": 70.0,
        "adjHigh": 71.5,
        "adjLow": 66.3,
        "adjClose": 67.0,
        "adjVolume": 1000.0,
        "divCash": 0.0,
        "splitFactor": 1.0,
    },
    {
        "date": "2008-10-10T00:00:00.000Z",
        "open": 90.0,
        "high": 92.0,
        "low": 84.0,
        "close": 89.0,
        "volume": 2000.0,
        "adjOpen": 66.3,
        "adjHigh": 67.8,
        "adjLow": 61.9,
        "adjClose": 65.6,
        "adjVolume": 2000.0,
        "divCash": 0.0,
        "splitFactor": 1.0,
    },
]


def test_tiingo_maps_adjusted_fields_and_passes_checks():
    bars = tiingo.tiingo_bars("SPY", SAMPLE, datetime(2026, 12, 12, tzinfo=UTC))
    assert list(bars.close) == [67.0, 65.6] and list(bars.open) == [70.0, 66.3]
    assert (bars.source == "tiingo").all() and (bars.adjustment == "all").all()
    assert bars.session.iloc[0] == pd.Timestamp("2008-10-09")
    sessions = expected_sessions(pd.Timestamp("2008-10-09"), pd.Timestamp("2008-10-10"))
    assert validate_bars(bars, sessions).valid


def test_token_goes_in_header_not_url(monkeypatch):
    seen = {}

    class Resp:
        def raise_for_status(self):
            pass

        def json(self):
            return SAMPLE

    def fake_get(url, params=None, headers=None, timeout=None):
        seen.update(url=url, params=params, headers=headers)
        return Resp()

    monkeypatch.setattr(tiingo.requests, "get", fake_get)
    out = tiingo.fetch_tiingo_json("SPY", date(2008, 10, 9), date(2008, 10, 10), "SECRET123")
    assert out == SAMPLE
    assert "SECRET123" not in seen["url"] and "SECRET123" not in str(seen["params"])
    assert seen["headers"]["Authorization"] == "Token SECRET123"


def test_calendar_covers_windows_older_than_twenty_years():
    s = expected_sessions(pd.Timestamp("2000-01-03"), pd.Timestamp("2000-01-31"))
    assert s[0] == pd.Timestamp("2000-01-03") and len(s) == 20


def test_latest_by_name_picks_newest_of_that_name(tmp_path):
    bars = tiingo.tiingo_bars("SPY", SAMPLE, datetime(2026, 12, 12, tzinfo=UTC))
    t0, t1 = datetime(2026, 12, 12, 1, tzinfo=UTC), datetime(2026, 12, 12, 2, tzinfo=UTC)
    a = write_snapshot({"bars": bars}, {"config": {"name": "x"}}, root=tmp_path, created_at=t0)
    b = write_snapshot({"bars": bars.iloc[:1]}, {"config": {"name": "y"}}, root=tmp_path, created_at=t1)
    assert resolve_snapshot("latest:x", tmp_path) == a
    assert resolve_snapshot("latest:y", tmp_path) == b
    assert resolve_snapshot("latest", tmp_path) == b
