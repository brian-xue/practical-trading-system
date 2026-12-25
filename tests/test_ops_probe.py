"""Publication-time probe: read-only, before start_session only, never touches the ledger."""

from __future__ import annotations

import io
import json
from datetime import date, timedelta
from pathlib import Path

from pts.ops.calendar import MarketCalendar
from pts.ops.data import DataSourceError, ReplaySource
from pts.ops.ledger import Ledger
from pts.ops.probe import PROBE_FILE, probe_publication, summarize
from pts.ops.rehearsal import SimClock, synthetic_bars
from pts.ops.runner import EXIT_OK, Runner, load_config

CAL = MarketCalendar()
CFG_PATH = Path(__file__).resolve().parents[1] / "configs" / "ops" / "shadow_v1.yaml"
S1 = date(2026, 12, 21)
START = date(2027, 1, 4)
SYMS = ["SPY", "EFA", "IEF", "GLD"]


class LateSource(ReplaySource):
    """A symbol's bar for ``session`` appears only ``delay`` minutes after the close."""

    def __init__(self, rows, clock, delays):
        super().__init__(rows)
        self.clock = clock
        self.delays = delays
        self.calls = 0

    def fetch(self, symbols, start, end):
        self.calls += 1
        rows = super().fetch(symbols, start, end)
        now = self.clock()
        out = []
        for r in rows:
            d = date.fromisoformat(r["session"])
            if now >= CAL.info(d).close_utc + timedelta(minutes=self.delays.get(r["symbol"], 0)):
                out.append(r)
        return out


def _setup(tmp_path, delays, probe=True):
    rows = synthetic_bars(CAL, S1 - timedelta(days=21), S1 + timedelta(days=5))
    clock = SimClock(CAL.info(S1).close_utc)
    src = LateSource(rows, clock, delays)
    cfg = dict(load_config(CFG_PATH), start_session=START.isoformat(), version="probe-test-v1")
    r = Runner(
        cfg,
        tmp_path,
        src,
        provenance="rehearsal",
        clock=clock,
        calendar=CAL,
        code_version="test",
        log_stream=io.StringIO(),
        probe_publication=probe,
    )
    return r, clock, src


def test_probe_bounds_publication_time_and_stops_when_all_seen(tmp_path):
    r, clock, src = _setup(tmp_path, {"SPY": 40, "EFA": 40, "IEF": 70, "GLD": 100})
    for minutes in (30, 60, 90, 120, 150):
        clock.set(CAL.info(S1).close_utc + timedelta(minutes=minutes))
        assert r.run() == EXIT_OK
    calls_after_all_seen = src.calls
    clock.set(CAL.info(S1).close_utc + timedelta(minutes=180))
    assert r.run() == EXIT_OK
    assert src.calls == calls_after_all_seen  # nothing left to look for, so no request
    got = {x["symbol"]: x for x in summarize(tmp_path)}
    assert got["SPY"] == {
        "session": "2026-12-21",
        "symbol": "SPY",
        "last_absent_minutes": 30.0,
        "first_seen_minutes": 60.0,
        "first_seen_utc": got["SPY"]["first_seen_utc"],
    }
    assert got["IEF"]["last_absent_minutes"] == 60.0 and got["IEF"]["first_seen_minutes"] == 90.0
    assert got["GLD"]["last_absent_minutes"] == 90.0 and got["GLD"]["first_seen_minutes"] == 120.0


def test_probe_writes_nothing_to_the_ledger(tmp_path):
    r, clock, _ = _setup(tmp_path, {})
    clock.set(CAL.info(S1).close_utc + timedelta(minutes=30))
    r.run()
    kinds_with = [x["kind"] for x in Ledger(r.ledger_path, r.provenance).records]
    r2, clock2, _ = _setup(tmp_path / "no_probe", {}, probe=False)
    clock2.set(CAL.info(S1).close_utc + timedelta(minutes=30))
    r2.run()
    kinds_without = [x["kind"] for x in Ledger(r2.ledger_path, r2.provenance).records]
    assert kinds_with == kinds_without == ["config"] + ["init"] * 3
    assert (tmp_path / PROBE_FILE).exists() and not (tmp_path / "no_probe" / PROBE_FILE).exists()


def test_probe_is_off_by_default_outside_forward_runs(tmp_path):
    rows = synthetic_bars(CAL, S1 - timedelta(days=21), S1 + timedelta(days=5))
    cfg = dict(load_config(CFG_PATH), start_session=START.isoformat(), version="probe-test-v1")
    clock = SimClock(CAL.info(S1).close_utc + timedelta(minutes=30))
    r = Runner(
        cfg,
        tmp_path,
        ReplaySource(rows),
        provenance="rehearsal",
        clock=clock,
        calendar=CAL,
        code_version="test",
        log_stream=io.StringIO(),
    )
    assert r.probe_publication is False
    r.run()
    assert not (tmp_path / PROBE_FILE).exists()


def test_probe_never_runs_once_forward_recording_has_started(tmp_path):
    r, clock, src = _setup(tmp_path, {})
    r.start = S1  # the latest finished session is now on or after the start
    r.cfg = dict(r.cfg, start_session=S1.isoformat())
    clock.set(CAL.info(S1).close_utc + timedelta(minutes=130))
    src.available_through = S1
    r.run()
    assert not (tmp_path / PROBE_FILE).exists()


def test_failed_request_is_recorded_and_the_run_still_succeeds(tmp_path):
    class Down:
        name = "down"

        def fetch(self, symbols, start, end):
            raise DataSourceError("tiingo SPY: HTTPError: 503")

    now = CAL.info(S1).close_utc + timedelta(minutes=30)
    rec = probe_publication(Down(), CAL, SYMS, now, tmp_path)
    assert rec["present"] == rec["absent"] == []
    assert rec["unknown"] == sorted(SYMS) and "503" in rec["error"]
    rows = summarize(tmp_path)
    assert {x["symbol"] for x in rows} == set(SYMS)
    assert all(x["failed_checks"] == 1 for x in rows)
    assert all("last_absent_minutes" not in x and "first_seen_minutes" not in x for x in rows)


def test_legacy_probe_error_does_not_move_a_confirmed_bound(tmp_path):
    path = tmp_path / PROBE_FILE
    path.parent.mkdir(parents=True)
    base = {"kind": "publication_probe", "session": S1.isoformat()}
    rows = [
        dict(base, checked_utc="21:05", minutes_after_close=5, absent=["GLD"]),
        dict(base, checked_utc="21:35", minutes_after_close=35, absent=["GLD"], error="503"),
        dict(base, checked_utc="22:05", minutes_after_close=65, present=["GLD"]),
    ]
    raw = "".join(json.dumps(row) + "\n" for row in rows)
    path.write_text(raw)
    (report,) = summarize(tmp_path)
    assert report["last_absent_minutes"] == 5
    assert report["first_seen_minutes"] == 65
    assert report["failed_checks"] == 1
    assert path.read_text() == raw


def test_torn_probe_line_is_ignored(tmp_path):
    p = tmp_path / PROBE_FILE
    p.parent.mkdir(parents=True)
    p.write_text(
        json.dumps(
            {
                "kind": "publication_probe",
                "session": "2026-12-21",
                "checked_utc": "x",
                "minutes_after_close": 30.0,
                "present": ["SPY"],
                "absent": [],
            }
        )
        + '\n{"kind": "publ'
    )
    assert [r["symbol"] for r in summarize(tmp_path)] == ["SPY"]
