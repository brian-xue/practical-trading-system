"""Phase 5 shadow runner: restart safety, data failures, deadlines, halt, immutability, audit."""

from __future__ import annotations

import io
import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from pts.ops.calendar import MarketCalendar
from pts.ops.data import DataSourceError, ReplaySource
from pts.ops.ledger import Ledger, RunLock, canonical
from pts.ops.rehearsal import SimClock, run_scenario, synthetic_bars
from pts.ops.runner import EXIT_ERROR, EXIT_OK, EXIT_RETRY, Runner, audit, load_config

CAL = MarketCalendar()
CFG_PATH = Path(__file__).resolve().parents[1] / "configs" / "ops" / "shadow_v1.yaml"
START = date(2026, 11, 30)
READY = timedelta(minutes=125)


def make(tmp_path, *, fault=None, start=START, cfg=None, provenance="rehearsal", rows=None):
    cfg = dict(cfg or load_config(CFG_PATH), start_session=start.isoformat(), version="test-v1")
    rows = (
        rows
        if rows is not None
        else synthetic_bars(CAL, start - timedelta(days=21), start + timedelta(days=40))
    )
    clock = SimClock(CAL.info(start).close_utc)
    src = ReplaySource(rows, fault=fault)
    r = Runner(
        cfg,
        tmp_path,
        src,
        provenance=provenance,
        clock=clock,
        calendar=CAL,
        code_version="test",
        log_stream=io.StringIO(),
    )
    return r, clock, src


def at(r, clock, src, s: date, delta=READY):
    t = CAL.info(s).close_utc + delta
    clock.set(t)
    src.available_through = CAL.latest_finished(t, timedelta(0))
    return r.run()


def decisions(r):
    led = Ledger(r.ledger_path, r.provenance)
    return {
        (x["payload"]["portfolio"], x["payload"]["session"]): x["payload"]["action"]
        for x in led.of_kind("decision")
    }


def test_normal_run_and_idempotent_rerun(tmp_path):
    r, clock, src = make(tmp_path)
    for s in CAL.sessions_between(START, date(2026, 12, 2)):
        assert at(r, clock, src, s) == EXIT_OK
    led = Ledger(r.ledger_path, "rehearsal")
    n = len(led.records)
    d = decisions(r)
    assert d[("P0", "2026-11-30")] == "TRADE" and d[("P0", "2026-12-01")] == "HOLD"
    assert d[("P1", "2026-12-01")] == "TRADE"  # first decision of December: scheduled rebalance
    assert at(r, clock, src, date(2026, 12, 2)) == EXIT_OK  # duplicate scheduled run
    assert len(Ledger(r.ledger_path, "rehearsal").records) == n
    assert audit(Ledger(r.ledger_path, "rehearsal"), r.cfg, CAL) == []


def test_catch_up_after_downtime_records_missed_then_acts(tmp_path):
    r, clock, src = make(tmp_path)
    assert at(r, clock, src, date(2026, 12, 4)) == EXIT_OK  # host was down since the start
    d = decisions(r)
    for s in CAL.sessions_between(START, date(2026, 12, 3)):
        assert d[("P0", s.isoformat())] == "MISSED"  # never a backdated decision
    assert d[("P0", "2026-12-04")] == "TRADE"  # first decision that could still reach the open
    led = Ledger(r.ledger_path, "rehearsal")
    assert all(
        led.get(f"session_done:{s.isoformat()}") for s in CAL.sessions_between(START, date(2026, 12, 4))
    )
    assert audit(led, r.cfg, CAL) == []


def test_missed_deadline_is_recorded_not_backfilled(tmp_path):
    r, clock, src = make(tmp_path)
    s = START
    nxt = CAL.next_session(s)
    clock_t = CAL.info(nxt).open_utc - timedelta(minutes=10)  # past the 30-minute deadline
    clock.set(clock_t)
    src.available_through = s
    assert r.run() == EXIT_OK
    assert set(decisions(r).values()) == {"MISSED"}


def test_missing_bar_retries_then_skips_after_final_attempt(tmp_path):
    def fault(latest, rows, attempt):
        return [x for x in rows if not (x["session"] == "2026-12-01" and x["symbol"] == "GLD")]

    r, clock, src = make(tmp_path, fault=fault)
    at(r, clock, src, START)
    assert at(r, clock, src, date(2026, 12, 1)) == EXIT_RETRY
    assert ("P0", "2026-12-01") not in decisions(r)
    final = (
        CAL.info(date(2026, 12, 2)).open_utc - timedelta(minutes=60) - CAL.info(date(2026, 12, 1)).close_utc
    )
    assert at(r, clock, src, date(2026, 12, 1), final + timedelta(minutes=1)) == EXIT_OK
    d = decisions(r)
    assert d[("P1", "2026-12-01")] == "SKIP"  # partial data: no rebalance on a missing price
    led = Ledger(r.ledger_path, "rehearsal")
    data = led.payload("data:2026-12-01")
    assert data["status"] == "partial" and "GLD" in data["problems"]
    book = led.payload("book:P0:2026-12-01")
    assert book["book"]["mark_age"]["GLD"] == 1  # last valid mark carried, never zero


def test_failed_requests_retry_and_never_write(tmp_path):
    def fault(latest, rows, attempt):
        if latest == "2026-12-01" and attempt < 2:
            raise DataSourceError("HTTP 503")
        return rows

    r, clock, src = make(tmp_path, fault=fault)
    at(r, clock, src, START)
    n = len(Ledger(r.ledger_path, "rehearsal").records)
    assert at(r, clock, src, date(2026, 12, 1)) == EXIT_RETRY
    led = Ledger(r.ledger_path, "rehearsal")
    assert led.get("data:2026-12-01") is None and len(led.of_kind("data_attempt")) >= 1
    assert all(x["kind"] in ("data_attempt", "alert") for x in led.records[n:])
    assert at(r, clock, src, date(2026, 12, 1), READY + timedelta(minutes=30)) == EXIT_RETRY
    assert at(r, clock, src, date(2026, 12, 1), READY + timedelta(minutes=60)) == EXIT_OK
    assert decisions(r)[("P1", "2026-12-01")] == "TRADE"


def test_halt_switch_records_halted(tmp_path):
    r, clock, src = make(tmp_path)
    at(r, clock, src, START)
    (tmp_path / "HALT").write_text("test\n")
    at(r, clock, src, date(2026, 12, 1))
    assert decisions(r)[("P1", "2026-12-01")] == "HALTED"


def test_crash_mid_session_resumes_without_duplicates(tmp_path):
    class Crash(Runner):
        armed = True

        def _decide(self, name, s, data, book):
            if self.armed and name == "P1":
                self.armed = False
                raise SystemExit("kill")
            return super()._decide(name, s, data, book)

    r, clock, src = make(tmp_path)
    r.__class__ = Crash
    with pytest.raises(SystemExit):
        at(r, clock, src, START)
    led = Ledger(r.ledger_path, "rehearsal")
    assert led.get("decision:P0:2026-11-30") and not led.get("decision:P1:2026-11-30")
    assert at(r, clock, src, START) == EXIT_OK
    ref, rc, rs = make(tmp_path / "ref")
    at(ref, rc, rs, START)
    skip = ("alert", "data_attempt", "recovery")
    a = {x["key"]: x["payload"] for x in Ledger(r.ledger_path, "rehearsal").records if x["kind"] not in skip}
    b = {
        x["key"]: x["payload"] for x in Ledger(ref.ledger_path, "rehearsal").records if x["kind"] not in skip
    }
    assert a == b


def test_torn_write_is_quarantined_and_run_continues(tmp_path):
    r, clock, src = make(tmp_path)
    at(r, clock, src, START)
    with open(r.ledger_path, "ab") as fh:
        fh.write(b'{"seq": 9, "key": "deci')
    assert at(r, clock, src, date(2026, 12, 1)) == EXIT_OK
    led = Ledger(r.ledger_path, "rehearsal")
    assert led.of_kind("recovery") and list(r.ledger_path.parent.glob("*.torn.*"))
    assert audit(led, r.cfg, CAL) == []


def test_concurrent_run_is_skipped(tmp_path):
    r, clock, src = make(tmp_path)
    tmp_path.mkdir(exist_ok=True)
    with RunLock(tmp_path / "run.lock").hold():
        assert at(r, clock, src, START) == EXIT_OK
    assert not r.ledger_path.exists()


def test_tampered_ledger_stops_with_critical_alert(tmp_path):
    r, clock, src = make(tmp_path)
    at(r, clock, src, START)
    lines = r.ledger_path.read_text().splitlines()
    i = next(n for n, x in enumerate(lines) if json.loads(x)["key"] == "decision:P0:2026-11-30")
    rec = json.loads(lines[i])
    rec["payload"]["orders"][0]["qty"] += 1
    lines[i] = canonical(rec)
    r.ledger_path.write_text("\n".join(lines) + "\n")
    assert at(r, clock, src, date(2026, 12, 1)) == EXIT_ERROR
    alerts = [json.loads(x) for x in (tmp_path / "alerts.jsonl").read_text().splitlines()]
    assert alerts[-1]["level"] == "critical"


def test_changed_config_under_same_version_is_refused(tmp_path):
    r, clock, src = make(tmp_path)
    at(r, clock, src, START)
    before = r.ledger_path.read_bytes()
    cfg = dict(r.cfg)
    cfg["weights"] = dict(cfg["weights"], SPY=0.5, IEF=0.2)
    r2, c2, s2 = make(tmp_path, cfg=cfg)
    assert at(r2, c2, s2, date(2026, 12, 1)) == EXIT_ERROR
    after = r.ledger_path.read_bytes()
    assert after.startswith(before)  # history unchanged; only the alert event is appended
    added = [json.loads(x) for x in after[len(before) :].decode().splitlines()]
    assert [x["kind"] for x in added] == ["alert"] and added[0]["payload"]["level"] == "critical"


def test_forward_ledger_refuses_replayed_data(tmp_path):
    r, clock, src = make(tmp_path, provenance="forward")
    assert at(r, clock, src, START) == EXIT_ERROR
    assert Ledger(r.ledger_path, "forward").of_kind("decision") == []


def test_revised_bar_is_flagged_not_rewritten(tmp_path):
    rows = synthetic_bars(CAL, START - timedelta(days=21), START + timedelta(days=40))
    r, clock, src = make(tmp_path, rows=rows)
    at(r, clock, src, START)
    first = Ledger(r.ledger_path, "rehearsal").payload("data:2026-11-30")
    for x in rows:
        if x["session"] == "2026-11-30" and x["symbol"] == "SPY":
            x["close"] = round(x["close"] * 1.01, 4)
    r2, c2, s2 = make(tmp_path, rows=rows)
    at(r2, c2, s2, date(2026, 12, 1))
    led = Ledger(r.ledger_path, "rehearsal")
    assert led.payload("data:2026-11-30") == first
    assert any(k.startswith("revision:2026-11-30:SPY") for k in (x["key"] for x in led.records))


def test_full_rehearsal_scenario_is_consistent(tmp_path):
    a = run_scenario(tmp_path / "a", process_faults=True)
    run_scenario(tmp_path / "b", process_faults=False)
    cfg = a["cfg"]
    la = Ledger(tmp_path / "a" / "ledger" / f"{cfg['version']}.jsonl", "rehearsal")
    lb = Ledger(tmp_path / "b" / "ledger" / f"{cfg['version']}.jsonl", "rehearsal")
    skip = ("alert", "data_attempt", "recovery")
    ka = {x["key"]: x["payload"] for x in la.records if x["kind"] not in skip}
    kb = {x["key"]: x["payload"] for x in lb.records if x["kind"] not in skip}
    assert ka == kb
    assert audit(la, cfg, CAL) == [] and audit(lb, cfg, CAL) == []
    assert len(CAL.sessions_between(date(2026, 11, 16), date(2027, 1, 8))) >= 20
    assert -9 in a["codes"]["2026-12-01"]
