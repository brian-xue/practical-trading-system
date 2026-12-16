import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from pts.data import cboe
from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic
from pts.strategies import vrp

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


VIX_CSV = "DATE,OPEN,HIGH,LOW,CLOSE\n01/02/1990,17.24,17.24,17.24,17.24\n01/03/1990,18.19,18.19,18.19,18.19\n"
SKEW_CSV = "DATE,SKEW\n1990-01-02,126.09\n1990-01-03,123.34\n"
PC_CSV = (
    "CBOE TOTAL EXCHANGE VOLUME,,,,\nNotes line,,,,\n"
    "DATE,CALL,PUT,TOTAL,P/C Ratio\n11/1/2006,976510,623929,1600439,0.64\n11/2/2006,1,1,2,1.0\n"
)


def test_parse_cboe_files():
    v = cboe.parse_index(VIX_CSV, "VIX")
    assert list(v["close"]) == [17.24, 18.19] and v["session"].iloc[0] == pd.Timestamp("1990-01-02")
    s = cboe.parse_index(SKEW_CSV, "SKEW")
    assert s["close"].iloc[1] == 123.34 and s["open"].isna().all()
    pc = cboe.parse_put_call(PC_CSV, "total")
    assert list(pc["ratio"]) == [0.64, 1.0]


def test_expanding_rank_uses_only_the_past():
    x = pd.Series([3.0, 1.0, 2.0, 5.0, 0.0])
    r = vrp.expanding_rank(x, min_history=3)
    assert r.iloc[:2].isna().all()
    assert r.iloc[2] == 0.5 and r.iloc[3] == 1.0 and r.iloc[4] == 0.0
    # changing a later value never changes an earlier rank
    y = x.copy()
    y.iloc[4] = 99.0
    assert vrp.expanding_rank(y, 3).iloc[:4].equals(r.iloc[:4])


def _cboe_frame(sessions, spy_close, seed=1):
    rng = np.random.default_rng(seed)
    r = np.log(spy_close).diff().fillna(0.0)
    vol = r.rolling(21, min_periods=5).std().bfill() * np.sqrt(252) * 100
    vix = (vol * 1.15 + rng.normal(0, 1, len(vol))).clip(lower=9)
    rows = []
    for sym, scale, start in (("VIX", 1.0, sessions[0]), ("VIX3M", 1.05, pd.Timestamp("2007-12-04"))):
        v = (vix * scale)[sessions >= start]
        rows.append(
            pd.DataFrame(
                {
                    "session": v.index,
                    "symbol": sym,
                    "open": v.values,
                    "high": v.values,
                    "low": v.values,
                    "close": v.values,
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def test_signals_are_point_in_time():
    sessions = pd.bdate_range("1996-01-01", "2012-12-31")
    bars, _ = make_synthetic(sessions, assets={"SPY": (0.08, 0.17)}, seed=5)
    spy = bars.set_index("session")["close"]
    cb = _cboe_frame(sessions, spy)
    dates = pd.DatetimeIndex(spy.resample("ME").last().index)
    dates = pd.DatetimeIndex([spy.index[spy.index <= d][-1] for d in dates])
    full = vrp.signals(spy, cb, dates, 1)
    cut = dates[100]
    part = vrp.signals(spy[spy.index <= cut], cb[cb["session"] <= cut], dates[dates <= cut], 1)
    pd.testing.assert_series_equal(full.loc[cut], part.loc[cut])
    h3 = vrp.signals(spy, cb, dates, 3)
    assert h3["vrp_har"][h3.index < "2007-12-01"].isna().all()  # VIX3M starts Dec 2007


def test_overlay_never_exceeds_the_sleeve():
    sessions = pd.bdate_range("1996-01-01", "2012-12-31")
    bars, _ = make_synthetic(sessions, seed=5)
    close = bars.pivot(index="session", columns="symbol", values="close")
    spy_hist = bars[bars["symbol"] == "SPY"]
    cb = _cboe_frame(sessions, close["SPY"])
    base = {"name": "fixed", "weights": {"SPY": 1.0}}
    w0 = vrp.vrp_overlay_weights(close[["SPY"]], base=base, signal="none")
    w1 = vrp.vrp_overlay_weights(
        close[["SPY"]], base=base, signal="vrp_har", spy_history=spy_hist, cboe_indices=cb
    )
    assert (w1 <= w0.reindex(w1.index) + 1e-12).all().all() and (w1 >= 0).all().all()
    assert w1["SPY"].nunique() > 5
    with pytest.raises(ValueError):
        vrp.vrp_overlay_weights(close[["SPY"]], base=base, signal="vix_level")


def test_repo_d0_config_expands_to_fourteen_trials():
    mod = _load("d0_vrp")
    configs = mod.expand()
    assert len(configs) == 14
    for c in configs:
        assert c["hypothesis"] == "D-0" and c["stage"] == 2 and c["data"]["end"] == "2021-12-31"
        assert c["strategy"]["name"] == "vrp_overlay" and "lookbacks" not in c["strategy"]["params"]
    names = {c["name"] for c in configs}
    assert "d0_vrp__equity__none" in names and "d0_vrp__crisis__vrp_har_h3" in names


def test_d0_script_end_to_end_on_synthetic_data(tmp_path):
    sessions = pd.bdate_range("1996-01-01", "2021-12-31")
    bars, factors = make_synthetic(sessions, seed=11, trend_strength=1.0)
    cb = _cboe_frame(sessions, bars[bars.symbol == "SPY"].set_index("session")["close"])
    snap = write_snapshot(
        {"bars": bars, "factors": factors, "spy_history": bars[bars.symbol == "SPY"], "cboe_indices": cb},
        {"name": "etf_cboe_v1"},
        root=tmp_path / "snaps",
    )
    mod = _load("d0_vrp")
    rc = mod.main(
        [
            "run",
            "--snapshot",
            snap.name,
            "--data-root",
            str(tmp_path / "snaps"),
            "--no-log",
            "--report-dir",
            str(tmp_path / "rep"),
        ]
    )
    assert rc == 0
    rep = yaml.safe_load((tmp_path / "rep" / f"vrp__{snap.name}.json").read_text())
    assert set(rep["overlays"]) == {"equity", "crisis"}
    eq = rep["overlays"]["equity"]
    assert eq["h3"]["window_start"] >= "2010-11-30"
    assert set(eq["h1"]["vs_controls"]) == {"vrp_trailing", "har_vol"}
    assert rep["predictive"]["h1"]["vrp_har"]["out_of_sample"]["n"] > 0
    rc = mod.main(
        [
            "diagnose",
            "--snapshot",
            snap.name,
            "--data-root",
            str(tmp_path / "snaps"),
            "--report-dir",
            str(tmp_path / "rep"),
        ]
    )
    assert rc == 0
    diag = yaml.safe_load((tmp_path / "rep" / f"vrp_diagnostic__{snap.name}.json").read_text())
    assert diag["post_hoc"] is True
    assert len(diag["h3"]["vrp_har"]["non_overlapping"]) == 3
    assert len(diag["h1"]["vrp_har"]["non_overlapping"]) == 1
