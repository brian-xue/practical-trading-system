import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import missing_history_check as m

from pts.data.checks import expected_sessions


def test_snapshot_view_finds_bars_the_reuse_guard_drops():
    sessions = expected_sessions(pd.Timestamp(2015, 6, 1), pd.Timestamp(2026, 12, 31))
    late = sessions[(sessions >= pd.Timestamp(2025, 1, 1)) & (sessions < pd.Timestamp(2025, 3, 1))]
    early = sessions[(sessions >= pd.Timestamp(2018, 1, 1)) & (sessions < pd.Timestamp(2018, 3, 1))]
    bars = pd.DataFrame({"symbol": "XX", "session": list(early) + list(late)})
    spells = pd.DataFrame(
        {"symbol": ["XX"], "start": [pd.Timestamp(2016, 1, 4)], "end": [pd.Timestamp(2020, 1, 2)]}
    )
    v = m.snapshot_view("XX", bars, spells, sessions)
    assert v["raw_bars"] == len(early) + len(late)
    assert len(v["raw_segments"]) == 2
    assert [d["first"] for d in v["segments_dropped_by_reuse_guard"]] == [str(late[0].date())]
    assert v["bars_2017_2021_after_guard"] == len(early)
    assert v["panel_coverage_window_bars_2017_2021_after_guard"] == len(early)
