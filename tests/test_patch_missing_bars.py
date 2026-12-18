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

    out, rep, _prov = pm.patch_bars(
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

    out, rep, _prov = pm.patch_bars(
        bars, spells, ["BK"], {}, fetch, pd.Timestamp("2016-01-01"), pd.Timestamp("2021-12-31")
    )
    assert len(out) == 1 and "error" in rep["BK"]["requests"][0]


def test_rows_without_usable_close_are_replaced_and_recorded_usable_rows_never_change():
    bars = pd.DataFrame(
        {
            "symbol": ["IP", "IP", "IP", "KO"],
            "session": pd.to_datetime(["2019-01-02", "2019-01-03", "2026-12-07", "2019-01-02"]),
            "close": [float("nan"), 0.0, 40.0, 50.0],
        }
    )
    spells = pd.DataFrame({"symbol": ["IP"], "start": pd.to_datetime(["2016-01-01"]), "end": [pd.NaT]})

    def fetch(sym, start, end, asof):
        return pd.DataFrame(
            {
                "symbol": sym,
                "session": pd.to_datetime(["2019-01-02", "2019-01-03", "2019-01-04", "2026-12-07"]),
                "close": [30.0, 31.0, float("nan"), 99.0],
            }
        )

    out, rep, prov = pm.patch_bars(
        bars, spells, ["IP"], {}, fetch, pd.Timestamp("2016-01-01"), pd.Timestamp("2026-12-11")
    )
    ip = out[out["symbol"] == "IP"].set_index("session")["close"]
    assert ip[pd.Timestamp("2019-01-02")] == 30.0 and ip[pd.Timestamp("2019-01-03")] == 31.0
    assert ip[pd.Timestamp("2026-12-07")] == 40.0  # usable row kept, fetched value ignored
    assert pd.Timestamp("2019-01-04") not in ip.index  # a fetched bar without a close is not written
    assert len(out) == 4 and out["session"].duplicated(keep=False).sum() == 2  # IP and KO share a day
    assert rep["IP"]["rows_added"] == 2 and rep["IP"]["rows_replaced"] == 2
    assert rep["IP"]["unusable_rows_before"]["rows"] == 2
    assert prov["replaced_unusable_row"].tolist() == [True, True]
    assert out[out["symbol"] == "KO"]["close"].tolist() == [50.0]


def test_keep_unusable_reproduces_patch_1():
    bars = pd.DataFrame(
        {"symbol": ["IP"], "session": pd.to_datetime(["2019-01-02"]), "close": [float("nan")]}
    )
    spells = pd.DataFrame({"symbol": ["IP"], "start": pd.to_datetime(["2016-01-01"]), "end": [pd.NaT]})

    def fetch(sym, start, end, asof):
        return pd.DataFrame({"symbol": sym, "session": pd.to_datetime(["2019-01-02"]), "close": [30.0]})

    out, rep, _ = pm.patch_bars(
        bars,
        spells,
        ["IP"],
        {},
        fetch,
        pd.Timestamp("2016-01-01"),
        pd.Timestamp("2026-12-11"),
        replace_unusable=False,
    )
    assert rep["IP"]["rows_added"] == 0 and out["close"].isna().all()
