"""S2-0 Mac scripts run end to end on a synthetic snapshot with the SEC client stubbed, so a
real-data run fails only on things this machine cannot see (network, real filings)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd

from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic_members

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class FakeSec:
    def __init__(self, *a, **k):
        pass

    def ticker_list(self):
        return {}

    def submissions(self, cik):
        # cik 1: merged at the end with a cash price in the closing 8-K; cik 2: bankrupt
        last = FakeSec.last[cik]
        d = lambda days: str((last + pd.Timedelta(days=days)).date())  # noqa: E731
        if cik == 1:
            rows = [("DEFM14A", d(-60), "", "x1", "p.htm"), ("8-K", d(1), "2.01,5.01", "x2", "close.htm")]
        else:
            rows = [("8-K", d(-20), "1.03", "y1", "q.htm")]
        recent = {
            k: []
            for k in (
                "accessionNumber",
                "filingDate",
                "acceptanceDateTime",
                "form",
                "items",
                "primaryDocument",
            )
        }
        for form, date, items, acc, prim in rows:
            for k, v in zip(recent, (acc, date, date, form, items, prim), strict=True):
                recent[k].append(v)
        return [{"filings": {"recent": recent, "files": []}}]

    def cached_bytes(self, url, name, refresh=False):
        return b"<p>converted into the right to receive $50.00 in cash</p>"


def test_delisting_sec_script_end_to_end(tmp_path, monkeypatch):
    sessions = pd.bdate_range("2019-01-01", periods=900)
    bars, spells = make_synthetic_members(sessions, n_stocks=20)
    snap = write_snapshot(
        {"bars": bars, "membership": spells}, {"config": {"name": "t"}}, root=tmp_path / "snaps"
    )
    mod = _load("s2_0_delisting_sec")
    leavers = spells.dropna(subset=["end"])["symbol"].tolist()
    lasts = bars[bars["symbol"].isin(leavers)].groupby("symbol")["session"].max()
    a, b = leavers[0], leavers[1]
    FakeSec.last = {1: lasts[a], 2: lasts[b]}
    f345 = pd.DataFrame(
        {
            "cik": [1, 2],
            "ticker": [a, b],
            "filing_date": [lasts[a] - pd.Timedelta(days=100)] * 2,
            "issuer_name": ["A", "B"],
        }
    )
    monkeypatch.setattr(mod.edgar, "SecClient", FakeSec)
    monkeypatch.setattr(mod, "form345_filings", lambda *a, **k: f345)
    monkeypatch.setattr(mod, "OUT", tmp_path / "out")
    monkeypatch.setattr(mod, "resolve_snapshot", lambda s: snap)
    monkeypatch.setenv("SEC_USER_AGENT", "Test test@example.com")
    monkeypatch.setattr(sys, "argv", ["x", "--snapshot", snap.name])
    assert mod.main() == 0
    rep = json.loads(next((tmp_path / "out").glob("delisting_sec__*.json")).read_text())
    rows = {r["symbol"]: r for r in rep["rows"]}
    assert rows[a]["sec_class"] == "sec_merger" and rows[a]["cash_per_share"] == 50.0
    assert rows[b]["sec_class"] == "sec_bankruptcy"
    assert all(r["sec_class"] == "unmapped" for s, r in rows.items() if s not in (a, b))
    assert rep["imputed_share"] > 0
    # no market prices in the committed report
    assert "close" not in json.dumps(rep["rows"]).replace("closing", "")


def test_extreme_moves_script_end_to_end(tmp_path, monkeypatch):
    sessions = pd.bdate_range("2019-01-01", periods=900)
    bars, spells = make_synthetic_members(sessions, n_stocks=8)
    d = sessions[700]
    bars.loc[(bars["symbol"] == "S002") & (bars["session"] >= d), "close"] *= 18.0  # a splice
    snap = write_snapshot(
        {"bars": bars, "membership": spells}, {"config": {"name": "t"}}, root=tmp_path / "snaps"
    )
    audit = tmp_path / "audit"
    audit.mkdir()
    move = {
        "key": "S002",
        "session": str(d.date()),
        "logret": 2.9,
        "cause": "unverified_other",
        "month_return": 22.0,
    }
    (audit / f"stage1_audit__{snap.name}.json").write_text(
        json.dumps({"extremes": {"largest_unverified_stock_months": [move]}})
    )
    mod = _load("s2_0_extreme_moves")
    win = bars[bars["symbol"] == "S002"].set_index("session")

    def fake_bars(client, symbols, lo, hi, adjustment="all", asof=None):
        w = win.loc[str(lo) : str(hi)].reset_index()
        if adjustment == "raw":
            w = w.assign(close=w["close"].where(w["session"] < d, w["close"] / 18.0 * 0.15))
        return w

    def fake_tiingo(key, lo, hi, token):
        w = win.loc[str(lo) : str(hi)]
        return [
            {
                "date": str(s.date()) + "T00:00:00.000Z",
                "close": c,
                "adjClose": c,
                "splitFactor": 1.0,
                "divCash": 0.0,
            }
            for s, c in w["close"].items()
        ]

    FakeSec.last = {1: d, 2: d}
    monkeypatch.setattr(mod.alpaca, "make_client", lambda *a: object())
    monkeypatch.setattr(mod.alpaca, "fetch_daily_bars", fake_bars)
    monkeypatch.setattr(mod.tiingo, "fetch_tiingo_json", fake_tiingo)
    monkeypatch.setattr(mod.edgar, "SecClient", FakeSec)
    monkeypatch.setattr(
        mod,
        "quarter_filings",
        lambda *a: pd.DataFrame(
            {
                "cik": [1],
                "ticker": ["S002"],
                "filing_date": [d - pd.Timedelta(days=30)],
                "issuer_name": ["S two"],
            }
        ),
    )
    monkeypatch.setattr(mod, "alpaca_keys", lambda: ("k", "s"))
    monkeypatch.setattr(mod, "resolve_snapshot", lambda s: snap)
    monkeypatch.setattr(mod, "AUDIT", audit)
    monkeypatch.setattr(mod, "OUT", tmp_path / "out")
    monkeypatch.setattr(mod, "LOCAL", tmp_path / "local")
    monkeypatch.setenv("SEC_USER_AGENT", "Test test@example.com")
    monkeypatch.setenv("TIINGO_API_KEY", "x")
    monkeypatch.setattr(sys, "argv", ["x", "--snapshot", snap.name])
    assert mod.main() == 0
    rep = json.loads(next((tmp_path / "out").glob("extreme_moves__*.json")).read_text())
    m = rep["moves"][0]
    assert abs(m["snapshot_logret"] - m["alpaca_all_asof_before_logret"]) < 1e-9
    assert m["alpaca_raw_asof_before_logret"] < 0  # the holder's view: a loss
    assert any("raw and adjusted" in h for h in m["hints"])
    assert m["cik"] == 1 and m["filings"]
    assert "close" not in json.dumps(m).replace("closing", "").replace("close.htm", "")
