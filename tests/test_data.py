import pandas as pd
import pytest

from pts.data.checks import validate_bars
from pts.data.free_sources import parse_ff_daily_csv
from pts.data.store import content_hash, load_snapshot, write_snapshot

FF_SAMPLE = """This file was created by CMPT_ME_BEME_RETS_DAILY using the 202610 CRSP database.
The 1-month TBill return is from Ibbotson and Associates Inc.

,Mkt-RF,SMB,HML,RF
19260701,    0.09,   -0.25,   -0.27,    0.01
19260702,    0.45,   -0.33,   -0.06,    0.01

Copyright 2026 Eugene F. Fama and Kenneth R. French
"""


def test_parse_ff_daily():
    df = parse_ff_daily_csv(FF_SAMPLE)
    assert len(df) == 2
    assert df.mkt_rf.iloc[1] == pytest.approx(0.0045)
    assert df.rf.iloc[0] == pytest.approx(0.0001)
    assert str(df.session.iloc[0].date()) == "1926-07-01"


def test_clean_synthetic_passes(synthetic, sessions):
    bars, _ = synthetic
    assert validate_bars(bars, sessions).valid


def test_missing_bad_and_stale_detected(synthetic, sessions):
    bars, _ = synthetic
    spy = bars[bars.symbol == "SPY"]
    broken = bars.drop(spy.index[10])  # missing session
    i = broken[broken.symbol == "EFA"].index[5]
    broken.loc[i, "high"] = broken.loc[i, "low"] * 0.5  # high below low
    broken = broken.drop(broken[broken.symbol == "GLD"].index[-3:])  # stale
    r = validate_bars(broken, sessions)
    assert not r.valid
    assert "SPY" in r.missing_sessions
    assert any("EFA" in s for s in r.invalid_bars)
    assert "GLD" in r.stale_symbols


def test_conflicting_duplicate_detected(synthetic, sessions):
    bars, _ = synthetic
    row = bars[bars.symbol == "SPY"].iloc[[20]].copy()
    row["close"] *= 1.01
    r = validate_bars(pd.concat([bars, row]).sort_values(["symbol", "session"]), sessions)
    assert "SPY" in r.duplicate_sessions and not r.valid


def test_snapshot_roundtrip_and_tamper(tmp_path, synthetic):
    bars, factors = synthetic
    p1 = write_snapshot({"bars": bars, "factors": factors}, {"t": 1}, root=tmp_path / "a")
    # same content -> same id; fetched_at excluded from hash
    bars2 = bars.copy()
    bars2["fetched_at"] = pd.Timestamp("2027-01-01", tz="UTC")
    p2 = write_snapshot({"bars": bars2, "factors": factors}, {"t": 2}, root=tmp_path / "b")
    assert p1.name.split("-")[1] == p2.name.split("-")[1]
    manifest, data = load_snapshot(p1)
    assert content_hash(data["bars"]) == manifest["datasets"]["bars"]["content_sha256"]
    tampered = data["bars"].copy()
    tampered.loc[0, "close"] += 1
    tampered.to_parquet(p1 / "bars.parquet", index=False)
    with pytest.raises(ValueError):
        load_snapshot(p1)
