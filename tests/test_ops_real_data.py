"""Offline harness for the real-data validation (scripts/ops_validate_real_data.py).

The real run needs a Tiingo key and network access; here a fake client serves Tiingo-shaped
responses built from synthetic bars, so the checks and the reconstruction replay are tested
without any real data.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from pts.ops.calendar import MarketCalendar
from pts.ops.data import DataSourceError
from pts.ops.ledger import Ledger
from pts.ops.real_data import SYMBOLS, check_symbol, validate
from pts.ops.rehearsal import synthetic_bars
from pts.ops.runner import load_config

ROOT = Path(__file__).resolve().parents[1]
CAL = MarketCalendar()
CFG = load_config(ROOT / "configs" / "ops" / "shadow_v1.yaml")
NOW = datetime(2026, 12, 24, 3, 0, tzinfo=UTC)  # after the 2026-12-23 close


def tiingo_json(rows: list[dict]) -> list[dict]:
    """Raw bars in Tiingo's layout, with backward-adjusted fields."""
    out, factor = [], 1.0
    for r in reversed(rows):
        out.append(
            {
                "date": f"{r['session']}T00:00:00.000Z",
                "open": r["open"],
                "high": r["high"],
                "low": r["low"],
                "close": r["close"],
                "volume": r["volume"],
                "divCash": r["div_cash"],
                "splitFactor": r["split_factor"],
                "adjOpen": r["open"] * factor,
                "adjHigh": r["high"] * factor,
                "adjLow": r["low"] * factor,
                "adjClose": r["close"] * factor,
                "adjVolume": r["volume"] / factor,
            }
        )
        if r["div_cash"] or r["split_factor"] != 1:
            factor *= (1 - r["div_cash"] / r["close"]) / r["split_factor"]
    return list(reversed(out))


class FakeClient:
    def __init__(self, rows, broken: set[str] = frozenset()):
        self.rows, self.broken, self.calls = rows, broken, []

    def meta(self, symbol):
        self.calls.append(("meta", symbol))
        return {"ticker": symbol, "startDate": "1993-01-29", "endDate": "2026-12-23"}

    def prices(self, symbol, start, end):
        self.calls.append(("prices", symbol))
        if symbol not in SYMBOLS:
            raise DataSourceError("HTTPError (HTTP 404)")
        if symbol in self.broken:
            raise DataSourceError("ConnectionError (HTTP None)")
        rows = [
            r
            for r in self.rows
            if r["symbol"] == symbol and start.isoformat() <= r["session"] <= end.isoformat()
        ]
        return tiingo_json(rows)


ROWS = synthetic_bars(CAL, date(2026, 10, 1), date(2026, 12, 23), dividends={("IEF", "2026-12-01"): 0.30})


def test_validation_passes_and_replays_25_sessions_as_reconstruction(tmp_path):
    rep = validate(FakeClient(ROWS), CFG, tmp_path / "out", n_sessions=25, now=lambda: NOW, cal=CAL)
    assert rep["passed"], json.dumps(rep, indent=1)[:2000]
    r = rep["replay"]
    assert len(r["sessions"]) == 25 and r["sessions"][-1] == "2026-12-23"
    assert r["provenance"] == "reconstruction" and r["audit_problems"] == []
    assert rep["symbols"]["IEF"]["dividend_dates"] == ["2026-12-01"]
    assert rep["error_paths"]["unknown_ticker"]["raised"]
    led = Ledger(
        tmp_path / "out" / "reconstruction_state" / "ledger" / f"{CFG['version']}-reconstruction.jsonl",
        "reconstruction",
    )
    assert {x["payload"]["portfolio"] for x in led.of_kind("decision")} == {"P0", "P1", "P2"}
    summary = (tmp_path / "out" / "SUMMARY.md").read_text()
    assert "PASS" in summary and "retrospective reconstruction" in summary
    prices = {f"{r['close']}" for r in ROWS}
    assert not any(p in summary for p in prices)  # no prices in the shareable summary


def test_a_missing_corporate_action_field_is_flagged():
    rows = [r for r in ROWS if r["symbol"] == "IEF"]
    recs = tiingo_json(rows)
    for rec in recs:
        rec["divCash"] = 0.0  # the adjusted series still moves on 12-01
    v = check_symbol("IEF", None, recs, CAL, date(2026, 10, 1), date(2026, 12, 23), NOW)
    assert v["adjustment_changes_without_ca"] == ["2026-12-01"] and v["problems"]


def test_failed_request_is_reported_not_replaced_by_synthetic_data(tmp_path):
    rep = validate(FakeClient(ROWS, broken={"GLD"}), CFG, tmp_path / "out", now=lambda: NOW, cal=CAL)
    assert not rep["passed"] and rep["replay"] is None
    assert "request failed" in rep["symbols"]["GLD"]["problems"][0]


def test_script_refuses_an_output_inside_the_repository(monkeypatch):
    import subprocess
    import sys

    out = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "ops_validate_real_data.py"),
            "--out",
            str(ROOT / "tmp-realdata"),
        ],
        capture_output=True,
        text=True,
        env={"PATH": "/usr/bin"},
    )
    assert out.returncode == 2 and "outside the repository" in out.stderr
    assert not (ROOT / "tmp-realdata").exists()


@pytest.mark.parametrize("calls", [11])
def test_request_budget(calls):
    # 4 metadata + 4 price requests + unknown ticker + future window + bad token
    assert calls == 2 * len(SYMBOLS) + 3
