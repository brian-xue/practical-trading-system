import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import patch_missing_bars as pm

COLS = ["symbol", "session", "close"]


def _bars(sym, days):
    return pd.DataFrame({"symbol": sym, "session": pd.to_datetime(days), "close": 1.0})[COLS]


def test_only_missing_rows_added_with_member_label_and_spell_asof():
    bars = pd.concat([_bars("STI", ["2022-05-02"]), _bars("XYZ", ["2019-01-02"])], ignore_index=True)
    spells = pd.DataFrame(
        {
            "symbol": ["STI", "AABA"],
            "start": pd.to_datetime(["2016-01-01", "2016-01-01"]),
            "end": pd.to_datetime(["2019-12-09", "2017-06-19"]),
        }
    )
    calls = []

    def fetch(sym, start, end, asof):
        calls.append((sym, str(start), str(end), str(asof)))
        if sym == "STI":  # one day already in the snapshot is not added twice
            return _bars("STI", ["2019-12-06", "2022-05-02"])
        return _bars(sym, ["2017-06-16"])

    out, rep = pm.patch_bars(
        bars,
        spells,
        ["STI", "AABA"],
        {"AABA": "YHOO"},
        fetch,
        pd.Timestamp("2016-01-01"),
        pd.Timestamp("2026-12-11"),
    )
    assert calls == [
        ("STI", "2016-01-01", "2019-12-08", "2019-12-08"),
        ("YHOO", "2016-01-01", "2017-06-18", "2017-06-18"),
    ]
    assert rep["STI"]["rows_added"] == 1 and rep["AABA"]["rows_added"] == 1
    assert set(out["symbol"]) == {"STI", "AABA", "XYZ"}  # alias stored under the member symbol
    assert len(out) == 4
    # no existing row changed
    pd.testing.assert_frame_equal(
        out[out["symbol"] == "XYZ"].reset_index(drop=True), bars.iloc[1:].reset_index(drop=True)
    )


def test_fetch_error_is_reported_not_raised():
    bars = _bars("A", ["2019-01-02"])
    spells = pd.DataFrame({"symbol": ["BK"], "start": pd.to_datetime(["2017-01-01"]), "end": [pd.NaT]})

    def fetch(*_):
        raise RuntimeError("boom")

    out, rep = pm.patch_bars(
        bars, spells, ["BK"], {}, fetch, pd.Timestamp("2016-01-01"), pd.Timestamp("2021-12-31")
    )
    assert len(out) == 1 and "error" in rep["BK"]["requests"][0]
