import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

from pts.data.checks import expected_sessions

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("a3_audit", ROOT / "scripts" / "a3_audit.py")
au = importlib.util.module_from_spec(spec)
spec.loader.exec_module(au)


def _curve(sessions, seed, drift):
    rng = np.random.default_rng(seed)
    return pd.Series(np.cumprod(1 + drift + 0.01 * rng.standard_normal(len(sessions))), index=sessions)


def _setup(tmp_path):
    sessions = expected_sessions(pd.Timestamp("2022-01-31"), pd.Timestamp("2026-12-11"))
    led = tmp_path / "ledger" / "trials.jsonl"
    led.parent.mkdir()
    runs = tmp_path / "runs"
    rows = []
    for i, (v, seed) in enumerate([("primary", 1), ("ew_scored", 2)]):
        run_id = f"r{i}"
        d = runs / "locked" / run_id
        d.mkdir(parents=True)
        pd.DataFrame({"strategy": _curve(sessions, seed, 0.0003)}).to_parquet(d / "equity.parquet")
        rows.append(
            {
                "trial_id": f"A-3-{13 + i:04d}",
                "hypothesis": "A-3",
                "purpose": "locked_validation",
                "run_id": run_id,
                "data_snapshot": "s",
                "window": {"start": "2022-01-31", "end": "2026-12-11"},
                "config": {
                    "a3": {"variant": v},
                    "data": {"first_decision": "2022-01-31"},
                    "membership_universe": {"dataset": "membership"},
                },
                "locked": {"signal_id": au.a3.SIGNAL_ID},
            }
        )
    led.write_text("".join(json.dumps(r) + "\n" for r in rows))
    etf = pd.DataFrame(
        {
            t: _curve(
                expected_sessions(pd.Timestamp("2022-01-03"), pd.Timestamp("2026-12-16")), 10 + k, 0.0003
            )
            for k, t in enumerate(au.a3.ETFS)
        }
    )
    return led, runs, etf, sessions


def test_complete_months_drop_partial_december(tmp_path, monkeypatch):
    led, runs, etf, _sessions = _setup(tmp_path)
    monkeypatch.setattr(au, "etf_closes", lambda: etf)
    rc = au.main(
        ["--ledger", str(led), "--runs-dir", str(runs), "--report-dir", str(tmp_path / "rep"), "--skip-ic"]
    )
    assert rc == 0
    rep = json.loads(next((tmp_path / "rep").glob("a3_audit__*.json")).read_text())
    e = rep["economic"]
    assert e["reported_months"] == 59 and e["complete_months"] == 58
    assert e["dropped_month_ends"] == ["2026-12-31"]
    p = e["variants"]["primary"]
    assert p["reported"]["original_lag"]["n"] == 59 and p["complete_months"]["original_lag"]["n"] == 58
    # ETFs end later (12-16) but are measured on the strategy's own month-end sessions
    assert e["etf_alignment"]["months"] == 58 and e["etf_alignment"]["last"] == "2026-11-30"
    t = p["complete_months"]["original_lag"]
    assert t["superior_to_margin"]["t"] < t["superior_to_zero"]["t"]
    rows = [json.loads(x) for x in led.read_text().splitlines()]
    d = rows[-1]
    assert d["purpose"] == "diagnostic_reuse" and d["locked"]["confirmatory"] is False
    assert d["locked"]["diagnostic_of"] == ["A-3-0013", "A-3-0014"] and d["trial_id"] == "A-3-0003"


def test_complete_month_series_matches_reported_months():
    sessions = expected_sessions(pd.Timestamp("2022-01-31"), pd.Timestamp("2022-06-30"))
    eq = _curve(sessions, 3, 0.0)
    full = au.complete_month_ends(eq.index, eq.index.max())
    assert len(full) == 6  # January to June are all complete when the data reaches June 30
    sess = eq.index.to_series().groupby(eq.index.to_period("M")).max()
    m = au.monthly_on_sessions(eq, pd.DatetimeIndex(sess.to_numpy()))
    ref = au.e1.monthly(eq)
    ref.index = ref.index.as_unit("ns")
    pd.testing.assert_series_equal(m, ref, check_names=False, check_freq=False)


def test_ic_audit_drops_the_partial_last_decision():
    rng = np.random.default_rng(0)
    dates = pd.DatetimeIndex(["2026-09-30", "2026-10-30", "2026-11-30"])
    idx = pd.MultiIndex.from_product([dates, [f"S{i}" for i in range(40)]], names=["date", "symbol"])
    nf = pd.DataFrame(
        rng.standard_normal((len(idx), len(au.a2.PRICE_FEATURES) + 2)),
        index=idx,
        columns=["comp", "label", *au.a2.PRICE_FEATURES],
    )
    out = au.ic_audit(nf, pd.Timestamp("2026-12-11"), "comp")
    assert out["decisions_reported"] == 3 and out["decisions_complete"] == 2
    assert out["dropped_decisions"] == ["2026-11-30"]
