import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import pytest

from pts import forward
from pts.data.synthetic import make_synthetic
from pts.strategies import vrp

ROOT = Path(__file__).resolve().parents[1]


def _load():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location("forward_vrp", ROOT / "scripts" / "forward_vrp.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ny(s: str) -> datetime:
    return pd.Timestamp(s, tz="America/New_York").tz_convert(UTC).to_pydatetime()


def test_record_window_around_the_2026_year_end():
    mod = _load()
    # 2026-12-31 is the last session of December; 2027-01-01 is a holiday
    m, d = mod.record_dates(_ny("2026-12-31 17:00"))
    assert (m, d) == (pd.Timestamp("2026-12-31"), pd.Timestamp("2027-01-04"))
    assert mod.record_dates(_ny("2027-01-03 12:00")) == (m, d)
    assert mod.record_dates(_ny("2027-01-04 09:29")) == (m, d)
    with pytest.raises(ValueError, match="too late"):
        mod.record_dates(_ny("2027-01-04 09:30"))
    with pytest.raises(ValueError, match="too early"):
        mod.record_dates(_ny("2026-12-31 15:59"))
    # mid-month: the last month-end's window has closed
    with pytest.raises(ValueError, match="too late"):
        mod.record_dates(_ny("2027-01-15 20:00"))


def test_forecast_at_matches_the_locked_model_and_writes_a_record(tmp_path):
    mod = _load()
    sessions = pd.bdate_range("1996-01-01", "2027-01-29")
    bars, factors = make_synthetic(sessions, seed=5, trend_strength=1.0)
    spy = vrp.spy_close(bars[bars.symbol == "SPY"])
    cb = pd.DataFrame(
        {
            "session": sessions,
            "symbol": "VIX3M",
            "close": 18.0 + (spy.pct_change().abs() * 400).fillna(0).values,
        }
    )
    rf = factors.set_index("session")["rf"]
    m = pd.Timestamp("2026-12-31")
    v = mod.forecast_at(spy, cb, rf, m)
    assert set(v) >= {"vrp_har", "forecast_vrp", "forecast_mean", "n_train", "exposure_d0_h3"}
    # trains only on targets complete by the month-end: forecast months up to 2026-09-30
    assert v["last_training_pair"] <= "2026-09-30"
    assert 0.0 <= v["exposure_d0_h3"] <= 1.0
    # data past the month-end is ignored
    assert mod.forecast_at(spy, cb, rf, m) == mod.forecast_at(spy[spy.index <= m], cb, rf, m)
    e = forward.write_record(
        signal_id=mod.SIGNAL_ID,
        decision_date="2027-01-04",
        predictions=pd.DataFrame({"symbol": ["SPY"], "score": [v["forecast_vrp"]]}),
        weights=pd.DataFrame({"symbol": ["SPY"], "weight": [v["exposure_d0_h3"]]}),
        model_version="test",
        snapshot_id="snap",
        data_through=m,
        private_root=tmp_path / "private",
        public_log=tmp_path / "log.jsonl",
        now=_ny("2027-01-02 10:00"),
        extra=v,
    )
    rec = json.loads((tmp_path / "private" / mod.SIGNAL_ID / "2027-01-04.json").read_text())
    assert rec["extra"]["vrp_har"] == pytest.approx(v["vrp_har"])
    assert "forecast_mean" not in (tmp_path / "log.jsonl").read_text()
    assert forward.verify(tmp_path / "private", tmp_path / "log.jsonl")["problems"] == []
    with pytest.raises(ValueError, match="no VIX3M close"):
        mod.forecast_at(spy, cb[cb.session < m], rf, m)
    assert e["decision_date"] == "2027-01-04"
